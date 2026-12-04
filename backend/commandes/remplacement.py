"""Geste « annuler et remplacer » des documents d'une commande : livraison, annulation du
non-livré, retour (ADR 0020, M-19 ; après M-18 et M-20).

Même geste que `stock/remplacement.py`, réservé au superutilisateur actif, motif obligatoire :
rien de validé ne change ni ne s'efface ; le serveur écrit, dans une seule transaction, la
contre-passation de l'original (mêmes mouvements, signes inverses, date réelle de l'original)
et le document corrigé, passé par le service unique de M-3 (lien `remplace`), avec son détail
(`Livraison`, `Annulation`, `Retour`). Un document remplacé garde ses lignes mais ne compte
plus : `commandes.services` ne somme que les documents vivants (ceux qu'aucun autre ne
remplace), si bien que le reste à livrer, le retournable et `soldee_le` sont recalculés par les
services existants, sans compteur de plus.

- `remplacer_annulation` : aucun mouvement ; la contre-passation n'a pas de ligne.
- `remplacer_retour` : le corrigé reste rattaché à la même livraison, même site ; la cause peut
  changer (une reprise pour erreur rouvre le reste, B12).
- `remplacer_livraison` : le corrigé peut changer de site, de date et de lignes (T580 : la ligne
  de commande est celle du site, ou désignée par son site). Une livraison qui a des retours ne
  se remplace pas sans eux : les retours vivants se remplacent dans le même geste, rattachés à la
  livraison corrigée (`Retour.livraison` ne change jamais), chacun jugé contre elle ; sans eux,
  le refus les nomme (T620).

Ordre, dans une transaction (`CONTEXT.md`) : superutilisateur, clé UUID, motif, lignes lues ;
verrou de la commande (`verrouiller_commande`), verrou des opérations remplacées (par id),
clé déjà connue (le rejeu rend le remplacement tel quel), originaux pas encore remplacés,
contrôles de la commande (dates B7, reste), client en `FOR SHARE` si le remplacement rouvre une
commande soldée (H57), puis sites, articles et soldes de toutes les écritures pris d'un coup, et
les écritures : d'abord celles qui ne retirent rien du stock présent, pour que les autres soient
jugées sur l'état final (T47x) ; depuis l'ADR 0027 le stock ne refuse plus rien, l'ordre ne
joue plus que sur les bornes du solde.

Les clés se déduisent de celle du geste, qui est celle du document corrigé (ADR 0007).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from functools import partial
from uuid import UUID

from django.db import connection, transaction
from django.utils import timezone

from metier.commandes import (
    controler_annulation,
    controler_cause_annulation,
    controler_cause_retour,
    controler_livraison,
    controler_retour,
    controler_site_de_livraison,
    exiger_motif_hors_site,
    reste_a_livrer,
)
from metier.dates import controler_ordre
from metier.erreurs import RefusMetier
from metier.numeros import numero_operation
from metier.quantites import lire_quantite
from referentiels.models import Article, Client, Site
from stock.gestes import lire_lignes, rejeu
from stock.models import Nature, Operation
from stock.remplacement import (
    Remplacement,
    cle_de_la_contre_passation,
    cle_derivee,
    ecrire_contre,
    est_id,
    exiger_non_remplace,
    lignes_inverses,
    lire_geste,
)
from stock.services import (
    CleDejaUtilisee,
    Enregistrement,
    Ligne,
    StockApres,
    enregistrer_operation,
    verrouiller_ensemble,
)

from .livraisons import _id_du_site, _lire_groupes
from .models import (
    Annulation,
    Commande,
    LigneAnnulation,
    LigneLivraison,
    LigneRetour,
    Livraison,
    Retour,
)
from .services import (
    _refus_de_ligne,
    cumuls_par_ligne,
    designer_lignes_a_livrer,
    figer_et_solder,
    lignes_dans_la_livraison,
    lignes_dans_le_reste,
    lire_lignes_designees,
    restes_a_livrer,
    retenir_dans_le_reste,
    verrouiller_commande,
)

ROLE_RETOUR = "retour"
ROLE_CONTRE_RETOUR = "contre-retour"


@dataclass(frozen=True)
class RetourCorrige:
    """Le retour corrigé d'un retour que remplace une livraison remplacée : `lignes` en paires
    (id de l'article, quantité rendue). Par défaut : la cause, la date et le motif du retour
    remplacé ; les quantités sont toujours à donner."""

    original: Operation | int
    lignes: Iterable[tuple[object, object]]
    cause: str | None = None
    date_reelle: datetime | None = None
    motif: str | None = None


@dataclass(frozen=True)
class RemplacementLivraison:
    """Ce que rend `remplacer_livraison` : le remplacement de la livraison, et celui de chacun
    de ses retours ; `deja_enregistre` est vrai pour un rejeu de la clé, qui n'écrit rien."""

    livraison: Remplacement
    retours: tuple[Remplacement, ...]
    deja_enregistre: bool
    # A-30 : les constats du service, dans l'ordre des écritures ; vides au rejeu (T1063).
    stocks: tuple[StockApres, ...] = ()


# Annulation du non-livré


def remplacer_annulation(
    utilisateur,
    *,
    original: Operation | int,
    cle: UUID,
    motif: str,
    lignes: Iterable[tuple[object, object]],
    cause: str | None = None,
    date_reelle: datetime | None = None,
    motif_du_corrige: str | None = None,
    maintenant: datetime | None = None,
) -> Remplacement:
    """Remplace une annulation du non-livré, ou lève `RefusMetier`, `SiteNonAutorise`,
    `CleDejaUtilisee`.

    `lignes` : paires (id de l'article, quantité) ou triplets (id de l'article, quantité, id du
    site de la ligne), comme `annuler_non_livre`, jugées contre le reste que laisse le
    remplacement. `motif` : pourquoi on remplace, écrit sur la contre-passation et, sauf
    `motif_du_corrige`, sur le corrigé. `cause`, `date_reelle` : ceux de l'original par défaut.
    """
    motif = lire_geste(utilisateur, cle, motif)
    motif_corrige = _motif_du_corrige(motif, motif_du_corrige)
    if cause is not None:
        cause = controler_cause_annulation(cause)
    date_donnee = _date(date_reelle, "d'une annulation")
    lues = lire_lignes_designees(lignes, lire_quantite, "Une annulation porte au moins un article.")
    maintenant = maintenant or timezone.now()
    lu = _lire_original(original, Nature.ANNULATION, "une annulation du non-livré")
    detail = Annulation.objects.get(operation=lu)

    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, detail.commande_id)
        lu = _verrouiller(lu.pk)[0]
        deja = rejeu(utilisateur, cle, Nature.ANNULATION)
        if deja is not None:
            return _rejeu(lu, deja.operation)
        exiger_non_remplace(lu)
        date_corrigee = date_donnee or lu.date_reelle
        controler_ordre(date_corrigee, commande.date_reelle, geste="annulation", parent="commande")
        annulees = lignes_dans_le_reste(
            commande, lues, controler_annulation, restes=_restes_sans(commande, [lu.pk])
        )
        apres = _apres(commande, [lu.pk], annule=[(ligne.pk, q) for ligne, q in annulees])
        ouvertes = _rouvertes(commande, apres)
        verrouiller_ensemble(set(), ouvertes, set())  # aucun mouvement : seulement ces articles
        _exiger_articles_utilisables(ouvertes)

        cause_corrigee = detail.cause if cause is None else cause
        contre = ecrire_contre(
            utilisateur, lu, cle_de_la_contre_passation(cle), [], motif, maintenant
        ).operation
        nouveau = enregistrer_operation(
            utilisateur,
            nature=Nature.ANNULATION,
            site=lu.site_id,
            date_reelle=date_corrigee,
            cle=cle,
            lignes=[],  # aucun mouvement (H5, ADR 0003)
            motif=motif_corrige,
            maintenant=maintenant,
            remplace=lu.pk,
            date_libre=True,
        ).operation
        annulation = Annulation.objects.create(
            operation=nouveau, commande=commande, cause=cause_corrigee
        )
        LigneAnnulation.objects.bulk_create(
            LigneAnnulation(annulation=annulation, ligne_commande=ligne, quantite=q)
            for ligne, q in annulees
        )
        figer_et_solder(commande, maintenant=maintenant, recalculer_la_date=True)
    return Remplacement(lu, contre, nouveau, deja_enregistre=False)


