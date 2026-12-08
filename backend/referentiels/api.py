"""Routes des référentiels : articles, clients, sites (A-1).

Articles et clients sont globaux (ADR 0002) : les lire demande la session, les
créer ou les modifier le droit `gerer_articles` ou `gerer_clients` (T179). Les
listes sont celles de la saisie : sans les archivés, sauf `archives=inclus`
(rapports, écrans de gestion ; T180) ; lus un par un, archivés compris (A-11,
T260). Codes d'article, de site et de client donnés par le serveur, jamais reçus : un
`code` envoyé à la création est refusé (ADR 0017, 0018). L'unité d'un article se désigne
par son nom, choisie dans `GET /unites` (ADR 0017). Les sites se lisent selon le
périmètre ; les créer, renommer ou archiver demande
`gerer_sites` (A-14 ; superutilisateurs seuls, T131), sans clé d'idempotence : comme un
article, un site rejoué est refusé par l'unicité de son nom (ADR 0007 ne vise que les
opérations et les commandes).

Magasin et entrepôt (A-22, ADR 0023) : `vend_son_stock` se lit dans chaque sortie d'un site
(nul pour un entrepôt) ; un magasin se crée avec ce réglage (exigé) et son premier entrepôt
(`nom_depot`, « Entrepôt » suivi du nom du magasin s'il manque, T805), dans une transaction ;
la réponse porte le magasin et, dans `depot`, l'entrepôt (T806). `PATCH` change le réglage :
s'il change, superutilisateur seul (403, `droit`), puis les refus de `Site.clean()` (422).

Toute écriture passe par `full_clean()` : les refus de `clean()` (archivage
avec du stock, unité figée…) rendent 422 au lieu d'une erreur de la base (T182).
Les règles des sites qui ne vivent que dans la base (rattachement d'un dépôt à un
magasin, B2) reviennent avec le message du déclencheur, sur le champ `magasin`.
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
from config.erreurs import MESSAGE_SAISIE_REFUSEE, Erreur
from config.pagination import Page, Pagination, paginer
from referentiels.models import Article, Client, Site, Unite
from referentiels.services import creer_magasin, juger_reglage, nom_du_premier_depot

router = Router(tags=["référentiels"])

ERREURS = {401: Erreur, 403: Erreur, 422: Erreur}
MESSAGE_CODE_PRIS = "Ce code existe déjà."
MESSAGE_ARTICLE_INCONNU = "Article inconnu."
MESSAGE_CLIENT_INCONNU = "Client inconnu."
MESSAGE_SITE_INCONNU = "Site inconnu."
MESSAGE_NOM_PRIS = "Ce nom existe déjà."
DOUBLONS_DE_SITE = {"code": MESSAGE_CODE_PRIS, "nom": MESSAGE_NOM_PRIS}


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
    unite: str  # nom de l'unité
    archive: bool

    @staticmethod
    def resolve_unite(article) -> str:
        return article.unite_id


class PageArticles(Page):
    elements: list[ArticleSortie]


class ArticleCreation(Saisie):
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
    summary="Crée un article ; le serveur lui donne son code (ART-00001)",
)
def creer_article(request, saisie: ArticleCreation):
    article = Article(nom=saisie.nom, unite_id=saisie.unite)
    enregistrer(article)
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
    code: str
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
    summary="Clients, par nom ; recherche dans le nom, le téléphone ou le code",
)
def lister_clients(request, filtres: Query[FiltresDeListe]):
    requete = Client.objects.order_by("nom", "pk")
    if filtres.archives == "exclus":
        requete = requete.filter(archive=False)
    if filtres.recherche.strip():
        mot = filtres.recherche.strip()
        requete = requete.filter(
            Q(nom__icontains=mot) | Q(telephone__icontains=mot) | Q(code__icontains=mot)
        )
    return paginer(requete, filtres)


@router.post(
    "/clients",
    auth=porte("referentiels.gerer_clients", site=GLOBALE),
    response={201: ClientSortie, **ERREURS},
    operation_id="creer_client",
    summary="Crée un client ; le serveur lui donne son code (CLI-00001)",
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
    return sites_du_perimetre(request.user, magasin_courant=True)


class SiteSortie(Schema):
    id: int
    code: str
    nom: str
    nature: Literal["magasin", "depot"]
    magasin: int | None  # magasin de rattachement d'un dépôt
    # Magasin : vend-il aussi son propre stock (ADR 0023) ; nul pour un entrepôt.
    vend_son_stock: bool | None = None
    archive: bool

    @staticmethod
    def resolve_magasin(site) -> int | None:
        return site.magasin_id


class SiteCree(SiteSortie):
    """Le site créé ; pour un magasin, son premier entrepôt dans `depot` (ADR 0023)."""

    depot: SiteSortie | None = None


class SiteCreation(Saisie):
    nom: str = Field(min_length=1, max_length=100)
    nature: Literal["magasin", "depot"]
    magasin: int | None = None
    # Magasin seulement, exigé : vend-il aussi son propre stock (ADR 0023).
    vend_son_stock: bool | None = None
    # Magasin seulement : nom de son premier entrepôt ; absent, « Entrepôt <nom> » (T805).
    nom_depot: str | None = Field(None, min_length=1, max_length=100)


class SiteModification(Saisie):
    nom: str | None = Field(None, min_length=1, max_length=100)
    archive: bool | None = None
    vend_son_stock: bool | None = None  # magasin : superutilisateur seul (ADR 0023)


@router.post(
    "/sites",
    auth=porte("referentiels.gerer_sites", site=GLOBALE),
    response={201: SiteCree, **ERREURS},
    operation_id="creer_site",
    summary=(
        "Crée un magasin (MAG-001) avec son premier entrepôt (DEP-001), rendus ensemble, ou "
        "un entrepôt rattaché à un magasin"
    ),
)
def creer_site(request, saisie: SiteCreation):
    donnees = saisie.dict()
    reglage, nom_depot = donnees.pop("vend_son_stock"), donnees.pop("nom_depot")
    if saisie.nature == Site.Nature.MAGASIN:
        if saisie.magasin is not None:
            raise ValidationError({"magasin": "Un magasin n'est rattaché à aucun site."})
        return Status(201, creer_un_magasin(request.user, saisie.nom, reglage, nom_depot))
    if reglage is not None:
        raise ValidationError(
            {"vend_son_stock": "Un entrepôt n'a pas ce réglage : seul un magasin l'a."}
        )
    if nom_depot is not None:
        raise ValidationError({"nom_depot": "Seul un magasin nomme son premier entrepôt."})
    site = Site(**donnees | {"magasin_id": donnees.pop("magasin")})
    controler_site(site)
    try:
        with transaction.atomic():
            site.save()
    except IntegrityError as erreur:
        controler_site(site)  # un doublon arrivé entre-temps : le refus sur son champ
        # Seule règle de l'insertion tenue par la seule base : le déclencheur B2
        # (rattachement à un site qui n'est pas un magasin).
        raise ValidationError({"magasin": message_de_la_base(erreur)}) from None
    return Status(201, site)


def creer_un_magasin(utilisateur, nom: str, reglage: bool | None, nom_depot: str | None) -> Site:
    """Le magasin et son premier entrepôt (`creer_magasin`, ADR 0023) ; un doublon de nom
    arrivé entre le contrôle et l'écriture est refusé sur son champ, `nom` ou `nom_depot`."""
    try:
        magasin, depot = creer_magasin(
            utilisateur, nom=nom, vend_son_stock=reglage, nom_depot=nom_depot
        )
    except IntegrityError as erreur:
        if Site.objects.filter(nom=nom).exists():
            raise ValidationError({"nom": MESSAGE_NOM_PRIS}) from None
        if Site.objects.filter(nom=nom_depot or nom_du_premier_depot(nom)).exists():
            raise ValidationError({"nom_depot": MESSAGE_NOM_PRIS}) from None
        raise ValidationError(message_de_la_base(erreur)) from None
    magasin.depot = depot  # lu par `SiteCree`
    return magasin


