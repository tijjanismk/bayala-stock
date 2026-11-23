"""Requêtes de stock et fiche article (ADR 0004, 0009 ; M-11).

Le stock se calcule à partir des mouvements ; rien ici n'écrit. « Stock au jour
J » = mouvements dont la date réelle précède le début du jour J + 1 à Bamako
(T23) ; à date réelle égale, l'id départage.

Périmètre (ADR 0009, H46, T48) :
- quantités (`stock_a_date`, `stock_total`, `transit`) : sites de
  `sites_en_lecture` (archivés compris, B4), ou tous les sites avec le droit
  `comptes.voir_stock_tous_sites` ; elles ne portent ni auteur ni motif ;
- fiche article (auteur, motif, opération) : sites de `sites_en_lecture`
  seulement ; ce droit ne la donne pas. Un site hors lecture lève
  `SiteNonAutorise` (même texte, T49).
Un mouvement se lit par son propre site : la ligne en transit d'un envoi se lit
sur le site qui va recevoir (T88). La lecture de la réception par l'origine
attend la table Transfert (M-10).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import connection
from django.db.models import Q, Sum

from comptes.perimetre import SiteNonAutorise, sites_en_lecture
from metier.dates import debut_du_jour_a_bamako
from referentiels.models import Article, Site

from .models import Mouvement

ZERO = Decimal("0.000")
DROIT_TOUS_SITES = "comptes.voir_stock_tous_sites"


@dataclass(frozen=True)
class StockSite:
    """Stock d'un article sur un site à une date : quantités seulement (H46)."""

    site_id: int
    article_id: int
    disponible: Decimal  # hors transit
    transit: Decimal
    total: Decimal  # disponible + transit (H11)


@dataclass(frozen=True)
class StockTotal:
    """Stock d'un article sur tous les sites lisibles à une date, transit compris."""

    article_id: int
    disponible: Decimal
    transit: Decimal
    total: Decimal


@dataclass(frozen=True)
class LigneFiche:
    """Un mouvement de la fiche article, avec son opération et le stock après lui."""

    mouvement_id: int
    site_id: int
    quantite: Decimal
    en_transit: bool
    date_reelle: datetime
    operation_id: int
    nature: str
    auteur: str
    date_saisie: datetime
    motif: str
    reference: str
    stock_apres: Decimal  # disponible du site après ce mouvement ; le transit n'y entre pas (T85)


def _borne(jour: date) -> datetime:
    """Premier instant qui n'appartient plus au jour `jour` (T23)."""
    return debut_du_jour_a_bamako(jour + timedelta(days=1))


def _mouvements_lisibles(utilisateur, sites: Iterable[int] | None):
    """Mouvements dont l'utilisateur lit les quantités (ADR 0009, H46)."""
    mouvements = Mouvement.objects.all()
    if not (utilisateur.is_authenticated and utilisateur.is_active):
        return mouvements.none()
    if not utilisateur.has_perm(DROIT_TOUS_SITES):
        mouvements = mouvements.filter(site__in=sites_en_lecture(utilisateur))
    if sites is not None:
        mouvements = mouvements.filter(site_id__in=list(sites))
    return mouvements


def _sommes():
    return {
        "disponible": Sum("quantite", filter=Q(en_transit=False), default=ZERO),
        "transit": Sum("quantite", filter=Q(en_transit=True), default=ZERO),
    }


def stock_a_date(
    utilisateur,
    jour: date,
    *,
    sites: Iterable[int] | None = None,
    articles: Iterable[int] | None = None,
) -> list[StockSite]:
    """Stock de chaque (site, article) qui a un mouvement à la fin du jour `jour`.

    Triés par site puis article ; `sites` et `articles` restreignent la lecture,
    jamais au-delà du périmètre.
    """
    mouvements = _mouvements_lisibles(utilisateur, sites).filter(date_reelle__lt=_borne(jour))
    if articles is not None:
        mouvements = mouvements.filter(article_id__in=list(articles))
    lignes = (
        mouvements.values("site_id", "article_id")
        .annotate(**_sommes())
        .order_by("site_id", "article_id")
    )
    return [
        StockSite(
            site_id=ligne["site_id"],
            article_id=ligne["article_id"],
            disponible=ligne["disponible"],
            transit=ligne["transit"],
            total=ligne["disponible"] + ligne["transit"],
        )
        for ligne in lignes
    ]


