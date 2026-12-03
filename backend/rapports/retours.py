"""Liste des retours (A-29 ; porteur, 2026-12-03 : « dans retours on doit voir la liste des
retours et des trie complete date client et ajoute les necessaires »).

Une ligne par retour, jamais par article : date réelle, numéro, client, commande, livraison,
site où la marchandise revient, nombre d'articles, quantité rendue, cause, motif, auteur,
date de saisie, état du document. La même requête sert l'écran et le fichier
(`rapports/export.py`) ; rien ici n'écrit.

- Périmètre (ADR 0009, 0016, T990) : les retours des commandes des magasins lus, comme
  `GET /commandes/{id}/livraisons` et le rapport des commandes ; un retour remis à un entrepôt
  du magasin s'y lit donc par le magasin. Qui ne lit que l'entrepôt ne lit pas la commande ni
  son client (T892) : il ne voit pas ses retours ici.
- Filtres : période sur la date réelle (sans période, les 90 derniers jours, T189) ; `site`,
  le site où la marchandise revient, s'il est lu (sinon 403, `commun.sites_lus`) ; `magasin`,
  le magasin et ses entrepôts (comme le journal, A-27 ; T991) ; client ; commande (un morceau
  de son numéro, T993) ; article (un retour qui le porte) ; cause ; auteur.
- Document remplacé (ADR 0020, T992) : le retour remplacé reste une ligne, marquée
  « remplacé », avec son remplaçant ; le corrigé dit ce qu'il remplace ; la contre-passation
  n'est pas un retour (nature `contre_passation`, sans `Retour`) et n'apparaît jamais.
- Quantité rendue : la somme des lignes du retour, telle que le document la dit, remplacé ou
  non ; aucun total ni sous-total (T994).
- Du client, le nom et le quartier seulement, jamais le téléphone (T215).
"""

from datetime import date
from decimal import Decimal

