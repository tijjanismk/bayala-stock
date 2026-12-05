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
- Transferts (A-4) : liste et détail lus par l'origine comme par la destination
  (ADR 0009, T199) ; un envoi d'un autre site répond comme un inconnu (404, T183). Depuis
  l'ADR 0024 (A-23), l'envoi et la réception ne s'écrivent plus que par la validation d'un
  déplacement (`stock/api_deplacements.py`) : leurs routes sont retirées.
- Documents remplacés (ADR 0020, A-21) : la fiche article et les transferts disent
  « remplace » et « remplacé par » (T943, T944) ; un envoi remplacé n'est plus « en cours ».
- Détail d'une opération (A-28) : `document_id`, l'id de la livraison, de l'annulation ou du
  retour qu'elle porte ; une annulation dit aussi sa commande et son client.
- Bon d'une opération (A-33, ADR 0028) : `GET /operations/{id}.pdf?format=a4|a5`, le PDF
  fabriqué par `documents/bons.py` depuis le même détail, avec les mêmes droits et sites ;
  5 000 lignes au plus (`metier/documents.py`).
"""

import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404
from django.utils import timezone
from ninja import Field, Query, Router, Schema, Status
from pydantic import BeforeValidator, StrictInt, StrictStr
from pydantic_core import PydanticCustomError

from comptes.perimetre import sites_en_lecture
from comptes.portes import GLOBALE, OBJET, PERIMETRE, porte
from config.erreurs import Erreur
from config.horloge import dater
from config.idempotence import lire_cle
from config.pagination import Page, Pagination
from documents.bons import bon_d_operation
from documents.pdf import FICHIER_PDF, entete_de_la_societe, reponse_pdf
from metier.dates import jour_a_bamako
from metier.documents import controler_lignes_du_bon
from metier.numeros import numero_commande, numero_operation
from rapports import export
from rapports.commun import FICHIER_XLSX, nom_de_fichier
from rapports.export import Colonne, telecharger
from referentiels.api import MESSAGE_ARTICLE_INCONNU
from referentiels.models import Article, Site

from .avertissement import LigneAvertie, Negatifs, stock_negatif, stocks_negatifs
from .corrections import DROIT as DROIT_CORRECTION
from .corrections import corriger_stock
from .entrees import DROIT as DROIT_ENTREE
from .entrees import saisir_entree
from .models import Mouvement, Nature, Operation, Reception, Transfert
from .requetes import (
    ZERO,
    StockSite,
    envois_en_transit,
    fiche_article,
    lignes_du_transfert,
    reception_de,
    stock_a_date,
    stock_present,
    stock_total,
    transferts_lisibles,
    transit,
)
from .transferts import DROIT_ENVOI, ENVOI_INCONNU

router = Router(tags=["stock"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
ERREURS_ECRITURE = {400: Erreur, 409: Erreur, **ERREURS}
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


class LigneOperation(LigneAvertie):  # A-30 : `stock_negatif`, à l'écriture seulement
    article_id: int
    code: str
    nom: str
    unite: str
    site_id: int
    quantite: str  # signée, chaîne décimale (H15)
    en_transit: bool


class LiensDeRemplacement(Schema):
    """Annuler et remplacer (ADR 0020, A-18) : le document que celui-ci remplace et celui qui
    le remplace, id de l'opération et numéro (ADR 0018) ; vides sinon. Facultatifs dans le
    schéma : rien d'avant ne casse (T922). Repris par les sorties des commandes."""

    remplace_id: int | None = None
    remplace_numero: str | None = None
    remplacee_par_id: int | None = None
    remplacee_par_numero: str | None = None


