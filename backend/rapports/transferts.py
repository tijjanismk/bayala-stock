"""Rapports des transferts (A-7) : marchandise en transit et écarts à la réception.

Une ligne par transfert et par article de l'envoi, d'une seule requête (`lignes_de_transfert`) :
- `transit` : envois sans réception ; sans période, tous (un envoi bloqué depuis longtemps
  doit paraître, T220) ; une période porte sur la date d'envoi ;
- `ecarts` : réceptions dont le reçu diffère de l'envoyé, retours à l'expéditeur compris
  (H33, H37) ; datés à la réception, 90 derniers jours sans période (T208, T220).

Périmètre (ADR 0009, T219) : la règle de lecture des transferts est `transferts_lisibles`
(`stock/requetes.py`) : l'origine et la destination lisent les mêmes lignes, un troisième
site rien, même avec `voir_stock_tous_sites` (T190). Un site demandé hors de la lecture
répond 403 (`commun.sites_lus`). Envoyé, reçu et écart se calculent ici en SQL, comme
`lignes_du_transfert` les calcule en Python pour un seul transfert (un test les compare) :
l'envoyé est le mouvement en transit de l'envoi, le reçu l'entrée hors transit de la
réception (zéro sans entrée, T95), l'écart leur différence. Rien ici n'écrit.
"""

from datetime import date
from decimal import Decimal

