"""Routes des référentiels : articles, clients, sites (A-1).

Articles et clients sont globaux (ADR 0002) : les lire demande la session, les
créer ou les modifier le droit `gerer_articles` ou `gerer_clients` (T179). Les
listes sont celles de la saisie : sans les archivés, sauf `archives=inclus`
(rapports, écrans de gestion ; T180) ; lus un par un, archivés compris (A-11,
T260). Les sites se lisent selon le périmètre, sans route d'écriture (`gerer_sites`
reste à l'admin, T131).

Toute écriture passe par `full_clean()` : les refus de `clean()` (archivage
avec du stock, unité figée…) rendent 422 au lieu d'une erreur de la base (T182).
Le journal d'audit est tenu par la base (ADR 0005) ; l'auteur vient de la session.
"""

from typing import Literal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from ninja import Field, Query, Router, Schema, Status

from comptes.api import SiteDuPerimetre, sites_du_perimetre
from comptes.portes import GLOBALE, PERIMETRE, porte
from config.erreurs import Erreur
from config.pagination import Page, Pagination, paginer
from referentiels.models import Article, Client

router = Router(tags=["référentiels"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
MESSAGE_CODE_PRIS = "Ce code existe déjà."
MESSAGE_ARTICLE_INCONNU = "Article inconnu."
MESSAGE_CLIENT_INCONNU = "Client inconnu."


class Saisie(Schema):
    model_config = {"str_strip_whitespace": True, "extra": "forbid"}


class FiltresDeListe(Pagination):
    recherche: str = Field("", max_length=100)
    archives: Literal["exclus", "inclus"] = "exclus"


# Articles


class ArticleSortie(Schema):
    id: int
    code: str
    nom: str
    unite: str
    archive: bool


class PageArticles(Page):
    elements: list[ArticleSortie]


class ArticleCreation(Saisie):
    code: str = Field(min_length=1, max_length=30)
    nom: str = Field(min_length=1, max_length=200)
    unite: str = Field("pièce", min_length=1, max_length=20)


class ArticleModification(Saisie):
    nom: str | None = Field(None, min_length=1, max_length=200)
    unite: str | None = Field(None, min_length=1, max_length=20)
    archive: bool | None = None


@router.get(
    "/articles",
    auth=porte(site=GLOBALE),
    response={200: PageArticles, **ERREURS},
    operation_id="lister_articles",
    summary="Articles, par code ; recherche dans le code ou le nom",
)
def lister_articles(request, filtres: Query[FiltresDeListe]):
    requete = Article.objects.order_by("code")
    if filtres.archives == "exclus":
        requete = requete.filter(archive=False)
    if filtres.recherche.strip():
        mot = filtres.recherche.strip()
        requete = requete.filter(Q(code__icontains=mot) | Q(nom__icontains=mot))
    return paginer(requete, filtres)


@router.post(
    "/articles",
    auth=porte("referentiels.gerer_articles", site=GLOBALE),
    response={201: ArticleSortie, **ERREURS},
    operation_id="creer_article",
    summary="Crée un article",
)
def creer_article(request, saisie: ArticleCreation):
    if Article.objects.filter(code=saisie.code).exists():
        raise ValidationError({"code": MESSAGE_CODE_PRIS})
    article = Article(**saisie.dict())
    enregistrer(article, champ_unique="code")
    return Status(201, article)


@router.get(
    "/articles/{article_id}",
    auth=porte(site=GLOBALE),
    response={200: ArticleSortie, 404: Erreur, **ERREURS},
    operation_id="lire_article",
    summary="Un article, archivé compris",
)
def lire_article(request, article_id: int):
    return lire(Article, article_id, MESSAGE_ARTICLE_INCONNU)


@router.patch(
    "/articles/{article_id}",
    auth=porte("referentiels.gerer_articles", site=GLOBALE),
    response={200: ArticleSortie, 404: Erreur, **ERREURS},
    operation_id="modifier_article",
    summary="Modifie le nom ou l'unité d'un article, l'archive ou le désarchive",
)
def modifier_article(request, article_id: int, saisie: ArticleModification):
    return modifier(Article, article_id, saisie, MESSAGE_ARTICLE_INCONNU)


# Clients


class ClientSortie(Schema):
    id: int
    nom: str
    telephone: str
    quartier: str
    archive: bool


class PageClients(Page):
    elements: list[ClientSortie]


class ClientCreation(Saisie):
    nom: str = Field(min_length=1, max_length=200)
    telephone: str = Field("", max_length=30)
    quartier: str = Field("", max_length=100)


class ClientModification(Saisie):
    nom: str | None = Field(None, min_length=1, max_length=200)
    telephone: str | None = Field(None, max_length=30)
    quartier: str | None = Field(None, max_length=100)
    archive: bool | None = None


@router.get(
    "/clients",
    auth=porte(site=GLOBALE),
    response={200: PageClients, **ERREURS},
    operation_id="lister_clients",
    summary="Clients, par nom ; recherche dans le nom ou le téléphone",
)
def lister_clients(request, filtres: Query[FiltresDeListe]):
    requete = Client.objects.order_by("nom", "pk")
    if filtres.archives == "exclus":
        requete = requete.filter(archive=False)
    if filtres.recherche.strip():
        mot = filtres.recherche.strip()
        requete = requete.filter(Q(nom__icontains=mot) | Q(telephone__icontains=mot))
    return paginer(requete, filtres)


@router.post(
    "/clients",
    auth=porte("referentiels.gerer_clients", site=GLOBALE),
    response={201: ClientSortie, **ERREURS},
    operation_id="creer_client",
    summary="Crée un client",
)
def creer_client(request, saisie: ClientCreation):
    client = Client(**saisie.dict())
    enregistrer(client)
    return Status(201, client)


@router.get(
    "/clients/{client_id}",
    auth=porte(site=GLOBALE),
    response={200: ClientSortie, 404: Erreur, **ERREURS},
    operation_id="lire_client",
    summary="Un client, archivé compris",
)
def lire_client(request, client_id: int):
    return lire(Client, client_id, MESSAGE_CLIENT_INCONNU)


@router.patch(
    "/clients/{client_id}",
    auth=porte("referentiels.gerer_clients", site=GLOBALE),
    response={200: ClientSortie, 404: Erreur, **ERREURS},
    operation_id="modifier_client",
    summary="Modifie un client, l'archive ou le désarchive",
)
def modifier_client(request, client_id: int, saisie: ClientModification):
    return modifier(Client, client_id, saisie, MESSAGE_CLIENT_INCONNU)


# Sites


@router.get(
    "/sites",
    auth=porte(site=PERIMETRE),
    response={200: list[SiteDuPerimetre], 401: Erreur},
    operation_id="lister_sites",
    summary="Sites que l'utilisateur lit, chacun avec « ecriture » s'il peut y agir",
)
def lister_sites(request):
    return sites_du_perimetre(request.user)


# Écriture commune


def enregistrer(objet, champ_unique: str | None = None) -> None:
    """`full_clean()` puis `save()` ; un doublon arrivé entre les deux devient un 422."""
    objet.full_clean()
    try:
        with transaction.atomic():
            objet.save()
    except IntegrityError:
        if champ_unique is None:
            raise
        raise ValidationError({champ_unique: MESSAGE_CODE_PRIS}) from None


def lire(modele, pk: int, inconnu: str):
    """L'objet, archivé compris (la fiche d'un archivé s'ouvre, A-11) ; sinon 404, même
    pour un identifiant hors des bornes de la colonne `bigint` (jamais 500)."""
    objet = modele.objects.filter(pk=pk).first() if -(2**63) <= pk < 2**63 else None
    if objet is None:
        raise Http404(inconnu)
    return objet


def modifier(modele, pk: int, saisie: Schema, inconnu: str):
    """Applique les champs envoyés à l'objet verrouillé, contrôle, enregistre."""
    with transaction.atomic():
        objet = modele.objects.select_for_update().filter(pk=pk).first()
        if objet is None:
            raise Http404(inconnu)
        for champ, valeur in saisie.dict(exclude_unset=True).items():
            if valeur is None:
                raise ValidationError({champ: "Ce champ ne peut pas être vide."})
            setattr(objet, champ, valeur)
        objet.full_clean()
        objet.save()
    return objet
