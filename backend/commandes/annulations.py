"""Geste « annulation du non-livré » : solde tout ou partie du reste d'une commande, avec
une cause et un motif, sans bouger de stock (M-8 ; H5, H43, B11 ; ADR 0003, 0007, 0008).

Ordre (T105, comme `livrer`, T100) :
1. clé déjà connue (`stock.gestes.rejeu`, nature `annulation`) : même auteur,
   l'annulation est rendue sans rien écrire ; autre auteur ou autre nature,
   `CleDejaUtilisee` (ADR 0007, T72) ;
2. droit `commandes.annuler_non_livre` (`RefusMetier` avec `details["droit"]`, T77) ;
   cause connue (`rupture`, `client`, `erreur` ; H43, la base le refuse aussi, B11) ;
   motif non vide (H5) ; lignes : `None` pour toute la commande, sinon paires (id de
   l'article, quantité) lues par `stock.gestes.lire_lignes` (au moins une) ;
3. dans une seule transaction :
   - `verrouiller_commande` (FOR UPDATE de la commande en premier, puis périmètre du
     magasin : ADR 0008, B10) ; la clé relue sous ce verrou ;
   - pas datée avant sa commande (B7, H45) ;
   - reste lu sous le verrou (`restes_a_livrer` : commandé − livré − annulé) ; toute la
     commande = chaque reste positif, « Rien à annuler » si tout est nul (T106) ;
     sinon chaque ligne : article de la commande, quantité au plus égale au reste
     (`controler_annulation`) ; refus réunis à la forme de T74 ;
   - un seul appel à `enregistrer_operation` (nature `annulation`, site = magasin de la
     commande, aucune ligne de mouvement, motif), qui juge date, périmètre et archivage ;
   - détail `Annulation` et `LigneAnnulation`, puis `figer_et_solder` : `figee_le` à la
     première livraison ou annulation, `soldee_le` quand plus rien ne reste (date
     réelle la plus tardive des livraisons et annulations, T107).

Une cause « rupture » n'exige pas un manque de stock constaté : le geste est explicite
(H5, H56). Aucun chemin de livraison n'annule : `livrer` propose seulement (T104).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import transaction

from metier.commandes import controler_annulation, controler_cause_annulation
from metier.dates import controler_ordre
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from referentiels.models import Article
from stock.gestes import exiger_droit, lire_lignes, rejeu
from stock.models import Nature
from stock.services import Enregistrement, Ligne, enregistrer_operation

from .models import Annulation, Commande, LigneAnnulation, LigneCommande
from .services import (
    _lever,
    _refus_de_ligne,
    figer_et_solder,
    restes_a_livrer,
    verrouiller_commande,
)

DROIT = "commandes.annuler_non_livre"
GESTE = "d'annuler le non-livré"
RIEN_A_ANNULER = "Rien à annuler : la commande n'a plus de reste à livrer."


@dataclass(frozen=True)
class AnnulationFaite:
    """Ce que rend le geste : l'annulation relue en base (son opération en
    `annulation.operation`), et si elle existait déjà (rejeu de la clé)."""

    annulation: Annulation
    deja_enregistree: bool


def annuler_non_livre(
    utilisateur,
    commande: Commande | int,
    *,
    date_reelle: datetime,
    cle: UUID,
    cause: str,
    motif: str,
    lignes: Iterable[tuple[object, object]] | None = None,
    maintenant: datetime | None = None,
) -> AnnulationFaite:
    """Annule le non-livré de lignes d'une commande (`lignes`), ou de toute la commande
    (`lignes=None`), ou lève l'erreur qui dit pourquoi.

    Erreurs : `RefusMetier` (droit absent : `details["droit"]` ; lignes refusées :
    `details["lignes"]`), `SiteNonAutorise` (403), `CleDejaUtilisee` (409).
    """
    deja = rejeu(utilisateur, cle, Nature.ANNULATION)
    if deja is not None:
        return _relue(deja)
    exiger_droit(utilisateur, DROIT, GESTE)
    cause = controler_cause_annulation(cause)
    if not isinstance(motif, str) or not motif.strip():
        raise RefusMetier("Une annulation du non-livré porte un motif (H5).")
    lues = None
    if lignes is not None:
        lues = lire_lignes(lignes, lire_quantite, "Une annulation porte au moins un article.")

    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, commande)
        deja = rejeu(utilisateur, cle, Nature.ANNULATION)
        if deja is not None:
            return _relue(deja)
        controler_ordre(date_reelle, commande.date_reelle, geste="annulation", parent="commande")
        annulees = _toute_la_commande(commande) if lues is None else _choisir(commande, lues)

        enregistrement = enregistrer_operation(
            utilisateur,
            nature=Nature.ANNULATION,
            site=commande.magasin_id,
            date_reelle=date_reelle,
            cle=cle,
            lignes=[],  # aucun mouvement (H5, ADR 0003)
            motif=motif.strip(),
            maintenant=maintenant,
        )
        if enregistrement.deja_enregistree:  # sous le verrou, ne devrait pas arriver
            return _relue(enregistrement)

        annulation = Annulation.objects.create(
            operation=enregistrement.operation, commande=commande, cause=cause
        )
        LigneAnnulation.objects.bulk_create(
            LigneAnnulation(annulation=annulation, ligne_commande=ligne, quantite=q)
            for ligne, q in annulees
        )
        figer_et_solder(commande, maintenant=maintenant)
        return AnnulationFaite(Annulation.objects.get(pk=annulation.pk), deja_enregistree=False)


def _relue(enregistrement: Enregistrement) -> AnnulationFaite:
    return AnnulationFaite(
        Annulation.objects.get(operation=enregistrement.operation), deja_enregistree=True
    )


def _toute_la_commande(commande: Commande) -> list[tuple[LigneCommande, Decimal]]:
    """Chaque ligne qui a un reste positif, pour tout son reste (T106)."""
    restes = restes_a_livrer(commande)
    annulees = [
        (ligne, restes[ligne.article_id])
        for ligne in commande.lignes.all()
        if restes[ligne.article_id] > 0
    ]
    if not annulees:
        raise RefusMetier(RIEN_A_ANNULER)
    return annulees


def _choisir(commande: Commande, lues: list[Ligne]) -> list[tuple[LigneCommande, Decimal]]:
    """Chaque ligne demandée : (ligne de commande, quantité) ; tous les refus réunis
    (article hors de la commande, quantité au-delà du reste lu sous le verrou)."""
    par_article = {ligne.article_id: ligne for ligne in commande.lignes.all()}
    articles = Article.objects.in_bulk({demandee.article for demandee in lues})
    restes = restes_a_livrer(commande)
    refus: list[dict] = []
    annulees = []
    for rang, demandee in enumerate(lues, start=1):
        article = articles[demandee.article]  # existe : lu par `lire_lignes`
        ligne = par_article.get(demandee.article)
        try:
            if ligne is None:
                raise RefusMetier("cet article n'est pas dans la commande.")
            controler_annulation(restes[demandee.article], demandee.quantite)
        except RefusMetier as erreur:
            message = RefusMetier(f"{article} : {erreur.message}")
            refus.append(_refus_de_ligne(rang, article, commande.magasin_id, message))
        else:
            annulees.append((ligne, demandee.quantite))
    _lever(refus)
    return annulees
