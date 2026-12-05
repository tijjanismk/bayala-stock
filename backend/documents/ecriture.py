"""Quantités et dates écrites en français pour un document, comme à l'écran
(`frontend/src/stock/formats.ts`). Aucune règle : de l'écriture.

Les quantités restent des chaînes décimales (H15) : jamais de flottant. Les dates sont écrites
à l'heure de Bamako, avec des noms de jours et de mois écrits ici, jamais ceux de la `locale`
du serveur.
"""

import re
from datetime import datetime
from xml.sax.saxutils import escape

from metier.dates import FUSEAU

DECIMALE = re.compile(r"(-)?(\d+)(?:\.(\d+))?")
# Séparateur des milliers : l'écran prend l'espace fine (U+202F), mais ReportLab coupe une ligne
# sur elle (`platypus/paragraph.py`, `_wsc`) ; l'espace insécable (U+00A0) n'y est pas une
# coupure (T1192). Elle ne suffit pas : un mot plus large que sa colonne est coupé quand même ;
# la colonne des quantités s'élargit donc à son plus long texte (`bons._largeurs`, T1210).
ESPACE_INSECABLE = chr(0xA0)  # écrit ainsi : invisible dans la source sinon
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]


def quantite_lisible(valeur: str) -> str:
    """« 1284.500 » donne « 1 284,5 » (espace insécable) ; « -12.000 » donne « -12 »."""
    morceaux = DECIMALE.fullmatch(valeur)
    if morceaux is None:
        return valeur
    moins, entier, decimales = morceaux.group(1), morceaux.group(2), morceaux.group(3) or ""
    signe = "-" if moins and (entier + decimales).strip("0") else ""  # « -0.000 » : « 0 »
    entier = entier.lstrip("0") or "0"
    groupes = f"{int(entier):,}".replace(",", ESPACE_INSECABLE)  # entier exact, jamais de flottant
    reste = decimales.rstrip("0")
    return f"{signe}{groupes}{',' + reste if reste else ''}"


def sans_signe(valeur: str) -> str:
    """La quantité d'un bon à sens unique (livrée, rendue, reçue) : « -12.500 » donne « 12,5 »."""
    return quantite_lisible(valeur.removeprefix("-"))


def mouvement_lisible(valeur: str) -> str:
    """Le mot de l'écran : « sort 3 » pour « -3.000 », « entre 5 » pour « 5.000 »."""
    texte = quantite_lisible(valeur)
    if texte.startswith("-"):
        return f"sort {texte[1:]}"
    if texte == "0" or DECIMALE.fullmatch(valeur) is None:
        return texte
    return f"entre {texte}"


def date_longue(moment: datetime) -> str:
    """« samedi 5 décembre 2026 à 14 h 30 », à l'heure de Bamako."""
    m = moment.astimezone(FUSEAU)
    return f"{JOURS[m.weekday()]} {m.day} {MOIS[m.month - 1]} {m.year} à {m:%H} h {m:%M}"


def date_courte(moment: datetime) -> str:
    """« 05/12/2026 à 14 h 30 », à l'heure de Bamako."""
    m = moment.astimezone(FUSEAU)
    return f"{m:%d/%m/%Y} à {m:%H} h {m:%M}"


def texte(valeur: object) -> str:
    """Une donnée saisie, prête pour un paragraphe de ReportLab : son balisage (« <b> »,
    « & ») est échappé, jamais interprété."""
    return escape(str(valeur))