class OperationSortie(LiensDeRemplacement):
    id: int
    numero: str  # « ENT-301 », préfixe de la nature (ADR 0018)
    nature: str
    site_id: int
    site_code: str
    site_nom: str
    auteur: str
    date_reelle: datetime
    date_saisie: datetime
    motif: str
    reference: str
    # Pourquoi (A-11, T259) : la commande et le client d'une livraison, d'une annulation
    # (A-28) ou d'un retour, vides sinon ; du client, le nom et le quartier, jamais le
    # téléphone (T215).
    commande_id: int | None
    commande_numero: str | None
    client_id: int | None
    client_nom: str | None
    client_quartier: str | None
    lignes: list[LigneOperation]
    # A-28 : l'id de la livraison, de l'annulation ou du retour que porte l'opération, celui
    # de sa route de remplacement ; vide pour les autres natures. Facultatif : rien ne casse.
    document_id: int | None = None


def liens_de_remplacement(operation: Operation) -> dict:
    """« remplace » et « remplacé par » d'une opération (ADR 0020), avec les numéros (ADR
    0018) : une requête au plus par lien, aucune si `select_related` les a déjà lus."""
    remplace = operation.remplace if operation.remplace_id is not None else None
    try:
        remplacant = operation.remplacee_par
    except Operation.remplacee_par.RelatedObjectDoesNotExist:
        remplacant = None
    return {
        "remplace_id": None if remplace is None else remplace.pk,
        "remplace_numero": None
        if remplace is None
        else numero_operation(remplace.nature, remplace.pk),
        "remplacee_par_id": None if remplacant is None else remplacant.pk,
        "remplacee_par_numero": None
        if remplacant is None
        else numero_operation(remplacant.nature, remplacant.pk),
    }


def document_de(operation: Operation):
    """La livraison, l'annulation ou le retour que porte l'opération, par les relations
    inverses que `operation_lisible` charge dans sa requête (A-28) ; `None` pour les autres
    natures."""
    if operation.nature == Nature.LIVRAISON:
        return operation.livraison
    if operation.nature == Nature.ANNULATION:
        return operation.annulation
    if operation.nature == Nature.RETOUR:
        return operation.retour
    return None


def commande_de(operation: Operation):
    """La commande d'une livraison, d'une annulation (A-28) ou d'un retour (T262) ; `None`
    pour les autres natures."""
    if operation.nature == Nature.RETOUR:
        return operation.retour.livraison.commande
    document = document_de(operation)
    return None if document is None else document.commande


def detailler(operation: Operation, negatifs: Negatifs | None = None) -> dict:
    """Le détail d'une opération ; `negatifs` (A-30) : les stocks négatifs laissés par le
    geste qui vient de l'écrire, dits sur ses lignes hors transit."""
    negatifs = negatifs or {}
    mouvements = Mouvement.objects.filter(operation=operation).select_related("article")
    commande = commande_de(operation)
    client = None if commande is None else commande.client
    document = document_de(operation)
    return {
        "id": operation.pk,
        "document_id": None if document is None else document.pk,
        "numero": numero_operation(operation.nature, operation.pk),
        "nature": operation.nature,
        "site_id": operation.site_id,
        "site_code": operation.site.code,
        "site_nom": operation.site.nom,
        "auteur": operation.auteur.username,
        "date_reelle": operation.date_reelle,
        "date_saisie": operation.date_saisie,
        "motif": operation.motif,
        "reference": operation.reference,
        "commande_id": None if commande is None else commande.pk,
        "commande_numero": None if commande is None else numero_commande(commande.pk),
        "client_id": None if client is None else client.pk,
        "client_nom": None if client is None else client.nom,
        "client_quartier": None if client is None else client.quartier,
        "lignes": [
            {
                "article_id": m.article_id,
                "code": m.article.code,
                "nom": m.article.nom,
                "unite": m.article.unite_id,
                "site_id": m.site_id,
                "quantite": quantite(m.quantite),
                "en_transit": m.en_transit,
                "stock_negatif": None
                if m.en_transit
                else stock_negatif(negatifs, m.site_id, m.article_id),
            }
            for m in mouvements.order_by("id")
        ],
        **liens_de_remplacement(operation),
    }


