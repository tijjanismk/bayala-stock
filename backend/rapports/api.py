"""Routes des rapports des mouvements (A-5) : journal, corrections, ruptures.

Deux routes par rapport, une seule requête (`rapports/mouvements.py`) :
`GET /rapports/<nom>` rend une page JSON pour l'écran, `GET /rapports/<nom>.xlsx`
le fichier Excel de toutes les lignes (`rapports/export.py`, plafond T208). Aucun
droit à part (`docs/schema-donnees.md`) : session et périmètre ; un site demandé
hors de la lecture répond 403 (porte `site="site"`).
Sans période, les 90 derniers jours (porteur, 2026-11-26, comme la fiche article ;
T189, T208). Dates des filtres en `AAAA-MM-JJ` seulement (T207).
Aides communes à tous les rapports : `rapports/commun.py`.
"""

from datetime import date, datetime
from typing import Literal

from ninja import Query, Router, Schema

from comptes.portes import porte
from config.pagination import Pagination, paginer
from stock.models import Nature

from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json, telecharger
from .mouvements import (
    COLONNES_CORRECTIONS,
    COLONNES_JOURNAL,
    COLONNES_RUPTURES,
    ORDRE_CORRECTIONS,
    ORDRE_JOURNAL,
    ORDRE_RUPTURES,
    journal_des_mouvements,
    ruptures,
    sous_totaux_du_journal,
)
from .tri import Groupee, Ordre, PageReglee, Sens, reglage

router = Router(tags=["rapports"])

NatureMouvement = Literal[
    "stock_initial",
    "entree",
    "correction",
    "livraison",
    "retour",
    "envoi",
    "reception",
    "inventaire",
]


# Journal des mouvements et corrections

# Tri et regroupement (A-20) : les colonnes permises et les regroupements viennent des
# `Ordre` de `mouvements.py` ; une valeur inconnue répond 422.
TriJournal = Literal[tuple(ORDRE_JOURNAL.colonnes)]
GroupeJournal = Literal[tuple(ORDRE_JOURNAL.groupes)]
TriCorrections = Literal[tuple(ORDRE_CORRECTIONS.colonnes)]
GroupeCorrections = Literal[tuple(ORDRE_CORRECTIONS.groupes)]
TriRuptures = Literal[tuple(ORDRE_RUPTURES.colonnes)]


class FiltresPeriode(Periode):
    site: Id | None = None
    article: Id | None = None


class FiltresCorrections(FiltresPeriode):
    auteur: Id | None = None


class FiltresJournal(FiltresCorrections):
    nature: NatureMouvement | None = None


class ReglagesJournal(Schema):
    tri: TriJournal | None = None
    sens: Sens | None = None
    groupe: GroupeJournal | None = None


class ReglagesCorrections(Schema):
    tri: TriCorrections | None = None
    sens: Sens | None = None
    groupe: GroupeCorrections | None = None


class ParametresJournal(FiltresJournal, ReglagesJournal):
    pass


class ParametresCorrections(FiltresCorrections, ReglagesCorrections):
    pass


class PageJournalFiltres(ParametresJournal, Pagination):
    pass


class PageCorrectionsFiltres(ParametresCorrections, Pagination):
    pass


class LigneJournal(Groupee):
    mouvement_id: int
    date_reelle: datetime
    site_id: int
    site_code: str
    site_nom: str
    article_id: int
    article_code: str
    article_nom: str
    quantite: str  # signée, chaîne décimale (H15)
    en_transit: bool
    nature: str
    nature_libelle: str
    operation_id: int
    numero: str  # de l'opération, « COR-5 » (ADR 0018)
    auteur: str
    date_saisie: datetime
    motif: str
    reference: str


class PageJournal(PageReglee):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneJournal]


def lignes_du_journal(request, filtres, nature: str | None, ordre: Ordre):
    """Les lignes, la période, et les filtres que les sous-totaux relisent (A-20)."""
    depuis, jusqua = periode(filtres)
    selection = {
        "site": filtres.site,
        "article": filtres.article,
        "nature": nature,
        "auteur": filtres.auteur,
        "depuis": depuis,
        "jusqua": jusqua,
    }
    requete = journal_des_mouvements(
        request.user,
        ordre=ordre,
        tri=filtres.tri,
        sens=filtres.sens,
        groupe=filtres.groupe,
        **selection,
    )
    return requete, depuis, jusqua, selection


def totaux_du_journal(request, filtres, selection, ordre: Ordre) -> list[dict] | None:
    if filtres.groupe is None:
        return None
    return sous_totaux_du_journal(request.user, groupe=filtres.groupe, ordre=ordre, **selection)


