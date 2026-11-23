"""`backend/metier/` reste du Python pur : ni Django, ni base, ni application du projet (T40).

On lit le code au lieu d'inspecter `sys.modules` : pytest-django a déjà chargé
Django, ce qui ne prouverait rien. Les applications du projet sont découvertes
(dossiers frères de `metier/` qui ont un `apps.py`), plus `config`, le paquet
des réglages, qui n'en a pas.
"""

import ast
from pathlib import Path

DOSSIER_SERVEUR = Path(__file__).resolve().parent.parent
DOSSIER_METIER = DOSSIER_SERVEUR / "metier"
CADRES_INTERDITS = {"django", "ninja", "psycopg", "config"}


def applications_du_projet() -> set[str]:
    return {d.name for d in DOSSIER_SERVEUR.iterdir() if (d / "apps.py").is_file()}


def imports_interdits(source: str, interdits: set[str]) -> list[str]:
    trouves = []
    for noeud in ast.walk(ast.parse(source)):
        if isinstance(noeud, ast.Import):
            noms = [alias.name for alias in noeud.names]
        elif isinstance(noeud, ast.ImportFrom) and noeud.level == 0 and noeud.module:
            noms = [noeud.module]
        else:
            continue
        trouves += [nom for nom in noms if nom.split(".")[0] in interdits]
    return trouves


def test_les_applications_du_projet_sont_decouvertes():
    applications = applications_du_projet()
    assert "comptes" in applications
    assert "metier" not in applications
    assert "tests" not in applications


def test_le_controle_attrape_un_import_interdit():
    interdits = CADRES_INTERDITS | applications_du_projet()
    assert imports_interdits("import django", interdits) == ["django"]
    assert imports_interdits("from django.db import models", interdits) == ["django.db"]
    assert imports_interdits("import psycopg", interdits) == ["psycopg"]
    assert imports_interdits("from ninja import Router", interdits) == ["ninja"]
    assert imports_interdits("from config import settings", interdits) == ["config"]
    assert imports_interdits("from comptes.models import Utilisateur", interdits) == [
        "comptes.models"
    ]
    assert imports_interdits("from .erreurs import RefusMetier\nimport decimal", interdits) == []


def test_aucun_fichier_de_metier_n_importe_un_module_interdit():
    interdits = CADRES_INTERDITS | applications_du_projet()
    fichiers = sorted(DOSSIER_METIER.rglob("*.py"))
    assert fichiers, "backend/metier/ est vide"
    fautes = {
        str(f.relative_to(DOSSIER_METIER)): imports_interdits(
            f.read_text(encoding="utf-8"), interdits
        )
        for f in fichiers
    }
    assert {nom: noms for nom, noms in fautes.items() if noms} == {}