# Retour


def remplacer_retour(
    utilisateur,
    *,
    original: Operation | int,
    cle: UUID,
    motif: str,
    lignes: Iterable[tuple[object, object]],
    cause: str | None = None,
    date_reelle: datetime | None = None,
    motif_du_corrige: str | None = None,
    maintenant: datetime | None = None,
) -> Remplacement:
    """Remplace un retour, ou lève `RefusMetier`, `SiteNonAutorise`, `CleDejaUtilisee`.

    Le retour corrigé reste celui de la même livraison, remis au même site. `lignes` : paires
    (id de l'article, quantité), jugées contre le livré moins ce que les autres retours ont
    rendu. `cause`, `date_reelle` : ceux de l'original par défaut ; le motif du corrigé est
    `motif_du_corrige`, sinon `motif`.
    """
    motif = lire_geste(utilisateur, cle, motif)
    motif_corrige = _motif_du_corrige(motif, motif_du_corrige)
    if cause is not None:
        cause = controler_cause_retour(cause)
    date_donnee = _date(date_reelle, "d'un retour")
    lues = lire_lignes(lignes, lire_quantite, "Un retour porte au moins un article.")
    maintenant = maintenant or timezone.now()
    lu = _lire_original(original, Nature.RETOUR, "un retour")
    detail = Retour.objects.select_related("livraison__operation").get(operation=lu)
    livraison = detail.livraison

    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, livraison.commande_id)
        lu = _verrouiller(lu.pk)[0]
        deja = rejeu(utilisateur, cle, Nature.RETOUR)
        if deja is not None:
            return _rejeu(lu, deja.operation)
        exiger_non_remplace(lu)
        date_corrigee = date_donnee or lu.date_reelle
        controler_ordre(
            date_corrigee, livraison.operation.date_reelle, geste="retour", parent="livraison"
        )
        rendues = lignes_dans_la_livraison(livraison, lues, sauf=[lu.pk])
        cause_corrigee = detail.cause if cause is None else cause
        repris = (
            [(ligne.ligne_commande_id, q) for ligne, q in rendues]
            if cause_corrigee == Retour.Cause.ERREUR_SAISIE
            else []
        )
        apres = _apres(commande, [lu.pk], repris=repris)
        ouvertes = _rouvertes(commande, apres)
        lignes_corrigees = [
            Ligne(article=ligne.ligne_commande.article_id, quantite=q) for ligne, q in rendues
        ]
        lignes_contre = lignes_inverses(lu)
        verrouiller_ensemble(  # le corrigé peut porter d'autres articles que l'original
            {lu.site_id},
            {ligne.article for ligne in [*lignes_corrigees, *lignes_contre]} | ouvertes,
            {(lu.site_id, ligne.article) for ligne in [*lignes_corrigees, *lignes_contre]},
        )
        _exiger_articles_utilisables(ouvertes)

        # Le corrigé ne retire rien du stock : il passe d'abord, la contre-passation ensuite
        # est jugée sur l'état final (T47x).
        nouveau = enregistrer_operation(
            utilisateur,
            nature=Nature.RETOUR,
            site=lu.site_id,
            date_reelle=date_corrigee,
            cle=cle,
            lignes=lignes_corrigees,
            motif=motif_corrige,
            maintenant=maintenant,
            magasin_de_la_commande=commande.magasin_id,  # le dépôt de la livraison (ADR 0016)
            remplace=lu.pk,
            date_libre=True,
        )
        contre = ecrire_contre(
            utilisateur,
            lu,
            cle_de_la_contre_passation(cle),
            lignes_contre,
            motif,
            maintenant,
        )
        retour = Retour.objects.create(
            operation=nouveau.operation, livraison=livraison, cause=cause_corrigee
        )
        LigneRetour.objects.bulk_create(
            LigneRetour(retour=retour, ligne_livraison=ligne, quantite=q) for ligne, q in rendues
        )
        figer_et_solder(commande, maintenant=maintenant, recalculer_la_date=True)
    return Remplacement(
        lu,
        contre.operation,
        nouveau.operation,
        deja_enregistre=False,
        stocks=nouveau.stocks + contre.stocks,
    )


