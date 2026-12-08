"""Routes des rapports des mouvements (A-5) : journal (enrichi par A-26 et A-27, avec la liste
de ses auteurs), corrections, ruptures, bilan de période par article (A-25).

Chaque rapport utilise la même sélection pour la page JSON, l'Excel et le PDF
(`GET /rapports/<nom>`, `.xlsx`, `.pdf`). Chaque export vérifie son plafond. Aucun
droit à part (`docs/schema-donnees.md`) : session et périmètre ; un site demandé
hors de la lecture répond 403 (porte `site="site"`).
Sans période, les 90 derniers jours (porteur, 2026-11-26, comme la fiche article ;
T189, T208). Dates des filtres en `AAAA-MM-JJ` seulement (T207).
Aides communes à tous les rapports : `rapports/commun.py`.
"""

from datetime import date, datetime
from functools import partial
from typing import Literal

from ninja import Field, Query, Router, Schema

from comptes.portes import PERIMETRE, porte
from config.pagination import Page, Pagination, paginer
from documents.pdf import FICHIER_PDF, Document, Format
from documents.rapports import ColonnesMasquees, exporter_rapport_excel, imprimer_rapport
from documents.tableaux import imprimer_tableau, lignes_bornees
from referentiels.models import Site
from stock.models import Nature

from .bilan import (
    COLONNES_BILAN,
    NATURES,
    NATURES_SANS_MOUVEMENT,
    ORDRE_BILAN,
    bilan_de_periode,
)
from .bilan_journalier import (
    QUANTITES,
    DetailBilan,
    bilan_journalier,
    colonnes_journalieres,
    completer_journalier,
)
from .commun import ERREURS, FICHIER_XLSX, Id, Jour, Periode, nom_de_fichier, periode
from .export import en_json, telecharger
from .mouvements import (
    COLONNES_CORRECTIONS,
    COLONNES_JOURNAL,
    COLONNES_RUPTURES,
    ORDRE_CORRECTIONS,
    ORDRE_JOURNAL,
    ORDRE_RUPTURES,
    auteurs_lisibles,
    completer_documents,
    journal_des_mouvements,
    ruptures,
    sous_totaux_du_journal,
    totaux_du_journal,
)
from .tri import Groupee, Ordre, PageReglee, Sens, reglage

router = Router(tags=["rapports"])

# Toute nature du modèle qui écrit des mouvements, dans son ordre : une nature ajoutée
# (l'inventaire, ADR 0025) se filtre sans autre changement ; l'annulation du non-livré, qui
# n'en écrit aucun, reste refusée (422).
NatureMouvement = Literal[tuple(c for c in Nature.values if c not in NATURES_SANS_MOUVEMENT)]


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
    # A-26 : numéro de commande (« CMD-42 » ou « 42 »), référence en texte, saisis après coup.
    commande: str | None = Field(None, max_length=30)
    reference: str | None = Field(None, max_length=200)
    apres_coup: bool | None = None
    # A-27 : le magasin et ses entrepôts lisibles.
    magasin: Id | None = None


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
    # A-27 : entrée + sortie = quantité ; la sortie garde son signe ; vides en transit (T891).
    entree: str | None
    sortie: str | None
    stock_apres: str | None  # seulement si le filtre porte un site et un article
    en_transit: bool
    nature: str
    nature_libelle: str
    operation_id: int
    numero: str  # de l'opération, « COR-5 » (ADR 0018)
    # A-26 : document d'origine. Commande et client : vides hors du périmètre (T892).
    commande_id: int | None
    commande_numero: str | None
    client_id: int | None
    client_nom: str | None
    deplacement_id: int | None
    deplacement_numero: str | None
    origine_code: str | None
    origine_nom: str | None
    destination_code: str | None
    destination_nom: str | None
    annule_operation_id: int | None  # l'original que défait une contre-passation
    annule_numero: str | None
    document_etat: Literal["remplacé", "contre-passé"] | None  # ADR 0020
    remplacant_operation_id: int | None
    remplacant_numero: str | None
    # A-18 : l'original que remplace un document corrigé ; facultatifs, rien d'avant ne casse.
    remplace_operation_id: int | None = None
    remplace_numero: str | None = None
    auteur: str
    date_saisie: datetime
    saisi_apres_coup: bool  # jour de saisie après le jour du geste, à Bamako
    motif: str
    reference: str


class TotauxJournal(Schema):
    entrees: str
    sorties: str  # négatif ou nul


class PageJournal(PageReglee):
    depuis: date | None
    jusqua: date | None
    # A-27 : de tout le jeu filtré, seulement quand le filtre porte un article (T893).
    totaux: TotauxJournal | None = None
    elements: list[LigneJournal]


