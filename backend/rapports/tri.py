"""Tri et regroupement des rapports (A-20 ; porteur, 2026-11-30 : « un trie et des groupement
aussi dans les cas possible de recent a ancien » ; T700 à T704).

Un rapport déclare un `Ordre` : les colonnes permises (celles de son fichier Excel) et les
champs qui les ordonnent, la colonne et le sens par défaut, les champs qui départagent, et
ses regroupements. Les routes en tirent des `Literal` (une valeur inconnue : 422) et
appellent deux fonctions sur la même base filtrée :
- `ordonner` : les lignes, regroupées d'abord s'il y a un `groupe`, puis triées ;
- `sous_totaux` : une ligne par groupe sur tout le jeu filtré (jamais sur la seule page).

Règles (T700, T701) :
- `tri=<colonne>&sens=asc|desc` ; sans `tri`, la colonne par défaut du rapport (les rapports
  datés : la date, du plus récent au plus ancien) ; `sens` seul renverse la colonne par
  défaut ; une autre colonne sans `sens` est croissante ;
- ce que `tri` ne départage pas se départage par `depart` (la date, puis l'identifiant),
  dans le même sens : l'ordre est total, une page suivante ne répète ni n'oublie une ligne ;
- les valeurs vides d'une colonne qui peut en avoir (`vides`) viennent en dernier, dans les
  deux sens (PostgreSQL les mettrait d'abord en décroissant) ;
- `jour` se coupe à minuit de Bamako (T23), jamais en UTC ;
- `groupe` : les lignes sont rangées par groupe, puis par `tri` ; les groupes viennent dans
  l'ordre du regroupement (jour : le plus récent d'abord ; sinon par libellé, qui commence
  par le code). Chaque ligne porte `groupe` (clé stable) et `groupe_libelle`.
Sous-totaux (T702) : le nombre de lignes toujours ; les quantités seulement par article,
car des articles d'unités différentes ne s'additionnent pas (T214).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from django.db.models import CharField, Count, F, QuerySet, Value
from django.db.models.expressions import Expression
from django.db.models.functions import Cast, Concat, TruncDate
from ninja import Schema

from config.pagination import Page
from metier.dates import FUSEAU
from metier.erreurs import RefusMetier

from .export import Colonne

Sens = Literal["asc", "desc"]


@dataclass(frozen=True)
class Groupe:
    """Un regroupement : la clé stable, le libellé affiché, l'ordre des groupes, et si les
    quantités s'additionnent (un seul article : une seule unité)."""

    cle: Expression
    libelle: Expression
    descendant: bool = False
    additionne: bool = False


@dataclass(frozen=True)
class Ordre:
    colonnes: Mapping[str, tuple[str, ...]]  # colonne permise -> champs qui l'ordonnent
    defaut: str
    sens: Sens
    depart: tuple[str, ...]
    groupes: Mapping[str, Groupe] = field(default_factory=dict)
    vides: frozenset[str] = frozenset()  # colonnes permises qui peuvent être nulles


class Groupee(Schema):
    """Les deux champs qu'une ligne porte quand le rapport est regroupé (A-20)."""

    groupe: str | None = None  # clé stable du groupe : « 2026-11-30 », « RIZ »
    groupe_libelle: str | None = None


class SousTotal(Schema):
    groupe: str
    libelle: str
    lignes: int
    commandes: int | None = None  # commandes distinctes, pour le rapport des commandes
    quantites: dict[str, str] | None = None  # par colonne ; seulement par article


class PageReglee(Page):
    """Ce que toute page de rapport rend en plus de ses lignes : le tri appliqué, défauts
    compris, et, si regroupé, les sous-totaux de tout le jeu filtré. Champs facultatifs :
    un écran d'avant A-20 les ignore."""

    tri: str | None = None
    sens: Sens | None = None
    groupe: str | None = None
    sous_totaux: list[SousTotal] | None = None


def ordre_de(
    colonnes: Sequence[Colonne],
    *,
    defaut: str,
    sens: Sens,
    depart: Sequence[str],
    champs: Mapping[str, tuple[str, ...]] | None = None,
    exclues: Sequence[str] = (),
    groupes: Mapping[str, Groupe] | None = None,
    vides: Sequence[str] = (),
) -> Ordre:
    """Les colonnes permises sont celles du fichier, moins `exclues` ; `champs` dit par quoi
    ordonner celles qui ne s'ordonnent pas par leur propre clé (un numéro « COR-10 » se
    trie par son identifiant, pas comme un texte)."""
    champs = champs or {}
    permises = {c.cle: champs.get(c.cle, (c.cle,)) for c in colonnes if c.cle not in exclues}
    return Ordre(permises, defaut, sens, tuple(depart), groupes or {}, frozenset(vides))


