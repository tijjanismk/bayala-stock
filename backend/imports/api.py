"""Routes des imports Excel (I-1) : articles ; I-2 et I-3 ajouteront les leurs ici.

Droit `referentiels.importer_referentiels`, sans site (articles globaux, ADR 0002).
Le fichier arrive en `multipart/form-data`, champ `fichier`. L'aperçu n'écrit rien,
ni en base ni sur le disque ; la validation renvoie le même fichier et refait tout.
Pas de clé d'idempotence : l'empreinte du fichier en tient lieu (ADR 0007).
"""

from datetime import datetime

from django.http import HttpResponse
from ninja import File, Router, Schema, Status, UploadedFile

from comptes.portes import GLOBALE, porte
from config.erreurs import Erreur
from imports import articles
from imports.lecture import recevoir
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
