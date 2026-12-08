"""Rapport du journal d'audit (A-7 ; ADR 0005) : qui, quand, quelle ligne, avant, après.

Ouvert par le droit `audit.voir_journal_audit`, sans site : qui a le droit lit les lignes
de tous les sites (T221). Filtres : table suivie, objet, auteur, période sur `quand`
(90 derniers jours sans période, T208). Les plus récentes d'abord.

Instantanés (T222) : objets JSON pour l'écran (`avant_lisible`, `apres_lisible` : le modèle
a déjà `avant` et `apres`), texte JSON écrit par la base pour Excel.
Le déclencheur retire déjà le hachage du mot de passe ; la requête retire encore la clé
`password`, au cas où. `mot_de_passe_modifie` dit qu'il a changé, sans rien en montrer.
Données personnelles : les instantanés des clients portent nom, téléphone et quartier,
ceux des comptes l'identifiant, le nom, l'adresse électronique et les drapeaux de droits.
"""

from datetime import date

from django.db.models import (
    BigIntegerField,
    Case,
    CharField,
    F,
    Func,
    JSONField,
    OuterRef,
    QuerySet,
    Subquery,
    TextField,
    Value,
    When,
)
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, Coalesce, Concat, NullIf, Trim

from audit.models import Action, DecodeurDecimal, JournalAudit
from comptes.models import Utilisateur

from .commun import debut, fin
from .export import Colonne
from .tri import Sens, ordonner, ordre_de

# Tables suivies (ADR 0005, `docs/schema-donnees.md`) et leur nom pour l'écran.
TABLES = {
    "referentiels_site": "sites",
    "referentiels_article": "articles",
    "referentiels_client": "clients",
    "referentiels_unite": "unités",  # M-16 (ADR 0017)
    "comptes_utilisateur": "comptes",
    "comptes_utilisateur_groups": "groupes d'un compte",
    "comptes_utilisateur_user_permissions": "droits d'un compte",
    "auth_group": "groupes",
    "auth_group_permissions": "droits d'un groupe",
    "auth_permission": "droits",
    "comptes_siteautorise": "sites autorisés",
    "commandes_commande": "commandes",
    "commandes_lignecommande": "lignes de commande",
    "stock_deplacement": "déplacements",  # M-23 (ADR 0024)
    "stock_lignedeplacement": "lignes de déplacement",
    "stock_inventaire": "inventaires",  # M-24 (ADR 0025)
    "stock_ligneinventaire": "lignes d'inventaire",
}
SANS_AUTEUR = "hors application (console, migration)"  # ADR 0005
TABLES_LIEES_A_UN_COMPTE = (
    "comptes_utilisateur_groups",
    "comptes_utilisateur_user_permissions",
    "comptes_siteautorise",
)

TABLE_LIBELLE = Case(
    *[When(table_suivie=table, then=Value(libelle)) for table, libelle in TABLES.items()],
    default=F("table_suivie"),
    output_field=CharField(),
)
ACTION_LIBELLE = Case(
    *[When(action=code, then=Value(libelle)) for code, libelle in Action.choices],
    default=F("action"),
    output_field=CharField(),
)


class SansMotDePasse(Func):
    """`instantane - 'password'` : l'instantané sans la clé du hachage (T222)."""

    template = "(%(expressions)s)"
    arg_joiner = " - "
    output_field = JSONField(decoder=DecodeurDecimal)

    def __init__(self, champ: str):
        super().__init__(F(champ), Cast(Value("password"), TextField()))


def nom_lisible(prenom, nom, identifiant):
    nom_complet = Trim(Concat(prenom, Value(" "), nom, output_field=CharField()))
    return Coalesce(NullIf(nom_complet, Value("")), identifiant, output_field=CharField())


def compte_concerne():
    # Après pour une attribution, avant pour un retrait ou la suppression d'un compte.
    instantane = Coalesce("apres", "avant")
    compte_actuel = (
        Utilisateur.objects.filter(pk=OuterRef("compte_id"))
        .order_by()
        .annotate(nom_lisible=nom_lisible(F("first_name"), F("last_name"), F("username")))
        .values("nom_lisible")
    )
    return Case(
        When(
            table_suivie="comptes_utilisateur",
            then=nom_lisible(
                KeyTextTransform("first_name", instantane),
                KeyTextTransform("last_name", instantane),
                KeyTextTransform("username", instantane),
            ),
        ),
        When(table_suivie__in=TABLES_LIEES_A_UN_COMPTE, then=Subquery(compte_actuel)),
        output_field=CharField(),
    )


def journal_d_audit(
    *,
    table: str | None = None,
    objet: int | None = None,
    auteur: int | None = None,
    depuis: date | None = None,
    jusqua: date | None = None,
    tri: str | None = None,
    sens: Sens | None = None,
) -> QuerySet:
    """Les lignes du journal, filtrées, des plus récentes aux plus anciennes sauf `tri` ou
    `sens` (A-20) ; aucun site : la porte est le droit."""
    lignes = JournalAudit.objects.all()
    if table is not None:
        lignes = lignes.filter(table_suivie=table)
    if objet is not None:
        lignes = lignes.filter(objet_id=objet)
    if auteur is not None:
        lignes = lignes.filter(auteur_id=auteur)
    if depuis is not None:
        lignes = lignes.filter(quand__gte=debut(depuis))
    if jusqua is not None:
        lignes = lignes.filter(quand__lt=fin(jusqua))
    valeurs = (
        lignes.alias(
            compte_id=Cast(
                KeyTextTransform("utilisateur_id", Coalesce("apres", "avant")), BigIntegerField()
            )
        )
        .annotate(avant_lisible=SansMotDePasse("avant"), apres_lisible=SansMotDePasse("apres"))
        .values(
            "id",
            "quand",
            "table_suivie",
            "objet_id",
            "action",
            "auteur_id",
            "avant_lisible",
            "apres_lisible",
            table_libelle=TABLE_LIBELLE,
            action_libelle=ACTION_LIBELLE,
            auteur_nom=Coalesce(F("auteur__username"), Value(SANS_AUTEUR)),
            compte_nom=compte_concerne(),
            avant_texte=Cast("avant_lisible", TextField()),
            apres_texte=Cast("apres_lisible", TextField()),
        )
    )
    return ordonner(valeurs, ORDRE_AUDIT, tri, sens)


COLONNES_AUDIT = [
    Colonne("quand", "Quand", "date_heure"),
    Colonne("table_libelle", "Table", "texte", 20),
    Colonne("objet_id", "Objet", "entier"),
    Colonne("action_libelle", "Action", "texte", 14),
    Colonne("auteur_nom", "Auteur", "texte", 20),
    Colonne("avant_texte", "Avant", "texte", 60),
    Colonne("apres_texte", "Après", "texte", 60),
]

# Tri (A-20) : les colonnes du fichier, sauf les instantanés (un texte JSON ne se compare pas) ;
# pas de regroupement, il n'y a rien à additionner.
ORDRE_AUDIT = ordre_de(
    COLONNES_AUDIT,
    defaut="quand",
    sens="desc",
    depart=("quand", "id"),
    exclues=("avant_texte", "apres_texte"),
)
