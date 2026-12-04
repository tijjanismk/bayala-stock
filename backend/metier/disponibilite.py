"""Stock écrit après un mouvement : un constat, plus un refus (ADR 0027, M-25).

Le stock peut devenir négatif, partout et à toute date : un retrait n'est plus refusé parce
que le stock écrit ne suffit pas (l'ADR 0027 remplace le « jamais négatif » de l'ADR 0004 et
H7). Le service constate le stock présent que le geste laisse, négatif ou non, et le rend
avec l'opération. Le seul refus qui reste est celui des bornes de la colonne
`numeric(12,3)` : au-delà, la base ne saurait pas écrire le solde.
"""

from decimal import Decimal

from .erreurs import RefusMetier
from .quantites import PLAFOND, afficher_quantite, exiger_decimal


def stock_apres_mouvement(solde: Decimal, quantite: Decimal) -> Decimal:
    """Le stock présent après le mouvement : le solde d'avant plus la quantité signée.

    `solde` : stock présent du (site, article), lu sous son verrou ; `quantite` : celle du
    mouvement, négative pour un retrait. Le résultat peut être négatif (ADR 0027) ; il est
    refusé hors de ±`PLAFOND`, le plus grand nombre que la colonne sait écrire (T1040).
    """
    solde = exiger_decimal(solde, "solde")
    apres = solde + exiger_decimal(quantite, "quantité d'un mouvement")
    if apres > PLAFOND:
        raise RefusMetier(
            f"Le stock ne dépasse pas {afficher_quantite(PLAFOND)} : "
            f"il est de {afficher_quantite(solde)}."
        )
    if apres < -PLAFOND:
        raise RefusMetier(
            f"Le stock ne descend pas sous {afficher_quantite(-PLAFOND)} : "
            f"il est de {afficher_quantite(solde)}."
        )
    return apres