# Livraison


def remplacer_livraison(
    utilisateur,
    *,
    original: Operation | int,
    cle: UUID,
    motif: str,
    lignes: Iterable[tuple[object, object]],
    site: Site | int | None = None,
    date_reelle: datetime | None = None,
    retours: Iterable[RetourCorrige] = (),
    motif_du_corrige: str | None = None,
    maintenant: datetime | None = None,
) -> RemplacementLivraison:
    """Remplace une livraison (et ses retours), ou lève `RefusMetier`, `SiteNonAutorise`,
    `CleDejaUtilisee`.

    `lignes` : paires (id de l'article, quantité) ou triplets (id de l'article, quantité, id du
    site de la ligne), comme `livrer_depuis_sites` ; le corrigé part de `site` (celui de
    l'original par défaut : seul le superutilisateur le change, et un autre site que celui de
    la ligne se dit par le motif, ADR 0022). `retours` : un `RetourCorrige` par retour de
    l'original ; ni plus ni moins, sinon refus qui nomme les retours (T620).
    """
    motif = lire_geste(utilisateur, cle, motif)
    motif_corrige = _motif_du_corrige(motif, motif_du_corrige)
    date_donnee = _date(date_reelle, "d'une livraison")
    maintenant = maintenant or timezone.now()
    lu = _lire_original(original, Nature.LIVRAISON, "une livraison")
    detail = Livraison.objects.get(operation=lu)
    corriges = _lire_retours(retours)

    with transaction.atomic():
        commande = verrouiller_commande(utilisateur, detail.commande_id)
        # Les retours vivants se lisent sous le verrou de la commande : aucun ne s'ajoute.
        vivants = {
            r.operation_id: r
            for r in Retour.objects.select_related("operation").filter(
                livraison=detail, operation__remplacee_par__isnull=True
            )
        }
        verrouilles = {o.pk: o for o in _verrouiller(lu.pk, *vivants)}
        lu = verrouilles[lu.pk]
        deja = rejeu(utilisateur, cle, Nature.LIVRAISON)
        if deja is not None:
            return _rejeu_livraison(lu, deja.operation, cle)
        exiger_non_remplace(lu)
        _exiger_retours_d_accord(lu, vivants, corriges)

        site_id = lu.site_id if site is None else _id_du_site(site)
        groupes = _lire_groupes([(site_id, list(lignes))])
        rattachement = Site.objects.filter(pk=site_id).values_list("magasin_id", flat=True).first()
        controler_site_de_livraison(
            site_id, rattachement, commande.magasin_id, str(commande.magasin)
        )
        date_corrigee = date_donnee or lu.date_reelle
        controler_ordre(date_corrigee, commande.date_reelle, geste="livraison", parent="commande")
        designees = designer_lignes_a_livrer(commande, groupes)
        if any(ligne.site_id != site_id for _, ligne, _ in designees[site_id]):
            exiger_motif_hors_site(True, motif_corrige)
        ecartees = [lu.pk, *vivants]
        # Les retours corrigés se jugent contre la livraison corrigée avant son reste : un
        # retour « erreur de saisie » rend au reste ce qu'il reprend (B12, T627).
        demandees = [(ligne, q) for _, ligne, q in designees[site_id]]
        rendus = _retours_corriges(vivants, corriges, demandees, date_corrigee, site_id)
        reprises = [
            (_ligne_de(demandees, article).pk, q)
            for retour in rendus
            if retour.cause == Retour.Cause.ERREUR_SAISIE
            for article, q in retour.quantites.items()
        ]
        servies = retenir_dans_le_reste(
            commande,
            designees,
            controler_livraison,
            restes=_restes_sans(commande, ecartees, reprises),
        )[site_id]
        apres = _apres(
            commande, ecartees, livre=[(ligne.pk, q) for ligne, q in servies], repris=reprises
        )
        ouvertes = _rouvertes(commande, apres)

        lignes_nouvelle = [Ligne(article=ligne.article_id, quantite=-q) for ligne, q in servies]
        lignes_contre = lignes_inverses(lu)
        ecritures = [
            _Ecriture(
                "livraison",
                site_id,
                lignes_nouvelle,
                partial(
                    _ecrire_corrige,
                    utilisateur,
                    Nature.LIVRAISON,
                    lu,
                    cle,
                    site_id,
                    date_corrigee,
                    lignes_nouvelle,
                    motif_corrige,
                    maintenant,
                    commande,
                ),
            ),
            _Ecriture(
                "contre",
                lu.site_id,
                lignes_contre,
                partial(
                    ecrire_contre,
                    utilisateur,
                    lu,
                    cle_de_la_contre_passation(cle),
                    lignes_contre,
                    motif,
                    maintenant,
                ),
            ),
        ]
        for retour in rendus:
            ecritures += _ecritures_du_retour(
                retour, utilisateur, cle, site_id, motif, maintenant, commande
            )
        verrouiller_ensemble(
            {e.site for e in ecritures}
            | {ligne.site for e in ecritures for ligne in e.lignes if ligne.site},
            {ligne.article for e in ecritures for ligne in e.lignes} | ouvertes,
            {
                (ligne.site if ligne.site is not None else e.site, ligne.article)
                for e in ecritures
                for ligne in e.lignes
            },
        )
        _exiger_articles_utilisables(ouvertes)
        faites: dict[str, Enregistrement] = {}
        for ecriture in sorted(ecritures, key=lambda e: e.retire_du_stock):  # stable
            faites[ecriture.role] = ecriture.ecrire()
        ecrit = {role: fait.operation for role, fait in faites.items()}

        livraison = Livraison.objects.create(operation=ecrit["livraison"], commande=commande)
        lignes_livraison = LigneLivraison.objects.bulk_create(
            LigneLivraison(livraison=livraison, ligne_commande=ligne, quantite=q)
            for ligne, q in servies
        )
        par_article = {ll.ligne_commande.article_id: ll for ll in lignes_livraison}
        remplacements = []
        for retour in rendus:
            nouveau = Retour.objects.create(
                operation=ecrit[retour.role], livraison=livraison, cause=retour.cause
            )
            LigneRetour.objects.bulk_create(
                LigneRetour(retour=nouveau, ligne_livraison=par_article[article], quantite=q)
                for article, q in retour.quantites.items()
            )
            remplacements.append(
                Remplacement(
                    retour.original,
                    ecrit[retour.role_contre],
                    ecrit[retour.role],
                    deja_enregistre=False,
                )
            )
        figer_et_solder(commande, maintenant=maintenant, recalculer_la_date=True)
    return RemplacementLivraison(
        Remplacement(lu, ecrit["contre"], ecrit["livraison"], deja_enregistre=False),
        tuple(remplacements),
        deja_enregistre=False,
        stocks=tuple(stock for fait in faites.values() for stock in fait.stocks),
    )