from django.db.models import (
    BooleanField,
    Case,
    DecimalField,
    ExpressionWrapper,
    F,
    OuterRef,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce

from metier.erreurs import RefusMetier
from stock.models import Mouvement, Nature
from stock.requetes import transferts_lisibles

from .commun import MESSAGE_PERIODE_INVERSEE, Periode, debut, fin, numero_d_operation, sites_lus
from .export import Colonne
from .tri import Sens, ordonner, ordre_de, par_code_et_nom, par_jour, sous_totaux

QUANTITE = DecimalField(max_digits=12, decimal_places=3)  # comme `stock_mouvement.quantite`
ZERO = Decimal("0.000")
RECEPTION = "operation__transfert__reception__operation"


def periode_du_transit(filtres: Periode) -> tuple[date | None, date | None]:
    """La période demandée, sans défaut (T220) ; inversée, `RefusMetier` (422)."""
    if filtres.depuis and filtres.jusqua and filtres.depuis > filtres.jusqua:
        raise RefusMetier(MESSAGE_PERIODE_INVERSEE)
    return filtres.depuis, filtres.jusqua


def lignes_de_transfert(utilisateur, *, site: int | None, article: int | None) -> QuerySet:
    """Chaque article de chaque envoi lisible, avec sa réception s'il y en a une."""
    if site is not None:
        sites_lus(utilisateur, site)  # 403 si le site n'est pas lisible
    recu = Mouvement.objects.filter(
        operation_id=OuterRef(RECEPTION),
        article_id=OuterRef("article_id"),
        en_transit=False,
    ).values("quantite")[:1]
    lignes = Mouvement.objects.filter(
        operation__nature=Nature.ENVOI,
        en_transit=True,
        operation__transfert__in=transferts_lisibles(utilisateur, site=site).values("pk"),
    )
    if article is not None:
        lignes = lignes.filter(article_id=article)
    return lignes.annotate(
        recu=Case(
            When(**{f"{RECEPTION}__isnull": True}, then=Value(None, output_field=QUANTITE)),
            default=Coalesce(Subquery(recu, output_field=QUANTITE), Value(ZERO, QUANTITE)),
            output_field=QUANTITE,
        ),
        ecart=ExpressionWrapper(F("quantite") - F("recu"), output_field=QUANTITE),
    )


def _valeurs(lignes: QuerySet) -> QuerySet:
    return lignes.values(
        "article_id",
        transfert_id=F("operation_id"),
        transfert_numero=numero_d_operation("operation__nature", "operation_id"),
        date_envoi=F("operation__date_reelle"),
        origine_id=F("operation__site_id"),
        origine_code=F("operation__site__code"),
        origine_nom=F("operation__site__nom"),
        destination_id=F("operation__transfert__site_destination_id"),
        destination_code=F("operation__transfert__site_destination__code"),
        destination_nom=F("operation__transfert__site_destination__nom"),
        article_code=F("article__code"),
        article_nom=F("article__nom"),
        envoye=F("quantite"),
        recu=F("recu"),
        ecart=F("ecart"),
        auteur_envoi=F("operation__auteur__username"),
        reference=F("operation__reference"),
        reception_id=F(RECEPTION),
        reception_numero=numero_d_operation(f"{RECEPTION}__nature", RECEPTION),
        date_reception=F(f"{RECEPTION}__date_reelle"),
        site_reception_code=F(f"{RECEPTION}__site__code"),
        retour_expediteur=Case(
            When(**{f"{RECEPTION}__site_id": F("operation__site_id")}, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
        auteur_reception=F(f"{RECEPTION}__auteur__username"),
        motif_reception=F(f"{RECEPTION}__motif"),
    )


def transit_filtre(
    utilisateur,
    *,
    site: int | None = None,
    article: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
) -> QuerySet:
    """Articles envoyés et pas encore reçus : la base du rapport et de ses sous-totaux."""
    lignes = lignes_de_transfert(utilisateur, site=site, article=article).filter(
        **{f"{RECEPTION}__isnull": True}
    )
    if depuis is not None:
        lignes = lignes.filter(operation__date_reelle__gte=debut(depuis))
    if jusqua is not None:
        lignes = lignes.filter(operation__date_reelle__lt=fin(jusqua))
    return lignes


def ecarts_filtres(
    utilisateur,
    *,
    site: int | None = None,
    article: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
) -> QuerySet:
    """Articles reçus pour une autre quantité que l'envoyé : la base du rapport et de ses
    sous-totaux."""
    lignes = lignes_de_transfert(utilisateur, site=site, article=article).filter(
        **{f"{RECEPTION}__isnull": False}
    )
    lignes = lignes.exclude(ecart=0)
    if depuis is not None:
        lignes = lignes.filter(**{f"{RECEPTION}__date_reelle__gte": debut(depuis)})
    if jusqua is not None:
        lignes = lignes.filter(**{f"{RECEPTION}__date_reelle__lt": fin(jusqua)})
    return lignes


def transit(
    utilisateur,
    *,
    tri: str | None = None,
    sens: Sens | None = None,
    groupe: str | None = None,
    **filtres,
) -> QuerySet:
    """Articles envoyés et pas encore reçus, du plus récent envoi au plus ancien, sauf `tri`
    ou `sens` (A-20 ; `sens=asc` redonne l'envoi le plus ancien d'abord, T220)."""
    lignes = _valeurs(transit_filtre(utilisateur, **filtres))
    return ordonner(lignes, ORDRE_TRANSIT, tri, sens, groupe)


def ecarts(
    utilisateur,
    *,
    tri: str | None = None,
    sens: Sens | None = None,
    groupe: str | None = None,
    **filtres,
) -> QuerySet:
    """Articles reçus pour moins que l'envoyé, de la réception la plus récente à la plus
    ancienne, sauf `tri` ou `sens` (H37, A-20)."""
    lignes = _valeurs(ecarts_filtres(utilisateur, **filtres))
    return ordonner(lignes, ORDRE_ECARTS, tri, sens, groupe)


def sous_totaux_du_transit(utilisateur, *, groupe: str, **filtres) -> list[dict]:
    """Lignes par groupe ; l'envoyé seulement par article (une seule unité)."""
    return sous_totaux(
        transit_filtre(utilisateur, **filtres),
        ORDRE_TRANSIT,
        groupe,
        sommes={"envoye": Sum("quantite")},
    )


def sous_totaux_des_ecarts(utilisateur, *, groupe: str, **filtres) -> list[dict]:
    """Lignes par groupe ; envoyé, reçu et écart seulement par article."""
    return sous_totaux(
        ecarts_filtres(utilisateur, **filtres),
        ORDRE_ECARTS,
        groupe,
        sommes={"envoye": Sum("quantite"), "recu": Sum("recu"), "ecart": Sum("ecart")},
    )


COLONNES_TRANSIT = [
    Colonne("transfert_numero", "Numéro", "texte", 12),
    Colonne("date_envoi", "Date d'envoi", "date_heure"),
    Colonne("origine_code", "Origine", "texte", 10),
    Colonne("origine_nom", "Nom de l'origine"),
    Colonne("destination_code", "Destination", "texte", 12),
    Colonne("destination_nom", "Nom de la destination"),
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("envoye", "Envoyé", "quantite"),
    Colonne("auteur_envoi", "Auteur de l'envoi", "texte", 16),
    Colonne("reference", "Référence", "texte", 20),
]

COLONNES_ECARTS = [
    *COLONNES_TRANSIT[:9],
    Colonne("recu", "Reçu", "quantite"),
    Colonne("ecart", "Écart", "quantite"),
    Colonne("reception_numero", "Réception", "texte", 12),
    Colonne("date_reception", "Date de réception", "date_heure"),
    Colonne("site_reception_code", "Reçu par", "texte", 10),
    Colonne("retour_expediteur", "Retour à l'expéditeur", "oui_non", 12),
    Colonne("auteur_reception", "Auteur de la réception", "texte", 16),
    Colonne("motif_reception", "Motif", "texte", 40),
]

# Tri et regroupements (A-20) : les colonnes permises sont celles du fichier.

_GROUPES_COMMUNS = {
    "origine": par_code_et_nom("operation__site__code", "operation__site__nom"),
    "destination": par_code_et_nom(
        "operation__transfert__site_destination__code",
        "operation__transfert__site_destination__nom",
    ),
    "article": par_code_et_nom("article__code", "article__nom", additionne=True),
}
_DEPART = ("transfert_id", "article_code")

ORDRE_TRANSIT = ordre_de(
    COLONNES_TRANSIT,
    defaut="date_envoi",
    sens="desc",
    depart=("date_envoi", *_DEPART),
    champs={"transfert_numero": ("transfert_id",)},
    groupes={"jour": par_jour("operation__date_reelle"), **_GROUPES_COMMUNS},
)
ORDRE_ECARTS = ordre_de(
    COLONNES_ECARTS,
    defaut="date_reception",
    sens="desc",
    depart=("date_reception", *_DEPART),
    champs={"transfert_numero": ("transfert_id",), "reception_numero": ("reception_id",)},
    groupes={"jour": par_jour(f"{RECEPTION}__date_reelle"), **_GROUPES_COMMUNS},
)
