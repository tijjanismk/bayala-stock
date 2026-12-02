"""Geste « livraison » : marchandise remise au client pour une commande (M-7, M-15, M-21 ;
H2 révisée, H5, T28 ; ADR 0003, 0004, 0007, 0008, 0015, 0022).

Un geste sert la commande depuis un ou plusieurs sites : le magasin de la commande et
ses dépôts, jamais un autre magasin (ADR 0015). Il écrit une `Livraison` par site
touché, dans une seule transaction (`livrer_depuis_sites`) ; `livrer` en est la forme à
un seul site.

Une ligne se livre depuis son site, pour tous (ADR 0022) : un envoi depuis le site S sert,
pour chaque article, la ligne de cet article à S. Faute de ligne à S, c'est la ligne unique
de l'article, livrée d'un autre site ; ou la ligne que l'envoi désigne par son site, quand
l'article est sur plusieurs lignes (T587). Livrer d'un autre site : le superutilisateur
actif seul, avec un motif
(`Operation.motif`), la commande ne changeant pas (T581, T582). Un article ne figure qu'une
fois par `Livraison`, pour que le retour le désigne (T120).

Clés (ADR 0007, T340) : la livraison du site au plus petit id porte la clé du geste ;
chaque autre, `uuid5(clé, "site-<id>")`. Un rejeu relit toutes les livraisons du geste.

Ordre (T100, M-15) :
1. clé du geste déjà connue (`stock.gestes.rejeu`, nature `livraison`) : même auteur,
   les livraisons sont rendues sans rien écrire ; autre auteur ou autre nature,
   `CleDejaUtilisee` (ADR 0007, T72) ;
2. droit `commandes.livrer` (`RefusMetier` avec `details["droit"]`, T77 ; un
   utilisateur inactif le reçoit) ; chaque site au plus une fois ; lignes lues par
   `stock.gestes.lire_lignes` (au moins une par site ; paires (id de l'article,
   quantité), refus réunis à la forme de T74, rang compté dans tout le geste) ;
3. dans une seule transaction :
   - `verrouiller_commande` (FOR UPDATE de la commande en premier, puis périmètre :
     ADR 0008, B10) ; la clé relue sous ce verrou ;
   - chaque site : le magasin de la commande ou l'un de ses dépôts (ADR 0015 ; la base
     le refuse aussi, `commandes/0006`) ; livraison pas datée avant sa commande (B7) ;
   - chaque ligne : article de la commande, ligne désignée (`designer_lignes_a_livrer`) ;
     un autre site que celui de la ligne : superutilisateur actif (403) et motif (422) ;
     quantités d'une même ligne, tous envois confondus, au plus égales au reste de la
     ligne lu sous le verrou (`restes_a_livrer`) ;
   - un appel à `enregistrer_operation` par site, par id de site croissant : les
     soldes sont verrouillés triés (site, article) sur tout le geste (T70) ; il juge
     périmètre (le magasin et ses dépôts, `exiger_site_de_livraison`), date, archivage
     et stock, chaque site dans son point de reprise : les refus de tous les sites sont
     réunis en un seul (A-13, T360) ; stock insuffisant : son refus est relevé
     avec le manque de chaque ligne et, pour un manque réel, dit à qui a
     `commandes.annuler_non_livre` (le chef, H59) que l'annulation du non-livré est
     possible, sans rien annuler ni figer (H5, H43, T104, T171) ;
   - détail `Livraison` et `LigneLivraison` par site, puis un seul UPDATE de la
     commande par `figer_et_solder` (T101 ; T28).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid5

from django.db import transaction
from django.db.models import Q

from metier.commandes import (
    controler_livraison,
    controler_site_de_livraison,
    controler_sites_du_geste,
    exiger_motif_hors_site,
    lire_motif_de_livraison,
)
from metier.dates import controler_ordre
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from referentiels.models import Site
from stock.gestes import exiger_droit, lire_lignes, rejeu
from stock.models import Nature
from stock.services import CleDejaUtilisee, Enregistrement, Ligne, enregistrer_operation

from .models import Commande, LigneLivraison, Livraison
from .services import (
    GroupeDeLignes,
    designer_lignes_a_livrer,
    figer_et_solder,
    retenir_dans_le_reste,
    verrouiller_commande,
)

DROIT = "commandes.livrer"
DROIT_ANNULER = "commandes.annuler_non_livre"
GESTE = "de livrer une commande"
AUCUNE = "Une livraison porte au moins un article."
ANNULATION_POSSIBLE = (
    "Stock insuffisant : l'annulation du non-livré de ces lignes est possible (H5) ; "
    "rien n'a été livré ni annulé."
)


@dataclass(frozen=True)
class LivraisonFaite:
    """Ce que rend `livrer` : la livraison relue en base (son opération en
    `livraison.operation`), et si elle existait déjà (rejeu de la clé, T103)."""

    livraison: Livraison
    deja_enregistree: bool


@dataclass(frozen=True)
class LivraisonsFaites:
    """Ce que rend `livrer_depuis_sites` : une livraison par site touché, relues en
    base, par id de site croissant ; `deja_enregistree` pour un rejeu de la clé."""

    livraisons: tuple[Livraison, ...]
    deja_enregistree: bool


def cle_du_site(cle: UUID, site_id: int, premier: bool) -> UUID:
    """La clé de l'opération d'un site dans un geste (T340) : celle du geste pour le site
    au plus petit id, sinon dérivée de l'id du site (la même à chaque rejeu)."""
    return cle if premier else uuid5(cle, f"site-{site_id}")


