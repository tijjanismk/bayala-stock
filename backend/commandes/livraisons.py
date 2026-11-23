"""Geste « livraison » : marchandise remise au client pour une commande (M-7 ; H2, H5,
T28 ; ADR 0003, 0004, 0007, 0008).

Ordre (T100) :
1. clé déjà connue (`stock.gestes.rejeu`, nature `livraison`) : même auteur, la
   livraison est rendue sans rien écrire ; autre auteur ou autre nature,
   `CleDejaUtilisee` (ADR 0007, T72) ;
2. droit `commandes.livrer` (`RefusMetier` avec `details["droit"]`, T77 ; un
   utilisateur inactif le reçoit) ; lignes lues par `stock.gestes.lire_lignes` (au
   moins une ; paires (id de l'article, quantité), refus réunis à la forme de T74) ;
3. dans une seule transaction :
   - `verrouiller_commande` (FOR UPDATE de la commande en premier, puis périmètre :
     ADR 0008, B10) ; la clé relue sous ce verrou (le second de deux envois
     simultanés de la même clé y attendait) ;
   - site saisi = magasin de la commande (H2, T102) ; livraison pas datée avant sa
     commande (B7) ;
   - chaque ligne : article de la commande, quantité au plus égale au reste lu sous
     le verrou (`restes_a_livrer`) ;
   - un seul appel à `enregistrer_operation` (site = magasin, −q par ligne), qui juge
     date, archivage et stock ; stock insuffisant : son refus est relevé avec le
     manque de chaque ligne et dit que l'annulation du non-livré est possible, sans
     rien annuler ni figer (H5, T104) ;
   - détail `Livraison` et `LigneLivraison`, puis un seul UPDATE de la commande :
     `figee_le` à la première livraison (heure du serveur, T101), `soldee_le` quand
     tout reste est nul (date réelle de la livraison qui solde, T101 ; T28).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from metier.commandes import controler_livraison, controler_site_de_livraison
from metier.dates import controler_ordre
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from referentiels.models import Article, Site
from stock.gestes import exiger_droit, lire_lignes, rejeu
from stock.models import Nature
from stock.services import Enregistrement, Ligne, enregistrer_operation

from .models import Commande, LigneCommande, LigneLivraison, Livraison
from .services import (
    _lever,
    _refus_de_ligne,
    restes_a_livrer,
    verrouiller_commande,
)

DROIT = "commandes.livrer"
GESTE = "de livrer une commande"
ANNULATION_POSSIBLE = (
    "Stock insuffisant : l'annulation du non-livré de ces lignes est possible (H5) ; "
    "rien n'a été livré ni annulé."
)


@dataclass(frozen=True)
class LivraisonFaite:
    """Ce que rend le geste : la livraison relue en base (son opération en
    `livraison.operation`), et si elle existait déjà (rejeu de la clé, T103)."""

    livraison: Livraison
    deja_enregistree: bool


def livrer(
    utilisateur,
    commande: Commande | int,
    *,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    maintenant: datetime | None = None,
) -> LivraisonFaite:
    """Livre des lignes d'une commande, ou lève l'erreur qui dit pourquoi.

    Erreurs : `RefusMetier` (droit absent : `details["droit"]` ; lignes refusées :
    `details["lignes"]`, avec disponible et manque pour le stock, et
    `details["annulation_possible"]`), `SiteNonAutorise` (403), `CleDejaUtilisee` (409).
    """
    deja = rejeu(utilisateur, cle, Nature.LIVRAISON)
    if deja is not None:
        return _relue(deja)
    exiger_droit(utilisateur, DROIT, GESTE)
    site_id = site.pk if isinstance(site, Site) else site
    if not isinstance(site_id, int) or isinstance(site_id, bool):
        site_id = None  # jamais égal au magasin : refusé sous le verrou
    lues = lire_lignes(lignes, lire_quantite, "Une livraison porte au moins un article.", site_id)

    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, commande)
        deja = rejeu(utilisateur, cle, Nature.LIVRAISON)
        if deja is not None:
            return _relue(deja)
        controler_site_de_livraison(site_id, commande.magasin_id, str(commande.magasin))
        controler_ordre(date_reelle, commande.date_reelle, geste="livraison", parent="commande")
        servies = _servir(commande, lues)

        try:
            enregistrement = enregistrer_operation(
                utilisateur,
                nature=Nature.LIVRAISON,
                site=commande.magasin_id,
                date_reelle=date_reelle,
                cle=cle,
                lignes=[Ligne(article=ligne.article_id, quantite=-q) for ligne, q in servies],
                maintenant=maintenant,
            )
        except RefusMetier as refus:
            refusees = refus.details.get("lignes") or []
            if any(ligne.get("manque") for ligne in refusees):
                raise RefusMetier(
                    f"{refus.message} {ANNULATION_POSSIBLE}",
                    lignes=refusees,
                    annulation_possible=True,
                ) from None
            raise
        if enregistrement.deja_enregistree:  # sous le verrou, ne devrait pas arriver
            return _relue(enregistrement)

        livraison = Livraison.objects.create(operation=enregistrement.operation, commande=commande)
        LigneLivraison.objects.bulk_create(
            LigneLivraison(livraison=livraison, ligne_commande=ligne, quantite=q)
            for ligne, q in servies
        )
        _figer_et_solder(commande, enregistrement, maintenant)
        return LivraisonFaite(Livraison.objects.get(pk=livraison.pk), deja_enregistree=False)


def _relue(enregistrement: Enregistrement) -> LivraisonFaite:
    return LivraisonFaite(
        Livraison.objects.get(operation=enregistrement.operation), deja_enregistree=True
    )


def _servir(commande: Commande, lues: list[Ligne]) -> list[tuple[LigneCommande, Decimal]]:
    """Chaque ligne demandée : (ligne de commande, quantité) ; tous les refus réunis
    (article hors de la commande, quantité au-delà du reste lu sous le verrou)."""
    par_article = {ligne.article_id: ligne for ligne in commande.lignes.all()}
    articles = Article.objects.in_bulk({demandee.article for demandee in lues})
    restes = restes_a_livrer(commande)  # la seule source du reste (M-8 et M-9 l'étendent)
    refus: list[dict] = []
    servies = []
    for rang, demandee in enumerate(lues, start=1):
        article = articles[demandee.article]  # existe : lu par `lire_lignes`
        ligne = par_article.get(demandee.article)
        try:
            if ligne is None:
                raise RefusMetier("cet article n'est pas dans la commande.")
            reste = restes[demandee.article]
            controler_livraison(reste, demandee.quantite)
        except RefusMetier as erreur:
            message = RefusMetier(f"{article} : {erreur.message}")
            refus.append(_refus_de_ligne(rang, article, commande.magasin_id, message))
        else:
            servies.append((ligne, demandee.quantite))
    _lever(refus)
    return servies


def _figer_et_solder(
    commande: Commande, enregistrement: Enregistrement, maintenant: datetime | None
) -> None:
    """Un seul UPDATE : `figee_le` à la première livraison, `soldee_le` si tout reste est
    nul (`restes_a_livrer`, relu sous le même verrou, livraison qu'on vient d'écrire
    comprise)."""
    champs = []
    if commande.figee_le is None:
        commande.figee_le = maintenant or timezone.now()
        champs.append("figee_le")
    if commande.soldee_le is None and not any(restes_a_livrer(commande).values()):
        commande.soldee_le = enregistrement.operation.date_reelle
        champs.append("soldee_le")
    if champs:
        commande.save(update_fields=champs)