@dataclass(frozen=True)
class _RetourRendu:
    """Un retour corrigé, jugé : de quoi l'écrire, par article."""

    original: Operation
    cause: str
    date: datetime
    motif: str
    quantites: dict[int, Decimal]

    @property
    def role(self) -> str:
        return f"{ROLE_RETOUR}-{self.original.pk}"

    @property
    def role_contre(self) -> str:
        return f"{ROLE_CONTRE_RETOUR}-{self.original.pk}"


@dataclass(frozen=True)
class _Ecriture:
    """Une des écritures du geste : son rôle, son site, ses lignes, et de quoi l'écrire."""

    role: str
    site: int
    lignes: list[Ligne]
    ecrire: Callable[[], Enregistrement]

    @property
    def retire_du_stock(self) -> bool:
        return any(ligne.quantite < 0 for ligne in self.lignes)


def _lire_retours(retours: Iterable[RetourCorrige]) -> dict[int, tuple[RetourCorrige, list]]:
    """Les retours corrigés par id du retour remplacé, lignes lues (refus de saisie d'abord).
    Une ligne refusée porte `retour`, l'id du retour remplacé, en plus de son rang dans les
    lignes de ce retour : sans lui, rien ne la distinguerait d'une ligne de la livraison (T925)."""
    lus: dict[int, tuple[RetourCorrige, list]] = {}
    for corrige in retours:
        pk = getattr(corrige.original, "pk", corrige.original)
        if not est_id(pk):
            raise RefusMetier("Retour inconnu.")
        if pk in lus:
            raise RefusMetier("Un retour ne se remplace qu'une fois par geste.")
        if corrige.cause is not None:
            controler_cause_retour(corrige.cause)
        try:
            lues = lire_lignes(
                corrige.lignes, lire_quantite, "Un retour porte au moins un article."
            )
        except RefusMetier as refus:
            for ligne in refus.details.get("lignes", []):
                ligne["retour"] = pk
            raise
        lus[pk] = (corrige, lues)
    return lus


