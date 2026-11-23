"""`backend/metier/` reste du Python pur : aucun import de Django ni des applications (T40).

On lit le code au lieu d'inspecter `sys.modules` : pytest-django a déjà chargé
Django, ce qui ne prouverait rien.
"""

import ast
from pathlib import Path

DOSSIER_METIER = Path(__file__).resolve().parent.parent / "metier"
INTERDITS = {"django", "ninja", "config", "comptes", "referentiels", "stock", "commandes", "audit"}


def imports_interdits(source: str) -> list[str]:
    trouves = []
    for noeud in ast.walk(ast.parse(source)):
        if isinstance(noeud, ast.Import):
            noms = [alias.name for alias in noeud.names]
        elif isinstance(noeud, ast.ImportFrom) and noeud.level == 0 and noeud.module:
            noms = [noeud.module]
        else:
            continue
        trouves += [nom for nom in noms if nom.split(".")[0] in INTERDITS]
    return trouves


def test_le_controle_reconnait_un_import_de_django():
    assert imports_interdits("import django") == ["django"]
    assert imports_interdits("from django.db import models") == ["django.db"]
    assert imports_interdits("from referentiels.models import Site") == ["referentiels.models"]
    assert imports_interdits("from .erreurs import RefusMetier\nimport decimal") == []


def test_aucun_fichier_de_metier_n_importe_django():
    fichiers = sorted(DOSSIER_METIER.rglob("*.py"))
    assert fichiers, "backend/metier/ est vide"
    fautes = {
        str(f.relative_to(DOSSIER_METIER)): imports_interdits(f.read_text(encoding="utf-8"))
        for f in fichiers
    }
    assert {nom: noms for nom, noms in fautes.items() if noms} == {}