from django.db.models import (
    Case,
    CharField,
    Count,
    DecimalField,
    Exists,
    F,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Cast, Coalesce

from commandes.models import LigneRetour, Retour
from comptes.perimetre import sites_en_lecture
from referentiels.models import Site

from .commun import (
    debut,
    fin,
    numero_d_operation,
    numero_de_commande,
    sites_du_magasin,
    sites_lus,
)
from .export import Colonne
from .tri import Sens, ordonner, ordre_de

SOMME = DecimalField(max_digits=20, decimal_places=3)  # une somme de lignes dépasse (12,3)
REMPLACE = "remplacé"  # en mots, comme le journal (ADR 0020, ADR 0021)

# Libellé de la cause (« rendu par le client »), calculé par la base : l'écran et le fichier
# lisent les mêmes lignes.
CAUSE_LIBELLE = Case(
    *[When(cause=code, then=Value(libelle)) for code, libelle in Retour.Cause.choices],
    default=F("cause"),
    output_field=CharField(),
)
DOCUMENT_ETAT = Case(
    When(operation__remplacee_par__isnull=False, then=Value(REMPLACE)),
    default=Value(None),
    output_field=CharField(),
)

# Les lignes d'un retour, lues par des sous-requêtes : une jointure multiplierait les retours.
_LIGNES = LigneRetour.objects.filter(retour=OuterRef("pk")).order_by().values("retour")
ARTICLES = Coalesce(
    Subquery(
        _LIGNES.annotate(n=Count("ligne_livraison__ligne_commande__article", distinct=True)).values(
            "n"
        ),
        output_field=IntegerField(),
    ),
    Value(0),
)
QUANTITE_RENDUE = Coalesce(
    Subquery(_LIGNES.annotate(q=Cast(Sum("quantite"), SOMME)).values("q"), output_field=SOMME),
    Value(Decimal("0.000")),
    output_field=SOMME,
)


def retours_filtres(
    utilisateur,
    *,
    site: int | None = None,
    magasin: int | None = None,
    client: int | None = None,
    commande: str | None = None,
    article: int | None = None,
    cause: str | None = None,
    auteur: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
) -> QuerySet:
    """Les retours lisibles, filtrés : la base de la liste."""
    retours = Retour.objects.filter(livraison__commande__magasin__in=sites_en_lecture(utilisateur))
    if site is not None:
        retours = retours.filter(operation__site_id__in=sites_lus(utilisateur, site))
    if magasin is not None:
        # Le magasin est jugé comme au journal (lu, sinon 403 ; un magasin, sinon 422) ; ses
        # entrepôts comptent tous, lus ou non : le retour d'une commande lue se lit (ADR 0016).
        sites_du_magasin(utilisateur, magasin)
        retours = retours.filter(
            Q(operation__site_id=magasin)
            | Q(operation__site__magasin_id=magasin, operation__site__nature=Site.Nature.DEPOT)
        )
    if client is not None:
        retours = retours.filter(livraison__commande__client_id=client)
    if commande is not None and commande.strip():
        retours = retours.alias(
            numero_de_la_commande=numero_de_commande("livraison__commande_id")
        ).filter(numero_de_la_commande__icontains=commande.strip())
    if article is not None:
        porte_l_article = LigneRetour.objects.filter(
            retour=OuterRef("pk"), ligne_livraison__ligne_commande__article_id=article
        )
        retours = retours.filter(Exists(porte_l_article))
    if cause is not None:
        retours = retours.filter(cause=cause)
    if auteur is not None:
        retours = retours.filter(operation__auteur_id=auteur)
    if depuis is not None:
        retours = retours.filter(operation__date_reelle__gte=debut(depuis))
    if jusqua is not None:
        retours = retours.filter(operation__date_reelle__lt=fin(jusqua))
    return retours


def liste_des_retours(
    utilisateur, *, tri: str | None = None, sens: Sens | None = None, **filtres
) -> QuerySet:
    """Une ligne par retour lisible, du plus récent au plus ancien, sauf `tri` ou `sens`
    (A-20, `rapports/tri.py`)."""
    lignes = retours_filtres(utilisateur, **filtres).values(
        "operation_id",
        "livraison_id",
        "cause",
        date_reelle=F("operation__date_reelle"),
        numero=numero_d_operation("operation__nature", "operation_id"),
        client_id=F("livraison__commande__client_id"),
        client_nom=F("livraison__commande__client__nom"),
        client_quartier=F("livraison__commande__client__quartier"),
        commande_id=F("livraison__commande_id"),
        commande_numero=numero_de_commande("livraison__commande_id"),
        livraison_numero=numero_d_operation("livraison__operation__nature", "livraison_id"),
        site_id=F("operation__site_id"),
        site_code=F("operation__site__code"),
        site_nom=F("operation__site__nom"),
        articles=ARTICLES,
        quantite=QUANTITE_RENDUE,
        cause_libelle=CAUSE_LIBELLE,
        motif=F("operation__motif"),
        auteur=F("operation__auteur__username"),
        date_saisie=F("operation__date_saisie"),
        document_etat=DOCUMENT_ETAT,
        remplacant_operation_id=F("operation__remplacee_par__id"),
        remplacant_numero=numero_d_operation(
            "operation__remplacee_par__nature", "operation__remplacee_par__id"
        ),
        remplace_operation_id=F("operation__remplace_id"),
        remplace_numero=numero_d_operation("operation__remplace__nature", "operation__remplace_id"),
    )
    return ordonner(lignes, ORDRE_RETOURS, tri, sens)


COLONNES_RETOURS = [
    Colonne("date_reelle", "Date réelle", "date_heure"),
    Colonne("numero", "Numéro", "texte", 12),
    Colonne("client_nom", "Client", "texte", 28),
    Colonne("client_quartier", "Quartier", "texte", 18),
    Colonne("commande_numero", "Commande", "texte", 12),
    Colonne("livraison_numero", "Livraison", "texte", 12),
    Colonne("site_code", "Site", "texte", 10),
    Colonne("site_nom", "Nom du site"),
    Colonne("articles", "Articles", "entier", 10),
    Colonne("quantite", "Quantité rendue", "quantite", 16),
    Colonne("cause_libelle", "Cause", "texte", 28),
    Colonne("motif", "Motif", "texte", 40),
    Colonne("auteur", "Auteur", "texte", 16),
    Colonne("date_saisie", "Date de saisie", "date_heure"),
    Colonne("document_etat", "État du document", "texte", 16),
    Colonne("remplacant_numero", "Remplacé par", "texte", 14),
    Colonne("remplace_numero", "Remplace", "texte", 12),
]

# Tri (A-20) : toute colonne du fichier ; un numéro se trie par sa clé, pas comme un texte
# (« RET-10 » après « RET-9 ») ; les colonnes qui peuvent être vides le sont en dernier.
ORDRE_RETOURS = ordre_de(
    COLONNES_RETOURS,
    defaut="date_reelle",
    sens="desc",
    depart=("date_reelle", "operation_id"),
    champs={
        "numero": ("operation_id",),
        "commande_numero": ("commande_id",),
        "livraison_numero": ("livraison_id",),
        "remplacant_numero": ("remplacant_operation_id",),
        "remplace_numero": ("remplace_operation_id",),
    },
    vides=("document_etat", "remplacant_numero", "remplace_numero"),
)
