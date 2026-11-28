"""Rapports des mouvements (A-5) : journal des mouvements, corrections, ruptures.

Chaque requête rend un `QuerySet` de dictionnaires typés, la même pour l'écran et
pour le fichier (`rapports/export.py`). Rien ici n'écrit.

Périmètre (ADR 0009, T206) : les lignes portent l'auteur et le motif, donc
`sites_en_lecture` seulement ; `comptes.voir_stock_tous_sites` n'y ajoute rien
(H46). Un mouvement se lit par son site ; ceux d'un transfert se lisent aussi
par l'autre côté (envoi et réception, origine et destination). Le filtre `site`
garde les mouvements posés sur ce site ; un site demandé hors de la lecture (ou
inconnu, ou mal formé) lève `SiteNonAutorise` (403, T49 ; `commun.sites_lus`).
Période : `depuis` et `jusqua` compris, en jours du calendrier à Bamako (T23).
"""

from datetime import date

from django.db.models import Case, CharField, Count, F, Q, QuerySet, Sum, Value, When

from commandes.models import Annulation, LigneAnnulation
from stock.models import Mouvement, Nature, Operation

from .commun import debut, fin, numero_d_operation, sites_lus
from .export import Colonne

# Libellé français de la nature (« entrée »), calculé par la base : l'écran et le
# fichier lisent les mêmes lignes, sans retouche en Python.
NATURE_LIBELLE = Case(
    *[When(operation__nature=code, then=Value(libelle)) for code, libelle in Nature.choices],
    default=F("operation__nature"),
    output_field=CharField(),
)


def _mouvements_lisibles(utilisateur, site):
    sites = sites_lus(utilisateur, site)
    if site is not None:
        return Mouvement.objects.filter(site_id__in=sites)
    # L'autre côté d'un transfert (ADR 0009) : l'origine lit la ligne en transit de son
    # envoi (posée sur la destination) et la réception ; la destination lit l'envoi
    # (et la destination d'un retour à l'expéditeur, H33).
    transferts = Operation.objects.filter(
        Q(nature=Nature.ENVOI, transfert__site_destination__in=sites)
        | Q(nature=Nature.RECEPTION, reception__transfert__operation__site__in=sites)
        | Q(nature=Nature.RECEPTION, reception__transfert__site_destination__in=sites)
    ).values("pk")
    return Mouvement.objects.filter(
        Q(site_id__in=sites) | Q(operation__site_id__in=sites) | Q(operation__in=transferts)
    )


def journal_des_mouvements(
    utilisateur,
    *,
    site: int | None = None,
    article: int | None = None,
    nature: str | None = None,
    auteur: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
) -> QuerySet:
    """Chaque mouvement lisible, avec son opération, dans l'ordre (date réelle, id)."""
    mouvements = _mouvements_lisibles(utilisateur, site)
    if article is not None:
        mouvements = mouvements.filter(article_id=article)
    if nature is not None:
        mouvements = mouvements.filter(operation__nature=nature)
    if auteur is not None:
        mouvements = mouvements.filter(operation__auteur_id=auteur)
    if depuis is not None:
        mouvements = mouvements.filter(date_reelle__gte=debut(depuis))
    if jusqua is not None:
        mouvements = mouvements.filter(date_reelle__lt=fin(jusqua))
    return mouvements.order_by("date_reelle", "id").values(
        "date_reelle",
        "quantite",
        "en_transit",
        "site_id",
        "article_id",
        "operation_id",
        mouvement_id=F("id"),
        site_code=F("site__code"),
        site_nom=F("site__nom"),
        article_code=F("article__code"),
        article_nom=F("article__nom"),
        nature=F("operation__nature"),
        nature_libelle=NATURE_LIBELLE,
        numero=numero_d_operation("operation__nature", "operation_id"),
        auteur=F("operation__auteur__username"),
        date_saisie=F("operation__date_saisie"),
        motif=F("operation__motif"),
        reference=F("operation__reference"),
    )


def ruptures(
    utilisateur,
    *,
    site: int | None = None,
    article: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
) -> QuerySet:
    """Quantités annulées pour rupture (H43, B11), par magasin et par article ; les
    annulations de cause `client` ou `erreur` n'y entrent pas."""
    lignes = LigneAnnulation.objects.filter(
        annulation__cause=Annulation.Cause.RUPTURE,
        annulation__operation__site_id__in=sites_lus(utilisateur, site),
    )
    if article is not None:
        lignes = lignes.filter(ligne_commande__article_id=article)
    if depuis is not None:
        lignes = lignes.filter(annulation__operation__date_reelle__gte=debut(depuis))
    if jusqua is not None:
        lignes = lignes.filter(annulation__operation__date_reelle__lt=fin(jusqua))
    return (
        lignes.values(
            site_id=F("annulation__operation__site_id"),
            site_code=F("annulation__operation__site__code"),
            site_nom=F("annulation__operation__site__nom"),
            article_id=F("ligne_commande__article_id"),
            article_code=F("ligne_commande__article__code"),
            article_nom=F("ligne_commande__article__nom"),
        )
        .annotate(quantite=Sum("quantite"), annulations=Count("annulation", distinct=True))
        .order_by("site_code", "article_code")
    )


COLONNES_JOURNAL = [
    Colonne("date_reelle", "Date réelle", "date_heure"),
    Colonne("site_code", "Site", "texte", 10),
    Colonne("site_nom", "Nom du site"),
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("quantite", "Quantité", "quantite"),
    Colonne("en_transit", "En transit", "oui_non", 10),
    Colonne("nature_libelle", "Nature", "texte", 22),
    Colonne("numero", "Numéro", "texte", 12),
    Colonne("auteur", "Auteur", "texte", 16),
    Colonne("date_saisie", "Date de saisie", "date_heure"),
    Colonne("motif", "Motif", "texte", 40),
    Colonne("reference", "Référence", "texte", 20),
]

COLONNES_CORRECTIONS = [
    c for c in COLONNES_JOURNAL if c.cle not in ("en_transit", "nature_libelle")
]

COLONNES_RUPTURES = [
    Colonne("site_code", "Magasin", "texte", 10),
    Colonne("site_nom", "Nom du magasin"),
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("quantite", "Quantité annulée", "quantite", 16),
    Colonne("annulations", "Annulations", "entier", 12),
]