@router.patch(
    "/sites/{site_id}",
    auth=porte("referentiels.gerer_sites", site=GLOBALE),
    response={200: SiteSortie, 404: Erreur, **ERREURS},
    operation_id="modifier_site",
    summary=(
        "Renomme un site, l'archive ou le désarchive, change ce que vend un magasin "
        "(superutilisateur) ; code, nature et magasin ne changent pas"
    ),
)
def modifier_site(request, site_id: int, saisie: SiteModification):
    if not -(2**63) <= site_id < 2**63:
        raise Http404(MESSAGE_SITE_INCONNU)

    def controler(site: Site) -> None:
        # Lu dans la transaction, sous le verrou de `modifier` : la valeur d'avant.
        avant = Site.objects.filter(pk=site.pk).values_list("vend_son_stock", flat=True).get()
        juger_reglage(request.user, site, avant)
        controler_site(site)

    try:
        return modifier(Site, site_id, saisie, MESSAGE_SITE_INCONNU, controler=controler)
    except IntegrityError as erreur:
        # Le nom est unique : un doublon arrivé entre le contrôle et l'écriture est
        # refusé sur son champ par un nouveau contrôle ; sinon, le message de la base.
        site = Site.objects.get(pk=site_id)
        for champ, valeur in saisie.dict(exclude_unset=True).items():
            setattr(site, champ, valeur)  # nom, archive : ni clé ni code
        controler_site(site)
        raise ValidationError(message_de_la_base(erreur)) from None


