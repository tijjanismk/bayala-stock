"""Geste « correction » : ajustement du stock d'un site (H9, M-4, T75).

Ordre : superutilisateur actif, clé déjà connue (`stock/gestes.py`), puis lignes et quantités
signées (`lire_quantite_signee`, T76) et motif obligatoire ; puis un seul appel au
service de M-3, qui ne refuse rien faute de stock : une correction peut laisser un
stock négatif, même à une date passée (ADR 0027).
Une correction qui répare un geste en cite le numéro dans son motif (ADR 0003,
« entrée en trop ou en double ») ; aucun lien en base.
"""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from comptes.portes import DROIT_SUPERUTILISATEUR, MESSAGE_SUPERUTILISATEUR
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite_signee
from referentiels.models import Site

from .gestes import lire_lignes, rejeu
from .models import Nature
from .services import Enregistrement, enregistrer_operation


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
    if not (utilisateur.is_active and utilisateur.is_superuser):
        raise RefusMetier(MESSAGE_SUPERUTILISATEUR, droit=DROIT_SUPERUTILISATEUR)
    deja = rejeu(utilisateur, cle, Nature.CORRECTION)
    if deja is not None:
        return deja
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
