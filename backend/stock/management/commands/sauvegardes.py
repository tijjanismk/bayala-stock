"""Sauvegarde de Bayala Stock et restauration dans une copie locale."""

import json
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_STORED, BadZipFile, ZipFile

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from imports.conservation import EMPREINTE

DEPOT_SQL = "base.dump"
MANIFESTE = "manifeste.json"
FICHIER_IMPORT = re.compile(rf"imports/[a-z0-9_]+/{EMPREINTE.pattern}\.xlsx")
NOM_COPIE = re.compile(r"bayala_copie_[a-z0-9_]{1,50}")


def postgres(nom: str, bin_postgres: Path | None, *arguments: str) -> None:
    base = settings.DATABASES["default"]
    fichier = f"{nom}.exe" if os.name == "nt" else nom
    if bin_postgres is None and os.name == "nt":
        postgres18 = Path(os.environ["PROGRAMFILES"]) / "PostgreSQL" / "18" / "bin"
        if (postgres18 / fichier).is_file():
            bin_postgres = postgres18
    executable = shutil.which(nom)
    if bin_postgres is not None:
        chemin = bin_postgres.resolve() / fichier
        executable = str(chemin) if chemin.is_file() else None
    if executable is None:
        raise CommandError(f"{nom} est introuvable. Indiquez --bin-postgres.")
    env = {cle: valeur for cle, valeur in os.environ.items() if not cle.upper().startswith("PG")}
    for cle in ("HOST", "PORT", "USER", "PASSWORD"):
        env[f"PG{cle}"] = base[cle]
    env["PGDATABASE"] = base["NAME"]
    env["PGCONNECT_TIMEOUT"] = "10"
    subprocess.run([executable, "--no-password", *arguments], env=env, check=True)


def creer(destination: Path, imports: Path, bin_postgres: Path | None) -> Path:
    if destination.is_relative_to(imports):
        raise CommandError("Choisissez une destination en dehors du dossier des imports.")
    destination.mkdir(parents=True, exist_ok=True)
    instant = datetime.now(UTC)
    archive = destination / f"Bayala-Stock-{instant:%Y%m%dT%H%M%SZ}-{uuid4().hex[:8]}.zip"
    manifeste = {
        "version": 1,
        "date_utc": instant.isoformat(),
        "base": settings.DATABASES["default"]["NAME"],
        "imports": {},
    }
    with TemporaryDirectory(dir=destination) as dossier:
        temporaire = Path(dossier)
        dump = temporaire / DEPOT_SQL
        postgres("pg_dump", bin_postgres, "--format=custom", "--file", str(dump))
        with ZipFile(temporaire / archive.name, "x", compression=ZIP_STORED) as zip_:
            zip_.write(dump, DEPOT_SQL)
            for fichier in sorted(imports.glob("*/*.xlsx")):
                nom = f"imports/{fichier.relative_to(imports).as_posix()}"
                if (
                    FICHIER_IMPORT.fullmatch(nom)
                    and fichier.is_file()
                    and not fichier.is_symlink()
                    and not fichier.parent.is_symlink()
                    and not fichier.parent.is_junction()
                ):
                    manifeste["imports"][nom] = fichier.stat().st_mtime_ns
                    zip_.write(fichier, nom)
            zip_.writestr(MANIFESTE, json.dumps(manifeste, ensure_ascii=False))
        with ZipFile(temporaire / archive.name) as zip_:
            if zip_.testzip() is not None:
                raise CommandError("L’archive produite est illisible.")
        (temporaire / archive.name).replace(archive)
    return archive


