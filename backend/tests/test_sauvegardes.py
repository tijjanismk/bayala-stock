import json
import subprocess
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from imports.conservation import chemin, conserver
from stock.management.commands import sauvegardes


@pytest.fixture
def dossier_imports(settings, tmp_path, monkeypatch):
    dossier = tmp_path / "imports_actifs"
    settings.DOSSIER_IMPORTS = dossier
    monkeypatch.setitem(settings.DATABASES["default"], "HOST", "127.0.0.1")
    return dossier


def test_archive_et_classeurs_restaures(dossier_imports, tmp_path, monkeypatch):
    empreinte = sha256(b"classeur original").hexdigest()
    conserver("clients", empreinte, b"classeur nettoye")
    classeur = chemin("clients", empreinte)
    classeur.with_suffix(".part").write_bytes(b"import en cours")
    commandes = []

    def postgres(nom, _, *arguments):
        commandes.append((nom, arguments))
        if nom == "pg_dump":
            Path(arguments[-1]).write_bytes(b"dump de test")

    monkeypatch.setattr(sauvegardes, "postgres", postgres)
    call_command("sauvegardes", "creer", str(tmp_path / "archives"))
    (archive,) = (tmp_path / "archives").glob("*.zip")
    copie_imports = tmp_path / "copie_imports"
    call_command(
        "sauvegardes",
        "restaurer",
        str(archive),
        "--copie",
        "bayala_copie_test",
        "--imports-copie",
        str(copie_imports),
    )

    restaure = copie_imports / classeur.relative_to(dossier_imports)
    assert list(copie_imports.rglob("*.*")) == [restaure]
    assert restaure.read_bytes() == classeur.read_bytes()
    assert restaure.stat().st_mtime_ns == classeur.stat().st_mtime_ns
    assert [nom for nom, _ in commandes] == ["pg_dump", "createdb", "pg_restore"]
    assert commandes[1][1][-1] == "bayala_copie_test"
    assert commandes[2][1][-2] == "bayala_copie_test"


def test_archive_non_publiee_si_pg_dump_echoue(dossier_imports, tmp_path, monkeypatch):
    def echec(*args):
        raise subprocess.CalledProcessError(1, ["pg_dump"])

    monkeypatch.setattr(sauvegardes, "postgres", echec)
    destination = tmp_path / "archives"
    with pytest.raises(CommandError, match="pg_dump a échoué"):
        call_command("sauvegardes", "creer", str(destination))
    assert list(destination.iterdir()) == []


def test_archive_avec_chemin_etranger_refusee_avant_creation_base(dossier_imports, tmp_path):
    archive = tmp_path / "incorrecte.zip"
    cible = tmp_path / "copie_imports"
    nom = "imports/../classeur.xlsx"
    with ZipFile(archive, "w") as contenu:
        contenu.writestr("base.dump", b"dump")
        contenu.writestr(nom, b"classeur")
        contenu.writestr(
            "manifeste.json",
            json.dumps({"version": 1, "base": "bayala_stock", "imports": {nom: 0}}),
        )
    with pytest.raises(CommandError, match="liste des classeurs"):
        sauvegardes.restaurer(archive, "bayala_copie_test", cible, dossier_imports, None)
    assert not cible.exists()


def test_refuse_une_copie_dans_les_imports_actifs(dossier_imports, tmp_path):
    with pytest.raises(CommandError, match="dossier de copie doit être séparé"):
        sauvegardes.restaurer(
            tmp_path / "archive.zip",
            "bayala_copie_test",
            dossier_imports / "copie",
            dossier_imports,
            None,
        )