def controler_site(site: Site) -> None:
    """`full_clean()`, le doublon de code ou de nom dit comme pour un article (A-1)."""
    try:
        site.full_clean()
    except ValidationError as erreur:
        if not hasattr(erreur, "error_dict"):
            raise
        for champ, message in DOUBLONS_DE_SITE.items():
            if any(e.code == "unique" for e in erreur.error_dict.get(champ, ())):
                erreur.error_dict[champ] = [ValidationError(message, code="unique")]
        raise


# Unités (ADR 0017)


class UniteSortie(Schema):
    id: int
    nom: str
    archive: bool


class FiltresUnites(Schema):
    archives: Literal["exclus", "inclus"] = "exclus"


@router.get(
    "/unites",
    auth=porte(site=GLOBALE),
    response={200: list[UniteSortie], 401: Erreur, 422: Erreur},
    operation_id="lister_unites",
    summary="Unités d'article, par nom ; les archivées seulement avec archives=inclus",
)
def lister_unites(request, filtres: Query[FiltresUnites]):
    requete = Unite.objects.order_by("nom")
    if filtres.archives == "exclus":
        requete = requete.filter(archive=False)
    return list(requete)


# Écriture commune


def enregistrer(objet) -> None:
    """`full_clean()` puis `save()` ; le code, vide, est tiré d'une séquence à l'insertion :
    deux créations simultanées n'ont jamais le même (ADR 0017)."""
    objet.full_clean()
    with transaction.atomic():
        objet.save()


def message_de_la_base(erreur: IntegrityError) -> str:
    """Le message, en français, du déclencheur ou de la contrainte qui a refusé l'écriture."""
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "message_primary", None) or MESSAGE_SAISIE_REFUSEE


def lire(modele, pk: int, inconnu: str):
    """L'objet, archivé compris (la fiche d'un archivé s'ouvre, A-11) ; sinon 404, même
    pour un identifiant hors des bornes de la colonne `bigint` (jamais 500)."""
    objet = modele.objects.filter(pk=pk).first() if -(2**63) <= pk < 2**63 else None
    if objet is None:
        raise Http404(inconnu)
    return objet


def modifier(modele, pk: int, saisie: Schema, inconnu: str, controler=None):
    """Applique les champs envoyés à l'objet verrouillé, contrôle, enregistre."""
    with transaction.atomic():
        objet = modele.objects.select_for_update().filter(pk=pk).first()
        if objet is None:
            raise Http404(inconnu)
        for champ, valeur in saisie.dict(exclude_unset=True).items():
            if valeur is None:
                raise ValidationError({champ: "Ce champ ne peut pas être vide."})
            setattr(objet, modele._meta.get_field(champ).attname, valeur)
        (controler or type(objet).full_clean)(objet)
        objet.save()
    return objet
