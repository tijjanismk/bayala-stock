"""Rapports des commandes et des clients (A-6) : commandes et reste à livrer, rapport
d'un client, rapport global des clients.

Chaque requête rend un `QuerySet` de dictionnaires typés, la même pour l'écran et pour
le fichier (`rapports/export.py`) ; les totaux sont des sommes de la base
(`values(...).annotate(Sum(...))`), donc `paginer` les compte. Rien ici n'écrit.

Cumuls d'une ligne de commande : les sous-requêtes de `commandes/services.py` (une par
cumul, jamais deux `Sum` sur deux relations inverses dans un même `annotate`).
- livré : livré moins repris pour erreur (B12, H42) ; une reprise n'est pas un retour ;
- retourné : retours de cause `client` seulement ;
- site de la ligne : où la commande promet de la prendre (ADR 0022, A-19) ; sites de
  livraison : codes des sites d'où la ligne est sortie (ADR 0015, A-13), qui peuvent
  différer (superutilisateur, motif) ; les rapports d'un client et des clients somment les
  lignes d'un même article sur tous les sites ;
- reste : commandé − livré − annulé, soit commandé − livré brut − annulé + repris (consigne
  « Gestes », la même formule que `restes_a_livrer`, comparée par un test).
Période (T212) : la date réelle de la commande, jours compris à Bamako ; ses gestes
comptent jusqu'à aujourd'hui, si bien que le reste de chaque ligne est vrai.
Périmètre (ADR 0002, 0009) : les commandes des magasins lus (`commun.sites_lus`) ; un
client commun à plusieurs magasins (H26) n'apporte que ses commandes lisibles. Du client,
le nom et le quartier, jamais le téléphone (T215).
"""

from datetime import date

