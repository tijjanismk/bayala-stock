"""Quantités : décimal exact, trois décimales au plus, jamais de flottant (H15, T42)."""

import re
from decimal import Decimal

from .erreurs import RefusMetier

DECIMALES = 3
PLAFOND = Decimal("999999999.999")  # numeric(12,3)
_ECRITURE = re.compile(r"[0-9]+(\.[0-9]{1,3})?")
_PAS = Decimal("0.001")


def lire_quantite(valeur: object) -> Decimal:
    """Rend la quantité en `Decimal` à trois décimales, ou lève `RefusMetier`."""
    if isinstance(valeur, bool | float):
        raise RefusMetier("Une quantité s'écrit en décimal exact, jamais en nombre flottant.")
    if isinstance(valeur, str):
        if not _ECRITURE.fullmatch(valeur):
            raise RefusMetier(
                "Une quantité s'écrit avec des chiffres et un point, trois décimales au plus."
            )
        quantite = Decimal(valeur)
    elif isinstance(valeur, int):
        quantite = Decimal(valeur)
    elif isinstance(valeur, Decimal):
        if not valeur.is_finite():
            raise RefusMetier("Une quantité doit être un nombre fini.")
        exposant = valeur.as_tuple().exponent
        if isinstance(exposant, int) and exposant < -DECIMALES:
            raise RefusMetier("Une quantité a trois décimales au plus.")
        quantite = valeur
    else:
        raise RefusMetier("Une quantité s'écrit en décimal exact.")

    if quantite <= 0:
        raise RefusMetier("Une quantité doit être strictement positive.")
    if quantite > PLAFOND:
        raise RefusMetier(f"Une quantité ne dépasse pas {afficher_quantite(PLAFOND)}.")
    return quantite.quantize(_PAS)


def afficher_quantite(quantite: Decimal) -> str:
    """Écrit une quantité à la française, sans zéros inutiles : 12,5 ; 3."""
    texte = f"{quantite:f}"
    if "." in texte:
        texte = texte.rstrip("0").rstrip(".")
    return texte.replace(".", ",")
