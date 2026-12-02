"""Route du journal d'audit (A-7) ; les rapports du transit et des écarts sont retirés (A-23).

Deux routes, une seule requête, comme A-5 (`rapports/api.py`) : `GET /rapports/audit` rend
une page JSON, `GET /rapports/audit.xlsx` le fichier Excel ; droit `audit.voir_journal_audit`,
sans site (T221). Dates des filtres en `AAAA-MM-JJ` seulement (T207) ; période inversée : 422.
Le transit et les écarts n'existent plus depuis l'ADR 0024 : leurs routes et leur requête
(`rapports/transferts.py`) sont retirées (T827).
"""

from datetime import date, datetime
from typing import Any, Literal

from ninja import Query, Router, Schema

from comptes.portes import GLOBALE, porte
from config.pagination import Pagination, paginer

from .audit import COLONNES_AUDIT, ORDRE_AUDIT, TABLES, journal_d_audit
from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json, telecharger
from .tri import PageReglee, Sens, reglage

router = Router(tags=["rapports"])

DROIT_AUDIT = "audit.voir_journal_audit"

# Tri (A-20) : les colonnes permises viennent de l'`Ordre` d'`audit.py` ; une valeur inconnue
# répond 422.
TriAudit = Literal[tuple(ORDRE_AUDIT.colonnes)]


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
