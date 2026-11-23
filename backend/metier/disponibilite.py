"""Disponibilité d'un article sur un site pour un retrait, à toute date (ADR 0004, T43).

Le stock ne passe sous zéro à aucun moment : ni au jour du retrait, ni après,
une fois rejoués les mouvements postérieurs. Le stock présent ne suffit donc
pas à dire oui quand le retrait est antidaté.
"""

from collections.abc import Iterable
from decimal import Decimal

from .erreurs import RefusMetier
from .quantites import afficher_quantite, exiger_decimal, exiger_positive


def controler_retrait(
    stock_a_la_date: Decimal,
    mouvements_posterieurs: Iterable[Decimal],
    retrait: Decimal,
) -> None:
    """Refuse le retrait s'il fait passer le stock sous zéro à un moment de la série.

    `stock_a_la_date` : stock du (site, article) à l'instant exact du retrait,
    mouvements de même date réelle compris (le nouveau prendra un id plus
    grand, T23) ; ce n'est pas le stock de fin de journée ;
    `mouvements_posterieurs` : quantités signées des mouvements strictement
    postérieurs à cet instant, triés par (date réelle, id) par l'appelant ;
    `retrait` : quantité positive.
    """
    retrait = exiger_positive(retrait, "quantité retirée")
    courant = exiger_decimal(stock_a_la_date, "stock à la date")
    disponible = courant
    for mouvement in mouvements_posterieurs:
        courant += exiger_decimal(mouvement, "mouvement postérieur")
        disponible = min(disponible, courant)
    if retrait <= disponible:
        return

    manque = retrait - disponible
    present_suffit = courant >= retrait
    message = (
        f"Stock insuffisant : disponible {afficher_quantite(disponible)}, "
        f"manque {afficher_quantite(manque)}."
    )
    if present_suffit:
        message += (
            " Le stock d'aujourd'hui suffit, mais pas à la date choisie : à ce moment, "
            "ou à un moment qui suit, le stock passerait sous zéro."
        )
    raise RefusMetier(message, disponible=disponible, manque=manque, present_suffit=present_suffit)