def operation_lisible(utilisateur, operation_id: int) -> Operation:
    """L'opération si son site est en lecture, ou, pour un transfert, si l'autre côté
    l'est (ADR 0009, T190), ou, pour une livraison ou un retour, si le magasin de la
    commande l'est (ADR 0016) ; sinon 404, inconnue ou d'un autre site (T183)."""
    lisibles = sites_en_lecture(utilisateur).values("pk")
    operation = (
        Operation.objects.filter(pk=operation_id)
        .filter(
            Q(site__in=lisibles)
            | Q(nature=Nature.ENVOI, transfert__site_destination__in=lisibles)
            | Q(nature=Nature.RECEPTION, reception__transfert__operation__site__in=lisibles)
            # Retour à l'expéditeur : la réception porte l'origine (H33) ; la destination la lit.
            | Q(nature=Nature.RECEPTION, reception__transfert__site_destination__in=lisibles)
            # Livraison ou retour d'un dépôt pour une commande d'un magasin lu (ADR 0016).
            | Q(nature=Nature.LIVRAISON, livraison__commande__magasin__in=lisibles)
            | Q(nature=Nature.RETOUR, retour__livraison__commande__magasin__in=lisibles)
        )
        # La commande et le client d'une livraison ou d'un retour, dans la même requête.
        .select_related(
            "site",
            "auteur",
            "livraison__commande__client",
            "annulation__commande__client",  # A-28
            "retour__livraison__commande__client",
            "remplace",  # liens de remplacement (A-18)
            "remplacee_par",
        )
        .first()
    )
    if operation is None:
        raise Http404(MESSAGE_OPERATION_INCONNUE)
    return operation


class DemandeDeBon(Schema):
    """A4 par défaut ; l'écran passe toujours le format choisi à l'impression (E-46)."""

    model_config = {"extra": "forbid"}
    format: Literal["a4", "a5"] = "a4"


def noms_des_sites(utilisateur, detail: dict) -> dict[int, str]:
    """« nom (code) » des autres sites des lignes (un envoi touche l'origine et la
    destination), lus par le filtre central comme l'écran les lit (`GET /api/sites`) : un site
    hors du périmètre n'a pas de nom ici, le bon dit « Site n° 3 » comme l'écran (T1211)."""
    ids = {ligne["site_id"] for ligne in detail["lignes"]} - {detail["site_id"]}
    lisibles = sites_en_lecture(utilisateur).filter(pk__in=ids)
    return {s.pk: f"{s.nom} ({s.code})" for s in lisibles}


# La route `.pdf` passe avant sa jumelle, comme les fichiers Excel (A-11).
@router.get(
    "/operations/{operation_id}.pdf",
    auth=porte(site=OBJET),
    response={404: Erreur, **ERREURS},  # 422 : format inconnu, plus de 5 000 lignes
    openapi_extra=FICHIER_PDF,
    operation_id="bon_d_operation_pdf",
    summary="Bon d'une opération en PDF, en A4 ou en A5 (mêmes droits que son détail)",
)
def bon_d_operation_pdf(request, operation_id: int, demande: Query[DemandeDeBon]):
    operation = operation_lisible(request.user, operation_id)
    # Compté avant d'être lu : rien n'est chargé au-delà du plafond (porteur, 2026-12-05).
    controler_lignes_du_bon(Mouvement.objects.filter(operation=operation).count())
    detail = detailler(operation)
    contenu = bon_d_operation(
        detail,
        demande.format,
        imprime_le=timezone.now(),
        noms_des_sites=noms_des_sites(request.user, detail),
        entete=entete_de_la_societe(),  # sans fiche : l'en-tête s'en passe (ADR 0029)
    )
    return reponse_pdf(contenu, detail["numero"])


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
    # Même corps au rejeu (T186), sans l'avertissement, que le rejeu ne constate pas (T1063).
    return Status(201, detailler(enregistrement.operation, stocks_negatifs(enregistrement.stocks)))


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
    # Même corps au rejeu (T186), sans l'avertissement, que le rejeu ne constate pas (T1063).
    return Status(201, detailler(enregistrement.operation, stocks_negatifs(enregistrement.stocks)))


# Stock d'un site, stock total


class LigneStock(Schema):
    article_id: int
    code: str
    nom: str
    unite: str
    disponible: str
    transit: str
    total: str  # disponible + transit (H11)