from django.db.models import (
    CharField,
    Count,
    DecimalField,
    F,
    Max,
    OuterRef,
    Q,
    QuerySet,
    StringAgg,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Cast, Coalesce

from commandes.models import LigneCommande, LigneLivraison, LigneRetour, Retour
from commandes.services import (
    _annule_par_ligne,
    _livre_par_ligne,
    _repris_par_ligne,
    _somme_par_ligne,
)
from stock.models import QUANTITE

from .commun import debut, fin, numero_de_commande, sites_lus
from .export import Colonne
from .tri import Groupe, Sens, ordonner, ordre_de, par_code_et_nom, par_jour, sous_totaux

QUANTITES = ["commandee", "livre", "annule", "retourne", "reste"]


SOMME = {"max_digits": 20, "decimal_places": 3}  # une somme de lignes dépasse numeric(12,3)


def _quantite(expression, precision=QUANTITE) -> Cast:
    """En `numeric` à trois décimales : un cumul nul se lit « 0.000 », comme une quantité."""
    return Cast(expression, DecimalField(**precision))


def _somme(champ: str) -> Cast:
    """Somme des lignes d'un groupe, sans débordement (un 500 sinon)."""
    return _quantite(Sum(champ), SOMME)


def lignes_lisibles(
    utilisateur,
    *,
    site: int | None = None,
    client: int | None = None,
    article: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
) -> QuerySet:
    """Les lignes de commande lisibles, filtrées, avec leurs cumuls (`QUANTITES`)."""
    lignes = LigneCommande.objects.filter(commande__magasin_id__in=sites_lus(utilisateur, site))
    if client is not None:
        lignes = lignes.filter(commande__client_id=client)
    if article is not None:
        lignes = lignes.filter(article_id=article)
    if depuis is not None:
        lignes = lignes.filter(commande__date_reelle__gte=debut(depuis))
    if jusqua is not None:
        lignes = lignes.filter(commande__date_reelle__lt=fin(jusqua))
    retourne = _somme_par_ligne(
        LigneRetour, "ligne_livraison__ligne_commande", retour__cause=Retour.Cause.CLIENT
    )
    return lignes.annotate(
        livre_brut=_livre_par_ligne(),
        repris=_repris_par_ligne(),
        annule=_quantite(_annule_par_ligne()),
        retourne=_quantite(retourne),
    ).annotate(
        livre=_quantite(F("livre_brut") - F("repris")),
        reste=_quantite(F("quantite") - F("livre_brut") + F("repris") - F("annule")),
    )


def commandes_filtrees(
    utilisateur,
    *,
    site: int | None = None,
    client: int | None = None,
    article: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
    etat: str = "toutes",
) -> QuerySet:
    """Les lignes de commande lisibles, filtrées, avec leurs cumuls : la base du rapport et
    de ses sous-totaux."""
    lignes = lignes_lisibles(
        utilisateur, site=site, client=client, article=article, depuis=depuis, jusqua=jusqua
    )
    if etat == "ouvertes":
        lignes = lignes.filter(commande__soldee_le__isnull=True)
    elif etat == "soldees":
        lignes = lignes.filter(commande__soldee_le__isnull=False)
    return lignes


def commandes_et_restes(
    utilisateur,
    *,
    tri: str | None = None,
    sens: Sens | None = None,
    groupe: str | None = None,
    **filtres,
) -> QuerySet:
    """Une ligne par ligne de commande, de la plus récente commande à la plus ancienne,
    sauf `tri` ou `sens` (A-20, `rapports/tri.py`)."""
    lignes = commandes_filtrees(utilisateur, **filtres).values(
        "commande_id",
        "article_id",
        "site_id",
        "livre",
        "annule",
        "retourne",
        "reste",
        site_code=F("site__code"),
        site_nom=F("site__nom"),
        commande_numero=numero_de_commande("commande_id"),
        commande_reference=F("commande__reference"),
        date_reelle=F("commande__date_reelle"),
        magasin_id=F("commande__magasin_id"),
        magasin_code=F("commande__magasin__code"),
        magasin_nom=F("commande__magasin__nom"),
        client_id=F("commande__client_id"),
        client_nom=F("commande__client__nom"),
        client_quartier=F("commande__client__quartier"),
        article_code=F("article__code"),
        article_nom=F("article__nom"),
        unite=F("article__unite"),
        commandee=F("quantite"),
        soldee=Q(commande__soldee_le__isnull=False),
        sites_livraison=Coalesce(_sites_de_livraison(), Value("")),
    )
    return ordonner(lignes, ORDRE_COMMANDES, tri, sens, groupe)


def sous_totaux_des_commandes(utilisateur, *, groupe: str, **filtres) -> list[dict]:
    """Une ligne par groupe sur tout le jeu filtré : lignes et commandes toujours ; les
    cinq quantités seulement par article (une seule unité)."""
    return sous_totaux(
        commandes_filtrees(utilisateur, **filtres),
        ORDRE_COMMANDES,
        groupe,
        sommes={
            "commandee": _somme("quantite"),
            "livre": _somme("livre"),
            "annule": _somme("annule"),
            "retourne": _somme("retourne"),
            "reste": _somme("reste"),
        },
        commandes=Count("commande_id", distinct=True),
    )


def _sites_de_livraison() -> Subquery:
    """Codes des sites d'où la ligne a été livrée, « MAG1, DEP1 » (ADR 0015, A-13) : une
    sous-requête corrélée, pour ne pas multiplier les lignes des cumuls. Livraisons vivantes
    seulement : une livraison remplacée n'a plus rien livré (ADR 0020, T626)."""
    codes = (
        LigneLivraison.objects.filter(
            ligne_commande=OuterRef("pk"), livraison__operation__remplacee_par__isnull=True
        )
        .values("ligne_commande")
        .annotate(
            codes=StringAgg(
                "livraison__operation__site__code",
                Value(", "),
                distinct=True,
                order_by="livraison__operation__site__code",
            )
        )
        .values("codes")
    )
    return Subquery(codes, output_field=CharField())


def rapport_client(
    utilisateur,
    client: int,
    *,
    site: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
    tri: str | None = None,
    sens: Sens | None = None,
) -> QuerySet:
    """Les commandes d'un client sur la période, totalisées par magasin et par article :
    un client commun à deux magasins a un seul rapport, avec les deux (H26)."""
    lignes = lignes_lisibles(utilisateur, site=site, client=client, depuis=depuis, jusqua=jusqua)
    regroupees = lignes.values(
        "article_id",
        magasin_id=F("commande__magasin_id"),
        magasin_code=F("commande__magasin__code"),
        magasin_nom=F("commande__magasin__nom"),
        article_code=F("article__code"),
        article_nom=F("article__nom"),
        unite=F("article__unite"),
    ).annotate(
        commandee=_somme("quantite"),
        livre=_somme("livre"),
        annule=_somme("annule"),
        retourne=_somme("retourne"),
        reste=_somme("reste"),
        commandes=Count("commande_id", distinct=True),
    )
    return ordonner(regroupees, ORDRE_CLIENT, tri, sens)


def rapport_clients(
    utilisateur,
    *,
    site: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
    tri: str | None = None,
    sens: Sens | None = None,
) -> QuerySet:
    """Une ligne par client qui a commandé sur la période, dans les magasins lus, avec la
    liste de ces magasins (H26, T214). Sans quantité : des articles d'unités différentes
    ne s'additionnent pas."""
    lignes = lignes_lisibles(utilisateur, site=site, depuis=depuis, jusqua=jusqua)
    regroupees = lignes.values(
        client_id=F("commande__client_id"),
        client_nom=F("commande__client__nom"),
        client_quartier=F("commande__client__quartier"),
    ).annotate(
        magasins=StringAgg(
            "commande__magasin__code",
            Value(", "),
            distinct=True,
            order_by="commande__magasin__code",
        ),
        commandes=Count("commande_id", distinct=True),
        commandes_ouvertes=Count(
            "commande_id", distinct=True, filter=Q(commande__soldee_le__isnull=True)
        ),
        lignes_a_livrer=Count("id", filter=Q(reste__gt=0)),
        derniere_commande=Max("commande__date_reelle"),
    )
    return ordonner(regroupees, ORDRE_CLIENTS, tri, sens)


COLONNES_QUANTITES = [
    Colonne("commandee", "Commandé", "quantite"),
    Colonne("livre", "Livré", "quantite"),
    Colonne("annule", "Annulé", "quantite"),
    Colonne("retourne", "Retourné", "quantite"),
    Colonne("reste", "Reste à livrer", "quantite", 16),
]

COLONNES_COMMANDES = [
    Colonne("date_reelle", "Date de la commande", "date_heure", 19),
    Colonne("commande_numero", "Numéro", "texte", 12),
    Colonne("commande_reference", "Référence", "texte", 20),
    Colonne("magasin_code", "Magasin", "texte", 10),
    Colonne("client_nom", "Client", "texte", 28),
    Colonne("client_quartier", "Quartier", "texte", 18),
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("unite", "Unité", "texte", 10),
    Colonne("site_code", "Site de la ligne", "texte", 16),
    *COLONNES_QUANTITES,
    Colonne("sites_livraison", "Livré depuis", "texte", 16),
    Colonne("soldee", "Terminée", "oui_non", 8),
]

COLONNES_CLIENT = [
    Colonne("magasin_code", "Magasin", "texte", 10),
    Colonne("magasin_nom", "Nom du magasin"),
    Colonne("article_code", "Article", "texte", 12),
    Colonne("article_nom", "Nom de l'article", "texte", 30),
    Colonne("unite", "Unité", "texte", 10),
    *COLONNES_QUANTITES,
    Colonne("commandes", "Commandes", "entier", 12),
]

COLONNES_CLIENTS = [
    Colonne("client_nom", "Client", "texte", 28),
    Colonne("client_quartier", "Quartier", "texte", 18),
    Colonne("magasins", "Magasins", "texte", 20),
    Colonne("commandes", "Commandes", "entier", 12),
    Colonne("commandes_ouvertes", "Commandes ouvertes", "entier", 18),
    Colonne("lignes_a_livrer", "Lignes à livrer", "entier", 15),
    Colonne("derniere_commande", "Dernière commande", "date_heure", 19),
]

# Tri et regroupements (A-20) : les colonnes permises sont celles du fichier.

ORDRE_COMMANDES = ordre_de(
    COLONNES_COMMANDES,
    defaut="date_reelle",
    sens="desc",
    depart=("date_reelle", "commande_id", "id"),
    champs={"commande_numero": ("commande_id",)},
    vides=("commande_reference",),
    groupes={
        "jour": par_jour("commande__date_reelle"),
        "magasin": par_code_et_nom("commande__magasin__code", "commande__magasin__nom"),
        "client": Groupe(F("commande__client_id"), F("commande__client__nom")),
        "article": par_code_et_nom("article__code", "article__nom", additionne=True),
    },
)
ORDRE_CLIENT = ordre_de(
    COLONNES_CLIENT,
    defaut="magasin_code",
    sens="asc",
    depart=("magasin_code", "article_code"),
)
ORDRE_CLIENTS = ordre_de(
    COLONNES_CLIENTS, defaut="client_nom", sens="asc", depart=("client_nom", "client_id")
)
