"""Routes « annuler et remplacer » des documents d'une commande : livraison (avec ses retours),
annulation du non-livré, retour (A-18, ADR 0020 ; service `commandes/remplacement.py`, M-19).

Mêmes règles que `stock/api_remplacement.py` : superutilisateur actif seulement, en-tête
`Idempotency-Key` (la clé du document corrigé ; rejeu : 201 et le même corps ; autre auteur :
409), `motif` obligatoire, `date_reelle` du corrigé obligatoire, jamais `null` (T923, porteur le
2026-12-03), document inconnu ou d'une autre sorte : 404 (T922). La route lit le corps, appelle
le service et rend l'original, sa contre-passation et le corrigé, avec les liens « remplace » et
« remplacé par ».

Une livraison qui a des retours se remplace avec eux (T620) : `retours` en donne un par retour
vivant, désigné par son id, avec sa date réelle, obligatoire elle aussi (A-28). Une ligne
refusée d'un de ces retours porte `retour` (l'id du retour remplacé) en plus de son rang dans
les lignes de ce retour (T925). Les retours vivants se lisent dans `GET …/livraisons` (A-28).
"""

from typing import Literal

from django.http import Http404
from ninja import Field, Router, Schema, Status
from pydantic import StrictInt, StrictStr

from comptes.perimetre import sites_en_lecture
from comptes.portes import porte_superutilisateur
from config.idempotence import lire_cle
from stock.api import LigneSaisie as LigneStricte
from stock.api import OperationSortie, detailler, operation_lisible
from stock.api_remplacement import DateExigee
from stock.avertissement import Negatifs, hors_des_corriges, stocks_negatifs
from stock.remplacement import Remplacement

from .api import (
    ECRITURE,
    AnnulationSortie,
    LivraisonSortie,
    RetourSortie,
    Saisie,
    livraison_lue,
    paires,
    sortie_d_annulation,
    sortie_de_livraison,
    sortie_de_retour,
)
from .models import Annulation, Livraison, Retour
from .remplacement import (
    RemplacementLivraison,
    RetourCorrige,
    remplacer_annulation,
    remplacer_livraison,
    remplacer_retour,
)

router = Router(tags=["commandes"])

MESSAGE_ANNULATION_INCONNUE = "Annulation inconnue."
MESSAGE_RETOUR_INCONNU = "Retour inconnu."


class LigneDeCommandeStricte(Saisie):
    """Une ligne corrigée : l'article, la quantité, et au choix le site de la ligne de
    commande servie ou annulée (ADR 0022) ; absent, la ligne unique de l'article (T640)."""

    article: StrictInt
    quantite: StrictStr = Field(min_length=1, max_length=30)
    site: StrictInt | None = None


class RemplacementSaisie(Saisie):
    motif: StrictStr = Field(min_length=1, max_length=500)  # contre-passation et corrigé
    motif_du_corrige: StrictStr | None = Field(None, min_length=1, max_length=500)
    date_reelle: DateExigee  # du corrigé, toujours donnée (T923, porteur le 2026-12-03)


class LigneDeLivraisonCorrigee(LigneDeCommandeStricte):
    """Une ligne de la livraison corrigée : une quantité vide n'est pas refusée par la saisie,
    sans rang (`champs.quantite`), mais par le service, sous sa ligne (`lignes`, rang, A-28)."""

    quantite: StrictStr = Field(max_length=30)


class RetourRemplace(Saisie):
    """Le retour corrigé d'un retour de la livraison remplacée ; cause et motif : ceux du
    retour remplacé par défaut, quantités toujours à donner (T624). Sa date est obligatoire,
    jamais `null`, comme celle du document corrigé (T923 ; décision par délégation du
    2026-12-03, A-28) ; le refus est `champs.date_reelle`, sans le rang du retour."""

    retour: StrictInt  # id du retour remplacé
    lignes: list[LigneStricte]
    cause: Literal["client", "erreur_saisie"] | None = None
    date_reelle: DateExigee
    motif: StrictStr | None = Field(None, min_length=1, max_length=500)


class RemplacementLivraisonSaisie(RemplacementSaisie):
    site: StrictInt | None = None  # d'où part le corrigé ; absent : celui de l'original
    lignes: list[LigneDeLivraisonCorrigee]
    retours: list[RetourRemplace] = []  # chaque retour vivant de la livraison, ni plus ni moins


class RemplacementAnnulationSaisie(RemplacementSaisie):
    cause: Literal["rupture", "client", "erreur"] | None = None  # absente : celle de l'original
    lignes: list[LigneDeCommandeStricte]


class RemplacementRetourSaisie(RemplacementSaisie):
    cause: Literal["client", "erreur_saisie"] | None = None  # absente : celle de l'original
    lignes: list[LigneStricte]


class RemplacementRetourSortie(Schema):
    original: RetourSortie  # avec « remplacé par »
    contre_passation: OperationSortie
    corrige: RetourSortie  # avec « remplace »


class RemplacementLivraisonSortie(Schema):
    original: LivraisonSortie
    contre_passation: OperationSortie
    corrige: LivraisonSortie
    retours: list[RemplacementRetourSortie]  # par id du retour remplacé croissant


class RemplacementAnnulationSortie(Schema):
    original: AnnulationSortie
    contre_passation: OperationSortie  # sans ligne : une annulation n'a pas de mouvement
    corrige: AnnulationSortie


def _reponses(sortie: type[Schema]) -> dict:
    return {201: sortie, **ECRITURE}


def _triplets(lignes: list[LigneDeCommandeStricte]) -> list[tuple]:
    return [(ligne.article, ligne.quantite, ligne.site) for ligne in lignes]


