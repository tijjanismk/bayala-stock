"""Geste « entrée » : arrivée de marchandise sur un site (H8, M-4, T75).

Ordre : clé déjà connue (le rejeu est rendu tel quel, avant le droit, T72) ;
droit `stock.saisir_entree` (T77) ; lignes et quantités strictement positives
(`lire_quantite`) ; référence libre, facultative (H50), 200 caractères au plus
(T78) ; puis un seul appel au service de M-3, qui juge le site, la date,
l'archivage et les doublons, et écrit l'opération et ses mouvements.
"""

from collections.abc import Callable, Iterable
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from referentiels.models import Site

from .models import Nature, Operation
from .services import Enregistrement, Ligne, enregistrer_operation, operation_deja_enregistree

DROIT = "stock.saisir_entree"
LONGUEUR_REFERENCE = Operation._meta.get_field("reference").max_length


def rejeu(utilisateur, cle: object, nature: str) -> Enregistrement | None:
    """L'opération déjà enregistrée sous cette clé, ou `None` (ADR 0007, T72).

    Une clé qui n'est pas un UUID, ou un utilisateur inactif, sont laissés au service,
    qui les refuse."""
    if not isinstance(cle, UUID) or not utilisateur.is_authenticated or not utilisateur.is_active:
        return None
    return operation_deja_enregistree(utilisateur, cle, nature)


def exiger_droit(utilisateur, droit: str, geste: str) -> None:
    """Refus lisible, pas une exception de Django : l'API choisira son code (T77)."""
    if not utilisateur.has_perm(droit):
        raise RefusMetier(f"Vous n'avez pas le droit {geste}.", droit=droit)


def lire_lignes(
    lignes: Iterable[tuple[object, object]], lire: Callable[[object], Decimal], aucune: str
) -> list[Ligne]:
    """Lit les paires (id de l'article, quantité saisie) ; un refus nomme sa ligne (T75)."""
    lues = []
    for rang, paire in enumerate(lignes, start=1):
        try:
            article, quantite = paire
        except TypeError, ValueError:
            raise RefusMetier(f"Ligne {rang} : un article et une quantité.", rang=rang) from None
        if not isinstance(article, int) or isinstance(article, bool):
            raise RefusMetier(f"Ligne {rang} : article inconnu.", rang=rang)
        try:
            lues.append(Ligne(article=article, quantite=lire(quantite)))
        except RefusMetier as erreur:
            raise RefusMetier(f"Ligne {rang} : {erreur.message}", rang=rang) from None
    if not lues:
        raise RefusMetier(aucune)
    return lues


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
    lues = lire_lignes(lignes, lire_quantite, "Une entrée porte au moins un article.")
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