def livrer(
    utilisateur,
    commande: Commande | int,
    *,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    motif: object = None,
    maintenant: datetime | None = None,
) -> LivraisonFaite:
    """Livre des lignes d'une commande depuis un seul site (M-7), ou lève l'erreur qui
    dit pourquoi ; mêmes règles et erreurs que `livrer_depuis_sites`."""
    faites = livrer_depuis_sites(
        utilisateur,
        commande,
        date_reelle=date_reelle,
        cle=cle,
        envois=[(site, lignes)],
        motif=motif,
        maintenant=maintenant,
    )
    return LivraisonFaite(faites.livraisons[0], faites.deja_enregistree)


def livrer_depuis_sites(
    utilisateur,
    commande: Commande | int,
    *,
    date_reelle: datetime,
    cle: UUID,
    envois: Iterable[tuple[Site | int, Iterable[tuple[object, object]]]],
    motif: object = None,
    maintenant: datetime | None = None,
    proposer_annulation: bool = True,
) -> LivraisonsFaites:
    """Livre une commande depuis un ou plusieurs sites (le magasin, ses dépôts) en un
    seul geste : une `Livraison` par site, dans une seule transaction (ADR 0015).

    `envois` : paires (site de départ, lignes), lignes en paires (id de l'article,
    quantité) : la ligne servie est celle de l'article à ce site ; en triplets (id de
    l'article, quantité, id du site de la ligne), la ligne est désignée par son site, que
    l'article soit sur une ou plusieurs lignes (T587). `motif` : texte libre,
    gardé sur chaque opération du geste s'il est donné ; exigé, avec le superutilisateur
    actif, dès qu'une ligne part d'un autre site que le sien (ADR 0022).
    `proposer_annulation` : faux quand la commande naît dans le même geste (A-16, T665) :
    elle n'existe pas encore, aucun refus ne propose de l'annuler.
    Erreurs : `RefusMetier` (droit absent : `details["droit"]` — `commandes.livrer`, ou
    `superutilisateur` pour un autre site que celui de la ligne ; lignes refusées :
    `details["lignes"]`, rang dans le geste et site de la ligne, avec disponible et
    manque pour le stock, et `details["annulation_possible"]` pour qui peut annuler),
    `SiteNonAutorise` (403), `CleDejaUtilisee` (409).
    """
    deja = rejeu(utilisateur, cle, Nature.LIVRAISON)
    if deja is not None:
        return _relues(utilisateur, deja)
    exiger_droit(utilisateur, DROIT, GESTE)
    envois = [(_id_du_site(site), list(lignes)) for site, lignes in envois]
    controler_sites_du_geste([site_id for site_id, _ in envois])
    groupes = _lire_groupes(envois)
    texte = lire_motif_de_livraison(motif)

    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, commande)
        deja = rejeu(utilisateur, cle, Nature.LIVRAISON)
        if deja is not None:
            return _relues(utilisateur, deja)
        rattachements = dict(
            Site.objects.filter(
                pk__in=[g.site_id for g in groupes if g.site_id is not None]
            ).values_list("pk", "magasin_id")
        )
        for groupe in groupes:
            controler_site_de_livraison(
                groupe.site_id,
                rattachements.get(groupe.site_id),
                commande.magasin_id,
                str(commande.magasin),
            )
        controler_ordre(date_reelle, commande.date_reelle, geste="livraison", parent="commande")
        designees = designer_lignes_a_livrer(commande, groupes)
        if any(
            ligne.site_id != depart
            for depart, lignes in designees.items()
            for _, ligne, _ in lignes
        ):
            exiger_motif_hors_site(utilisateur.is_superuser and utilisateur.is_active, texte)
        servies = retenir_dans_le_reste(commande, designees, controler_livraison)
        rangs = {g.site_id: g.rang_depart for g in groupes}

        livraisons, refus = [], []
        for rang_du_site, site_id in enumerate(sorted(servies)):
            lignes = servies[site_id]
            try:
                with transaction.atomic():  # un point de reprise par site (A-13)
                    enregistrement = _enregistrer(
                        utilisateur,
                        site_id,
                        rangs[site_id],
                        magasin_id=commande.magasin_id,
                        date_reelle=date_reelle,
                        cle=cle_du_site(cle, site_id, premier=rang_du_site == 0),
                        servies=lignes,
                        motif=texte or "",
                        maintenant=maintenant,
                        proposer_annulation=proposer_annulation,
                    )
                    if enregistrement.deja_enregistree:
                        if rang_du_site == 0:  # même clé en même temps, autre commande
                            return _relues(utilisateur, enregistrement)
                        raise CleDejaUtilisee()  # clé dérivée déjà prise : rien n'est gardé
                    livraison = Livraison.objects.create(
                        operation=enregistrement.operation, commande=commande
                    )
                    LigneLivraison.objects.bulk_create(
                        LigneLivraison(livraison=livraison, ligne_commande=ligne, quantite=q)
                        for ligne, q in lignes
                    )
                    livraisons.append(livraison.pk)
            except RefusMetier as erreur:
                if not erreur.details.get("lignes"):
                    raise
                refus.append(erreur)  # les autres sites sont jugés aussi (A-13, T360)
        if refus:
            raise _reunir(refus)  # rien n'est gardé : la transaction est défaite
        figer_et_solder(commande, maintenant=maintenant)
        relues = Livraison.objects.in_bulk(livraisons)
        return LivraisonsFaites(tuple(relues[pk] for pk in livraisons), deja_enregistree=False)