def lignes_du_journal(request, filtres, nature: str | None, ordre: Ordre):
    """Les lignes, la période, et les filtres que les sous-totaux relisent (A-20). Les
    corrections n'ont pas les filtres d'A-26 et A-27."""
    depuis, jusqua = periode(filtres)
    selection = {
        "site": filtres.site,
        "article": filtres.article,
        "nature": nature,
        "auteur": filtres.auteur,
        "depuis": depuis,
        "jusqua": jusqua,
    }
    if ordre is ORDRE_JOURNAL:
        selection |= {
            "magasin": filtres.magasin,
            "commande": filtres.commande,
            "reference": filtres.reference,
            "apres_coup": filtres.apres_coup,
        }
    else:
        # Corrections (A-21, T942) : une correction remplacée n'est plus courante ; son corrigé
        # compte à sa place et dit ce qu'il remplace (`remplace_numero`). Sinon −1 remplacé par
        # −2 donnait −3 au sous-total (N1 de la relecture d'A-18).
        selection["sans_remplaces"] = True
    requete = journal_des_mouvements(
        request.user,
        ordre=ordre,
        tri=filtres.tri,
        sens=filtres.sens,
        groupe=filtres.groupe,
        **selection,
    )
    return requete, depuis, jusqua, selection


def groupes_du_journal(request, filtres, selection, ordre: Ordre) -> list[dict] | None:
    if filtres.groupe is None:
        return None
    return sous_totaux_du_journal(
        request.user,
        groupe=filtres.groupe,
        ordre=ordre,
        enrichi=ordre is ORDRE_JOURNAL,
        **selection,
    )


QUANTITES_DU_JOURNAL = ["quantite", "entree", "sortie", "stock_apres"]


def page_du_journal(request, filtres, nature: str | None, ordre: Ordre) -> dict:
    requete, depuis, jusqua, selection = lignes_du_journal(request, filtres, nature, ordre)
    page = paginer(requete, filtres)
    page["elements"] = [
        en_json(ligne, QUANTITES_DU_JOURNAL, ["date_reelle", "date_saisie"])
        for ligne in completer_documents(request.user)(page["elements"])
    ]
    return {
        "depuis": depuis,
        "jusqua": jusqua,
        **reglage(ordre, filtres.tri, filtres.sens, filtres.groupe),
        "sous_totaux": groupes_du_journal(request, filtres, selection, ordre),
        "totaux": totaux_du_journal(request.user, **selection) if ordre is ORDRE_JOURNAL else None,
        **page,
    }


def fichier_du_journal(
    request, filtres, nature: str | None, ordre: Ordre, nom, titre, colonnes, exporter
):
    requete, depuis, jusqua, selection = lignes_du_journal(request, filtres, nature, ordre)
    return exporter(
        nom_de_fichier(nom, depuis, jusqua),
        titre,
        colonnes,
        requete,
        groupes_du_journal(request, filtres, selection, ordre),
        completer_documents(request.user),
        periode_appliquee=(depuis, jusqua),
    )


@router.get(
    "/rapports/mouvements",
    auth=porte(site="site"),
    response={200: PageJournal, **ERREURS},
    operation_id="rapport_mouvements",
    summary=(
        "Journal des mouvements : filtres site, magasin et ses entrepôts, article, nature, "
        "auteur, période, commande, référence, saisis après coup"
    ),
)
def journal(request, filtres: Query[PageJournalFiltres]):
    return page_du_journal(request, filtres, filtres.nature, ORDRE_JOURNAL)


class Auteur(Schema):
    id: int
    identifiant: str


class PageAuteurs(Schema):
    elements: list[Auteur]
    total: int


@router.get(
    "/rapports/mouvements/auteurs",
    auth=porte(site=PERIMETRE),
    response={200: PageAuteurs, **ERREURS},
    operation_id="rapport_mouvements_auteurs",
    summary="Auteurs des mouvements lisibles, identifiant seul (filtre par auteur du journal)",
)
def auteurs_du_journal(request, filtres: Query[Pagination]):
    return paginer(auteurs_lisibles(request.user), filtres)


