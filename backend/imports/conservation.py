"""Conservation des fichiers importés (I-1, décision du porteur du 2026-11-28 ; T350).

Pas de table : un fichier importé est gardé dans `settings.DOSSIER_IMPORTS/<nature>/`
sous le nom `<empreinte>.xlsx` ; sa présence dit « déjà importé », sa date de
modification dit quand. Jamais le nom envoyé comme chemin : l'empreinte est calculée
par le serveur (64 caractères hexadécimaux).

Le disque n'est pas dans la transaction : le fichier s'écrit après l'enregistrement
en base. Si l'écriture échoue, les lignes restent créées et un second envoi ne crée
rien (codes déjà connus) ; deux validations simultanées butent sur l'unicité en base.
"""

import os
import re
from datetime import datetime
from pathlib import Path

from django.conf import settings

from metier.dates import FUSEAU

EMPREINTE = re.compile(r"[0-9a-f]{64}")


def chemin(nature: str, empreinte: str) -> Path:
    if not EMPREINTE.fullmatch(empreinte):
        raise ValueError("empreinte invalide")
    return Path(settings.DOSSIER_IMPORTS) / nature / f"{empreinte}.xlsx"


def importe_le(nature: str, empreinte: str) -> datetime | None:
    """Quand ce fichier a été importé, ou `None` s'il ne l'a jamais été."""
    try:
        return datetime.fromtimestamp(chemin(nature, empreinte).stat().st_mtime, FUSEAU)
    except FileNotFoundError:
        return None


def message_deja_importe(quand: datetime) -> str:
    moment = quand.astimezone(FUSEAU)
    return f"Ce fichier a déjà été importé le {moment:%d/%m/%Y} à {moment:%H} h {moment:%M}."


def conserver(nature: str, empreinte: str, contenu: bytes) -> None:
    """Écrit le fichier sous son empreinte, par un fichier temporaire renommé."""
    cible = chemin(nature, empreinte)
    cible.parent.mkdir(parents=True, exist_ok=True)
    temporaire = cible.with_suffix(f".{os.getpid()}.part")
    temporaire.write_bytes(contenu)
    os.replace(temporaire, cible)
