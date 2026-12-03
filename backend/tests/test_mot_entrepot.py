"""E-30 (ADR 0023, D2) : ce que le serveur montre ou produit dit « entrepôt ».

Le code garde `depot` (champs, variables, fichiers, valeur `"depot"`, codes `DEP-001`) : le
mot refusé est celui qui s'écrit avec un accent (« dépôt », « Dépôts », « DÉPÔT »), jamais
l'identifiant sans accent. Trois lectures :

1. les chaînes des sources Python du serveur (refus, libellés, aides, titres d'export,
   gabarits d'import, textes des commandes), hors docstrings, commentaires, tests et
   migrations (une migration appliquée ne se réécrit pas : son effet se lit en 3) ;
2. le schéma de l'API, où vont les résumés et les docstrings des routes ;
3. les fonctions de la base, où vivent les messages des déclencheurs.
"""

import ast
import json
import re
from pathlib import Path

import pytest
from django.db import connection

from config.api import api

SERVEUR = Path(__file__).resolve().parents[1]

MOT = re.compile(r"dép[oô]t|depôt", re.IGNORECASE)

# Dossiers hors de la lecture 1 : les essais (noms de sites et messages d'avant, données
# d'essai), les migrations (lues par leur effet), l'environnement.
HORS_LECTURE = ("tests/", ".venv/")

# Chaînes gardées, par fichier, chacune avec sa raison. La liste ne grossit pas en douce :
# une exception devenue inutile fait échouer `test_chaque_exception_est_encore_dans_son_fichier`.
PERMIS: dict[str, list[str]] = {
    # L'ancien nom du groupe, gardé pour retrouver le groupe déjà créé et le renommer
    # « Gestionnaire d'entrepôt » (`ANCIENS_NOMS`, S-13) : une clé de recherche, que la
    # commande ne montre qu'en écrivant ce qu'elle a renommé.
    "comptes/management/commands/initialiser_groupes.py": ["Gestionnaire de dépôt"],
}


def docstrings(arbre: ast.AST) -> set[int]:
    """Les docstrings de module, de classe et de fonction : du commentaire, pas du texte
    affiché (ceux des routes vont au schéma de l'API, lu à part)."""
    trouvees = set()
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            premier = noeud.body[0] if noeud.body else None
            if isinstance(premier, ast.Expr) and isinstance(premier.value, ast.Constant):
                trouvees.add(id(premier.value))
    return trouvees


def chaines_avec_le_mot(source: str) -> list[tuple[int, str]]:
    """(ligne, chaîne) de chaque chaîne du code qui dit « dépôt », hors docstrings."""
    arbre = ast.parse(source)
    hors = docstrings(arbre)
    return [
        (noeud.lineno, noeud.value)
        for noeud in ast.walk(arbre)
        if isinstance(noeud, ast.Constant)
        and isinstance(noeud.value, str)
        and id(noeud) not in hors
        and MOT.search(noeud.value)
    ]


def trouvees() -> list[tuple[str, int, str]]:
    resultat = []
    for chemin in sorted(SERVEUR.rglob("*.py")):
        fichier = chemin.relative_to(SERVEUR).as_posix()
        if fichier.startswith(HORS_LECTURE) or "/migrations/" in fichier:
            continue
        for ligne, chaine in chaines_avec_le_mot(chemin.read_text(encoding="utf-8")):
            resultat.append((fichier, ligne, chaine))
    return resultat


def test_aucune_chaine_du_serveur_ne_dit_depot():
    fautes = [
        f"{fichier}:{ligne} : {chaine}"
        for fichier, ligne, chaine in trouvees()
        if chaine not in PERMIS.get(fichier, [])
    ]

    assert fautes == []


def test_chaque_exception_est_encore_dans_son_fichier():
    presentes = {(fichier, chaine) for fichier, _, chaine in trouvees()}
    absentes = [
        f"{fichier} : {chaine}"
        for fichier, chaines in PERMIS.items()
        for chaine in chaines
        if (fichier, chaine) not in presentes
    ]

    assert absentes == []


def test_le_schema_de_l_api_ne_dit_pas_depot():
    # Résumés, descriptions (docstrings des routes), titres et descriptions des champs.
    schema = json.dumps(api.get_openapi_schema(), ensure_ascii=False, indent=0)

    assert [ligne for ligne in schema.splitlines() if MOT.search(ligne)] == []


@pytest.mark.django_db
def test_les_fonctions_de_la_base_ne_disent_pas_depot():
    # Les messages des déclencheurs (`RAISE EXCEPTION`) sont dans les migrations ; on lit
    # leur état final dans la base, commentaires SQL (`--`) retirés.
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT p.proname, p.prosrc FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = current_schema() AND p.prokind = 'f' ORDER BY p.proname"
        )
        fonctions = curseur.fetchall()

    assert len(fonctions) > 10  # la base porte bien ses déclencheurs
    fautes = [
        f"{nom} : {ligne.strip()}"
        for nom, source in fonctions
        for ligne in source.splitlines()
        if MOT.search(ligne.split("--")[0])
    ]
    assert fautes == []


def test_la_nature_d_un_site_se_lit_entrepot_et_s_ecrit_depot():
    from referentiels.models import Site

    assert Site.Nature.DEPOT.value == "depot"
    assert Site.Nature.DEPOT.label == "entrepôt"


@pytest.mark.parametrize(
    "texte", ["Un dépôt", "Dépôts du magasin", "DÉPÔT", "le dépot", "ce depôt", "Dépôt-vente"]
)
def test_le_motif_reconnait_le_mot_affiche(texte):
    assert MOT.search(texte)


@pytest.mark.parametrize(
    "texte", ["depot", "nom_depot", "depots", "Nature.DEPOT", "Nom Depot", "DEP-001", "entrepôt"]
)
def test_le_motif_laisse_le_mot_du_code(texte):
    assert not MOT.search(texte)


def test_les_docstrings_et_les_commentaires_ne_sont_pas_des_textes_affiches():
    source = (
        '"""Module : le dépôt d\'un magasin."""\n'
        "def f():\n"
        '    """Un dépôt."""\n'
        "    # le dépôt\n"
        '    return "Un dépôt affiché", f"Le dépôt {1}"\n'
    )

    assert chaines_avec_le_mot(source) == [(5, "Un dépôt affiché"), (5, "Le dépôt ")]
