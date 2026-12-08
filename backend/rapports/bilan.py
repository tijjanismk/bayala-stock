"""Bilan de période par article (A-25 ; porteur, 2026-12-02 : « peaufiner journal de mouvement »).

Pour un site et une période : une ligne par article qui a du stock au début ou un mouvement
dans la période ; le stock au début (ADR 0004 : la somme des mouvements d'avant le premier
jour), une colonne par nature d'opération, le stock à la fin. Début + colonnes = fin, par
construction : chaque mouvement de la période tombe dans la colonne de sa nature.

Le stock est celui du site, hors transit, comme `Solde` et le « stock après » de la fiche
article (T85) ; depuis l'ADR 0024 un déplacement validé écrit un transit qui dure zéro seconde,
donc rien ne s'y perd (T890).

Colonnes : une par nature de `Nature.choices`, dans son ordre, sauf celles qui n'écrivent
jamais de mouvement (l'annulation du non-livré, H5) ; une nature ajoutée au modèle (l'inventaire,
ADR 0025) y prend sa colonne seule. L'envoi et la réception s'affichent « Déplacements envoyés »
et « Déplacements reçus » (ADR 0024).

Documents remplacés (ADR 0020, A-21, T940) : un original remplacé et sa contre-passation sortent
du bilan, le corrigé compte à sa place ; chaque colonne est la somme des seuls documents vivants.
La paire a la même date réelle et des quantités opposées : début + colonnes = fin tient toujours,
et la fin reste le stock à la date de fin. La colonne des contre-passations, toujours nulle, est
retirée comme celle de l'annulation (T941) ; le journal des mouvements les montre.

Périmètre : le site est obligatoire et lu par `sites_lus` (403 hors lecture, T49), comme les
autres rapports des mouvements (ADR 0009, T206). Rien ici n'écrit.
"""

from datetime import date
from decimal import Decimal

from django.db.models import Count, F, Q, QuerySet, Sum, Value
from django.db.models.fields import DecimalField

from stock.models import Mouvement, Nature

from .commun import debut, fin, sites_lus, vivants
from .export import Colonne
from .tri import Ordre, Sens, ordonner

ZERO = Decimal("0.000")

# Natures qui n'écrivent aucun mouvement (ADR 0003) : pas de colonne toujours vide.
NATURES_SANS_MOUVEMENT = frozenset({Nature.ANNULATION.value})
# Natures sans colonne au bilan : la contre-passation y est toujours nulle (A-21, T941).
NATURES_HORS_BILAN = NATURES_SANS_MOUVEMENT | {Nature.CONTRE_PASSATION.value}
# Titres qui ne sont pas le libellé de la nature : le mot de l'écran (ADR 0024).
TITRES = {
    Nature.ENVOI.value: "Déplacements envoyés",
    Nature.RECEPTION.value: "Déplacements reçus",
}


def _titre(code: str, libelle: str) -> str:
    return TITRES.get(code, libelle[:1].upper() + libelle[1:])


def natures_du_bilan() -> list[tuple[str, str]]:
    """(code, titre) de chaque colonne de nature, dans l'ordre de `Nature.choices`."""
    return [
        (code, _titre(code, str(libelle)))
        for code, libelle in Nature.choices
        if code not in NATURES_HORS_BILAN
    ]


NATURES = natures_du_bilan()

COLONNES_BILAN = [
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("unite", "Unité", "texte", 10),
    Colonne("stock_debut", "Stock au début", "quantite", 16),
    *[Colonne(code, titre, "quantite", 16) for code, titre in NATURES],
    Colonne("stock_fin", "Stock à la fin", "quantite", 16),
]

# Tri (A-20) : toute colonne du fichier ; par défaut l'article, par code croissant.
ORDRE_BILAN = Ordre(
    colonnes={c.cle: (c.cle,) for c in COLONNES_BILAN},
    defaut="article_code",
    sens="asc",
    depart=("article_code", "article_id"),
)


def bilan_de_periode(
    utilisateur,
    *,
    site: int,
    article: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
    tri: str | None = None,
    sens: Sens | None = None,
) -> QuerySet:
    """Les lignes du bilan, une par article : `stock_debut`, une clé par nature, `stock_fin`.

    Sans `depuis`, le début est l'ouverture du site (stock nul) ; sans `jusqua`, la fin est le
    stock présent. Une seule requête, groupée par article, sur les mouvements du site."""
    mouvements = mouvements_du_bilan(utilisateur, site, article)
    return ordonner(lignes_du_stock(mouvements, depuis, jusqua), ORDRE_BILAN, tri, sens)


def mouvements_du_bilan(utilisateur, site: int, article: int | None = None) -> QuerySet:
    (site_id,) = sites_lus(utilisateur, site)
    mouvements = vivants(Mouvement.objects.filter(site_id=site_id, en_transit=False))
    return mouvements.filter(article_id=article) if article is not None else mouvements


def lignes_du_stock(
    mouvements: QuerySet, depuis: date | None, jusqua: date | None, *, journalier: bool = False
) -> QuerySet:
    if jusqua is not None:
        mouvements = mouvements.filter(date_reelle__lt=fin(jusqua))
    if depuis is not None:
        dans = Q(date_reelle__gte=debut(depuis))
        stock_debut = Sum("quantite", filter=~dans, default=ZERO)
        mouvements_dans = Count("pk", filter=dans)
    else:
        dans = Q()
        stock_debut = Value(ZERO, output_field=DecimalField(max_digits=12, decimal_places=3))
        mouvements_dans = Count("pk")
    if journalier:
        flux = {
            "entree": Sum("quantite", filter=dans & Q(quantite__gt=0), default=ZERO),
            "sortie": Sum("quantite", filter=dans & Q(quantite__lt=0), default=ZERO) * -1,
        }
    else:
        flux = {
            code: Sum("quantite", filter=dans & Q(operation__nature=code), default=ZERO)
            for code, _ in NATURES
        }
    return (
        mouvements.values(
            "article_id",
            article_code=F("article__code"),
            article_nom=F("article__nom"),
            unite=F("article__unite_id"),
        )
        .annotate(
            stock_debut=stock_debut,
            **flux,
            stock_fin=Sum("quantite", default=ZERO),
            mouvements_dans=mouvements_dans,
        )
        # Un article sans stock au début ni mouvement dans la période n'a rien à dire.
        .filter(Q(mouvements_dans__gt=0) | ~Q(stock_debut=0))
    )
