"""Routes « annuler et remplacer » des documents du stock : entrée, correction, stock initial
(A-18, ADR 0020 ; service `stock/remplacement.py`, M-18).

- Porte : superutilisateur actif seulement (`porte_superutilisateur`) ; un compte à qui l'on a
  donné tous les droits reçoit 403.
- En-tête `Idempotency-Key` obligatoire (ADR 0007) : c'est la clé du document corrigé ; le
  même envoi rejoué rend 201 et le même corps, la clé d'un autre auteur 409.
- Corps : `motif` obligatoire (pourquoi on remplace) ; `date_reelle` du corrigé obligatoire,
  jamais `null` (T923, porteur le 2026-12-03) : absente, 422 sous le champ ; les lignes du
  corrigé, toutes à donner.
- Un document inconnu, ou d'une autre sorte que celle du chemin, répond 404 (T922).
- Les routes ne jugent rien : elles lisent le corps, appellent le service, et rendent
  l'original, sa contre-passation et le corrigé, chacun avec ses liens « remplace » et
  « remplacé par » (ADR 0018). Les refus du service sont traduits par `config/erreurs.py`.
"""

from datetime import datetime
from typing import Annotated

from django.http import Http404
from ninja import Field, Router, Schema, Status
from pydantic import BeforeValidator, StrictInt, StrictStr
from pydantic_core import PydanticCustomError

from comptes.perimetre import sites_en_lecture
from comptes.portes import porte_superutilisateur
from config.erreurs import Erreur
from config.idempotence import lire_cle

from .api import (
    ERREURS_ECRITURE,
    LigneSaisie,
    OperationSortie,
    Saisie,
    date_iso,
    detailler,
    operation_lisible,
    paires,
)
from .avertissement import hors_des_corriges, stocks_negatifs
from .models import Nature, Operation
from .remplacement import Remplacement, remplacer_document

router = Router(tags=["stock"])


def date_exigee(valeur: object) -> object:
    """Une date réelle obligatoire (T923) : `null` est refusé comme un champ absent, « Ce champ
    est obligatoire. » ; sinon un texte ISO 8601 avec son fuseau (`date_iso`, T201)."""
    if valeur is None:
        raise PydanticCustomError("missing", "Ce champ est obligatoire.")
    return date_iso(valeur)


DateExigee = Annotated[datetime, BeforeValidator(date_exigee)]


class RemplacementSaisie(Saisie):
    """Le commun des trois corps : motif du remplacement, lignes du corrigé, date réelle."""

    motif: StrictStr = Field(min_length=1, max_length=500)  # contre-passation et corrigé
    motif_du_corrige: StrictStr | None = Field(None, min_length=1, max_length=500)
    date_reelle: DateExigee  # du corrigé, toujours donnée (T923, porteur le 2026-12-03)
    lignes: list[LigneSaisie]


class RemplacementEntreeSaisie(RemplacementSaisie):
    site: StrictInt | None = None  # absent : celui de l'original
    reference: StrictStr | None = None  # absente : celle de l'original


class RemplacementCorrectionSaisie(RemplacementSaisie):
    site: StrictInt | None = None  # absent : celui de l'original


class RemplacementStockInitialSaisie(RemplacementSaisie):
    """Le site d'un stock initial ne change pas (H34) ; son fichier se donne comme à l'import."""

    nom_fichier: StrictStr
    empreinte: StrictStr  # SHA-256 du fichier, 64 caractères hexadécimaux


class RemplacementSortie(Schema):
    original: OperationSortie  # avec « remplacé par »
    contre_passation: OperationSortie
    corrige: OperationSortie  # avec « remplace »


REPONSES = {201: RemplacementSortie, 404: Erreur, **ERREURS_ECRITURE}


def document(request, operation_id: int, nature: str, message: str) -> Operation:
    """L'opération du chemin si elle est de cette nature et lisible ; sinon 404 (T922)."""
    operation = Operation.objects.filter(
        pk=operation_id, nature=nature, site__in=sites_en_lecture(request.user)
    ).first()
    if operation is None:
        raise Http404(message)
    return operation


def sortie(request, remplacement: Remplacement) -> dict:
    """Les trois documents relus après l'écriture : les liens sont ceux de la base ; les
    stocks négatifs laissés, sur le corrigé, et sur la contre-passation pour un article que le
    corrigé ne porte plus (A-30, T1062)."""
    negatifs = stocks_negatifs(remplacement.stocks)  # vides au rejeu (T1063)
    return {
        "original": detailler(operation_lisible(request.user, remplacement.original.pk)),
        "contre_passation": detailler(
            operation_lisible(request.user, remplacement.contre_passation.pk),
            hors_des_corriges(negatifs, [remplacement.corrige]),
        ),
        "corrige": detailler(operation_lisible(request.user, remplacement.corrige.pk), negatifs),
    }


@router.post(
    "/stock/entrees/{operation_id}/remplacement",
    auth=porte_superutilisateur(),
    response=REPONSES,
    operation_id="remplacer_entree",
    summary="Annule et remplace une entrée (superutilisateur ; Idempotency-Key obligatoire)",
)
def remplacer_entree(request, operation_id: int, saisie: RemplacementEntreeSaisie):
    cle = lire_cle(request)
    original = document(request, operation_id, Nature.ENTREE, "Entrée inconnue.")
    fait = remplacer_document(
        request.user,
        original=original.pk,
        cle=cle,
        motif=saisie.motif,
        motif_du_corrige=saisie.motif_du_corrige,
        lignes=paires(saisie.lignes),
        site=saisie.site,
        date_reelle=saisie.date_reelle,
        reference=saisie.reference,
    )
    # Même corps au rejeu (T186), sans l'avertissement, que le rejeu ne constate pas (T1063).
    return Status(201, sortie(request, fait))


@router.post(
    "/stock/corrections/{operation_id}/remplacement",
    auth=porte_superutilisateur(),
    response=REPONSES,
    operation_id="remplacer_correction",
    summary="Annule et remplace une correction (superutilisateur ; Idempotency-Key obligatoire)",
)
def remplacer_correction(request, operation_id: int, saisie: RemplacementCorrectionSaisie):
    cle = lire_cle(request)
    original = document(request, operation_id, Nature.CORRECTION, "Correction inconnue.")
    fait = remplacer_document(
        request.user,
        original=original.pk,
        cle=cle,
        motif=saisie.motif,
        motif_du_corrige=saisie.motif_du_corrige,
        lignes=paires(saisie.lignes),
        site=saisie.site,
        date_reelle=saisie.date_reelle,
    )
    return Status(201, sortie(request, fait))


@router.post(
    "/stock/stock-initial/{operation_id}/remplacement",
    auth=porte_superutilisateur(),
    response=REPONSES,
    operation_id="remplacer_stock_initial",
    summary="Annule et remplace un stock initial (superutilisateur ; Idempotency-Key obligatoire)",
)
def remplacer_stock_initial(request, operation_id: int, saisie: RemplacementStockInitialSaisie):
    cle = lire_cle(request)
    original = document(request, operation_id, Nature.STOCK_INITIAL, "Stock initial inconnu.")
    fait = remplacer_document(
        request.user,
        original=original.pk,
        cle=cle,
        motif=saisie.motif,
        motif_du_corrige=saisie.motif_du_corrige,
        lignes=paires(saisie.lignes),
        date_reelle=saisie.date_reelle,
        nom_fichier=saisie.nom_fichier,
        empreinte=saisie.empreinte,
    )
    return Status(201, sortie(request, fait))