def stock_total(
    utilisateur, jour: date, *, articles: Iterable[int] | None = None
) -> list[StockTotal]:
    """Stock de chaque article, tous les sites lisibles réunis, transit compris (H11).

    Un site archivé depuis compte à une date passée (B4).
    """
    mouvements = _mouvements_lisibles(utilisateur, None).filter(date_reelle__lt=_borne(jour))
    if articles is not None:
        mouvements = mouvements.filter(article_id__in=list(articles))
    lignes = mouvements.values("article_id").annotate(**_sommes()).order_by("article_id")
    return [
        StockTotal(
            article_id=ligne["article_id"],
            disponible=ligne["disponible"],
            transit=ligne["transit"],
            total=ligne["disponible"] + ligne["transit"],
        )
        for ligne in lignes
    ]


def transit(
    utilisateur, jour: date | None = None, *, sites: Iterable[int] | None = None
) -> list[StockSite]:
    """Marchandise en transit vers chaque site, à la fin du jour `jour` (aujourd'hui
    si `None`) ; seuls les couples dont le transit n'est pas nul (index partiel)."""
    mouvements = _mouvements_lisibles(utilisateur, sites).filter(en_transit=True)
    if jour is not None:
        mouvements = mouvements.filter(date_reelle__lt=_borne(jour))
    lignes = (
        mouvements.values("site_id", "article_id")
        .annotate(transit=Sum("quantite"))
        .exclude(transit=0)
        .order_by("site_id", "article_id")
    )
    return [
        StockSite(
            site_id=ligne["site_id"],
            article_id=ligne["article_id"],
            disponible=ZERO,
            transit=ligne["transit"],
            total=ligne["transit"],
        )
        for ligne in lignes
    ]


# La somme glissante court sur tout l'historique du site, puis la période est
# bornée à l'extérieur : le « stock après » de la première ligne montrée est juste
# (ADR 0004 : jamais enregistré).
FICHE = """
SELECT f.id, f.site_id, f.quantite, f.en_transit, f.date_reelle, o.id, o.nature,
       u.username, o.date_saisie, o.motif, o.reference, f.stock_apres
FROM (
    SELECT m.id, m.site_id, m.quantite, m.en_transit, m.date_reelle, m.operation_id,
           SUM(CASE WHEN m.en_transit THEN 0 ELSE m.quantite END)
               OVER (PARTITION BY m.site_id ORDER BY m.date_reelle, m.id) AS stock_apres
    FROM stock_mouvement m
    WHERE m.article_id = %s AND m.site_id = ANY(%s)
) f
JOIN stock_operation o ON o.id = f.operation_id
JOIN comptes_utilisateur u ON u.id = o.auteur_id
WHERE {periode}
ORDER BY f.date_reelle, f.id
"""


def fiche_article(
    utilisateur,
    article: Article | int,
    site: Site | int | None = None,
    *,
    depuis: date | None = None,
    jusqua: date | None = None,
) -> list[LigneFiche]:
    """Chaque mouvement de l'article, avec son opération, son auteur, ses deux dates,
    son motif, et le stock disponible du site après lui.

    `site=None` : tous les sites de `sites_en_lecture` ; la dernière ligne de chaque
    site égale son solde. `depuis` et `jusqua` bornent la période, jours compris.
    """
    lisibles = sites_en_lecture(utilisateur)
    if site is None:
        sites = list(lisibles.values_list("pk", flat=True))
    else:
        site_id = site.pk if isinstance(site, Site) else site
        try:
            if not lisibles.filter(pk=site_id).exists():
                raise SiteNonAutorise()
        except TypeError, ValueError:
            raise SiteNonAutorise() from None
        sites = [site_id]
    if not sites:
        return []
    article_id = article.pk if isinstance(article, Article) else article
    periode, bornes = ["TRUE"], []
    if depuis is not None:
        periode.append("f.date_reelle >= %s")
        bornes.append(debut_du_jour_a_bamako(depuis))
    if jusqua is not None:
        periode.append("f.date_reelle < %s")
        bornes.append(_borne(jusqua))
    requete = FICHE.format(periode=" AND ".join(periode))
    with connection.cursor() as curseur:
        curseur.execute(requete, [article_id, sites, *bornes])
        return [LigneFiche(*ligne) for ligne in curseur.fetchall()]