def _exiger_retours_d_accord(lu: Operation, vivants: dict[int, Retour], corriges: dict) -> None:
    """Une livraison ne se remplace pas sans ses retours, ni avec un retour qui n'est pas à elle."""
    inconnus = sorted(set(corriges) - set(vivants))
    if inconnus:
        raise RefusMetier(
            f"Le retour n° {inconnus[0]} n'est pas un retour de "
            f"{numero_operation(lu.nature, lu.pk)} ou il est déjà remplacé.",
            retours=inconnus,
        )
    manquants = sorted(set(vivants) - set(corriges))
    if manquants:
        nommes = ", ".join(numero_operation(Nature.RETOUR, pk) for pk in manquants)
        raise RefusMetier(
            f"{numero_operation(lu.nature, lu.pk)} a déjà des retours ({nommes}) : une livraison "
            "ne se remplace pas sans ses retours ; remplacez-les ensemble, avec les quantités "
            "rendues (ADR 0020).",
            retours=manquants,
        )


def _ligne_de(servies: list, article_id: int):
    return next(ligne for ligne, _ in servies if ligne.article_id == article_id)


def _retours_corriges(
    vivants: dict[int, Retour],
    corriges: dict,
    servies: list,
    date_livraison: datetime,
    site_id: int,
) -> list[_RetourRendu]:
    """Chaque retour corrigé jugé contre la livraison corrigée : article livré, rendu au plus
    le livré moins ce que les autres retours corrigés rendent (causes confondues, H13), date
    pas avant la livraison (B7), article non archivé. Les lignes refusées d'un retour sont
    dites ensemble, à la forme de T74, avec `retour` (T925) ; `site_id` : celui de la
    livraison corrigée, où le retour revient."""
    livre = {ligne.article_id: q for ligne, q in servies}
    deja: dict[int, Decimal] = {}
    articles = Article.objects.in_bulk(
        {ligne.article for _, lues in corriges.values() for ligne in lues}
    )
    rendus = []
    for pk in sorted(corriges):
        corrige, lues = corriges[pk]
        retour = vivants[pk]
        numero = numero_operation(Nature.RETOUR, pk)
        quantites: dict[int, Decimal] = {}
        refus: list[dict] = []
        for rang, demandee in enumerate(lues, start=1):
            article = articles[demandee.article]
            try:
                if demandee.article not in livre:
                    raise RefusMetier("cet article n'est pas dans la livraison corrigée.")
                if article.archive:
                    raise RefusMetier("article archivé : il ne reçoit plus de mouvement.")
                controler_retour(
                    livre[demandee.article],
                    deja.get(demandee.article, Decimal(0)),
                    demandee.quantite,
                )
            except RefusMetier as erreur:
                message = RefusMetier(f"{numero} corrigé : {article} : {erreur.message}")
                refus.append({**_refus_de_ligne(rang, article, site_id, message), "retour": pk})
                continue
            deja[demandee.article] = deja.get(demandee.article, Decimal(0)) + demandee.quantite
            quantites[demandee.article] = demandee.quantite
        if refus:
            message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
            raise RefusMetier(message, lignes=refus)
        date = retour.operation.date_reelle if corrige.date_reelle is None else corrige.date_reelle
        if not isinstance(date, datetime):
            raise RefusMetier("La date réelle d'un retour est une date et une heure.")
        controler_ordre(date, date_livraison, geste=f"retour corrigé {numero}", parent="livraison")
        motif = retour.operation.motif if corrige.motif is None else corrige.motif
        if not isinstance(motif, str) or not motif.strip():
            raise RefusMetier("Un retour porte un motif (H13).")
        rendus.append(
            _RetourRendu(
                original=retour.operation,
                cause=retour.cause if corrige.cause is None else corrige.cause,
                date=date,
                motif=motif.strip(),
                quantites=quantites,
            )
        )
    return rendus


