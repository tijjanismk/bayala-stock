"""Geste « stock initial » : le stock d'un site à son ouverture, importé une fois (H10, H34, M-5).

Ordre (T90, `stock/gestes.py`) : clé déjà connue (rejeu rendu tel quel, avant le
droit, T72) ; droit `stock.importer_stock_initial` ; nom et empreinte du fichier
(référence, T91) ; lignes, une ligne à zéro étant ignorée (T93) et au moins un
article non nul exigé (H53) ; site dans le périmètre ; puis, dans une
transaction : verrou exclusif du site, rejeu relu, refus si le site a déjà une
opération à lui (T92), refus si le même fichier (même empreinte) a fait le stock
initial d'un autre site (H61 ; deux imports simultanés : index unique de
`stock/0005`, T165), et un seul appel au service de M-3, qui juge la date,
l'archivage et le plafond ; les rangs de ses refus sont ramenés à ceux des lignes
reçues. Le fichier Excel est lu par I-3 : M-5 ne reçoit pas le fichier ; sa
conservation relève d'I-3.
"""

import re
from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from django.db import connection, transaction

from comptes.perimetre import exiger_site
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite_ou_zero
from referentiels.models import Site

from .gestes import exiger_droit, lire_lignes, rejeu
from .models import Nature, Operation
from .services import Enregistrement, enregistrer_operation

DROIT = "stock.importer_stock_initial"
LONGUEUR_REFERENCE = Operation._meta.get_field("reference").max_length
_EMPREINTE = re.compile(r"[0-9a-fA-F]{64}")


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
    # Rang de chaque ligne retenue dans les lignes reçues : le service numérote les siennes.
    rangs, lues = [], []
    for rang, ligne in enumerate(lire_lignes(lignes, lire_quantite_ou_zero, aucune, site), 1):
        if ligne.quantite != 0:
            rangs.append(rang)
            lues.append(ligne)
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
        _exiger_fichier_neuf(reference)
        try:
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
        except RefusMetier as refus:
            for ligne in refus.details.get("lignes", []):
                ligne["rang"] = rangs[ligne["rang"] - 1]
            raise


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


def _exiger_fichier_neuf(reference: str, sauf_site: int | None = None) -> None:
    """Un fichier déjà importé pour un site (même empreinte) est refusé pour un autre,
    avec le nom du site déjà fait (H61). La référence finit par l'empreinte (T91).
    `sauf_site` : le site dont on remplace le stock initial, qui peut reprendre son fichier
    (ADR 0020, M-18)."""
    empreinte = reference[reference.rindex(" (SHA-256 ") :]
    deja = (
        Operation.objects.filter(nature=Nature.STOCK_INITIAL, reference__endswith=empreinte)
        .exclude(site_id=sauf_site)
        .select_related("site")
        .first()
    )
    if deja is not None:
        raise RefusMetier(
            f"Ce fichier a déjà servi au stock initial du site « {deja.site} » (H61).",
            site_id=deja.site_id,
        )


def _verrouiller_site(site_id: int) -> None:
    """Verrou exclusif du site (T92) : les gestes du site, qui le prennent en partage
    (T70), attendent la fin de l'import ; posé avant les verrous du service."""
    with connection.cursor() as curseur:
        curseur.execute(f"SELECT id FROM {Site._meta.db_table} WHERE id = %s FOR UPDATE", [site_id])


def _exiger_site_vierge(site_id: int) -> None:
    """Une seule opération par site, avant toute autre (H34) : seules comptent les
    opérations du site ; un transit entrant, venu d'un envoi d'un autre site, ne bloque
    pas son stock initial (T92)."""
    if Operation.objects.filter(site_id=site_id, nature=Nature.STOCK_INITIAL).exists():
        raise RefusMetier("Ce site a déjà son stock initial (H34).")
    if Operation.objects.filter(site_id=site_id).exists():
        raise RefusMetier(
            "Ce site a déjà des opérations : le stock initial vient avant tout autre geste (H34)."
        )
