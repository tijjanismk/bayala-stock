"""Numéro affiché d'un document : préfixe de trois lettres, tiret, clé primaire (ADR 0018, T24).

Seul endroit de la règle. Une opération prend le préfixe de sa nature (`stock.Operation.nature`,
dont les valeurs sont les clés de `PREFIXES`) ; livraison, annulation, retour, envoi et
réception ont pour clé celle de leur opération. La commande n'est pas une opération : `CMD`.
Les rapports construisent leur expression SQL depuis ces mêmes constantes.
"""

import re

from .erreurs import RefusMetier

SEPARATEUR = "-"
PREFIXE_COMMANDE = "CMD"
PREFIXE_DEPLACEMENT = "DPL"  # ADR 0024, T822
PREFIXE_INVENTAIRE = "CPT"  # le comptage d'un site (ADR 0025, T871) ; ses écarts : « INV »
PREFIXES = {
    "stock_initial": "SIN",
    "entree": "ENT",
    "correction": "COR",
    "livraison": "LIV",
    "annulation": "ANN",
    "retour": "RET",
    "envoi": "ENV",
    "reception": "REC",
    "contre_passation": "CTR",
    "inventaire": "INV",  # écarts d'un inventaire validé (ADR 0025, T871)
}

MESSAGE_NUMERO_INVALIDE = "Numéro de commande invalide."
# « CMD-42 », « cmd-42 », « 42 » ; chiffres ASCII seulement, 18 au plus (tient dans un bigint).
_NUMERO_DE_COMMANDE = re.compile(rf"(?:{PREFIXE_COMMANDE}{SEPARATEUR})?([0-9]{{1,18}})", re.I)


def numero_operation(nature: str, cle: int) -> str:
    """« LIV-1234 » ; une nature inconnue lève `KeyError` plutôt que d'inventer un préfixe."""
    return f"{PREFIXES[nature]}{SEPARATEUR}{cle}"


def numero_commande(cle: int) -> str:
    """« CMD-42 »."""
    return f"{PREFIXE_COMMANDE}{SEPARATEUR}{cle}"


def numero_deplacement(cle: int) -> str:
    """« DPL-7 » : le déplacement n'est pas une opération (ADR 0024 ; « DEP » est le code
    d'un dépôt, ADR 0017)."""
    return f"{PREFIXE_DEPLACEMENT}{SEPARATEUR}{cle}"


def numero_inventaire(cle: int) -> str:
    """« CPT-3 » : l'inventaire n'est pas une opération ; l'opération de ses écarts porte
    « INV-… » (ADR 0025, T871)."""
    return f"{PREFIXE_INVENTAIRE}{SEPARATEUR}{cle}"


def cle_de_commande(texte: str) -> int:
    """La clé d'une commande cherchée par son numéro, avec ou sans préfixe ; sinon refus."""
    trouve = _NUMERO_DE_COMMANDE.fullmatch(texte.strip())
    if trouve is None:
        raise RefusMetier(MESSAGE_NUMERO_INVALIDE)
    return int(trouve.group(1))