def extraire(archive: Path, temporaire: Path, copie: str) -> None:
    with ZipFile(archive) as zip_:
        manifeste = json.loads(zip_.read(MANIFESTE))
        if not isinstance(manifeste, dict) or manifeste.get("version") != 1:
            raise CommandError("Format de sauvegarde inconnu.")
        if manifeste.get("base") == copie:
            raise CommandError("La base de copie doit avoir un autre nom que la base sauvegardée.")
        dates = manifeste.get("imports")
        if not isinstance(dates, dict) or any(
            not FICHIER_IMPORT.fullmatch(nom) or type(date) is not int or date < 0
            for nom, date in dates.items()
        ):
            raise CommandError("La liste des classeurs dans l’archive est invalide.")
        if sorted(zip_.namelist()) != sorted([MANIFESTE, DEPOT_SQL, *dates]):
            raise CommandError("Les fichiers de l’archive diffèrent du manifeste.")
        (temporaire / "imports").mkdir()
        for nom in [DEPOT_SQL, *dates]:
            cible = temporaire / nom
            cible.parent.mkdir(parents=True, exist_ok=True)
            with zip_.open(nom) as source, cible.open("xb") as sortie:
                shutil.copyfileobj(source, sortie)
            if nom in dates:
                os.utime(cible, ns=(dates[nom], dates[nom]))


def restaurer(
    archive: Path, copie: str, destination: Path, imports: Path, bin_postgres: Path | None
) -> None:
    base = settings.DATABASES["default"]
    if base["HOST"] not in {"localhost", "127.0.0.1", "::1"}:
        raise CommandError("La restauration exige un serveur PostgreSQL local.")
    if not NOM_COPIE.fullmatch(copie) or copie == base["NAME"]:
        raise CommandError(
            "Indiquez une base neuve nommée bayala_copie_… (minuscules et chiffres)."
        )
    if destination.is_relative_to(imports) or imports.is_relative_to(destination):
        raise CommandError(
            "Le dossier de copie doit être séparé du dossier des imports en service."
        )
    if destination.exists():
        raise CommandError("Indiquez un dossier neuf, distinct du dossier des imports en service.")

    with TemporaryDirectory() as dossier:
        temporaire = Path(dossier)
        extraire(archive, temporaire, copie)
        postgres(
            "createdb", bin_postgres, "--maintenance-db=postgres", "--template=template0", copie
        )
        postgres(
            "pg_restore",
            bin_postgres,
            "--single-transaction",
            "--no-owner",
            "--no-privileges",
            "--dbname",
            copie,
            str(temporaire / DEPOT_SQL),
        )
        shutil.copytree(temporaire / "imports", destination)


class Command(BaseCommand):
    help = "Sauvegarde la base et les classeurs importés ou les restaure dans une copie locale."

    def add_arguments(self, parser) -> None:
        actions = parser.add_subparsers(dest="action", required=True)
        sauvegarde = actions.add_parser("creer")
        sauvegarde.add_argument("destination", type=Path)
        restauration = actions.add_parser("restaurer")
        restauration.add_argument("archive", type=Path)
        restauration.add_argument("--copie", required=True)
        restauration.add_argument("--imports-copie", required=True, type=Path)
        for action in (sauvegarde, restauration):
            action.add_argument("--bin-postgres", type=Path)

    def handle(self, *args, **options) -> None:
        imports = settings.DOSSIER_IMPORTS.resolve()
        bin_postgres = options["bin_postgres"]
        try:
            if options["action"] == "creer":
                archive = creer(options["destination"].resolve(), imports, bin_postgres)
                self.stdout.write(str(archive))
            else:
                destination = options["imports_copie"].resolve()
                restaurer(options["archive"], options["copie"], destination, imports, bin_postgres)
                self.stdout.write(f"Base {options['copie']} restaurée. Imports dans {destination}.")
        except subprocess.CalledProcessError as erreur:
            outil = Path(erreur.cmd[0]).stem
            raise CommandError(f"{outil} a échoué (code {erreur.returncode}).") from erreur
        except (
            BadZipFile,
            KeyError,
            NotImplementedError,
            OSError,
            RuntimeError,
            ValueError,
        ) as erreur:
            raise CommandError(f"Sauvegarde ou restauration interrompue. {erreur}") from erreur
