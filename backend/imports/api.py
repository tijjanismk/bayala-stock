"""Routes des imports Excel (I-1) : articles ; I-2 et I-3 ajouteront les leurs ici.

Droit `referentiels.importer_referentiels`, sans site (articles globaux, ADR 0002).
Le fichier arrive en `multipart/form-data`, champ `fichier`. L'aperçu n'écrit rien,
ni en base ni sur le disque ; la validation renvoie le même fichier et refait tout.
Pas de clé d'idempotence : l'empreinte du fichier en tient lieu (ADR 0007).
"""

from datetime import datetime

from django.http import HttpResponse
from ninja import File, Router, Schema, Status, UploadedFile

from comptes.perimetre import exiger_site
from comptes.portes import GLOBALE, porte
from config.erreurs import Erreur
from config.idempotence import lire_cle
from imports import articles, clients, stock_initial
from imports.lecture import recevoir
from metier.numeros import numero_operation
from rapports.commun import FICHIER_XLSX
from rapports.export import TYPE_XLSX

router = Router(tags=["imports"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
DROIT = "referentiels.importer_referentiels"


class ErreurImport(Schema):
    ligne: int
    colonne: str  # lettre Excel ; vide quand la colonne manque
    champ: str
    message: str


class ArticleApercu(Schema):
    ligne: int
    code: str
    nom: str
    unite: str


class CodeConnuApercu(Schema):
    ligne: int
    code: str


class ApercuArticles(Schema):
    nom_fichier: str
    empreinte: str
    deja_importe_le: datetime | None
    a_creer: list[ArticleApercu]
    deja_connus: list[CodeConnuApercu]
    erreurs: list[ErreurImport]
    colonnes_ignorees: list[str]


class ResultatImportArticles(Schema):
    crees: int
    deja_connus: int
    fichier_conserve: bool


@router.post(
    "/imports/articles/apercu",
    auth=porte(DROIT, site=GLOBALE),
    response={200: ApercuArticles, **ERREURS},
    operation_id="apercu_import_articles",
    summary="Aperçu d'un fichier d'articles : à créer, déjà connus, erreurs ; rien n'est écrit",
)
def apercu_articles(request, fichier: File[UploadedFile]):
    examen = articles.examiner(recevoir(fichier))
    return {
        "nom_fichier": examen.fichier.nom,
        "empreinte": examen.fichier.empreinte,
        "deja_importe_le": examen.deja_importe_le,
        "a_creer": examen.resultat.a_creer,
        "deja_connus": examen.resultat.deja_connus,
        "erreurs": examen.erreurs(),
        "colonnes_ignorees": examen.lecture.colonnes_ignorees,
    }


@router.post(
    "/imports/articles",
    auth=porte(DROIT, site=GLOBALE),
    response={201: ResultatImportArticles, **ERREURS},
    operation_id="importer_articles",
    summary="Importe les articles d'un fichier : tout ou rien, codes connus ignorés",
)
def importer_articles(request, fichier: File[UploadedFile]):
    return Status(201, articles.importer(recevoir(fichier)))


@router.get(
    "/imports/articles/gabarit.xlsx",
    auth=porte(DROIT, site=GLOBALE),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="gabarit_import_articles",
    summary="Gabarit Excel de l'import des articles",
)
def gabarit_articles(request):
    reponse = HttpResponse(articles.gabarit(), content_type=TYPE_XLSX)
    reponse["Content-Disposition"] = 'attachment; filename="gabarit_articles.xlsx"'
    return reponse


# I-2 : clients ------------------------------------------------------------------------


class ClientApercu(Schema):
    ligne: int
    nom: str
    telephone: str
    quartier: str


class DoublonApercu(Schema):
    ligne: int
    nom: str
    telephone: str
    deja_ligne: int | None  # ligne du fichier qui le porte déjà ; `None` : déjà en base


class ApercuClients(Schema):
    nom_fichier: str
    empreinte: str
    deja_importe_le: datetime | None
    a_creer: list[ClientApercu]
    doublons: list[DoublonApercu]
    erreurs: list[ErreurImport]
    colonnes_ignorees: list[str]


class ResultatImportClients(Schema):
    crees: int
    doublons: int
    fichier_conserve: bool


@router.post(
    "/imports/clients/apercu",
    auth=porte(DROIT, site=GLOBALE),
    response={200: ApercuClients, **ERREURS},
    operation_id="apercu_import_clients",
    summary="Aperçu d'un fichier de clients : à créer, doublons, erreurs ; rien n'est écrit",
)
def apercu_clients(request, fichier: File[UploadedFile]):
    examen = clients.examiner(recevoir(fichier))
    return {
        "nom_fichier": examen.fichier.nom,
        "empreinte": examen.fichier.empreinte,
        "deja_importe_le": examen.deja_importe_le,
        "a_creer": examen.resultat.a_creer,
        "doublons": examen.resultat.doublons,
        "erreurs": examen.erreurs(),
        "colonnes_ignorees": examen.lecture.colonnes_ignorees,
    }


@router.post(
    "/imports/clients",
    auth=porte(DROIT, site=GLOBALE),
    response={201: ResultatImportClients, **ERREURS},
    operation_id="importer_clients",
    summary="Importe les clients d'un fichier : tout ou rien, doublons non créés",
)
def importer_clients(request, fichier: File[UploadedFile]):
    return Status(201, clients.importer(recevoir(fichier)))


@router.get(
    "/imports/clients/gabarit.xlsx",
    auth=porte(DROIT, site=GLOBALE),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="gabarit_import_clients",
    summary="Gabarit Excel de l'import des clients",
)
def gabarit_clients(request):
    reponse = HttpResponse(clients.gabarit(), content_type=TYPE_XLSX)
    reponse["Content-Disposition"] = 'attachment; filename="gabarit_clients.xlsx"'
    return reponse


# I-3 : stock initial d'un site. Droit `stock.importer_stock_initial`, site dans le chemin ;
# la porte ne lit pas le fichier : la vue exige le site avant de le lire. La validation
# exige une clé d'idempotence (ADR 0007) ; la date réelle est l'heure du serveur (T375).

DROIT_STOCK_INITIAL = "stock.importer_stock_initial"
ERREURS_STOCK_INITIAL = {400: Erreur, 401: Erreur, 403: Erreur, 409: Erreur, 422: Erreur}


class LigneStockInitial(Schema):
    ligne: int
    code: str
    nom: str
    unite: str
    quantite: str  # chaîne décimale (H15) ; « 0.000 » pour une case vide
    vide: bool


class ControleStockInitial(Schema):
    lignes: int
    articles: int  # quantité non nulle
    zeros: int  # zéro écrit dans la case
    cases_vides: int  # case de quantité vide : vaut zéro (H61)
    total: str


class SiteImporte(Schema):
    id: int
    nom: str


class ApercuStockInitial(Schema):
    nom_fichier: str
    empreinte: str
    site: SiteImporte
    lignes: list[LigneStockInitial]
    erreurs: list[ErreurImport]
    colonnes_ignorees: list[str]
    controle: ControleStockInitial


class EnregistreStockInitial(Schema):
    articles: int
    total: str


class ResultatImportStockInitial(Schema):
    operation_id: int
    numero: str  # ADR 0018 : « SIN-12 »
    site: SiteImporte
    deja_enregistree: bool
    fichier: ControleStockInitial
    enregistre: EnregistreStockInitial
    fichier_conserve: bool


def controle_en_json(controle) -> dict:
    return {
        "lignes": controle.lignes,
        "articles": controle.articles,
        "zeros": controle.zeros,
        "cases_vides": controle.cases_vides,
        "total": str(controle.total),
    }


@router.get(
    "/imports/stock-initial/gabarit.xlsx",
    auth=porte(DROIT_STOCK_INITIAL, site=GLOBALE),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="gabarit_import_stock_initial",
    summary="Gabarit Excel de l'import du stock initial",
)
def gabarit_stock_initial(request):
    reponse = HttpResponse(stock_initial.gabarit(), content_type=TYPE_XLSX)
    reponse["Content-Disposition"] = 'attachment; filename="gabarit_stock_initial.xlsx"'
    return reponse


@router.post(
    "/imports/stock-initial/{site_id}/apercu",
    auth=porte(DROIT_STOCK_INITIAL, site="site_id"),
    response={200: ApercuStockInitial, **ERREURS_STOCK_INITIAL},
    operation_id="apercu_import_stock_initial",
    summary="Aperçu du stock initial d'un site, avec son rapport de contrôle ; rien n'est écrit",
)
def apercu_stock_initial(request, site_id: int, fichier: File[UploadedFile]):
    site = exiger_site(request.user, site_id)
    examen = stock_initial.examiner(recevoir(fichier))
    articles_du_fichier = examen.articles
    return {
        "nom_fichier": examen.fichier.nom,
        "empreinte": examen.fichier.empreinte,
        "site": {"id": site.pk, "nom": site.nom},
        "lignes": [
            {
                "ligne": q.ligne,
                "code": q.code,
                "nom": articles_du_fichier[q.code].nom,
                "unite": articles_du_fichier[q.code].unite_id,
                "quantite": str(q.quantite),
                "vide": q.vide,
            }
            for q in examen.resultat.lignes
        ],
        "erreurs": examen.erreurs(),
        "colonnes_ignorees": examen.lecture.colonnes_ignorees,
        "controle": controle_en_json(examen.resultat.controle),
    }


@router.post(
    "/imports/stock-initial/{site_id}",
    auth=porte(DROIT_STOCK_INITIAL, site="site_id"),
    response={201: ResultatImportStockInitial, **ERREURS_STOCK_INITIAL},
    operation_id="importer_stock_initial",
    summary="Importe le stock initial d'un site : tout ou rien ; Idempotency-Key obligatoire",
)
def importer_stock_initial(request, site_id: int, fichier: File[UploadedFile]):
    site = exiger_site(request.user, site_id)
    cle = lire_cle(request)
    resultat = stock_initial.importer(request.user, site=site, cle=cle, recu=recevoir(fichier))
    return Status(
        201,
        {
            "operation_id": resultat.operation_id,
            "numero": numero_operation("stock_initial", resultat.operation_id),
            "site": {"id": resultat.site.pk, "nom": resultat.site.nom},
            "deja_enregistree": resultat.deja_enregistree,
            "fichier": controle_en_json(resultat.fichier),
            "enregistre": {
                "articles": resultat.enregistre.articles,
                "total": str(resultat.enregistre.total),
            },
            "fichier_conserve": resultat.fichier_conserve,
        },
    )