@router.get(
    "/rapports/mouvements.pdf",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_mouvements_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def journal_pdf(
    request,
    filtres: Query[ParametresJournal],
    format: Format = "a4",
    colonnes_masquees: ColonnesMasquees = "",
):
    exporter = partial(
        imprimer_rapport,
        format=format,
        profil="mouvements",
        filtres=filtres,
        colonnes_masquees=colonnes_masquees,
    )
    return _journal_export(request, filtres, exporter)


@router.get(
    "/rapports/mouvements.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_mouvements_xlsx",
    summary="Journal des mouvements en fichier Excel (mêmes filtres, toutes les lignes)",
)
def journal_xlsx(request, filtres: Query[ParametresJournal]):
    return _journal_export(request, filtres, exporter_rapport_excel)


def _journal_export(request, filtres, exporter):
    return fichier_du_journal(
        request,
        filtres,
        filtres.nature,
        ORDRE_JOURNAL,
        "mouvements",
        "Journal des mouvements",
        COLONNES_JOURNAL,
        exporter,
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
    "/rapports/corrections.pdf",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_corrections_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def corrections_pdf(request, filtres: Query[ParametresCorrections], format: Format = "a4"):
    exporter = partial(imprimer_rapport, format=format, profil="corrections", filtres=filtres)
    return _corrections_export(request, filtres, exporter)


@router.get(
    "/rapports/corrections.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_corrections_xlsx",
    summary="Corrections de stock en fichier Excel (mêmes filtres, toutes les lignes)",
)
def corrections_xlsx(request, filtres: Query[ParametresCorrections]):
    return _corrections_export(request, filtres, exporter_rapport_excel)


def _corrections_export(request, filtres, exporter):
    return fichier_du_journal(
        request,
        filtres,
        Nature.CORRECTION,
        ORDRE_CORRECTIONS,
        "corrections",
        "Corrections",
        COLONNES_CORRECTIONS,
        exporter,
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
    "/rapports/ruptures.pdf",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_ruptures_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def rapport_ruptures_pdf(request, filtres: Query[ParametresRuptures], format: Format = "a4"):
    exporter = partial(imprimer_rapport, format=format, profil="ruptures", filtres=filtres)
    return _rapport_ruptures_export(request, filtres, exporter)


@router.get(
    "/rapports/ruptures.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_ruptures_xlsx",
    summary="Ruptures en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_ruptures_xlsx(request, filtres: Query[ParametresRuptures]):
    return _rapport_ruptures_export(request, filtres, exporter_rapport_excel)


def _rapport_ruptures_export(request, filtres, exporter):
    requete, depuis, jusqua = lignes_des_ruptures(request, filtres)
    return exporter(
        nom_de_fichier("ruptures", depuis, jusqua),
        "Ruptures",
        COLONNES_RUPTURES,
        requete,
        periode_appliquee=(depuis, jusqua),
    )


# Bilan de période par article (A-25)

TriBilan = Literal[tuple(ORDRE_BILAN.colonnes)]


class ParametresBilan(Periode):
    site: Id  # obligatoire : un bilan est celui d'un site
    article: Id | None = None
    tri: TriBilan | None = None
    sens: Sens | None = None


class PageBilanFiltres(ParametresBilan, Pagination):
    pass


class ColonneDeNature(Schema):
    cle: str  # code de la nature, clé de `natures` dans chaque ligne
    titre: str


class LigneBilan(Schema):
    article_id: int
    article_code: str
    article_nom: str
    unite: str
    stock_debut: str  # chaîne décimale (H15)
    natures: dict[str, str]  # somme des mouvements de la période, par code de nature
    stock_fin: str


class PageBilan(PageReglee):
    site_id: int
    depuis: date | None
    jusqua: date | None
    colonnes: list[ColonneDeNature]  # les natures, dans l'ordre des colonnes
    elements: list[LigneBilan]


def lignes_du_bilan(request, filtres):
    depuis, jusqua = periode(filtres)
    requete = bilan_de_periode(
        request.user,
        site=filtres.site,
        article=filtres.article,
        depuis=depuis,
        jusqua=jusqua,
        tri=filtres.tri,
        sens=filtres.sens,
    )
    return requete, depuis, jusqua


def ligne_de_bilan(ligne: dict) -> dict:
    return {
        "article_id": ligne["article_id"],
        "article_code": ligne["article_code"],
        "article_nom": ligne["article_nom"],
        "unite": ligne["unite"],
        "stock_debut": str(ligne["stock_debut"]),
        "natures": {code: str(ligne[code]) for code, _ in NATURES},
        "stock_fin": str(ligne["stock_fin"]),
    }


@router.get(
    "/rapports/bilan",
    auth=porte(site="site"),
    response={200: PageBilan, **ERREURS},
    operation_id="rapport_bilan",
    summary="Bilan de période par article : stock au début, une colonne par nature, à la fin",
)
def rapport_bilan(request, filtres: Query[PageBilanFiltres]):
    requete, depuis, jusqua = lignes_du_bilan(request, filtres)
    page = paginer(requete, filtres)
    page["elements"] = [ligne_de_bilan(ligne) for ligne in page["elements"]]
    return {
        "site_id": filtres.site,
        "depuis": depuis,
        "jusqua": jusqua,
        "colonnes": [{"cle": code, "titre": titre} for code, titre in NATURES],
        **reglage(ORDRE_BILAN, filtres.tri, filtres.sens, None),
        **page,
    }


@router.get(
    "/rapports/bilan.pdf",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_bilan_pdf",
    summary="Imprime ce rapport en A4 ou A5 avec les filtres de la liste",
)
def rapport_bilan_pdf(request, filtres: Query[ParametresBilan], format: Format = "a4"):
    exporter = partial(imprimer_rapport, format=format, profil="bilan", filtres=filtres)
    return _rapport_bilan_export(request, filtres, exporter)


@router.get(
    "/rapports/bilan.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_bilan_xlsx",
    summary="Bilan de période par article en fichier Excel (mêmes filtres, toutes les lignes)",
)
def rapport_bilan_xlsx(request, filtres: Query[ParametresBilan]):
    return _rapport_bilan_export(request, filtres, exporter_rapport_excel)


def _rapport_bilan_export(request, filtres, exporter):
    requete, depuis, jusqua = lignes_du_bilan(request, filtres)
    return exporter(
        nom_de_fichier("bilan", depuis, jusqua),
        "Bilan de période",
        COLONNES_BILAN,
        requete,
        periode_appliquee=(depuis, jusqua),
    )


class ParametresBilanJournalier(Schema):
    site: Id
    jour: Jour
    article: Id | None = None
    detail: DetailBilan = "aucun"


class PageBilanJournalierFiltres(ParametresBilanJournalier, Pagination):
    pass


class PieceBilanJournalier(Schema):
    numero: str
    quantite: str


class LigneBilanJournalier(Schema):
    rang: int
    article_id: int
    article_nom: str
    stock_debut: str
    entree: str
    sortie: str
    stock_fin: str
    details_entree: list[PieceBilanJournalier]
    details_sortie: list[PieceBilanJournalier]


class PageBilanJournalier(Page):
    site_id: int
    site_nom: str
    jour: date
    elements: list[LigneBilanJournalier]


@router.get(
    "/rapports/bilan-journalier",
    auth=porte(site="site"),
    response={200: PageBilanJournalier, **ERREURS},
    operation_id="rapport_bilan_journalier",
)
def rapport_bilan_journalier(request, filtres: Query[PageBilanJournalierFiltres]):
    lignes, mouvements = bilan_journalier(request.user, filtres.site, filtres.jour, filtres.article)
    page = paginer(lignes, filtres)
    completer = completer_journalier(
        request.user,
        mouvements,
        filtres.detail,
        depart=(filtres.page - 1) * filtres.par_page + 1,
    )
    return {
        **page,
        "site_id": filtres.site,
        "site_nom": Site.objects.get(pk=filtres.site).nom,
        "jour": filtres.jour,
        "elements": [en_json(ligne, QUANTITES, []) for ligne in completer(page["elements"])],
    }


@router.get(
    "/rapports/bilan-journalier.pdf",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_PDF,
    operation_id="rapport_bilan_journalier_pdf",
)
def rapport_bilan_journalier_pdf(
    request, filtres: Query[ParametresBilanJournalier], format: Format = "a4"
):
    lignes, mouvements = bilan_journalier(request.user, filtres.site, filtres.jour, filtres.article)
    site = Site.objects.get(pk=filtres.site)
    completer = completer_journalier(request.user, mouvements, filtres.detail, export=True)
    return imprimer_tableau(
        f"bilan-journalier-{filtres.jour}",
        Document("Bilan journalier du stock", "", [site.nom, f"Le {filtres.jour:%d/%m/%Y}"]),
        format,
        colonnes_journalieres(filtres.detail),
        completer(lignes_bornees(lignes)),
    )


@router.get(
    "/rapports/bilan-journalier.xlsx",
    auth=porte(site="site"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="rapport_bilan_journalier_xlsx",
)
def rapport_bilan_journalier_xlsx(request, filtres: Query[ParametresBilanJournalier]):
    lignes, mouvements = bilan_journalier(request.user, filtres.site, filtres.jour, filtres.article)
    site = Site.objects.get(pk=filtres.site)
    return telecharger(
        f"bilan-journalier-{filtres.jour}",
        f"{site.code} {filtres.jour:%d-%m-%Y}",
        colonnes_journalieres(filtres.detail),
        lignes,
        completer=completer_journalier(request.user, mouvements, filtres.detail, export=True),
    )
