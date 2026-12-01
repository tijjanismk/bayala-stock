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
from config.pagination import Pagination, paginer

from .audit import COLONNES_AUDIT, ORDRE_AUDIT, TABLES, journal_d_audit
from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json, telecharger
from .transferts import (
    COLONNES_ECARTS,
    COLONNES_TRANSIT,
    ORDRE_ECARTS,
    ORDRE_TRANSIT,
    ecarts,
    periode_du_transit,
    sous_totaux_des_ecarts,
    sous_totaux_du_transit,
    transit,
)
from .tri import Groupee, PageReglee, Sens, reglage

router = Router(tags=["rapports"])

DROIT_AUDIT = "audit.voir_journal_audit"
QUANTITES = ["envoye", "recu", "ecart"]
DATES = ["date_envoi", "date_reception"]

# Tri et regroupement (A-20) : les colonnes permises et les regroupements viennent des
# `Ordre` de `transferts.py` et d'`audit.py` ; une valeur inconnue répond 422.
TriTransit = Literal[tuple(ORDRE_TRANSIT.colonnes)]
GroupeTransit = Literal[tuple(ORDRE_TRANSIT.groupes)]
TriEcarts = Literal[tuple(ORDRE_ECARTS.colonnes)]
GroupeEcarts = Literal[tuple(ORDRE_ECARTS.groupes)]
TriAudit = Literal[tuple(ORDRE_AUDIT.colonnes)]


# Transit et écarts


class FiltresTransferts(Periode):
    site: Id | None = None  # origine ou destination
    article: Id | None = None


class ReglagesTransit(Schema):
    tri: TriTransit | None = None
    sens: Sens | None = None
    groupe: GroupeTransit | None = None


class ReglagesEcarts(Schema):
    tri: TriEcarts | None = None
    sens: Sens | None = None
    groupe: GroupeEcarts | None = None


class ParametresTransit(FiltresTransferts, ReglagesTransit):
    pass


class ParametresEcarts(FiltresTransferts, ReglagesEcarts):
    pass


class PageTransitFiltres(ParametresTransit, Pagination):
    pass


class PageEcartsFiltres(ParametresEcarts, Pagination):
    pass


class LigneTransit(Groupee):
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


class PageTransit(PageReglee):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneTransit]


class PageEcarts(PageReglee):
    depuis: date | None
    jusqua: date | None
    elements: list[LigneEcart]


def lignes_du_transit(request, filtres):
    depuis, jusqua = periode_du_transit(filtres)
    selection = {
        "site": filtres.site,
        "article": filtres.article,
        "depuis": depuis,
        "jusqua": jusqua,
    }
    requete = transit(
        request.user, tri=filtres.tri, sens=filtres.sens, groupe=filtres.groupe, **selection
    )
    totaux = None
    if filtres.groupe is not None:
        totaux = sous_totaux_du_transit(request.user, groupe=filtres.groupe, **selection)
    return requete, depuis, jusqua, totaux


def lignes_des_ecarts(request, filtres):
    depuis, jusqua = periode(filtres)
    selection = {
        "site": filtres.site,
        "article": filtres.article,
        "depuis": depuis,
        "jusqua": jusqua,
    }
    requete = ecarts(
        request.user, tri=filtres.tri, sens=filtres.sens, groupe=filtres.groupe, **selection
    )
    totaux = None
    if filtres.groupe is not None:
        totaux = sous_totaux_des_ecarts(request.user, groupe=filtres.groupe, **selection)
    return requete, depuis, jusqua, totaux


def page_de(lignes, ordre, filtres) -> dict:
    requete, depuis, jusqua, totaux = lignes
    page = paginer(requete, filtres)
    page["elements"] = [en_json(ligne, QUANTITES, DATES) for ligne in page["elements"]]
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ordre, filtres.tri, filtres.sens, filtres.groupe),
        "sous_totaux": totaux,
        **page,
    }


@router.get(
    "/rapports/transit",
    auth=porte(site="site"),
    response={200: PageTransit, **ERREURS},
    operation_id="rapport_transit",
    summary="Marchandise en transit : envois sans réception, filtres site, article, période",
)
def rapport_transit(request, filtres: Query[PageTransitFiltres]):
    return page_de(lignes_du_transit(request, filtres), ORDRE_TRANSIT, filtres)


@router.get(
    "/rapports/transit.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_transit_xlsx",
    summary="Marchandise en transit en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_transit_xlsx(request, filtres: Query[ParametresTransit]):
    requete, depuis, jusqua, totaux = lignes_du_transit(request, filtres)
    return telecharger(
        nom_de_fichier("transit", depuis, jusqua), "Transit", COLONNES_TRANSIT, requete, totaux
    )


@router.get(
    "/rapports/ecarts",
    auth=porte(site="site"),
    response={200: PageEcarts, **ERREURS},
    operation_id="rapport_ecarts",
    summary="Écarts à la réception des transferts : filtres site, article, période",
)
def rapport_ecarts(request, filtres: Query[PageEcartsFiltres]):
    return page_de(lignes_des_ecarts(request, filtres), ORDRE_ECARTS, filtres)


@router.get(
    "/rapports/ecarts.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_ecarts_xlsx",
    summary="Écarts des transferts en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_ecarts_xlsx(request, filtres: Query[ParametresEcarts]):
    requete, depuis, jusqua, totaux = lignes_des_ecarts(request, filtres)
    return telecharger(
        nom_de_fichier("ecarts", depuis, jusqua),
        "Écarts des transferts",
        COLONNES_ECARTS,
        requete,
        totaux,
    )


# Journal d'audit

TableSuivie = Literal[tuple(TABLES)]


class FiltresAudit(Periode):
    table: TableSuivie | None = None
    objet: Id | None = None
    auteur: Id | None = None


class ReglagesAudit(Schema):
    tri: TriAudit | None = None
    sens: Sens | None = None


class ParametresAudit(FiltresAudit, ReglagesAudit):
    pass


class PageAuditFiltres(ParametresAudit, Pagination):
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


class PageAudit(PageReglee):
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
        tri=filtres.tri,
        sens=filtres.sens,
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
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ORDRE_AUDIT, filtres.tri, filtres.sens, None),
        **page,
    }


@router.get(
    "/rapports/audit.xlsx",
    auth=porte(DROIT_AUDIT, site=GLOBALE),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_audit_xlsx",
    summary="Journal d'audit en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_audit_xlsx(request, filtres: Query[ParametresAudit]):
    requete, depuis, jusqua = lignes_du_journal_d_audit(filtres)
    return telecharger(
        nom_de_fichier("audit", depuis, jusqua), "Journal d'audit", COLONNES_AUDIT, requete
    )