def page_du_journal(request, filtres, nature: str | None, ordre: Ordre) -> dict:
    requete, depuis, jusqua, selection = lignes_du_journal(request, filtres, nature, ordre)
    page = paginer(requete, filtres)
    page["elements"] = [
        en_json(ligne, ["quantite"], ["date_reelle", "date_saisie"]) for ligne in page["elements"]
    ]
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ordre, filtres.tri, filtres.sens, filtres.groupe),
        "sous_totaux": totaux_du_journal(request, filtres, selection, ordre),
        **page,
    }


def fichier_du_journal(request, filtres, nature: str | None, ordre: Ordre, nom, titre, colonnes):
    requete, depuis, jusqua, selection = lignes_du_journal(request, filtres, nature, ordre)
    return telecharger(
        nom_de_fichier(nom, depuis, jusqua),
        titre,
        colonnes,
        requete,
        totaux_du_journal(request, filtres, selection, ordre),
    )


@router.get(
    "/rapports/mouvements",
    auth=porte(site="site"),
    response={200: PageJournal, **ERREURS},
    operation_id="rapport_mouvements",
    summary="Journal des mouvements : filtres site, article, nature, auteur, période",
)
def journal(request, filtres: Query[PageJournalFiltres]):
    return page_du_journal(request, filtres, filtres.nature, ORDRE_JOURNAL)


@router.get(
    "/rapports/mouvements.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_mouvements_xlsx",
    summary="Journal des mouvements en fichier Excel (mêmes filtres, toutes les lignes)",
)
def journal_xlsx(request, filtres: Query[ParametresJournal]):
    return fichier_du_journal(
        request,
        filtres,
        filtres.nature,
        ORDRE_JOURNAL,
        "mouvements",
        "Journal des mouvements",
        COLONNES_JOURNAL,
    )


@router.get(
    "/rapports/corrections",
    auth=porte(site="site"),
    response={200: PageJournal, **ERREURS},
    operation_id="rapport_corrections",
    summary="Corrections de stock : filtres site, article, auteur, période",
)
def corrections(request, filtres: Query[PageCorrectionsFiltres]):
    return page_du_journal(request, filtres, Nature.CORRECTION, ORDRE_CORRECTIONS)


@router.get(
    "/rapports/corrections.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_corrections_xlsx",
    summary="Corrections de stock en fichier Excel (mêmes filtres, toutes les lignes)",
)
def corrections_xlsx(request, filtres: Query[ParametresCorrections]):
    return fichier_du_journal(
        request,
        filtres,
        Nature.CORRECTION,
        ORDRE_CORRECTIONS,
        "corrections",
        "Corrections",
        COLONNES_CORRECTIONS,
    )


# Ruptures


class ReglagesRuptures(Schema):
    tri: TriRuptures | None = None
    sens: Sens | None = None


class ParametresRuptures(FiltresPeriode, ReglagesRuptures):
    pass


class PageRupturesFiltres(ParametresRuptures, Pagination):
    pass


class LigneRupture(Schema):
    site_id: int
    site_code: str
    site_nom: str
    article_id: int
    article_code: str
    article_nom: str
    quantite: str  # quantité annulée pour rupture, chaîne décimale (H15)
    annulations: int


class PageRuptures(PageReglee):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneRupture]


def lignes_des_ruptures(request, filtres):
    depuis, jusqua = periode(filtres)
    requete = ruptures(
        request.user,
        site=filtres.site,
        article=filtres.article,
        depuis=depuis,
        jusqua=jusqua,
        tri=filtres.tri,
        sens=filtres.sens,
    )
    return requete, depuis, jusqua


@router.get(
    "/rapports/ruptures",
    auth=porte(site="site"),
    response={200: PageRuptures, **ERREURS},
    operation_id="rapport_ruptures",
    summary="Ruptures : quantités annulées pour rupture, par magasin et par article",
)
def rapport_ruptures(request, filtres: Query[PageRupturesFiltres]):
    requete, depuis, jusqua = lignes_des_ruptures(request, filtres)
    page = paginer(requete, filtres)
    page["elements"] = [en_json(ligne, ["quantite"], []) for ligne in page["elements"]]
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ORDRE_RUPTURES, filtres.tri, filtres.sens, None),
        **page,
    }


@router.get(
    "/rapports/ruptures.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_ruptures_xlsx",
    summary="Ruptures en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_ruptures_xlsx(request, filtres: Query[ParametresRuptures]):
    requete, depuis, jusqua = lignes_des_ruptures(request, filtres)
    return telecharger(
        nom_de_fichier("ruptures", depuis, jusqua), "Ruptures", COLONNES_RUPTURES, requete
    )