class PageStock(Page):
    jour: date
    # Compteurs des cartes, sur toutes les lignes, hors recherche et pagination (T258).
    en_stock: int  # articles dont le disponible est positif
    en_transit: int  # articles dont le transit n'est pas nul
    envois: int  # envois encore en transit
    a_zero: int  # articles dont le disponible est nul
    elements: list[LigneStock]


class FiltresStockXlsx(Schema):
    jour: date | None = None  # absent : stock présent (T188)
    recherche: str = Field("", max_length=100)  # dans le code ou le nom (T258)
    # A-30 : les articles au disponible négatif seulement (ADR 0027, C2) ; sur le total, le
    # disponible additionné des sites lus (T1065). Les compteurs ne changent pas.
    negatifs: bool = False


class FiltresStock(FiltresStockXlsx, Pagination):
    pass


COLONNES_STOCK = [
    Colonne("code", "Code", "texte", 14),
    Colonne("nom", "Article", "texte", 36),
    Colonne("unite", "Unité", "texte", 12),
    Colonne("disponible", "Disponible", "quantite"),
    Colonne("transit", "En transit", "quantite"),
    Colonne("total", "Total", "quantite"),
]


def pour_un_nom(code: str) -> str:
    """Un code dans un nom de fichier : lettres, chiffres, « - » et « _ » seulement."""
    return re.sub(r"[^A-Za-z0-9_-]", "-", code)


def lignes_de_stock(stocks) -> list[dict]:
    articles = Article.objects.in_bulk({s.article_id for s in stocks})
    lignes = [
        {
            "article_id": s.article_id,
            "code": articles[s.article_id].code,
            "nom": articles[s.article_id].nom,
            "unite": articles[s.article_id].unite_id,
            "disponible": quantite(s.disponible),
            "transit": quantite(s.transit),
            "total": quantite(s.total),
        }
        for s in stocks
    ]
    return sorted(lignes, key=lambda ligne: ligne["code"])


def stock_demande(
    utilisateur, site_id: int | None, filtres: FiltresStockXlsx, *, compteurs: bool = True
) -> dict:
    """Le stock d'un site (le total si `site_id` est `None`), ses compteurs et ses lignes
    filtrées par la recherche et, au choix, aux négatifs (A-30) : une seule requête pour le
    JSON et le fichier (A-11)."""
    sites = None if site_id is None else [site_id]
    jour = filtres.jour or aujourdhui()
    if site_id is None:
        stocks = stock_total(utilisateur, jour)
    elif filtres.jour is not None:
        stocks = stock_a_date(utilisateur, filtres.jour, sites=sites)
    else:  # écran du jour : le solde, plus le transit à part (ADR 0004, T188)
        soldes = {s.article_id: s.disponible for s in stock_present(utilisateur, sites=sites)}
        en_transit = {s.article_id: s.transit for s in transit(utilisateur, sites=sites)}
        stocks = []
        for article_id in soldes.keys() | en_transit.keys():
            disponible = soldes.get(article_id, ZERO)
            arrive = en_transit.get(article_id, ZERO)
            stocks.append(StockSite(site_id, article_id, disponible, arrive, disponible + arrive))
    mot = filtres.recherche.strip().casefold()
    montres = [s for s in stocks if s.disponible < 0] if filtres.negatifs else stocks
    return {
        "jour": jour,
        "en_stock": sum(1 for s in stocks if s.disponible > 0),
        "en_transit": sum(1 for s in stocks if s.transit != 0),
        # Le fichier n'a pas de cartes : il ne compte pas les envois (`compteurs=False`).
        "envois": envois_en_transit(utilisateur, filtres.jour, sites=sites) if compteurs else 0,
        "a_zero": sum(1 for s in stocks if s.disponible == 0),
        "lignes": [
            ligne
            for ligne in lignes_de_stock(montres)
            if mot in ligne["code"].casefold() or mot in ligne["nom"].casefold()
        ],
    }


def page_de_stock(stock: dict, pagination: Pagination) -> dict:
    lignes = stock.pop("lignes")
    return {**stock, **page_de(lignes, pagination)}


