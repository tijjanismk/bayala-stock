"""Geste « entrée » : arrivée de marchandise sur un site (H8, M-4, T75).

Ordre (`stock/gestes.py`) : clé déjà connue (le rejeu est rendu tel quel, avant
le droit, T72) ; droit `stock.saisir_entree` (T77 ; un utilisateur inactif reçoit
ce refus « pas le droit », pas `SiteNonAutorise`) ; lignes et quantités strictement positives
(`lire_quantite`) ; référence libre, facultative (H50), 200 caractères au plus
(T78) ; puis un seul appel au service de M-3, qui juge le site, la date,
l'archivage et les doublons, et écrit l'opération et ses mouvements.
"""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from referentiels.models import Site

from .gestes import exiger_droit, lire_lignes, rejeu
from .models import Nature, Operation
from .services import Enregistrement, enregistrer_operation

DROIT = "stock.saisir_entree"
LONGUEUR_REFERENCE = Operation._meta.get_field("reference").max_length


def saisir_entree(
    utilisateur,
    *,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    reference: str = "",
    maintenant: datetime | None = None,
) -> Enregistrement:
    """Enregistre une entrée, ou lève `RefusMetier`, `SiteNonAutorise`, `CleDejaUtilisee`."""
    deja = rejeu(utilisateur, cle, Nature.ENTREE)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT, "d'enregistrer une entrée")
    lues = lire_lignes(lignes, lire_quantite, "Une entrée porte au moins un article.", site)
    if not isinstance(reference, str):
        raise RefusMetier("La référence d'une entrée est un texte.")
    reference = reference.strip()
    if len(reference) > LONGUEUR_REFERENCE:
        raise RefusMetier(f"La référence d'une entrée a {LONGUEUR_REFERENCE} caractères au plus.")
    return enregistrer_operation(
        utilisateur,
        nature=Nature.ENTREE,
        site=site,
        date_reelle=date_reelle,
        cle=cle,
        lignes=lues,
        reference=reference,
        maintenant=maintenant,
    )
