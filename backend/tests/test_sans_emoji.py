"""E-20, ADR 0021 : `scripts/sans_emoji.py` refuse un emoji et cite fichier et ligne.

Les emojis sont construits par `chr()` : aucun emoji littéral dans ce fichier, qui
passerait lui-même le verrou.
"""

import subprocess
import sys
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
SCRIPT = RACINE / "scripts" / "sans_emoji.py"

VISAGE = chr(0x1F600)
AVERTISSEMENT = chr(0x26A0) + chr(0xFE0F)


def lancer(dossier: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), str(dossier)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


@pytest.fixture
def depot(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "propre.py").write_text("print('Livraison enregistrée')\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    return tmp_path


def test_un_depot_sans_emoji_passe(depot):
    resultat = lancer(depot)

    assert resultat.returncode == 0, resultat.stdout
    assert "Aucun emoji" in resultat.stdout


def test_un_emoji_fait_echouer_le_script_et_cite_le_fichier_et_la_ligne(depot):
    (depot / "src").mkdir()
    (depot / "src" / "message.tsx").write_text(
        f"const a = 1;\nconst b = 'Réussi {VISAGE}';\n", encoding="utf-8"
    )
    subprocess.run(["git", "add", "."], cwd=depot, check=True)

    resultat = lancer(depot)

    assert resultat.returncode == 1
    assert "src/message.tsx:2:" in resultat.stdout
    assert "U+1F600" in resultat.stdout


def test_un_fichier_nouveau_pas_encore_ajoute_est_aussi_verifie(depot):
    (depot / "nouveau.txt").write_text(f"ligne\n{AVERTISSEMENT}\n", encoding="utf-8")

    resultat = lancer(depot)

    assert resultat.returncode == 1
    assert "nouveau.txt:2:1" in resultat.stdout
    assert "U+26A0" in resultat.stdout


def test_le_selecteur_d_emoji_seul_est_refuse(depot):
    (depot / "x.txt").write_text(f"a{chr(0xFE0F)}\n", encoding="utf-8")

    assert lancer(depot).returncode == 1


def test_docs_et_les_fichiers_binaires_sont_hors_du_verrou(depot):
    (depot / "docs").mkdir()
    (depot / "docs" / "adr.md").write_text(f"{VISAGE}\n", encoding="utf-8")
    (depot / "image.bin").write_bytes(b"\0" + VISAGE.encode("utf-8"))

    assert lancer(depot).returncode == 0


def test_les_signes_ordinaires_du_francais_passent(depot):
    # guillemets, tiret long, flèche simple, points de suite : pas des emojis.
    (depot / "texte.md").write_text("« Aperçu » — Étape 1 → 2 … fini\n", encoding="utf-8")

    assert lancer(depot).returncode == 0


def test_le_depot_lui_meme_est_sans_emoji():
    resultat = lancer(RACINE)

    assert resultat.returncode == 0, resultat.stdout
