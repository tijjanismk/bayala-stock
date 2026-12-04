"""Geste « commande livrée dans le même geste » (A-16 ; ADR 0007, 0015, 0022).

Enchaîne `creer_commande` et `livrer_depuis_sites` dans une seule transaction, sous une
seule clé d'idempotence, celle du geste :

- la commande porte la clé K ; la livraison porte `uuid5(K, "livraison")`, et les livraisons
  des autres sites la dérivation de T340 appliquée à cette clé (T660) ;
- sans « livrer maintenant », l'effet est celui de la création seule, au-delà du stock si
  besoin (« notre commande est la source ») ;
- avec « livrer maintenant », chaque ligne part de son site (aucune répartition donnée à
  part) ; le droit `commandes.livrer` s'ajoute à celui de saisir, vérifié avant d'écrire ;
  si une ligne ne peut pas être livrée (article ou site archivé, borne du solde), tout
  est refusé : ni commande ni opération (T662) ; le stock, lui, ne refuse rien : la commande
  est livrée même au-delà du stock écrit, qui devient négatif (ADR 0027, M-25) ;
- la livraison a la date réelle de la commande (T663) ;
- rejeu de la clé, même auteur : rien n'est écrit, la commande est rendue avec les livraisons
  que le geste a écrites, aucune s'il n'a pas livré ; le serveur ne compare pas les contenus
  (ADR 0007, T661). Autre auteur : `CleDejaUtilisee`. La clé dérivée déjà prise par une
  livraison d'une autre commande : `CleDejaUtilisee`, rien d'écrit (T362, T666).
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid5

from django.db import transaction

from metier.erreurs import RefusMetier
from referentiels.models import Client, Site
from stock.gestes import exiger_droit
from stock.services import CleDejaUtilisee, StockApres

from .livraisons import DROIT as DROIT_LIVRER
from .livraisons import GESTE as GESTE_LIVRER
from .livraisons import livrer_depuis_sites, relire_livraisons
from .models import Commande, Livraison
from .services import LigneDemandee, commande_deja_enregistree, creer_commande


@dataclass(frozen=True)
class CommandeLivree:
    """La commande relue en base, ses livraisons par id de site croissant (aucune si elle
    n'est pas livrée), et si le geste existait déjà (rejeu de la clé)."""

    commande: Commande
    livraisons: tuple[Livraison, ...]
    deja_enregistree: bool
    stocks: tuple[StockApres, ...] = ()  # A-30 : constats des livraisons, vides au rejeu


def cle_de_la_livraison(cle: UUID) -> UUID:
    """La clé de la livraison d'un geste « commande livrée » : dérivée de celle du geste."""
    return uuid5(cle, "livraison")


def regrouper_par_site(commande: Commande) -> tuple[list, list[int]]:
    """Les lignes de la commande en envois (site de la ligne, lignes), dans l'ordre de leur
    saisie, et le rang saisi de chaque ligne regroupée (pour redire un refus dans l'ordre
    saisi, T642) : chaque ligne part de son site (ADR 0022)."""
    groupes: dict[int, list[tuple[int, object]]] = {}
    lignes = commande.lignes.order_by("pk")
    for rang, ligne in enumerate(lignes, start=1):
        groupes.setdefault(ligne.site_id, []).append((rang, ligne))
    envois = [
        (site, [(ligne.article_id, ligne.quantite, site) for _, ligne in groupe])
        for site, groupe in groupes.items()
    ]
    return envois, [rang for groupe in groupes.values() for rang, _ in groupe]


def remettre_les_rangs(refus: RefusMetier, rangs: list[int]) -> RefusMetier:
    """Un refus de ligne compte le rang dans l'ordre des envois ; on le rend dans l'ordre où
    le client a saisi ses lignes (T642)."""
    lignes = [
        {**ligne, "rang": rangs[ligne["rang"] - 1]} if isinstance(ligne.get("rang"), int) else ligne
        for ligne in refus.details.get("lignes") or []
    ]
    return RefusMetier(refus.message, **{**refus.details, "lignes": lignes})


def creer_et_livrer(
    utilisateur,
    *,
    client: Client | int,
    magasin: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: list[LigneDemandee],
    reference: object = None,
    livrer_maintenant: bool = False,
    maintenant: datetime | None = None,
) -> CommandeLivree:
    """Crée la commande et, si `livrer_maintenant`, la livre depuis les sites de ses lignes,
    ou lève l'erreur qui dit pourquoi, sans rien écrire.

    Erreurs : celles de `creer_commande` et de `livrer_depuis_sites` : `RefusMetier` (droit
    absent : `details["droit"]`, `commandes.saisir_commande` ou `commandes.livrer` ; lignes
    refusées : `details["lignes"]`, au rang saisi, avec leur site), `SiteNonAutorise`
    (403), `CleDejaUtilisee` (409).
    """
    deja = commande_deja_enregistree(utilisateur, cle)
    if deja is not None:
        return _rendue(utilisateur, deja.commande, cle)
    if livrer_maintenant:
        exiger_droit(utilisateur, DROIT_LIVRER, GESTE_LIVRER)  # avant d'écrire quoi que ce soit

    with transaction.atomic():
        creation = creer_commande(
            utilisateur,
            client=client,
            magasin=magasin,
            date_reelle=date_reelle,
            cle=cle,
            lignes=lignes,
            reference=reference,
            maintenant=maintenant,
        )
        if creation.deja_enregistree:  # même clé en même temps : le geste est déjà écrit
            return _rendue(utilisateur, creation.commande, cle)
        if not livrer_maintenant:
            return CommandeLivree(creation.commande, (), deja_enregistree=False)
        envois, rangs = regrouper_par_site(creation.commande)
        try:
            faites = livrer_depuis_sites(
                utilisateur,
                creation.commande,
                date_reelle=date_reelle,
                cle=cle_de_la_livraison(cle),
                envois=envois,
                maintenant=maintenant,
            )
        except RefusMetier as refus:
            if not refus.details.get("lignes"):
                raise
            raise remettre_les_rangs(refus, rangs) from None
        if faites.deja_enregistree:  # la commande est neuve : la clé dérivée est à un autre geste
            raise CleDejaUtilisee()  # rien n'est gardé, commande comprise (T362, T666)
        commande = Commande.objects.get(pk=creation.commande.pk)  # figée par la livraison
        return CommandeLivree(
            commande, faites.livraisons, deja_enregistree=False, stocks=faites.stocks
        )


def _rendue(utilisateur, commande: Commande, cle: UUID) -> CommandeLivree:
    """Le rejeu du geste : sa commande et les seules livraisons de celle-ci (T666)."""
    livraisons = relire_livraisons(utilisateur, cle_de_la_livraison(cle))
    livraisons = tuple(x for x in livraisons if x.commande_id == commande.pk)
    return CommandeLivree(commande, livraisons, deja_enregistree=True)