def fichier_du_stock(nom: str, titre: str, stock: dict):
    return telecharger(f"{nom}_{stock['jour']}", titre, COLONNES_STOCK, stock["lignes"])


# Les routes `.xlsx` passent avant leurs jumelles : `{site_id}` lirait « 5.xlsx » (A-11).
@router.get(
    "/stock/sites/{site_id}.xlsx",
    auth=porte(site="site_id"),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="stock_du_site_xlsx",
    summary="Stock d'un site en fichier Excel (mêmes filtres, toutes les lignes)",
)
def stock_du_site_xlsx(request, site_id: int, filtres: Query[FiltresStockXlsx]):
    stock = stock_demande(request.user, site_id, filtres, compteurs=False)
    site = Site.objects.get(pk=site_id)  # lisible : `stock_demande` l'a contrôlé
    return fichier_du_stock(f"stock_{pour_un_nom(site.code)}", f"Stock {site.nom}", stock)


@router.get(
    "/stock/sites/{site_id}",
    auth=porte(site="site_id"),
    response={200: PageStock, **ERREURS},
    operation_id="stock_du_site",
    summary="Stock d'un site par article : présent, ou à la fin du jour « jour »",
)
def stock_du_site(request, site_id: int, filtres: Query[FiltresStock]):
    return page_de_stock(stock_demande(request.user, site_id, filtres), filtres)


@router.get(
    "/stock/total.xlsx",
    auth=porte(site=PERIMETRE),
    response=ERREURS,
    openapi_extra=FICHIER_XLSX,
    operation_id="stock_total_xlsx",
    summary="Stock total en fichier Excel (mêmes filtres, toutes les lignes)",
)
def total_xlsx(request, filtres: Query[FiltresStockXlsx]):
    stock = stock_demande(request.user, None, filtres, compteurs=False)
    return fichier_du_stock("stock_total", "Stock total", stock)


@router.get(
    "/stock/total",
    auth=porte(site=PERIMETRE),
    response={200: PageStock, **ERREURS},
    operation_id="stock_total",
    summary="Stock de chaque article, sites lisibles réunis, transit compris, à la fin d'un jour",
)
def total(request, filtres: Query[FiltresStock]):
    return page_de_stock(stock_demande(request.user, None, filtres), filtres)


# Fiche article


class LigneDeFiche(LiensDeRemplacement):  # A-21 : « remplace », « remplacé par » (T944)
    mouvement_id: int
    site_id: int
    site_code: str
    site_nom: str
    quantite: str
    en_transit: bool
    date_reelle: datetime
    operation_id: int
    numero: str  # de l'opération (ADR 0018)
    nature: str
    auteur: str
    date_saisie: datetime
    motif: str
    reference: str
    stock_apres: str | None  # vide sur la ligne d'un autre site (ADR 0009)
    # Pour ou depuis (T259) : client d'une livraison ou d'un retour, jamais son téléphone
    # (T215) ; autre site d'un transfert, lu comme dans `/transferts` (ADR 0009).
    client_id: int | None
    client_nom: str | None
    client_quartier: str | None
    autre_site_id: int | None
    autre_site_code: str | None
    autre_site_nom: str | None


class PageFiche(Page):
    article_id: int
    code: str
    nom: str
    unite: str
    site_id: int | None
    depuis: date | None
    jusqua: date | None
    elements: list[LigneDeFiche]  # du plus récent au plus ancien (T260)


class FiltresFicheXlsx(Schema):
    site: int | None = None
    depuis: date | None = None
    jusqua: date | None = None


class FiltresFiche(FiltresFicheXlsx, Pagination):
    pass


