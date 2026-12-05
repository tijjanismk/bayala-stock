"""Règles des documents PDF (ADR 0028) : le plafond de lignes d'un document.

Porteur, 2026-12-05 : 5 000 lignes au plus, pour un bon comme pour un rapport (A-35). Mesuré
en revue d'A-33 : un bon de 5 000 lignes sort en 7 s, un de 20 000 (un stock initial importé)
en 72 s et 572 pages. Au-delà, le document est refusé avec un message qui dit quoi faire.
"""

from .erreurs import RefusMetier

MAX_LIGNES_PDF = 5_000
MESSAGE_BON_TROP_LONG = (
    "Ce bon dépasse 5 000 lignes : consultez l'opération à l'écran ou exportez le stock en Excel."
)


def controler_lignes_du_bon(nombre: int) -> None:
    """Refuse un bon de plus de `MAX_LIGNES_PDF` lignes (lu à l'appel : un test le baisse)."""
    if nombre > MAX_LIGNES_PDF:
        raise RefusMetier(MESSAGE_BON_TROP_LONG)
