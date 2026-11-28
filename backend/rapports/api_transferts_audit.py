"""Routes des rapports des transferts et du journal d'audit (A-7).

Deux routes par rapport, une seule requête, comme A-5 (`rapports/api.py`) :
`GET /rapports/<nom>` rend une page JSON, `GET /rapports/<nom>.xlsx` le fichier Excel.
- `transit` et `ecarts` (`rapports/transferts.py`) : session et périmètre des transferts
  (ADR 0009) ; un site demandé hors de la lecture répond 403 (porte `site="site"`) ;
- `audit` (`rapports/audit.py`) : droit `audit.voir_journal_audit`, sans site (T221).
Dates des filtres en `AAAA-MM-JJ` seulement (T207) ; période inversée : 422.
"""

from datetime import date, datetime
from typing import Any, Literal

from ninja import Query, Router, Schema

from comptes.portes import GLOBALE, porte
from config.pagination import Page, Pagination, paginer

from .audit import COLONNES_AUDIT, TABLES, journal_d_audit
from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json, telecharger
from .transferts import COLONNES_ECARTS, COLONNES_TRANSIT, ecarts, periode_du_transit, transit

router = Router(tags=["rapports"])

DROIT_AUDIT = "audit.voir_journal_audit"
QUANTITES = ["envoye", "recu", "ecart"]
DATES = ["date_envoi", "date_reception"]


# Transit et écarts


class FiltresTransferts(Periode):
    site: Id | None = None  # origine ou destination
    article: Id | None = None


class PageTransfertsFiltres(FiltresTransferts, Pagination):
    pass


class LigneTransit(Schema):
    transfert_id: int
    transfert_numero: str  # « ENV-88 » (ADR 0018)
    date_envoi: datetime
    origine_id: int
    origine_code: str
    origine_nom: str
    destination_id: int
    destination_code: str
    destination_nom: str
    article_id: int
    article_code: str
    article_nom: str
    envoye: str  # chaîne décimale (H15)
    auteur_envoi: str
    reference: str


class LigneEcart(LigneTransit):
    recu: str
    ecart: str  # envoyé − reçu (H37)
    reception_id: int
    reception_numero: str  # « REC-91 »
    date_reception: datetime
    site_reception_code: str
    retour_expediteur: bool  # reçu par l'origine (H33)
    auteur_reception: str
    motif_reception: str


class PageTransit(Page):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneTransit]


class PageEcarts(Page):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneEcart]


def lignes_du_transit(request, filtres):
    depuis, jusqua = periode_du_transit(filtres)
    requete = transit(
        request.user, site=filtres.site, article=filtres.article, depuis=depuis, jusqua=jusqua
    )
    return requete, depuis, jusqua


def lignes_des_ecarts(request, filtres):
    depuis, jusqua = periode(filtres)
    requete = ecarts(
        request.user, site=filtres.site, article=filtres.article, depuis=depuis, jusqua=jusqua
    )
    return requete, depuis, jusqua


def page_de(requete, depuis, jusqua, filtres) -> dict:
    page = paginer(requete, filtres)
    page["elements"] = [en_json(ligne, QUANTITES, DATES) for ligne in page["elements"]]
    return {"depuis": depuis, "jusqua": jusqua, **page}


@router.get(
    "/rapports/transit",
    auth=porte(site="site"),
    response={200: PageTransit, **ERREURS},
    operation_id="rapport_transit",
    summary="Marchandise en transit : envois sans réception, filtres site, article, période",
)
def rapport_transit(request, filtres: Query[PageTransfertsFiltres]):
    return page_de(*lignes_du_transit(request, filtres), filtres)


@router.get(
    "/rapports/transit.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_transit_xlsx",
    summary="Marchandise en transit en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_transit_xlsx(request, filtres: Query[FiltresTransferts]):
    requete, depuis, jusqua = lignes_du_transit(request, filtres)
    return telecharger(
        nom_de_fichier("transit", depuis, jusqua), "Transit", COLONNES_TRANSIT, requete
    )


@router.get(
    "/rapports/ecarts",
    auth=porte(site="site"),
    response={200: PageEcarts, **ERREURS},
    operation_id="rapport_ecarts",
    summary="Écarts à la réception des transferts : filtres site, article, période",
)
def rapport_ecarts(request, filtres: Query[PageTransfertsFiltres]):
    return page_de(*lignes_des_ecarts(request, filtres), filtres)


@router.get(
    "/rapports/ecarts.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_ecarts_xlsx",
    summary="Écarts des transferts en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_ecarts_xlsx(request, filtres: Query[FiltresTransferts]):
    requete, depuis, jusqua = lignes_des_ecarts(request, filtres)
    return telecharger(
        nom_de_fichier("ecarts", depuis, jusqua), "Écarts des transferts", COLONNES_ECARTS, requete
    )


# Journal d'audit

TableSuivie = Literal[tuple(TABLES)]


class FiltresAudit(Periode):
    table: TableSuivie | None = None
    objet: Id | None = None
    auteur: Id | None = None


class PageAuditFiltres(FiltresAudit, Pagination):
    pass


class LigneAudit(Schema):
    id: int
    quand: datetime
    table_suivie: str
    table_libelle: str
    objet_id: int
    action: str
    action_libelle: str
    auteur_id: int | None  # vide : hors application (console, migration)
    auteur_nom: str
    avant_lisible: dict[str, Any] | None  # sans la clé `password` (T222)
    apres_lisible: dict[str, Any] | None


class PageAudit(Page):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneAudit]


def lignes_du_journal_d_audit(filtres):
    depuis, jusqua = periode(filtres)
    requete = journal_d_audit(
        table=filtres.table,
        objet=filtres.objet,
        auteur=filtres.auteur,
        depuis=depuis,
        jusqua=jusqua,
    )
    return requete, depuis, jusqua


@router.get(
    "/rapports/audit",
    auth=porte(DROIT_AUDIT, site=GLOBALE),
    response={200: PageAudit, **ERREURS},
    operation_id="rapport_audit",
    summary="Journal d'audit : filtres table, objet, auteur, période ; récents d'abord",
)
def rapport_audit(request, filtres: Query[PageAuditFiltres]):
    requete, depuis, jusqua = lignes_du_journal_d_audit(filtres)
    page = paginer(requete, filtres)
    page["elements"] = [en_json(ligne, [], ["quand"]) for ligne in page["elements"]]
    return {"depuis": depuis, "jusqua": jusqua, **page}


@router.get(
    "/rapports/audit.xlsx",
    auth=porte(DROIT_AUDIT, site=GLOBALE),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_audit_xlsx",
    summary="Journal d'audit en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_audit_xlsx(request, filtres: Query[FiltresAudit]):
    requete, depuis, jusqua = lignes_du_journal_d_audit(filtres)
    return telecharger(
        nom_de_fichier("audit", depuis, jusqua), "Journal d'audit", COLONNES_AUDIT, requete
    )