def _id_du_site(site: object) -> int | None:
    site_id = site.pk if isinstance(site, Site) else site
    if not isinstance(site_id, int) or isinstance(site_id, bool):
        return None  # jamais égal au magasin ni à un dépôt : refusé sous le verrou
    return site_id


def _lire_groupes(envois: list[tuple[int | None, list]]) -> list[GroupeDeLignes]:
    """Lit les lignes de chaque site ; refus réunis, rang compté dans tout le geste."""
    groupes, refus, depart = [], [], 1
    for site_id, brutes in envois:
        # Un troisième élément, au choix, dit le site de la ligne servie (T587).
        paires = [
            tuple(x[:2]) if isinstance(x, tuple | list) and len(x) == 3 else x for x in brutes
        ]
        sites = [x[2] if isinstance(x, tuple | list) and len(x) == 3 else None for x in brutes]
        try:
            lues = lire_lignes(paires, lire_quantite, AUCUNE, site_id)
        except RefusMetier as erreur:
            lignes = erreur.details.get("lignes")
            if not lignes:
                raise
            refus.extend({**x, "rang": x["rang"] + depart - 1} for x in lignes)
        else:
            groupes.append(GroupeDeLignes(site_id, depart, lues, sites))
        depart += len(paires)
    if refus:
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)
    return groupes


