#!/usr/bin/env python3
"""Refuse tout emoji dans les fichiers du dépôt (ADR 0021). LECTURE SEULE. Étape de verifier.

Parcourt les fichiers suivis par git (et les nouveaux, non ignorés), hors `docs/`
(les ADR ne se réécrivent pas), et cite fichier, ligne et point de code de chaque
emoji trouvé. Sort avec le code 1 s'il y en a un, 0 sinon.

Refusés : les points de code de la propriété Unicode `Extended_Pictographic`
(UTS #51, emoji-data.txt) et le sélecteur U+FE0F. Les plages sont écrites en
hexadécimal : aucun emoji littéral dans ce fichier.

Usage : python scripts/sans_emoji.py [racine]
"""

import subprocess
import sys
from pathlib import Path

# (début, fin) inclus : Extended_Pictographic, UTS #51.
PLAGES = [
    (0x00A9, 0x00A9),
    (0x00AE, 0x00AE),
    (0x203C, 0x203C),
    (0x2049, 0x2049),
    (0x2122, 0x2122),
    (0x2139, 0x2139),
    (0x2194, 0x2199),
    (0x21A9, 0x21AA),
    (0x231A, 0x231B),
    (0x2328, 0x2328),
    (0x2388, 0x2388),
    (0x23CF, 0x23CF),
    (0x23E9, 0x23F3),
    (0x23F8, 0x23FA),
    (0x24C2, 0x24C2),
    (0x25AA, 0x25AB),
    (0x25B6, 0x25B6),
    (0x25C0, 0x25C0),
    (0x25FB, 0x25FE),
    (0x2600, 0x2605),
    (0x2607, 0x2612),
    (0x2614, 0x2685),
    (0x2690, 0x2705),
    (0x2708, 0x2712),
    (0x2714, 0x2714),
    (0x2716, 0x2716),
    (0x271D, 0x271D),
    (0x2721, 0x2721),
    (0x2728, 0x2728),
    (0x2733, 0x2734),
    (0x2744, 0x2744),
    (0x2747, 0x2747),
    (0x274C, 0x274C),
    (0x274E, 0x274E),
    (0x2753, 0x2755),
    (0x2757, 0x2757),
    (0x2763, 0x2767),
    (0x2795, 0x2797),
    (0x27A1, 0x27A1),
    (0x27B0, 0x27B0),
    (0x27BF, 0x27BF),
    (0x2934, 0x2935),
    (0x2B05, 0x2B07),
    (0x2B1B, 0x2B1C),
    (0x2B50, 0x2B50),
    (0x2B55, 0x2B55),
    (0x3030, 0x3030),
    (0x303D, 0x303D),
    (0x3297, 0x3297),
    (0x3299, 0x3299),
    (0x1F000, 0x1F0FF),
    (0x1F10D, 0x1F10F),
    (0x1F12F, 0x1F12F),
    (0x1F16C, 0x1F171),
    (0x1F17E, 0x1F17F),
    (0x1F18E, 0x1F18E),
    (0x1F191, 0x1F19A),
    (0x1F1AD, 0x1F1E5),
    (0x1F201, 0x1F20F),
    (0x1F21A, 0x1F21A),
    (0x1F22F, 0x1F22F),
    (0x1F232, 0x1F23A),
    (0x1F23C, 0x1F23F),
    (0x1F249, 0x1F3FA),
    (0x1F400, 0x1F53D),
    (0x1F546, 0x1F64F),
    (0x1F680, 0x1F6FF),
    (0x1F774, 0x1F77F),
    (0x1F7D5, 0x1F7FF),
    (0x1F80C, 0x1F80F),
    (0x1F848, 0x1F84F),
    (0x1F85A, 0x1F85F),
    (0x1F888, 0x1F88F),
    (0x1F8AE, 0x1F8FF),
    (0x1F90C, 0x1F93A),
    (0x1F93C, 0x1F945),
    (0x1F947, 0x1FAFF),
    (0x1FC00, 0x1FFFD),
    (0xFE0F, 0xFE0F),  # sélecteur de présentation en emoji
]

HORS = ("docs/",)


def est_emoji(point: int) -> bool:
    return any(debut <= point <= fin for debut, fin in PLAGES)


def trouver(texte: str) -> list[tuple[int, int, int]]:
    """(ligne, colonne, point de code) de chaque emoji du texte, à partir de 1."""
    trouves = []
    for numero, ligne in enumerate(texte.splitlines(), start=1):
        for colonne, signe in enumerate(ligne, start=1):
            if est_emoji(ord(signe)):
                trouves.append((numero, colonne, ord(signe)))
    return trouves


def fichiers(racine: Path) -> list[str]:
    sortie = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=racine,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return sorted({f for f in sortie.split("\0") if f and not f.startswith(HORS)})


def main() -> int:
    racine = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    refus = 0
    for nom in fichiers(racine):
        chemin = racine / nom
        if not chemin.is_file():  # suivi, mais supprimé du disque
            continue
        brut = chemin.read_bytes()
        if b"\0" in brut:  # binaire : image, police
            continue
        try:
            texte = brut.decode("utf-8")
        except UnicodeDecodeError:
            continue
        for ligne, colonne, point in trouver(texte):
            print(f"{nom}:{ligne}:{colonne} : emoji U+{point:04X} (ADR 0021)")
            refus += 1
    if refus:
        print(f"{refus} emoji : retire-les, l'etat se dit en mots (ADR 0021).")
        return 1
    print("Aucun emoji.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
