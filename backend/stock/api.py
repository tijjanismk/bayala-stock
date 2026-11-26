"""Routes du stock : entrées, corrections, stock d'un site et total, fiche article,
détail d'une opération (A-2).

Les routes ne jugent rien : elles lisent la saisie, appellent le geste ou la
requête de `stock/` et laissent `config/erreurs.py` traduire les refus (T177).
- Écritures : clé d'idempotence obligatoire (`config/idempotence.py`, T184) ;
  quantités en chaîne décimale, jamais en nombre JSON (T185) ; date réelle
  facultative, l'heure du serveur sinon (T187) ; jamais de `date_saisie` (H58).
  Réponse : 201 et le détail de l'opération, le même au rejeu (T186).
- Quantités (stock d'un site, total) : périmètre de `stock/requetes.py` (ADR 0009,
  H46) ; fiche et détail d'une opération : sites en lecture seulement (T190).
- Transferts (A-4) : envoi, réception (drapeau « retour à l'expéditeur » contrôlé
  contre le site, T198), liste et détail lus par l'origine comme par la destination
  (ADR 0009, T199) ; un envoi d'un autre site répond comme un inconnu (404, T183).
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from django.db.models import Q
from django.http import Http404
from django.utils import timezone
from ninja import Field, Query, Router, Schema, Status
from pydantic import BeforeValidator, StrictBool, StrictInt, StrictStr
from pydantic_core import PydanticCustomError

from comptes.perimetre import exiger_site, sites_en_lecture
from comptes.portes import OBJET, PERIMETRE, porte
from config.erreurs import Erreur
from config.horloge import dater
from config.idempotence import lire_cle
from config.pagination import Page, Pagination
from metier.dates import jour_a_bamako
from metier.transferts import controler_site_de_reception
from referentiels.models import Article

from .corrections import DROIT as DROIT_CORRECTION
from .corrections import corriger_stock
from .entrees import DROIT as DROIT_ENTREE
from .entrees import saisir_entree
from .models import Mouvement, Nature, Operation, Reception, Transfert
from .requetes import (
    ZERO,
    StockSite,
    fiche_article,
    lignes_du_transfert,
    reception_de,
    stock_a_date,
    stock_present,
    stock_total,
    transferts_lisibles,
    transit,
)
from .services import CleDejaUtilisee
from .transferts import DROIT_ENVOI, DROIT_RECEPTION, ENVOI_INCONNU
from .transferts import envoyer_transfert as envoyer_le_transfert
from .transferts import recevoir_transfert as recevoir_le_transfert

router = Router(tags=["stock"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
ERREURS_ECRITURE = {400: Erreur, 409: Erreur, **ERREURS}
MESSAGE_ARTICLE_INCONNU = "Article inconnu."
MESSAGE_OPERATION_INCONNUE = "Opération inconnue."
JOURS_FICHE_TOUS_SITES = 90  # trois derniers mois (porteur, 2026-11-23 ; T189)


def aujourdhui() -> date:
    return jour_a_bamako(timezone.now())


def quantite(valeur: Decimal | None) -> str | None:
    return None if valeur is None else str(valeur)


def page_de(lignes: list, pagination: Pagination) -> dict:
    debut = (pagination.page - 1) * pagination.par_page
    return {"elements": lignes[debut : debut + pagination.par_page], "total": len(lignes)}


# Détail d'une opération


class LigneOperation(Schema):
    article_id: int
    code: str
    nom: str
    site_id: int
    quantite: str  # signée, chaîne décimale (H15)
    en_transit: bool


class OperationSortie(Schema):
    id: int
    nature: str
    site_id: int
    site_code: str
    site_nom: str
    auteur: str
    date_reelle: datetime
    date_saisie: datetime
    motif: str
    reference: str
    lignes: list[LigneOperation]


def detailler(operation: Operation) -> dict:
    mouvements = Mouvement.objects.filter(operation=operation).select_related("article")
    return {
        "id": operation.pk,
        "nature": operation.nature,
        "site_id": operation.site_id,
        "site_code": operation.site.code,
        "site_nom": operation.site.nom,
        "auteur": operation.auteur.username,
        "date_reelle": operation.date_reelle,
        "date_saisie": operation.date_saisie,
        "motif": operation.motif,
        "reference": operation.reference,
        "lignes": [
            {
                "article_id": m.article_id,
                "code": m.article.code,
                "nom": m.article.nom,
                "site_id": m.site_id,
                "quantite": quantite(m.quantite),
                "en_transit": m.en_transit,
            }
            for m in mouvements.order_by("id")
        ],
    }


def operation_lisible(utilisateur, operation_id: int) -> Operation:
    """L'opération si son site est en lecture, ou, pour un transfert, si l'autre côté
    l'est (ADR 0009, T190) ; sinon 404, inconnue ou d'un autre site (T183)."""
    lisibles = sites_en_lecture(utilisateur).values("pk")
    operation = (
        Operation.objects.filter(pk=operation_id)
        .filter(
            Q(site__in=lisibles)
            | Q(nature=Nature.ENVOI, transfert__site_destination__in=lisibles)
            | Q(nature=Nature.RECEPTION, reception__transfert__operation__site__in=lisibles)
            # Retour à l'expéditeur : la réception porte l'origine (H33) ; la destination la lit.
            | Q(nature=Nature.RECEPTION, reception__transfert__site_destination__in=lisibles)
        )
        .select_related("site", "auteur")
        .first()
    )
    if operation is None:
        raise Http404(MESSAGE_OPERATION_INCONNUE)
    return operation


@router.get(
    "/operations/{operation_id}",
    auth=porte(site=OBJET),
    response={200: OperationSortie, 404: Erreur, **ERREURS},
    operation_id="lire_operation",
    summary="Détail d'une opération : nature, site, auteur, dates, motif, lignes",
)
def lire_operation(request, operation_id: int):
    return detailler(operation_lisible(request.user, operation_id))


# Entrées et corrections


class Saisie(Schema):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}


class LigneSaisie(Saisie):
    article: StrictInt
    quantite: StrictStr  # « 12.5 » ; un nombre JSON est refusé (T185)


def date_iso(valeur: object) -> object:
    """`date_reelle` des routes de A-4 (T201) : un texte ISO 8601 avec son fuseau, jamais
    un nombre (que pydantic lirait comme un horodatage Unix, même écrit en texte)."""
    if valeur is None or isinstance(valeur, datetime):
        return valeur
    try:
        lue = datetime.fromisoformat(valeur) if isinstance(valeur, str) else None
    except ValueError:
        lue = None
    if lue is None or lue.tzinfo is None:
        raise PydanticCustomError("date_iso", "Une date est un texte ISO 8601 avec son fuseau.")
    return lue


DateReelle = Annotated[datetime | None, BeforeValidator(date_iso)]


class EntreeSaisie(Saisie):
    site: StrictInt
    lignes: list[LigneSaisie]
    reference: str = ""
    date_reelle: datetime | None = None  # absente : l'heure du serveur (T187)


class CorrectionSaisie(Saisie):
    site: StrictInt
    lignes: list[LigneSaisie]
    motif: str
    date_reelle: datetime | None = None


def paires(lignes: list[LigneSaisie]) -> list[tuple[int, str]]:
    return [(ligne.article, ligne.quantite) for ligne in lignes]


@router.post(
    "/stock/entrees",
    auth=porte(DROIT_ENTREE, site="site"),
    response={201: OperationSortie, **ERREURS_ECRITURE},
    operation_id="saisir_entree",
    summary="Enregistre une entrée ; en-tête Idempotency-Key obligatoire",
)
def creer_entree(request, saisie: EntreeSaisie):
    cle = lire_cle(request)
    enregistrement = saisir_entree(
        request.user,
        site=saisie.site,
        **dater(saisie.date_reelle),
        cle=cle,
        lignes=paires(saisie.lignes),
        reference=saisie.reference,
    )
    return Status(201, detailler(enregistrement.operation))  # même corps au rejeu (T186)


@router.post(
    "/stock/corrections",
    auth=porte(DROIT_CORRECTION, site="site"),
    response={201: OperationSortie, **ERREURS_ECRITURE},
    operation_id="corriger_stock",
    summary="Enregistre une correction (quantités signées, motif) ; Idempotency-Key obligatoire",
)
def creer_correction(request, saisie: CorrectionSaisie):
    cle = lire_cle(request)
    enregistrement = corriger_stock(
        request.user,
        site=saisie.site,
        **dater(saisie.date_reelle),
        cle=cle,
        lignes=paires(saisie.lignes),
        motif=saisie.motif,
    )
    return Status(201, detailler(enregistrement.operation))  # même corps au rejeu (T186)


# Stock d'un site, stock total


class LigneStock(Schema):
    article_id: int
    code: str
    nom: str
    disponible: str
    transit: str
    total: str  # disponible + transit (H11)


class PageStock(Page):
    jour: date
    elements: list[LigneStock]


class FiltresStock(Pagination):
    jour: date | None = None  # absent : stock présent (T188)


def lignes_de_stock(stocks) -> list[dict]:
    articles = Article.objects.in_bulk({s.article_id for s in stocks})
    lignes = [
        {
            "article_id": s.article_id,
            "code": articles[s.article_id].code,
            "nom": articles[s.article_id].nom,
            "disponible": quantite(s.disponible),
            "transit": quantite(s.transit),
            "total": quantite(s.total),
        }
        for s in stocks
    ]
    return sorted(lignes, key=lambda ligne: ligne["code"])


@router.get(
    "/stock/sites/{site_id}",
    auth=porte(site="site_id"),
    response={200: PageStock, **ERREURS},
    operation_id="stock_du_site",
    summary="Stock d'un site par article : présent, ou à la fin du jour « jour »",
)
def stock_du_site(request, site_id: int, filtres: Query[FiltresStock]):
    if filtres.jour is not None:
        stocks = stock_a_date(request.user, filtres.jour, sites=[site_id])
        jour = filtres.jour
    else:  # écran du jour : le solde, plus le transit à part (ADR 0004, T188)
        soldes = {s.article_id: s.disponible for s in stock_present(request.user, sites=[site_id])}
        en_transit = {s.article_id: s.transit for s in transit(request.user, sites=[site_id])}
        stocks = []
        for article_id in soldes.keys() | en_transit.keys():
            disponible = soldes.get(article_id, ZERO)
            arrive = en_transit.get(article_id, ZERO)
            stocks.append(StockSite(site_id, article_id, disponible, arrive, disponible + arrive))
        jour = aujourdhui()
    return {"jour": jour, **page_de(lignes_de_stock(stocks), filtres)}


@router.get(
    "/stock/total",
    auth=porte(site=PERIMETRE),
    response={200: PageStock, **ERREURS},
    operation_id="stock_total",
    summary="Stock de chaque article, sites lisibles réunis, transit compris, à la fin d'un jour",
)
def total(request, filtres: Query[FiltresStock]):
    jour = filtres.jour or aujourdhui()
    return {"jour": jour, **page_de(lignes_de_stock(stock_total(request.user, jour)), filtres)}


# Fiche article


class LigneDeFiche(Schema):
    mouvement_id: int
    site_id: int
    quantite: str
    en_transit: bool
    date_reelle: datetime
    operation_id: int
    nature: str
    auteur: str
    date_saisie: datetime
    motif: str
    reference: str
    stock_apres: str | None  # vide sur la ligne d'un autre site (ADR 0009)


class PageFiche(Page):
    article_id: int
    code: str
    nom: str
    site_id: int | None
    depuis: date | None
    jusqua: date | None
    elements: list[LigneDeFiche]


class FiltresFiche(Pagination):
    site: int | None = None
    depuis: date | None = None
    jusqua: date | None = None


@router.get(
    "/stock/articles/{article_id}",
    auth=porte(site="site"),
    response={200: PageFiche, 404: Erreur, **ERREURS},
    operation_id="fiche_article",
    summary="Fiche article : chaque mouvement, son opération et le stock après lui",
)
def fiche(request, article_id: int, filtres: Query[FiltresFiche]):
    article = Article.objects.filter(pk=article_id).first()
    if article is None:
        raise Http404(MESSAGE_ARTICLE_INCONNU)
    depuis, jusqua = filtres.depuis, filtres.jusqua
    if filtres.site is None and depuis is None and jusqua is None:
        depuis = aujourdhui() - timedelta(days=JOURS_FICHE_TOUS_SITES)  # T189
    lignes = fiche_article(request.user, article, filtres.site, depuis=depuis, jusqua=jusqua)
    elements = [
        {
            **ligne.__dict__,
            "quantite": quantite(ligne.quantite),
            "stock_apres": quantite(ligne.stock_apres),
        }
        for ligne in lignes
    ]
    return {
        "article_id": article.pk,
        "code": article.code,
        "nom": article.nom,
        "site_id": filtres.site,
        "depuis": depuis,
        "jusqua": jusqua,
        **page_de(elements, filtres),
    }


# Transferts (A-4)


class EnvoiSaisie(Saisie):
    site: StrictInt
    site_destination: StrictInt
    lignes: list[LigneSaisie]
    date_reelle: DateReelle = None  # absente : l'heure du serveur (T187)


class ReceptionSaisie(Saisie):
    site: StrictInt
    retour_expediteur: StrictBool  # obligatoire, contrôlé contre le site (T198)
    lignes: list[LigneSaisie]  # chaque article de l'envoi, zéro compris (T95)
    motif: StrictStr = Field("", max_length=500)  # comme le motif d'un retour
    date_reelle: DateReelle = None


class TransfertResume(Schema):
    id: int  # celui de l'opération d'envoi
    origine_id: int
    origine_code: str
    origine_nom: str
    destination_id: int
    destination_code: str
    destination_nom: str
    auteur: str
    date_reelle: datetime
    date_saisie: datetime
    etat: Literal["en_cours", "recu"]
    reception_id: int | None
    retour_expediteur: bool | None  # vide tant que l'envoi n'est pas reçu


class LigneTransfert(Schema):
    article_id: int
    code: str
    nom: str
    envoye: str
    recu: str | None
    ecart: str | None  # envoyé − reçu (H37)


class ReceptionSortie(Schema):
    id: int
    site_id: int
    site_code: str
    site_nom: str
    auteur: str
    date_reelle: datetime
    date_saisie: datetime
    motif: str


class TransfertDetail(TransfertResume):
    lignes: list[LigneTransfert]
    reception: ReceptionSortie | None


class PageTransferts(Page):
    elements: list[TransfertResume]


class FiltresTransferts(Pagination):
    sens: Literal["envois", "arrivees", "tous"] = "tous"
    etat: Literal["en_cours", "recus", "tous"] = "en_cours"
    site: int | None = None  # absent : tous les sites lus


def resumer(transfert: Transfert, reception: Reception | None) -> dict:
    envoi = transfert.operation
    return {
        "id": transfert.pk,
        "origine_id": envoi.site_id,
        "origine_code": envoi.site.code,
        "origine_nom": envoi.site.nom,
        "destination_id": transfert.site_destination_id,
        "destination_code": transfert.site_destination.code,
        "destination_nom": transfert.site_destination.nom,
        "auteur": envoi.auteur.username,
        "date_reelle": envoi.date_reelle,
        "date_saisie": envoi.date_saisie,
        "etat": "en_cours" if reception is None else "recu",
        "reception_id": None if reception is None else reception.pk,
        "retour_expediteur": None
        if reception is None
        else reception.operation.site_id == envoi.site_id,
    }


def detailler_transfert(transfert: Transfert) -> dict:
    reception = reception_de(transfert)
    sortie = resumer(transfert, reception)
    sortie["lignes"] = [
        {
            "article_id": ligne.article_id,
            "code": ligne.code,
            "nom": ligne.nom,
            "envoye": quantite(ligne.envoye),
            "recu": quantite(ligne.recu),
            "ecart": quantite(ligne.ecart),
        }
        for ligne in lignes_du_transfert(transfert)
    ]
    sortie["reception"] = None
    if reception is not None:
        operation = reception.operation
        sortie["reception"] = {
            "id": operation.pk,
            "site_id": operation.site_id,
            "site_code": operation.site.code,
            "site_nom": operation.site.nom,
            "auteur": operation.auteur.username,
            "date_reelle": operation.date_reelle,
            "date_saisie": operation.date_saisie,
            "motif": operation.motif,
        }
    return sortie


def avec_sites(requete):
    return requete.select_related("operation__site", "operation__auteur", "site_destination")


def transfert_lu(utilisateur, transfert_id: int) -> Transfert:
    """L'envoi si l'utilisateur lit son origine ou sa destination ; sinon 404, comme un
    envoi inconnu (T183)."""
    transfert = avec_sites(transferts_lisibles(utilisateur).filter(pk=transfert_id)).first()
    if transfert is None:
        raise Http404(ENVOI_INCONNU)
    return transfert


@router.get(
    "/transferts",
    auth=porte(site=PERIMETRE),
    response={200: PageTransferts, **ERREURS},
    operation_id="lister_transferts",
    summary="Transferts lus par l'origine (envois) ou la destination (arrivées), récents d'abord",
)
def lister_transferts(request, filtres: Query[FiltresTransferts]):
    requete = transferts_lisibles(request.user, sens=filtres.sens, site=filtres.site)
    if filtres.etat == "en_cours":
        requete = requete.filter(reception__isnull=True)
    elif filtres.etat == "recus":
        requete = requete.filter(reception__isnull=False)
    requete = avec_sites(requete).order_by("-operation__date_reelle", "-pk")
    debut = (filtres.page - 1) * filtres.par_page
    page = list(requete[debut : debut + filtres.par_page])
    # Les réceptions de la page en une requête, pas une par transfert.
    receptions = {
        r.transfert_id: r
        for r in Reception.objects.filter(transfert__in=page).select_related("operation")
    }
    return {
        "elements": [resumer(t, receptions.get(t.pk)) for t in page],
        "total": requete.count(),
    }


@router.get(
    "/transferts/{transfert_id}",
    auth=porte(site=OBJET),
    response={200: TransfertDetail, 404: Erreur, **ERREURS},
    operation_id="lire_transfert",
    summary="Un transfert : envoi, réception, envoyé, reçu et écart par article",
)
def lire_transfert(request, transfert_id: int):
    return detailler_transfert(transfert_lu(request.user, transfert_id))


@router.post(
    "/transferts",
    auth=porte(DROIT_ENVOI, site="site"),
    response={201: TransfertDetail, **ERREURS_ECRITURE},
    operation_id="envoyer_transfert",
    summary="Envoie des articles d'un site à un autre ; en-tête Idempotency-Key obligatoire",
)
def envoyer(request, saisie: EnvoiSaisie):
    cle = lire_cle(request)
    enregistrement = envoyer_le_transfert(
        request.user,
        site=saisie.site,
        site_destination=saisie.site_destination,
        **dater(saisie.date_reelle),
        cle=cle,
        lignes=paires(saisie.lignes),
    )
    transfert = avec_sites(Transfert.objects).get(pk=enregistrement.operation.pk)
    return Status(201, detailler_transfert(transfert))


@router.post(
    "/transferts/{transfert_id}/reception",
    auth=porte(DROIT_RECEPTION, site="site"),
    response={201: TransfertDetail, 404: Erreur, **ERREURS_ECRITURE},
    operation_id="recevoir_transfert",
    summary="Reçoit un envoi, ou le retourne à l'expéditeur ; Idempotency-Key obligatoire",
)
def recevoir(request, transfert_id: int, saisie: ReceptionSaisie):
    cle = lire_cle(request)
    transfert = transfert_lu(request.user, transfert_id)
    exiger_site(request.user, saisie.site)  # 403 avant tout jugement du drapeau
    controler_site_de_reception(
        saisie.site,
        transfert.operation.site_id,
        transfert.site_destination_id,
        retour_expediteur=saisie.retour_expediteur,
    )
    enregistrement = recevoir_le_transfert(
        request.user,
        transfert=transfert.pk,
        site=saisie.site,
        **dater(saisie.date_reelle),
        cle=cle,
        lignes=paires(saisie.lignes),
        motif=saisie.motif,
    )
    if enregistrement.deja_enregistree and (
        enregistrement.operation.reception.transfert_id != transfert.pk
    ):
        raise CleDejaUtilisee()  # la clé d'une autre réception (T202)
    return Status(201, detailler_transfert(transfert))
