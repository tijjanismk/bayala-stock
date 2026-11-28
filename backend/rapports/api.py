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
from config.pagination import Page, Pagination, paginer
from stock.models import Nature

from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json, telecharger
from .mouvements import (
    COLONNES_CORRECTIONS,
    COLONNES_JOURNAL,
    COLONNES_RUPTURES,
    journal_des_mouvements,
    ruptures,
)

router = Router(tags=["rapports"])

NatureMouvement = Literal[
    "stock_initial", "entree", "correction", "livraison", "retour", "envoi", "reception"
]


# Journal des mouvements et corrections


class FiltresPeriode(Periode):
    site: Id | None = None
    article: Id | None = None


class FiltresCorrections(FiltresPeriode):
    auteur: Id | None = None


class FiltresJournal(FiltresCorrections):
    nature: NatureMouvement | None = None


class PageJournalFiltres(FiltresJournal, Pagination):
    pass


class PageCorrectionsFiltres(FiltresCorrections, Pagination):
    pass


class LigneJournal(Schema):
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


class PageJournal(Page):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneJournal]


def lignes_du_journal(request, filtres, nature: str | None):
    depuis, jusqua = periode(filtres)
    requete = journal_des_mouvements(
        request.user,
        site=filtres.site,
        article=filtres.article,
        nature=nature,
        auteur=filtres.auteur,
        depuis=depuis,
        jusqua=jusqua,
    )
    return requete, depuis, jusqua


def page_du_journal(request, filtres, nature: str | None) -> dict:
    requete, depuis, jusqua = lignes_du_journal(request, filtres, nature)
    page = paginer(requete, filtres)
    page["elements"] = [
        en_json(ligne, ["quantite"], ["date_reelle", "date_saisie"]) for ligne in page["elements"]
    ]
    return {"depuis": depuis, "jusqua": jusqua, **page}


@router.get(
    "/rapports/mouvements",
    auth=porte(site="site"),
    response={200: PageJournal, **ERREURS},
    operation_id="rapport_mouvements",
    summary="Journal des mouvements : filtres site, article, nature, auteur, période",
)
def journal(request, filtres: Query[PageJournalFiltres]):
    return page_du_journal(request, filtres, filtres.nature)


@router.get(
    "/rapports/mouvements.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_mouvements_xlsx",
    summary="Journal des mouvements en fichier Excel (mêmes filtres, toutes les lignes)",
)
def journal_xlsx(request, filtres: Query[FiltresJournal]):
    requete, depuis, jusqua = lignes_du_journal(request, filtres, filtres.nature)
    return telecharger(
        nom_de_fichier("mouvements", depuis, jusqua),
        "Journal des mouvements",
        COLONNES_JOURNAL,
        requete,
    )


@router.get(
    "/rapports/corrections",
    auth=porte(site="site"),
    response={200: PageJournal, **ERREURS},
    operation_id="rapport_corrections",
    summary="Corrections de stock : filtres site, article, auteur, période",
)
def corrections(request, filtres: Query[PageCorrectionsFiltres]):
    return page_du_journal(request, filtres, Nature.CORRECTION)


@router.get(
    "/rapports/corrections.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_corrections_xlsx",
    summary="Corrections de stock en fichier Excel (mêmes filtres, toutes les lignes)",
)
def corrections_xlsx(request, filtres: Query[FiltresCorrections]):
    requete, depuis, jusqua = lignes_du_journal(request, filtres, Nature.CORRECTION)
    return telecharger(
        nom_de_fichier("corrections", depuis, jusqua), "Corrections", COLONNES_CORRECTIONS, requete
    )


# Ruptures


class PageRupturesFiltres(FiltresPeriode, Pagination):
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


class PageRuptures(Page):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneRupture]


def lignes_des_ruptures(request, filtres):
    depuis, jusqua = periode(filtres)
    requete = ruptures(
        request.user, site=filtres.site, article=filtres.article, depuis=depuis, jusqua=jusqua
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
    return {"depuis": depuis, "jusqua": jusqua, **page}


@router.get(
    "/rapports/ruptures.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_ruptures_xlsx",
    summary="Ruptures en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_ruptures_xlsx(request, filtres: Query[FiltresPeriode]):
    requete, depuis, jusqua = lignes_des_ruptures(request, filtres)
    return telecharger(
        nom_de_fichier("ruptures", depuis, jusqua), "Ruptures", COLONNES_RUPTURES, requete
    )