def _ecritures_du_retour(
    retour: _RetourRendu, utilisateur, cle, site_id, motif, maintenant, commande
) -> list[_Ecriture]:
    """Les deux écritures d'un retour corrigé : son corrigé (au site de la livraison corrigée,
    positif) et la contre-passation de l'original (négative, à son site)."""
    corrigees = [Ligne(article=a, quantite=q) for a, q in retour.quantites.items()]
    contre = lignes_inverses(retour.original)
    return [
        _Ecriture(
            retour.role,
            site_id,
            corrigees,
            partial(
                _ecrire_corrige,
                utilisateur,
                Nature.RETOUR,
                retour.original,
                cle_derivee(cle, retour.role),
                site_id,
                retour.date,
                corrigees,
                retour.motif,
                maintenant,
                commande,
            ),
        ),
        _Ecriture(
            retour.role_contre,
            retour.original.site_id,
            contre,
            partial(
                ecrire_contre,
                utilisateur,
                retour.original,
                cle_derivee(cle, retour.role_contre),
                contre,
                motif,
                maintenant,
            ),
        ),
    ]


def _ecrire_corrige(
    utilisateur, nature, original, cle, site_id, date, lignes, motif, maintenant, commande
) -> Enregistrement:
    return enregistrer_operation(
        utilisateur,
        nature=nature,
        site=site_id,
        date_reelle=date,
        cle=cle,
        lignes=lignes,
        motif=motif,
        maintenant=maintenant,
        magasin_de_la_commande=commande.magasin_id,  # le magasin ou ses dépôts (ADR 0015, 0016)
        remplace=original.pk,
        date_libre=True,
    )


