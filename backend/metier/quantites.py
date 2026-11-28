"""Quantités : décimal exact, deux décimales au plus, jamais de flottant (H15, T42, ADR 0017).

La règle porte sur la valeur : « 12.500 » vaut 12,5 et passe (le serveur rend lui-même
ses quantités à trois décimales, comme la colonne `numeric(12,3)` : un écran qui renvoie
une quantité lue ne doit pas être refusé, T415) ; « 12.505 » est refusé. Une quantité lue
reste rendue à trois décimales (`_PAS`), comme la colonne.
"""

import re
from decimal import Decimal

from .erreurs import RefusMetier

DECIMALES = 2  # ADR 0017
PLAFOND = Decimal("999999999.999")  # numeric(12,3) : borne aussi le solde (stock.services)
_ECRITURE = re.compile(r"[0-9]+(\.[0-9]{1,3})?")
_PAS = Decimal("0.001")
MESSAGE_DECIMALES = "Une quantité a deux décimales au plus."


def a_deux_decimales(quantite: Decimal) -> bool:
    """Vrai si la valeur n'a pas plus de deux décimales (« 1.500 » oui, « 1.505 » non) ;
    lu sur les chiffres, sans arrondi ni contexte : ni un très grand nombre ni un nombre à
    trente décimales ne le trompent."""
    signe, chiffres, exposant = quantite.as_tuple()
    if not isinstance(exposant, int):
        return False
    zeros = len(chiffres) - len("".join(map(str, chiffres)).rstrip("0"))
    return exposant + zeros >= -DECIMALES or not any(chiffres)


def lire_quantite(valeur: object) -> Decimal:
    """Rend la quantité en `Decimal` (deux décimales au plus, écrite à trois), ou lève
    `RefusMetier`."""
    quantite = _lire_ecriture(valeur)
    if quantite <= 0:
        raise RefusMetier("Une quantité doit être strictement positive.")
    if quantite > PLAFOND:
        raise RefusMetier(f"Une quantité ne dépasse pas {afficher_quantite(PLAFOND)}.")
    return quantite.quantize(_PAS)


def lire_quantite_ou_zero(valeur: object) -> Decimal:
    """Comme `lire_quantite`, mais un zéro strict est rendu (0.000) au lieu d'être refusé :
    une valeur que `lire_quantite` accepterait si elle n'était pas nulle (« 0 », « 0.000 »,
    0, `Decimal("0.00")`). « -0 », `Decimal("-0")`, `Decimal("0E-5")`, « 0.0000 », 0.0
    et `False` restent refusés. Sert aux lignes ignorées à zéro (stock initial, T93)."""
    quantite = _lire_ecriture(valeur)
    if quantite == 0 and not quantite.is_signed():
        return Decimal(0).quantize(_PAS)
    return lire_quantite(valeur)


def _lire_ecriture(valeur: object) -> Decimal:
    """La forme d'une quantité (type, chiffres, décimales), sans juger sa valeur."""
    if isinstance(valeur, bool | float):
        raise RefusMetier("Une quantité s'écrit en décimal exact, jamais en nombre flottant.")
    if isinstance(valeur, str):
        if not _ECRITURE.fullmatch(valeur):
            raise RefusMetier(
                "Une quantité s'écrit avec des chiffres et un point, deux décimales au plus."
            )
        quantite = Decimal(valeur)
    elif isinstance(valeur, int):
        quantite = Decimal(valeur)
    elif isinstance(valeur, Decimal):
        if not valeur.is_finite():
            raise RefusMetier("Une quantité doit être un nombre fini.")
        exposant = valeur.as_tuple().exponent
        if isinstance(exposant, int) and exposant < -3:  # au-delà de l'échelle de la colonne
            raise RefusMetier(MESSAGE_DECIMALES)
        quantite = valeur
    else:
        raise RefusMetier("Une quantité s'écrit en décimal exact.")
    if not a_deux_decimales(quantite):
        raise RefusMetier(MESSAGE_DECIMALES)
    return quantite


def exiger_decimal(valeur: object, nom: str) -> Decimal:
    """Exige un `Decimal` fini, déjà lu par le serveur ; refuse flottant, entier, booléen."""
    if not isinstance(valeur, Decimal) or not valeur.is_finite():
        raise RefusMetier(f"« {nom} » doit être un décimal exact.", nom=nom)
    return valeur


def exiger_cumul(valeur: object, nom: str) -> Decimal:
    """Exige un cumul : `Decimal` fini, nul ou positif."""
    cumul = exiger_decimal(valeur, nom)
    if cumul < 0:
        raise RefusMetier(f"« {nom} » n'est jamais négatif.", nom=nom)
    return cumul


def exiger_positive(valeur: object, nom: str) -> Decimal:
    """Exige la quantité d'un geste : `Decimal` fini, strictement positif."""
    quantite = exiger_decimal(valeur, nom)
    if quantite <= 0:
        raise RefusMetier(f"« {nom} » doit être strictement positive.", nom=nom)
    return quantite


def exiger_signee(valeur: object, nom: str) -> Decimal:
    """Exige la quantité d'un mouvement : `Decimal` fini, non nul, signé, deux décimales
    au plus (ADR 0017) et valeur absolue sous le plafond de `numeric(12,3)` (T74)."""
    quantite = exiger_decimal(valeur, nom)
    if quantite == 0:
        raise RefusMetier(f"« {nom} » n'est jamais nulle.", nom=nom)
    if not a_deux_decimales(quantite):
        raise RefusMetier(f"« {nom} » a deux décimales au plus.", nom=nom)
    if abs(quantite) > PLAFOND:
        raise RefusMetier(
            f"« {nom} » ne dépasse pas {afficher_quantite(PLAFOND)} en valeur absolue.", nom=nom
        )
    return quantite


def lire_quantite_signee(valeur: object) -> Decimal:
    """Lit une quantité signée (correction) : le signe « - » à part, la valeur absolue
    par `lire_quantite` ; zéro refusé par son propre message (T76)."""
    if isinstance(valeur, Decimal) and not valeur.is_finite():
        raise RefusMetier("Une quantité doit être un nombre fini.")
    signe, absolue = 1, valeur
    if isinstance(valeur, str) and valeur.startswith("-"):
        signe, absolue = -1, valeur[1:]
    elif isinstance(valeur, Decimal | int) and not isinstance(valeur, bool) and valeur < 0:
        signe, absolue = -1, -valeur
    nulle = (
        isinstance(absolue, str) and _ECRITURE.fullmatch(absolue) and Decimal(absolue) == 0
    ) or (isinstance(absolue, Decimal | int) and not isinstance(absolue, bool) and absolue == 0)
    if nulle:
        raise RefusMetier("Une quantité signée n'est jamais nulle.")
    return signe * lire_quantite(absolue)


def afficher_quantite(quantite: Decimal) -> str:
    """Écrit une quantité à la française, sans zéros inutiles : 12,5 ; 3."""
    texte = f"{quantite:f}"
    if "." in texte:
        texte = texte.rstrip("0").rstrip(".")
    return texte.replace(".", ",")
