"""Routes des déplacements entre sites (ADR 0024, A-23).

Créer, lire, lister (filtre par état), modifier, rejeter, valider. Les routes ne jugent rien :
les services de `stock/deplacements.py` jugent, `config/erreurs.py` traduit leurs refus (T177).
- Lecture : par l'origine comme par la destination (ADR 0009) ; un déplacement d'ailleurs
  répond comme un inconnu (404, T183), avant tout autre contrôle, écritures comprises.
- Créer et valider exigent la clé `Idempotency-Key` (ADR 0007, T821, T823) ; modifier et
  rejeter n'en ont pas (ADR 0007 : modifier ; T826 : un second rejet est refusé).
- Valider : date réelle facultative, l'heure du serveur sinon (T187) ; 201 et le détail, le
  même au rejeu.
Les routes d'envoi et de réception directes, le retour à l'expéditeur et les rapports du
transit et des écarts sont retirés (ADR 0024) : la validation est le seul chemin d'écriture.
"""

from datetime import datetime
from typing import ClassVar, Literal

from django.db.models import Count
from django.http import Http404
from ninja import Field, Query, Router, Schema, Status
from pydantic import StrictInt, StrictStr

from comptes.portes import OBJET, PERIMETRE, porte
from config.erreurs import Erreur
from config.horloge import dater
from config.idempotence import lire_cle
from config.pagination import Page, Pagination
from documents.fiches import deplacement_pdf
from documents.pdf import FICHIER_PDF, Format
from metier.numeros import numero_operation

from .api import DateReelle, LigneSaisie, Saisie, paires, quantite
from .avertissement import AvecAvertissements, Negatifs, stock_negatif, stocks_negatifs
from .deplacements import (
    DEPLACEMENT_INCONNU,
    DROIT_PREPARER,
    DROIT_VALIDER,
    deplacements_lisibles,
    modifier_deplacement,
    preparer_deplacement,
    rejeter_deplacement,
    valider_deplacement,
)
from .models import Deplacement, Nature