COLONNES_FICHE = [
    Colonne("date_reelle", "Date du geste", "date_heure"),
    Colonne("site_nom", "Site", "texte"),
    Colonne("nature_libelle", "Geste", "texte", 22),
    Colonne("numero", "Numéro", "texte", 12),
    Colonne("quantite", "Quantité", "quantite"),
    Colonne("en_transit", "En transit", "oui_non", 11),
    Colonne("stock_apres", "Stock après", "quantite"),
    Colonne("auteur", "Par", "texte", 16),
    Colonne("pour_ou_depuis", "Pour ou depuis", "texte", 30),
    Colonne("motif", "Motif", "texte", 30),
    Colonne("reference", "Référence", "texte", 20),
    Colonne("date_saisie", "Date de saisie", "date_heure"),
    Colonne("remplacee_par_numero", "Remplacé par", "texte", 14),  # A-21, comme le journal
    Colonne("remplace_numero", "Remplace", "texte", 12),
]


def liens_des_operations(ids) -> dict[int, dict]:
    """« remplace » et « remplacé par » de chaque opération d'`ids` (ADR 0020), en une
    requête : la fiche montre tout, originaux et contre-passations, comme le journal (A-21)."""
    operations = Operation.objects.filter(pk__in=set(ids)).select_related(
        "remplace", "remplacee_par"
    )
    return {operation.pk: liens_de_remplacement(operation) for operation in operations}


def fiche_demandee(
    utilisateur, article_id: int, filtres: FiltresFicheXlsx, limite: int | None = None
) -> dict:
    """La fiche et ses lignes, du plus récent au plus ancien : une seule requête pour le
    JSON et le fichier (A-11). L'ordre s'inverse ici, pas dans la somme glissante :
    chaque « stock après » reste celui de son mouvement (T260)."""
    article = Article.objects.filter(pk=article_id).first()
    if article is None:
        raise Http404(MESSAGE_ARTICLE_INCONNU)
    depuis, jusqua = filtres.depuis, filtres.jusqua
    if filtres.site is None and depuis is None and jusqua is None:
        depuis = aujourdhui() - timedelta(days=JOURS_FICHE_TOUS_SITES)  # T189
    lignes = fiche_article(
        utilisateur, article, filtres.site, depuis=depuis, jusqua=jusqua, limite=limite
    )
    liens = liens_des_operations(ligne.operation_id for ligne in lignes)
    elements = [
        {
            **ligne.__dict__,
            **liens[ligne.operation_id],
            "numero": numero_operation(ligne.nature, ligne.operation_id),
            "quantite": quantite(ligne.quantite),
            "stock_apres": quantite(ligne.stock_apres),
        }
        for ligne in reversed(lignes)
    ]
    return {
        "article_id": article.pk,
        "code": article.code,
        "nom": article.nom,
        "unite": article.unite_id,
        "site_id": filtres.site,
        "depuis": depuis,
        "jusqua": jusqua,
        "elements": elements,
    }


@router.get(
    "/stock/articles/{article_id}.xlsx",
    auth=porte(site="site"),
    response={404: Erreur, **ERREURS},
    openapi_extra=FICHIER_XLSX,
    operation_id="fiche_article_xlsx",
    summary="Fiche article en fichier Excel (mêmes filtres, toutes les lignes)",
)
def fiche_xlsx(request, article_id: int, filtres: Query[FiltresFicheXlsx]):
    # Une ligne de plus que le plafond suffit pour refuser (T208) sans lire tout l'historique.
    fiche = fiche_demandee(request.user, article_id, filtres, limite=export.MAX_LIGNES + 1)
    libelles = dict(Nature.choices)
    lignes = [
        {
            **ligne,
            "nature_libelle": libelles.get(ligne["nature"], ligne["nature"]),
            "pour_ou_depuis": ligne["client_nom"] or ligne["autre_site_nom"],
        }
        for ligne in fiche["elements"]
    ]
    nom = f"fiche_{pour_un_nom(fiche['code'])}"
    if filtres.site is not None:  # lisible : `fiche_demandee` l'a contrôlé
        nom += f"_{pour_un_nom(Site.objects.get(pk=filtres.site).code)}"
    return telecharger(
        nom_de_fichier(nom, fiche["depuis"], fiche["jusqua"]),
        f"Fiche {fiche['code']}",
        COLONNES_FICHE,
        lignes,
    )