# Communs


def _motif_du_corrige(motif: str, motif_du_corrige: str | None) -> str:
    if motif_du_corrige is None:
        return motif
    if not isinstance(motif_du_corrige, str) or not motif_du_corrige.strip():
        raise RefusMetier("Le motif du document corrigé est un texte non vide.")
    return motif_du_corrige.strip()


def _date(date_reelle: object, de: str) -> datetime | None:
    if date_reelle is not None and not isinstance(date_reelle, datetime):
        raise RefusMetier(f"La date réelle {de} est une date et une heure.")
    return date_reelle


def _lire_original(original: Operation | int, nature: str, nom: str) -> Operation:
    """L'original, de la nature voulue ; « Document inconnu. » sinon. Lu sans verrou : une
    opération ne change jamais (ADR 0003), son lien de remplacement se relit sous verrou."""
    pk = getattr(original, "pk", original)
    lu = Operation.objects.filter(pk=pk).first() if est_id(pk) else None
    if lu is None:
        raise RefusMetier("Document inconnu.")
    if lu.nature == Nature.CONTRE_PASSATION:
        raise RefusMetier("Une contre-passation ne se remplace pas : elle défait l'original.")
    if lu.nature != nature:
        raise RefusMetier(
            f"{numero_operation(lu.nature, lu.pk)} n'est pas {nom} : "
            f"« {Nature(lu.nature).label} » ne se remplace pas par ce geste (M-19)."
        )
    return lu


def _verrouiller(*ids: int) -> list[Operation]:
    """Les opérations remplacées en `FOR UPDATE`, par id, après la commande (ADR 0020)."""
    return list(Operation.objects.select_for_update(of=("self",)).filter(pk__in=ids).order_by("pk"))


def _rejeu(original: Operation, corrige: Operation) -> Remplacement:
    """La clé est déjà celle d'un remplacement de cet original : rien n'est écrit."""
    if corrige.remplace_id != original.pk:
        raise CleDejaUtilisee()
    contre = Operation.objects.get(annule=original)
    return Remplacement(original, contre, corrige, deja_enregistre=True)


def _rejeu_livraison(original: Operation, corrige: Operation, cle: UUID) -> RemplacementLivraison:
    """Le remplacement de la livraison et de ses retours, tels que ce geste les a écrits : ses
    retours corrigés portent les clés dérivées de la sienne (un retour remplacé seul avant ne
    s'y trouve pas)."""
    livraison = _rejeu(original, corrige)
    retours = []
    for retour in Retour.objects.filter(livraison_id=original.pk).order_by("pk"):
        nouveau = Operation.objects.filter(
            cle=cle_derivee(cle, f"{ROLE_RETOUR}-{retour.pk}"), remplace_id=retour.pk
        ).first()
        if nouveau is not None:
            retours.append(
                Remplacement(
                    retour.operation,
                    Operation.objects.get(annule=retour.operation),
                    nouveau,
                    deja_enregistre=True,
                )
            )
    return RemplacementLivraison(livraison, tuple(retours), deja_enregistre=True)