def _contre_passation(request, remplacement: Remplacement, negatifs: Negatifs | None = None):
    """La contre-passation ; `negatifs` : les stocks négatifs qu'elle seule dit (T1062)."""
    return detailler(operation_lisible(request.user, remplacement.contre_passation.pk), negatifs)


def _sortie_de_retours(
    request,
    remplacement: Remplacement,
    negatifs: Negatifs | None = None,
    pour_la_contre: Negatifs | None = None,
) -> dict:
    """Un retour remplacé ; `negatifs` (A-30) : les stocks négatifs du geste, dits sur le
    corrigé ; `pour_la_contre` : ceux qu'aucun corrigé du geste ne porte, dits sur la
    contre-passation (T1062), calculés ici pour un retour remplacé seul."""
    negatifs = negatifs or {}
    if pour_la_contre is None:
        pour_la_contre = hors_des_corriges(negatifs, [remplacement.corrige])
    return {
        "original": sortie_de_retour(Retour.objects.get(pk=remplacement.original.pk)),
        "contre_passation": _contre_passation(request, remplacement, pour_la_contre),
        "corrige": sortie_de_retour(Retour.objects.get(pk=remplacement.corrige.pk), negatifs),
    }


@router.post(
    "/livraisons/{livraison_id}/remplacement",
    auth=porte_superutilisateur(),
    response=_reponses(RemplacementLivraisonSortie),
    operation_id="remplacer_livraison",
    summary="Annule et remplace une livraison et ses retours (superutilisateur ; Idempotency-Key)",
)
def remplacer_une_livraison(request, livraison_id: int, saisie: RemplacementLivraisonSaisie):
    cle = lire_cle(request)
    livraison = livraison_lue(request, livraison_id)  # 404 « Livraison inconnue. » sinon
    fait: RemplacementLivraison = remplacer_livraison(
        request.user,
        original=livraison.pk,
        cle=cle,
        motif=saisie.motif,
        motif_du_corrige=saisie.motif_du_corrige,
        lignes=_triplets(saisie.lignes),
        site=saisie.site,
        date_reelle=saisie.date_reelle,
        retours=[
            RetourCorrige(
                original=retour.retour,
                lignes=paires(retour.lignes),
                cause=retour.cause,
                date_reelle=retour.date_reelle,
                motif=retour.motif,
            )
            for retour in saisie.retours
        ],
    )
    remplacement = fait.livraison
    # A-30 : le stock laissé par tout le geste, livraison et retours ; vide au rejeu (T1063).
    negatifs = stocks_negatifs(fait.stocks)
    corriges = [remplacement.corrige, *(retour.corrige for retour in fait.retours)]
    pour_la_contre = hors_des_corriges(negatifs, corriges)
    sortie = {
        "original": sortie_de_livraison(Livraison.objects.get(pk=remplacement.original.pk)),
        "contre_passation": _contre_passation(request, remplacement, pour_la_contre),
        "corrige": sortie_de_livraison(Livraison.objects.get(pk=remplacement.corrige.pk), negatifs),
        "retours": [
            _sortie_de_retours(request, retour, negatifs, pour_la_contre) for retour in fait.retours
        ],
    }
    # Même corps au rejeu (T186), sans l'avertissement, que le rejeu ne constate pas (T1063).
    return Status(201, sortie)


@router.post(
    "/annulations/{annulation_id}/remplacement",
    auth=porte_superutilisateur(),
    response=_reponses(RemplacementAnnulationSortie),
    operation_id="remplacer_annulation",
    summary="Annule et remplace une annulation du non-livré (superutilisateur ; Idempotency-Key)",
)
def remplacer_une_annulation(request, annulation_id: int, saisie: RemplacementAnnulationSaisie):
    cle = lire_cle(request)
    annulation = Annulation.objects.filter(
        pk=annulation_id, commande__magasin__in=sites_en_lecture(request.user)
    ).first()
    if annulation is None:
        raise Http404(MESSAGE_ANNULATION_INCONNUE)
    fait = remplacer_annulation(
        request.user,
        original=annulation.pk,
        cle=cle,
        motif=saisie.motif,
        motif_du_corrige=saisie.motif_du_corrige,
        lignes=_triplets(saisie.lignes),
        cause=saisie.cause,
        date_reelle=saisie.date_reelle,
    )
    sortie = {
        "original": sortie_d_annulation(Annulation.objects.get(pk=fait.original.pk)),
        "contre_passation": _contre_passation(request, fait),
        "corrige": sortie_d_annulation(Annulation.objects.get(pk=fait.corrige.pk)),
    }
    return Status(201, sortie)


@router.post(
    "/retours/{retour_id}/remplacement",
    auth=porte_superutilisateur(),
    response=_reponses(RemplacementRetourSortie),
    operation_id="remplacer_retour",
    summary="Annule et remplace un retour (superutilisateur ; Idempotency-Key)",
)
def remplacer_un_retour(request, retour_id: int, saisie: RemplacementRetourSaisie):
    cle = lire_cle(request)
    retour = Retour.objects.filter(
        pk=retour_id, livraison__commande__magasin__in=sites_en_lecture(request.user)
    ).first()
    if retour is None:
        raise Http404(MESSAGE_RETOUR_INCONNU)
    fait = remplacer_retour(
        request.user,
        original=retour.pk,
        cle=cle,
        motif=saisie.motif,
        motif_du_corrige=saisie.motif_du_corrige,
        lignes=paires(saisie.lignes),
        cause=saisie.cause,
        date_reelle=saisie.date_reelle,
    )
    return Status(201, _sortie_de_retours(request, fait, stocks_negatifs(fait.stocks)))