@router.get(
    "/stock/articles/{article_id}",
    auth=porte(site="site"),
    response={200: PageFiche, 404: Erreur, **ERREURS},
    operation_id="fiche_article",
    summary="Fiche article : chaque mouvement, récent d'abord, son opération, le stock après lui",
)
def fiche(request, article_id: int, filtres: Query[FiltresFiche]):
    fiche = fiche_demandee(request.user, article_id, filtres)
    elements = fiche.pop("elements")
    return {**fiche, **page_de(elements, filtres)}


# Transferts (A-4)


class TransfertResume(LiensDeRemplacement):  # A-21 : liens de l'envoi (T943)
    id: int  # celui de l'opération d'envoi
    numero: str  # « ENV-88 » (ADR 0018)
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
    reception_numero: str | None  # « REC-91 », sa propre clé
    retour_expediteur: bool | None  # vide tant que l'envoi n'est pas reçu
    articles: int  # nombre d'articles de l'envoi (A-12, T263)


class LigneTransfert(Schema):
    article_id: int
    code: str
    nom: str
    unite: str
    envoye: str
    recu: str | None
    ecart: str | None  # envoyé − reçu (H37)


class ReceptionSortie(Schema):
    id: int
    numero: str  # « REC-91 »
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
        "numero": numero_operation(envoi.nature, envoi.pk),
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
        "reception_numero": None
        if reception is None
        else numero_operation(reception.operation.nature, reception.pk),
        "retour_expediteur": None
        if reception is None
        else reception.operation.site_id == envoi.site_id,
        "articles": transfert.articles,  # annoté par `avec_sites`
        **liens_de_remplacement(envoi),  # A-21 (T943)
    }


def detailler_transfert(transfert: Transfert) -> dict:
    reception = reception_de(transfert)
    sortie = resumer(transfert, reception)
    sortie["lignes"] = [
        {
            "article_id": ligne.article_id,
            "code": ligne.code,
            "nom": ligne.nom,
            "unite": ligne.unite,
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
            "numero": numero_operation(operation.nature, operation.pk),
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
    """Sites et auteur de l'envoi, et son nombre d'articles (un mouvement en transit par
    article, H11), dans la requête des transferts."""
    articles = (
        Mouvement.objects.filter(operation_id=OuterRef("pk"), en_transit=True)
        .values("operation_id")
        .annotate(nombre=Count("pk"))
        .values("nombre")
    )
    return requete.select_related(
        "operation__site",
        "operation__auteur",
        "operation__remplace",  # liens de remplacement (A-21)
        "operation__remplacee_par",
        "site_destination",
    ).annotate(articles=Coalesce(Subquery(articles), 0))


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
        # Un envoi remplacé n'est plus en route : sa contre-passation a défait son transit ;
        # son corrigé est l'envoi en cours (ADR 0020, A-21, T943 ; T608).
        requete = requete.filter(reception__isnull=True, operation__remplacee_par__isnull=True)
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


class Destination(Schema):
    """Un site vers lequel on peut envoyer ; rien d'autre d'un site non lu (ADR 0014)."""

    id: int
    code: str
    nom: str
    nature: Literal["magasin", "depot"]


# Avant `/transferts/{transfert_id}`, qui lirait « destinations » comme un identifiant.
@router.get(
    "/transferts/destinations",
    auth=porte(DROIT_ENVOI, site=GLOBALE),
    response={200: list[Destination], 401: Erreur, 403: Erreur},
    operation_id="destinations_d_un_envoi",
    summary="Sites vers lesquels envoyer : tous les sites ouverts, lus ou non (ADR 0014)",
)
def destinations(request):
    # Exactement ce que l'envoi accepte (T73) : tout site non archivé ; l'écran retire l'origine.
    return Site.objects.filter(archive=False).order_by("code", "pk")


@router.get(
    "/transferts/{transfert_id}",
    auth=porte(site=OBJET),
    response={200: TransfertDetail, 404: Erreur, **ERREURS},
    operation_id="lire_transfert",
    summary="Un transfert : envoi, réception, envoyé, reçu et écart par article",
)
def lire_transfert(request, transfert_id: int):
    return detailler_transfert(transfert_lu(request.user, transfert_id))
