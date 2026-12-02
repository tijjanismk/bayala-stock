"""Règles pures d'un déplacement entre sites (ADR 0024, M-23).

Un déplacement se prépare en brouillon, hors du stock ; il se modifie et se rejette tant
qu'il est brouillon ; validé ou rejeté, il ne change plus. Un rejet porte un motif. L'origine
et la destination sont deux sites différents (H12). Le stock se juge à la validation, par le
service unique du stock, jamais ici (ADR 0004).
"""

from .erreurs import RefusMetier

BROUILLON = "brouillon"
VALIDE = "valide"
REJETE = "rejete"
ETATS = (BROUILLON, VALIDE, REJETE)
LIBELLES = {BROUILLON: "brouillon", VALIDE: "validé", REJETE: "rejeté"}
MOTIF_MAX = 500  # comme le motif d'un retour ou d'une réception


def controler_brouillon(etat: str, numero: str) -> None:
    """Refuse tout changement d'un déplacement qui n'est plus un brouillon (ADR 0024)."""
    if etat not in ETATS:
        raise RefusMetier("État de déplacement inconnu.", etat=etat)
    if etat != BROUILLON:
        raise RefusMetier(
            f"Le déplacement {numero} est {LIBELLES[etat]} : il ne change plus.", etat=etat
        )


def controler_sites(origine: int, destination: int) -> None:
    """Un déplacement va vers un autre site que son origine (H12)."""
    if origine == destination:
        raise RefusMetier(
            "Un déplacement va vers un autre site que celui d'où part la marchandise (H12).",
            champs={"destination": "Choisissez un autre site que l'origine."},
        )


def lire_motif_de_rejet(motif: object) -> str:
    """Le motif d'un rejet, sans espaces autour, ou `RefusMetier` : vide, trop long, pas un
    texte, ou fait d'un caractère que la base refuse."""
    if not isinstance(motif, str):
        _refuser_le_motif("Le motif d'un rejet est un texte.")
    motif = motif.strip()
    if not motif:
        _refuser_le_motif("Un rejet porte un motif.")
    if len(motif) > MOTIF_MAX:
        _refuser_le_motif(f"Un motif tient en {MOTIF_MAX} caractères au plus.")
    if "\x00" in motif or not _encodable(motif):
        _refuser_le_motif("Un motif ne contient que des caractères valides.")
    return motif


def _refuser_le_motif(message: str):
    raise RefusMetier(message, champs={"motif": message})


def _encodable(texte: str) -> bool:
    try:
        texte.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True