def _restes_sans(
    commande: Commande, sauf: list[int], credits: Iterable[tuple[int, Decimal]] = ()
) -> dict[int, Decimal]:
    """Le reste de chaque ligne sans les documents de `sauf`, comme le laisserait leur retrait :
    sans jugement, un état intermédiaire peut être incohérent. `credits` : repris pour erreur
    que le corrigé rend au reste (ligne de commande, quantité)."""
    restes = {
        pk: c.commande - c.livre + c.repris - c.annule
        for pk, c in cumuls_par_ligne(commande, sauf=sauf).items()
    }
    for pk, quantite in credits:
        restes[pk] += quantite
    return restes


def _apres(
    commande: Commande,
    sauf: list[int],
    *,
    livre: Iterable[tuple[int, Decimal]] = (),
    annule: Iterable[tuple[int, Decimal]] = (),
    repris: Iterable[tuple[int, Decimal]] = (),
) -> dict[int, Decimal]:
    """Le reste de chaque ligne une fois le remplacement écrit : cumuls sans les documents de
    `sauf`, plus ceux du corrigé, jugés ligne à ligne par la règle pure du reste (B12 : livré
    moins repris, plus annulé, au plus le commandé). C'est l'état final qui se juge, jamais un
    état intermédiaire : un retour « erreur de saisie » remplacé par un retour « client » rouvre
    le livré, et le refus le dit."""
    en_plus: dict[str, dict[int, Decimal]] = {"livre": {}, "annule": {}, "repris": {}}
    for nom, paires in (("livre", livre), ("annule", annule), ("repris", repris)):
        for pk, quantite in paires:
            en_plus[nom][pk] = en_plus[nom].get(pk, Decimal(0)) + quantite
    lignes = {ligne.pk: ligne for ligne in commande.lignes.select_related("article")}
    restes = {}
    for pk, c in cumuls_par_ligne(commande, sauf=sauf).items():
        try:
            restes[pk] = reste_a_livrer(
                commande=c.commande,
                livre=c.livre + en_plus["livre"].get(pk, Decimal(0)),
                repris_pour_erreur=c.repris + en_plus["repris"].get(pk, Decimal(0)),
                annule=c.annule + en_plus["annule"].get(pk, Decimal(0)),
            )
        except RefusMetier as erreur:
            raise RefusMetier(
                f"{lignes[pk].article} : {erreur.message} Le remplacement laisserait la ligne "
                "incohérente (B12) ; remplacez aussi le document qui en dépend."
            ) from None
    return restes


def _rouvertes(commande: Commande, apres: dict[int, Decimal]) -> set[int]:
    """Les articles dont le remplacement rouvre ou accroît un reste (id d'article). Il suit la
    reprise pour erreur : si la commande est soldée, client verrouillé `FOR SHARE` après les
    documents remplacés (un archivage simultané attend), refusé s'il est archivé (H57)."""
    avant = restes_a_livrer(commande)
    if commande.soldee_le is not None and any(apres.values()):
        with connection.cursor() as curseur:
            curseur.execute(
                "SELECT id FROM referentiels_client WHERE id = %s FOR SHARE", [commande.client_id]
            )
        client = Client.objects.get(pk=commande.client_id)
        if client.archive:
            raise RefusMetier(
                f"Le client « {client} » est archivé : ce remplacement rouvrirait sa commande ; "
                "désarchivez-le d'abord (H57)."
            )
    return {
        ligne.article_id
        for ligne in commande.lignes.all()
        if apres[ligne.pk] > avant[ligne.pk] and apres[ligne.pk] > 0
    }


def _exiger_articles_utilisables(ids: set[int]) -> None:
    """Un article archivé ne retrouve pas de reste (B3) : l'annulation n'écrit aucun mouvement,
    le service du stock ne le verrait pas. À lire après le verrou des articles."""
    for article in Article.objects.filter(pk__in=ids):
        if article.archive:
            raise RefusMetier(
                f"« {article} » est archivé : ce remplacement rouvrirait son reste à livrer ; "
                "désarchivez-le d'abord (B3)."
            )