def _reunir(refus: list[RefusMetier]) -> RefusMetier:
    """Les refus de plusieurs sites en un seul : toutes leurs lignes, chacune avec son
    rang dans le geste et son site (A-13, T360)."""
    if len(refus) == 1:
        return refus[0]
    lignes = [ligne for erreur in refus for ligne in erreur.details["lignes"]]
    possible = any(erreur.details.get("annulation_possible") for erreur in refus)
    message = f"{len(lignes)} lignes refusées, sur {len(refus)} sites."
    if possible:
        return RefusMetier(
            f"{message} {ANNULATION_POSSIBLE}", lignes=lignes, annulation_possible=True
        )
    return RefusMetier(message, lignes=lignes)


def _enregistrer(
    utilisateur,
    site_id,
    rang_depart,
    *,
    magasin_id,
    date_reelle,
    cle,
    servies,
    motif,
    maintenant,
    proposer_annulation=True,
) -> Enregistrement:
    """L'opération d'un site ; un refus de stock garde le rang de la ligne dans le geste."""
    try:
        return enregistrer_operation(
            utilisateur,
            nature=Nature.LIVRAISON,
            site=site_id,
            date_reelle=date_reelle,
            cle=cle,
            lignes=[Ligne(article=ligne.article_id, quantite=-q) for ligne, q in servies],
            motif=motif,
            maintenant=maintenant,
            magasin_de_la_commande=magasin_id,  # le magasin ou ses dépôts (ADR 0015)
        )
    except RefusMetier as refus:
        refusees = [
            {**x, "rang": x["rang"] + rang_depart - 1} for x in refus.details.get("lignes") or []
        ]
        # Un manque réel seulement : si le stock d'aujourd'hui suffit, la date choisie
        # est en cause, pas une rupture (H43, T104). Proposée à qui peut annuler, le
        # chef (H59, M-13) ; aux autres, le refus tel quel (T171) ; jamais pour une
        # commande qui naît dans ce geste (A-16, T665).
        if (
            proposer_annulation
            and utilisateur.has_perm(DROIT_ANNULER)
            and any(x.get("manque") and not x.get("present_suffit") for x in refusees)
        ):
            raise RefusMetier(
                f"{refus.message} {ANNULATION_POSSIBLE}",
                lignes=refusees,
                annulation_possible=True,
            ) from None
        if refusees and rang_depart != 1:
            raise RefusMetier(refus.message, **{**refus.details, "lignes": refusees}) from None
        raise


def relire_livraisons(utilisateur, cle: UUID) -> tuple[Livraison, ...]:
    """Les livraisons que le geste de cette clé a écrites, ou rien s'il n'en a pas écrit
    (A-16, rejeu d'une commande livrée dans le même geste) ; `CleDejaUtilisee` si la clé
    est celle d'un autre auteur."""
    deja = rejeu(utilisateur, cle, Nature.LIVRAISON)
    return () if deja is None else _relues(utilisateur, deja).livraisons


def _relues(utilisateur, enregistrement: Enregistrement) -> LivraisonsFaites:
    """Toutes les livraisons du geste dont `enregistrement` porte la clé (T340)."""
    premiere = Livraison.objects.select_related("commande").get(operation=enregistrement.operation)
    magasin_id = premiere.commande.magasin_id
    sites = Site.objects.filter(Q(pk=magasin_id) | Q(magasin_id=magasin_id)).values_list(
        "pk", flat=True
    )
    cle = enregistrement.operation.cle
    autres = Livraison.objects.filter(
        commande=premiere.commande,
        operation__auteur=utilisateur,
        operation__nature=Nature.LIVRAISON,
        operation__cle__in=[uuid5(cle, f"site-{site_id}") for site_id in sites],
    ).select_related("operation")
    livraisons = sorted([premiere, *autres], key=lambda x: x.operation.site_id)
    return LivraisonsFaites(tuple(livraisons), deja_enregistree=True)
