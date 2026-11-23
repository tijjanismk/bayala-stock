"""Geste « stock initial » : le stock d'un site à son ouverture, importé une fois (H10, H34, M-5).

Ordre (T90, `stock/gestes.py`) : clé déjà connue (rejeu rendu tel quel, avant le
droit, T72) ; droit `stock.importer_stock_initial` ; nom et empreinte du fichier
(référence, T91) ; lignes, une ligne à zéro étant ignorée (T93) et au moins un
article non nul exigé (H53) ; site dans le périmètre ; puis, dans une
transaction : verrou exclusif du site, rejeu relu, refus si le site a déjà une
opération ou un mouvement (T92), et un seul appel au service de M-3, qui juge la
date, l'archivage et le plafond. Le fichier Excel est lu par I-3 : ce geste
reçoit des lignes déjà lues, et le fichier n'est pas gardé.
"""

import re
from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import connection, transaction

from comptes.perimetre import exiger_site
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from referentiels.models import Site

from .gestes import exiger_droit, lire_lignes, rejeu
from .models import Mouvement, Nature, Operation
from .services import Enregistrement, enregistrer_operation

DROIT = "stock.importer_stock_initial"
LONGUEUR_REFERENCE = Operation._meta.get_field("reference").max_length
_EMPREINTE = re.compile(r"[0-9a-fA-F]{64}")
_ZERO_ECRIT = re.compile(r"0+(\.0{1,3})?")  # forme acceptée par `lire_quantite`, valeur nulle


def importer_stock_initial(
    utilisateur,
    *,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    nom_fichier: str,
    empreinte: str,
    maintenant: datetime | None = None,
) -> Enregistrement:
    """Enregistre le stock initial du site, ou lève `RefusMetier`, `SiteNonAutorise`,
    `CleDejaUtilisee`."""
    deja = rejeu(utilisateur, cle, Nature.STOCK_INITIAL)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT, "d'importer le stock initial")
    reference = reference_du_fichier(nom_fichier, empreinte)
    aucune = "Un stock initial porte au moins un article de quantité non nulle (H53)."
    lues = [
        ligne for ligne in lire_lignes(lignes, _lire_ou_zero, aucune, site) if ligne.quantite != 0
    ]
    if not lues:
        raise RefusMetier(aucune)
    site_operation = exiger_site(utilisateur, site)

    with transaction.atomic():
        _verrouiller_site(site_operation.pk)
        # Même clé envoyée deux fois en même temps : la seconde attendait le verrou.
        deja = rejeu(utilisateur, cle, Nature.STOCK_INITIAL)
        if deja is not None:
            return deja
        _exiger_site_vierge(site_operation.pk)
        return enregistrer_operation(
            utilisateur,
            nature=Nature.STOCK_INITIAL,
            site=site_operation,
            date_reelle=date_reelle,
            cle=cle,
            lignes=lues,
            reference=reference,
            maintenant=maintenant,
        )


def reference_du_fichier(nom_fichier: object, empreinte: object) -> str:
    """« <nom> (SHA-256 <empreinte>) », 200 caractères au plus ; un nom trop long est
    tronqué et finit par « … », l'empreinte identifiant le fichier (T91)."""
    if not isinstance(empreinte, str) or not _EMPREINTE.fullmatch(empreinte):
        raise RefusMetier("L'empreinte du fichier est un SHA-256 en 64 caractères hexadécimaux.")
    if not isinstance(nom_fichier, str):
        raise RefusMetier("Le nom du fichier est un texte.")
    nom = nom_fichier.strip()
    if not nom:
        raise RefusMetier("Le stock initial porte le nom du fichier importé.")
    if "\x00" in nom:
        raise RefusMetier("Le nom du fichier ne contient pas de caractère nul.")
    suffixe = f" (SHA-256 {empreinte.lower()})"
    place = LONGUEUR_REFERENCE - len(suffixe)
    if len(nom) > place:
        nom = nom[: place - 1].rstrip() + "…"
    return nom + suffixe


def _lire_ou_zero(valeur: object) -> Decimal:
    """Zéro strict (une valeur que `lire_quantite` accepterait si elle n'était pas nulle)
    rendu tel quel, pour être retiré ; toute autre valeur lue par `lire_quantite` (T93)."""
    if _est_zero_strict(valeur):
        return Decimal("0.000")
    return lire_quantite(valeur)


def _est_zero_strict(valeur: object) -> bool:
    if isinstance(valeur, bool | float):
        return False
    if isinstance(valeur, int):
        return valeur == 0
    if isinstance(valeur, str):
        return _ZERO_ECRIT.fullmatch(valeur) is not None
    if isinstance(valeur, Decimal):
        exposant = valeur.as_tuple().exponent
        return (
            valeur.is_finite()
            and valeur.is_zero()
            and not valeur.is_signed()
            and isinstance(exposant, int)
            and exposant >= -3
        )
    return False


def _verrouiller_site(site_id: int) -> None:
    """Verrou exclusif du site (T92) : les gestes du site, qui le prennent en partage
    (T70), attendent la fin de l'import ; posé avant les verrous du service."""
    with connection.cursor() as curseur:
        curseur.execute(f"SELECT id FROM {Site._meta.db_table} WHERE id = %s FOR UPDATE", [site_id])


def _exiger_site_vierge(site_id: int) -> None:
    """Le stock initial vient avant tout autre geste du site (H34) ; un mouvement en
    transit venu d'un autre site compte aussi."""
    if Operation.objects.filter(site_id=site_id, nature=Nature.STOCK_INITIAL).exists():
        raise RefusMetier("Ce site a déjà son stock initial (H34).")
    if (
        Operation.objects.filter(site_id=site_id).exists()
        or Mouvement.objects.filter(site_id=site_id).exists()
    ):
        raise RefusMetier(
            "Ce site a déjà des opérations ou du stock : "
            "le stock initial vient avant tout autre geste (H34)."
        )
