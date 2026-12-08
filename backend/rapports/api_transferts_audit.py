"""Route du journal d'audit (A-7) ; les rapports du transit et des écarts sont retirés (A-23).

Une seule sélection pour la page JSON (`GET /rapports/audit`), l'Excel et le PDF (`.xlsx`,
`.pdf`). Le droit `audit.voir_journal_audit` vaut pour les trois routes, sans site (T221).
Les dates des filtres sont en `AAAA-MM-JJ` (T207). Une période inversée donne un refus 422.
Le transit et les écarts n'existent plus depuis l'ADR 0024 : leurs routes et leur requête
(`rapports/transferts.py`) sont retirées (T827).
"""

from datetime import date, datetime
from functools import partial
from typing import Any, Literal

from ninja import Query, Router, Schema

from comptes.portes import GLOBALE, porte
from config.pagination import Pagination, paginer
from documents.pdf import FICHIER_PDF, Format
from documents.rapports import ColonnesMasquees, exporter_rapport_excel, imprimer_rapport

from .audit import COLONNES_AUDIT, ORDRE_AUDIT, TABLES, journal_d_audit
from .commun import ERREURS, FICHIER_XLSX, Id, Periode, nom_de_fichier, periode
from .export import en_json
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
    compte_nom: str | None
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
    "/rapports/audit.pdf",
    auth=porte(DROIT_AUDIT, site=GLOBALE),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_audit_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def rapport_audit_pdf(
    request,
    filtres: Query[ParametresAudit],
    format: Format = "a4",
    colonnes_masquees: ColonnesMasquees = "",
):
    exporter = partial(
        imprimer_rapport,
        format=format,
        profil="audit",
        filtres=filtres,
        colonnes_masquees=colonnes_masquees,
    )
    return _rapport_audit_export(request, filtres, exporter)


@router.get(
    "/rapports/audit.xlsx",
    auth=porte(DROIT_AUDIT, site=GLOBALE),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_audit_xlsx",
    summary="Journal d'audit en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_audit_xlsx(request, filtres: Query[ParametresAudit]):
    return _rapport_audit_export(request, filtres, exporter_rapport_excel)


def _rapport_audit_export(request, filtres, exporter):
    requete, depuis, jusqua = lignes_du_journal_d_audit(filtres)
    return exporter(
        nom_de_fichier("audit", depuis, jusqua),
        "Journal d'audit",
        COLONNES_AUDIT,
        requete,
        periode_appliquee=(depuis, jusqua),
    )