def sens_effectif(ordre: Ordre, tri: str | None, sens: Sens | None) -> Sens:
    if sens is not None:
        return sens
    return ordre.sens if tri in (None, ordre.defaut) else "asc"


def reglage(ordre: Ordre, tri: str | None, sens: Sens | None, groupe: str | None) -> dict:
    return {
        "tri": tri or ordre.defaut,
        "sens": sens_effectif(ordre, tri, sens),
        "groupe": groupe,
    }


def _groupe_de(ordre: Ordre, groupe: str) -> Groupe:
    if groupe not in ordre.groupes:
        raise RefusMetier("Regroupement inconnu pour ce rapport.")
    return ordre.groupes[groupe]


def _ordre_des_groupes(g: Groupe) -> list:
    if g.descendant:
        return [F("groupe").desc()]
    return [F("groupe_libelle").asc(), F("groupe").asc()]


def _texte(expression) -> Cast:
    return Cast(expression, CharField())


def ordonner(
    lignes: QuerySet,
    ordre: Ordre,
    tri: str | None = None,
    sens: Sens | None = None,
    groupe: str | None = None,
) -> QuerySet:
    """Les lignes (un `values(...)`) rangées par groupe s'il y en a un, puis par `tri`."""
    tri = tri or ordre.defaut
    if tri not in ordre.colonnes:
        raise RefusMetier("Colonne de tri inconnue pour ce rapport.")
    descendant = sens_effectif(ordre, tri, sens) == "desc"
    # « Vides en dernier » seulement pour les colonnes qui peuvent l'être : sur les autres,
    # `NULLS LAST` en décroissant ne laisserait plus l'index de la date se lire à l'envers.
    vides = tri in ordre.vides

    def cle(champ: str, derniere: bool):
        f = F(champ)
        return (
            f.desc(nulls_last=derniere or None)
            if descendant
            else f.asc(nulls_last=derniere or None)
        )

    cles = [cle(c, vides) for c in ordre.colonnes[tri]] + [cle(c, False) for c in ordre.depart]
    if groupe is not None:
        g = _groupe_de(ordre, groupe)
        lignes = lignes.annotate(groupe=_texte(g.cle), groupe_libelle=_texte(g.libelle))
        cles = [*_ordre_des_groupes(g), *cles]
    return lignes.order_by(*cles)


def sous_totaux(
    base: QuerySet,
    ordre: Ordre,
    groupe: str,
    *,
    sommes: Mapping[str, Expression] | None = None,
    commandes: Expression | None = None,
    additionne: bool = False,
) -> list[dict]:
    """Une ligne par groupe de la base filtrée, non ordonnée et non projetée : un ordre ou une
    colonne de plus entrerait dans le regroupement de la base de données. `additionne` : la
    base n'a qu'un article (filtrée sur lui), les quantités de tout groupe s'additionnent."""
    g = _groupe_de(ordre, groupe)
    additionne = additionne or g.additionne
    calculs: dict = {"lignes": Count("pk")}
    if commandes is not None:
        calculs["commandes"] = commandes
    if additionne:
        calculs.update({f"somme_{cle}": expression for cle, expression in (sommes or {}).items()})
    resultat = (
        base.order_by()
        .values(groupe_cle=_texte(g.cle), groupe_libelle=_texte(g.libelle))
        .annotate(**calculs)
        .order_by(*([F("groupe_cle").desc()] if g.descendant else ["groupe_libelle", "groupe_cle"]))
    )
    sortie = []
    for ligne in resultat:
        quantites = None
        if additionne and sommes:
            quantites = {cle: str(ligne[f"somme_{cle}"]) for cle in sommes}
        sortie.append(
            {
                "groupe": ligne["groupe_cle"],
                "libelle": ligne["groupe_libelle"],
                "lignes": ligne["lignes"],
                "commandes": ligne.get("commandes"),
                "quantites": quantites,
            }
        )
    return sortie


# Regroupements communs

TEXTE_SEPARATEUR = Value(" — ")  # « MAG1 — Magasin 1 » : le code d'abord, pour l'ordre


def par_jour(champ: str) -> Groupe:
    """Le jour du calendrier à Bamako d'une date (T23) ; le plus récent d'abord."""
    jour = TruncDate(champ, tzinfo=FUSEAU)
    return Groupe(jour, jour, descendant=True)


def par_code_et_nom(code: str, nom: str, *, additionne: bool = False) -> Groupe:
    return Groupe(
        F(code),
        Concat(F(code), TEXTE_SEPARATEUR, F(nom), output_field=CharField()),
        additionne=additionne,
    )
