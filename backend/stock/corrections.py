"""Geste « correction » : ajustement du stock d'un site (H9, M-4, T75).

Ordre (`stock/gestes.py`) : clé déjà connue (rejeu rendu tel quel, avant le
droit, T72) ; droit `stock.corriger_stock` (T77 ; un utilisateur inactif reçoit
ce refus, pas `SiteNonAutorise`) ; lignes et quantités signées
(`lire_quantite_signee`, T76) ; motif obligatoire ; puis un seul appel au
service de M-3, qui ne refuse rien faute de stock : une correction peut laisser un
stock négatif, même à une date passée (ADR 0027).
Une correction qui répare un geste en cite le numéro dans son motif (ADR 0003,
« entrée en trop ou en double ») ; aucun lien en base.
"""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite_signee
from referentiels.models import Site

from .gestes import exiger_droit, lire_lignes, rejeu
from .models import Nature
from .services import Enregistrement, enregistrer_operation

DROIT = "stock.corriger_stock"


def corriger_stock(
    utilisateur,
    *,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    motif: str,
    maintenant: datetime | None = None,
) -> Enregistrement:
    """Enregistre une correction, ou lève `RefusMetier`, `SiteNonAutorise`, `CleDejaUtilisee`."""
    deja = rejeu(utilisateur, cle, Nature.CORRECTION)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT, "de corriger le stock")
    lues = lire_lignes(
        lignes, lire_quantite_signee, "Une correction porte au moins un article.", site
    )
    if not isinstance(motif, str) or not motif.strip():
        raise RefusMetier("Une correction porte un motif.")
    return enregistrer_operation(
        utilisateur,
        nature=Nature.CORRECTION,
        site=site,
        date_reelle=date_reelle,
        cle=cle,
        lignes=lues,
        motif=motif.strip(),
        maintenant=maintenant,
    )