router = Router(tags=["déplacements"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
ERREURS_OBJET = {404: Erreur, **ERREURS}
ERREURS_ECRITURE = {400: Erreur, 409: Erreur, **ERREURS_OBJET}


class DeplacementSaisi(Saisie):
    origine: StrictInt
    destination: StrictInt
    lignes: list[LigneSaisie]


class DeplacementModifie(Saisie):
    destination: StrictInt  # l'origine ne change pas (T825)
    lignes: list[LigneSaisie]  # remplacent les lignes du brouillon


class Rejet(Saisie):
    motif: StrictStr = Field(max_length=500)


class Validation(Saisie):
    date_reelle: DateReelle = None  # absente : l'heure du serveur (T187)


class DeplacementResume(Schema):
    id: int
    numero: str  # « DPL-7 » (T822)
    etat: Literal["brouillon", "valide", "rejete"]
    origine_id: int
    origine_code: str
    origine_nom: str
    destination_id: int
    destination_code: str
    destination_nom: str
    auteur: str
    validateur: str | None  # qui a validé ou rejeté
    motif_rejet: str
    cree_le: datetime
    modifie_le: datetime
    decide_le: datetime | None
    date_reelle: datetime | None  # celle de l'envoi et de la réception écrits
    envoi_id: int | None
    envoi_numero: str | None  # « ENV-88 »
    reception_id: int | None
    reception_numero: str | None  # « REC-89 »
    articles: int


class LigneDeplacementSortie(AvecAvertissements):
    """À la validation, le stock écrit à l'origine et à la destination, s'il est négatif ;
    absents sinon."""

    # A-30, T1061 : deux sites, deux champs.

    AVERTISSEMENTS: ClassVar[tuple[str, ...]] = (
        "stock_negatif_origine",
        "stock_negatif_destination",
    )

    article_id: int
    code: str
    nom: str
    unite: str
    quantite: str
    stock_negatif_origine: str | None = None
    stock_negatif_destination: str | None = None


class DeplacementDetail(DeplacementResume):
    lignes: list[LigneDeplacementSortie]


class PageDeplacements(Page):
    elements: list[DeplacementResume]


class FiltresDeplacements(Pagination):
    etat: Literal["brouillon", "valide", "rejete", "tous"] = "tous"


def lisibles(utilisateur):
    """Déplacements lus par l'origine ou la destination (ADR 0009), avec ce que rend la route."""
    return (
        deplacements_lisibles(utilisateur)
        .select_related(
            "origine",
            "destination",
            "auteur",
            "validateur",
            "envoi__operation",
            "envoi__reception",
        )
        .annotate(articles=Count("lignes"))
    )


def deplacement_lu(utilisateur, deplacement_id: int) -> Deplacement:
    deplacement = lisibles(utilisateur).filter(pk=deplacement_id).first()
    if deplacement is None:
        raise Http404(DEPLACEMENT_INCONNU)
    return deplacement


def resumer(deplacement: Deplacement) -> dict:
    envoi = deplacement.envoi
    reception = getattr(envoi, "reception", None) if envoi is not None else None
    return {
        "id": deplacement.pk,
        "numero": deplacement.numero,
        "etat": deplacement.etat,
        "origine_id": deplacement.origine_id,
        "origine_code": deplacement.origine.code,
        "origine_nom": deplacement.origine.nom,
        "destination_id": deplacement.destination_id,
        "destination_code": deplacement.destination.code,
        "destination_nom": deplacement.destination.nom,
        "auteur": deplacement.auteur.username,
        "validateur": deplacement.validateur.username if deplacement.validateur else None,
        "motif_rejet": deplacement.motif_rejet,
        "cree_le": deplacement.cree_le,
        "modifie_le": deplacement.modifie_le,
        "decide_le": deplacement.decide_le,
        "date_reelle": envoi.operation.date_reelle if envoi is not None else None,
        "envoi_id": envoi.pk if envoi is not None else None,
        "envoi_numero": numero_operation(Nature.ENVOI, envoi.pk) if envoi is not None else None,
        "reception_id": reception.pk if reception is not None else None,
        "reception_numero": numero_operation(Nature.RECEPTION, reception.pk)
        if reception is not None
        else None,
        "articles": deplacement.articles,  # annoté par `lisibles`
    }


def detailler(utilisateur, deplacement_id: int, negatifs: Negatifs | None = None) -> dict:
    """Le détail d'un déplacement ; `negatifs` (A-30) : les stocks négatifs que sa
    validation vient d'écrire, à l'origine et à la destination de chaque ligne."""
    negatifs = negatifs or {}
    deplacement = deplacement_lu(utilisateur, deplacement_id)
    sortie = resumer(deplacement)
    sortie["lignes"] = [
        {
            "article_id": ligne.article_id,
            "code": ligne.article.code,
            "nom": ligne.article.nom,
            "unite": ligne.article.unite_id,  # le nom de l'unité (`to_field="nom"`)
            "quantite": quantite(ligne.quantite),
            "stock_negatif_origine": stock_negatif(
                negatifs, deplacement.origine_id, ligne.article_id
            ),
            "stock_negatif_destination": stock_negatif(
                negatifs, deplacement.destination_id, ligne.article_id
            ),
        }
        for ligne in deplacement.lignes.select_related("article").order_by("id")
    ]
    return sortie


@router.get(
    "/deplacements",
    auth=porte(site=PERIMETRE),
    response={200: PageDeplacements, **ERREURS},
    operation_id="lister_deplacements",
    summary="Déplacements lus par l'origine ou la destination, filtrés par état, récents d'abord",
)
def lister_deplacements(request, filtres: Query[FiltresDeplacements]):
    requete = lisibles(request.user)
    if filtres.etat != "tous":
        requete = requete.filter(etat=filtres.etat)
    requete = requete.order_by("-cree_le", "-pk")
    debut = (filtres.page - 1) * filtres.par_page
    page = list(requete[debut : debut + filtres.par_page])
    return {"elements": [resumer(d) for d in page], "total": requete.count()}


@router.post(
    "/deplacements",
    auth=porte(DROIT_PREPARER, site="origine"),
    response={201: DeplacementDetail, **ERREURS_ECRITURE},
    operation_id="preparer_deplacement",
    summary="Prépare un déplacement en brouillon, sans stock ; en-tête Idempotency-Key obligatoire",
)
def preparer(request, saisie: DeplacementSaisi):
    cle = lire_cle(request)
    resultat = preparer_deplacement(
        request.user,
        origine=saisie.origine,
        destination=saisie.destination,
        lignes=paires(saisie.lignes),
        cle=cle,
    )
    return Status(201, detailler(request.user, resultat.deplacement.pk))


@router.get(
    "/deplacements/{deplacement_id}.pdf",
    auth=porte(site=OBJET),
    response=ERREURS_OBJET,
    openapi_extra=FICHIER_PDF,
    operation_id="fiche_deplacement_pdf",
    summary="Fiche de déplacement en PDF, en A4 ou en A5",
)
def fiche_deplacement_pdf(request, deplacement_id: int, format: Format = "a4"):
    return deplacement_pdf(detailler(request.user, deplacement_id), format)


@router.get(
    "/deplacements/{deplacement_id}",
    auth=porte(site=OBJET),
    response={200: DeplacementDetail, **ERREURS_OBJET},
    operation_id="lire_deplacement",
    summary="Un déplacement : sites, état, lignes, et l'envoi et la réception s'il est validé",
)
def lire_deplacement(request, deplacement_id: int):
    return detailler(request.user, deplacement_id)


@router.patch(
    "/deplacements/{deplacement_id}",
    auth=porte(DROIT_PREPARER, site=OBJET),
    response={200: DeplacementDetail, **ERREURS_OBJET},
    operation_id="modifier_deplacement",
    summary="Modifie la destination et les lignes d'un brouillon",
)
def modifier(request, deplacement_id: int, saisie: DeplacementModifie):
    deplacement_lu(request.user, deplacement_id)  # 404 avant tout jugement (T183)
    modifier_deplacement(
        request.user,
        deplacement_id,
        destination=saisie.destination,
        lignes=paires(saisie.lignes),
    )
    return detailler(request.user, deplacement_id)


@router.post(
    "/deplacements/{deplacement_id}/rejet",
    auth=porte(DROIT_VALIDER, site=OBJET),
    response={200: DeplacementDetail, **ERREURS_OBJET},
    operation_id="rejeter_deplacement",
    summary="Rejette un brouillon, avec son motif ; il est gardé",
)
def rejeter(request, deplacement_id: int, saisie: Rejet):
    deplacement_lu(request.user, deplacement_id)
    rejeter_deplacement(request.user, deplacement_id, motif=saisie.motif)
    return detailler(request.user, deplacement_id)


@router.post(
    "/deplacements/{deplacement_id}/validation",
    auth=porte(DROIT_VALIDER, site=OBJET),
    response={201: DeplacementDetail, **ERREURS_ECRITURE},
    operation_id="valider_deplacement",
    summary="Valide un brouillon : écrit l'envoi et sa réception entière ; Idempotency-Key",
)
def valider(request, deplacement_id: int, saisie: Validation):
    cle = lire_cle(request)
    deplacement_lu(request.user, deplacement_id)
    resultat = valider_deplacement(
        request.user, deplacement_id, cle=cle, **dater(saisie.date_reelle)
    )
    negatifs = stocks_negatifs(resultat.stocks)  # vides au rejeu (T1063)
    return Status(201, detailler(request.user, resultat.deplacement.pk, negatifs))
