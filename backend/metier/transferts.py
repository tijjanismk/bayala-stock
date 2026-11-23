"""Règles pures d'un transfert : la réception d'un envoi (H11, H33, H37, B8 ; M-10).

Une réception porte chaque article de l'envoi, une seule fois, avec sa quantité
reçue, zéro compris (T95) : un manque, même total, est un geste explicite. Le reçu
ne dépasse pas l'envoyé ; la différence est l'écart, qui quitte le stock total et
exige un motif (H37). Un article absent de l'envoi est refusé (B8).
"""

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal

from .erreurs import RefusMetier
from .quantites import afficher_quantite, lire_quantite

_ZERO_ECRIT = re.compile(r"0+(\.0{1,3})?")


def lire_quantite_recue(valeur: object) -> Decimal:
    """Comme `lire_quantite`, zéro en plus : un article de l'envoi qui n'est pas arrivé."""
    if isinstance(valeur, str) and _ZERO_ECRIT.fullmatch(valeur):
        return Decimal("0.000")
    if isinstance(valeur, int) and not isinstance(valeur, bool) and valeur == 0:
        return Decimal("0.000")
    if isinstance(valeur, Decimal) and valeur.is_finite() and valeur.is_zero():
        if valeur.is_signed():
            raise RefusMetier("Une quantité reçue n'est jamais négative.")
        return Decimal("0.000")
    return lire_quantite(valeur)


def controler_reception(
    envoye: Mapping[int, Decimal], recu: Sequence[tuple[int, Decimal]], motif: str
) -> dict[int, Decimal]:
    """Rend l'écart (envoyé − reçu) de chaque article qui en a un, ou lève `RefusMetier`.

    `envoye` : quantité envoyée par article ; `recu` : paires (article, quantité
    reçue) dans l'ordre de la saisie, chaque article une fois. Les lignes fautives
    sont listées dans `details["lignes"]` (rang à partir de 1, article, message) ;
    les articles de l'envoi sans quantité reçue dans `details["omis"]`.
    """
    refus = []
    for rang, (article, quantite) in enumerate(recu, start=1):
        if article not in envoye:
            message = "cet article n'est pas dans l'envoi (B8)."
        elif quantite > envoye[article]:
            message = (
                f"le reçu ({afficher_quantite(quantite)}) dépasse l'envoyé "
                f"({afficher_quantite(envoye[article])}) (H37)."
            )
        else:
            continue
        refus.append({"rang": rang, "article_id": article, "message": message})
    if refus:
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)

    omis = sorted(set(envoye) - {article for article, _ in recu})
    if omis:
        raise RefusMetier(
            "Une réception porte chaque article de l'envoi, avec sa quantité reçue, zéro compris.",
            omis=omis,
        )

    ecarts = {
        article: envoye[article] - quantite
        for article, quantite in recu
        if envoye[article] != quantite
    }
    if ecarts and not motif.strip():
        raise RefusMetier(
            "Une réception avec un écart porte un motif (H37).",
            ecarts={article: str(ecart) for article, ecart in ecarts.items()},
        )
    return ecarts
