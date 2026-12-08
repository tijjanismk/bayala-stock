"""Déplacement de marchandise entre sites : brouillon, puis validation ou rejet (ADR 0024, M-23).

Préparer et modifier : qui a `stock.envoyer_transfert` et l'origine dans son périmètre en
écriture ; la destination doit être ouverte et visible (ADR 0032). Ni l'origine ni la
destination n'est un magasin qui ne vend pas son propre stock (ADR 0023). Le brouillon
n'écrit aucun stock et ne réserve rien (ADR 0004, 0015).

Valider et rejeter : qui a `stock.valider_deplacement` (le superutilisateur l'a d'office),
son propre brouillon compris. La validation écrit, dans une seule transaction et à la même
date réelle, l'envoi puis sa réception entière par les gestes du transfert
(`ecrire_envoi`, `ecrire_reception`) : le transit dure zéro seconde. Ses opérations ont pour
auteur le validateur, qui doit pouvoir écrire sur l'origine et sur la destination (T824).
Un manque de stock ne refuse plus la validation : l'origine peut rester à un stock négatif
(ADR 0027). Un refus de ligne (article ou site archivé, borne du solde) garde le rang de la
ligne du déplacement et laisse le brouillon tel quel : rien n'est écrit avant que tout passe.

Verrous, dans l'ordre : le déplacement (`FOR UPDATE`), puis sites, articles et soldes des
deux sites, pris d'un coup (`verrouiller_ensemble`, T70), puis le transfert créé par la
validation, que nul autre ne voit.

Clés (ADR 0007) : la préparation porte la sienne (`Deplacement.cle`, T821) ; la clé de la
validation devient celle de l'opération d'envoi (T823) : la même clé, du même validateur, rend
le déplacement déjà validé sans rien écrire ; d'un autre, ou d'un autre geste, 409.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from comptes.perimetre import SiteNonAutorise, exiger_site, sites_en_lecture
from metier.deplacements import (
    REJETE,
    VALIDE,
    controler_brouillon,
    controler_sites,
    lire_motif_de_rejet,
)
from metier.erreurs import RefusMetier
from metier.quantites import lire_quantite
from metier.referentiels import controler_stock_propre, controler_utilisable
from referentiels.models import Article, Site

from .gestes import _refus, exiger_droit, lire_lignes
from .models import Deplacement, LigneDeplacement, Nature, Operation
from .services import CleDejaUtilisee, Ligne, StockApres, verrouiller_ensemble
from .transferts import DROIT_ENVOI, ecrire_envoi, ecrire_reception, id_de_site

DROIT_PREPARER = DROIT_ENVOI  # stock.envoyer_transfert sur l'origine (ADR 0024)
DROIT_VALIDER = "stock.valider_deplacement"
DEPLACEMENT_INCONNU = "Déplacement inconnu."
AUCUNE_LIGNE = "Un déplacement porte au moins un article."
CONTRAINTE_CLE = "stock_deplacement_cle_unique"


@dataclass(frozen=True)
class Resultat:
    """Le déplacement relu en base, si le geste était déjà fait sous cette clé, et les
    constats de la validation (A-30) : ceux de l'envoi, puis ceux de la réception ; vides au
    rejeu (T1063)."""

    deplacement: Deplacement
    deja_enregistre: bool
    stocks: tuple[StockApres, ...] = ()


def preparer_deplacement(
    utilisateur,
    *,
    origine: Site | int,
    destination: Site | int,
    lignes: Iterable[tuple[object, object]],
    cle: UUID,
) -> Resultat:
    """Crée le brouillon, ou lève `RefusMetier`, `SiteNonAutorise`, `CleDejaUtilisee`."""
    _exiger_cle_et_session(utilisateur, cle)
    deja = _preparation_deja_faite(utilisateur, cle)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT_PREPARER, "de préparer un déplacement")
    site_origine = exiger_site(utilisateur, origine)
    try:  # rien ne sort d'un magasin qui ne vend pas son propre stock (ADR 0023)
        controler_stock_propre(str(site_origine), site_origine.nature, site_origine.vend_son_stock)
    except RefusMetier as refus:
        raise RefusMetier(refus.message, champs={"origine": refus.message}) from None
    destination_id = _destination(utilisateur, site_origine.pk, destination)
    lues = _lire_lignes(lignes, site_origine.pk)

    try:
        with transaction.atomic():
            deplacement = Deplacement.objects.create(
                origine=site_origine,
                destination_id=destination_id,
                auteur=utilisateur,
                cle=cle,
            )
            LigneDeplacement.objects.bulk_create(
                LigneDeplacement(
                    deplacement=deplacement, article_id=ligne.article, quantite=ligne.quantite
                )
                for ligne in lues
            )
    except IntegrityError as erreur:
        # Même clé envoyée deux fois en même temps : l'index unique a fait attendre la seconde.
        if _contrainte(erreur) != CONTRAINTE_CLE:
            raise
        deja = _preparation_deja_faite(utilisateur, cle)
        if deja is None:
            raise
        return deja
    return Resultat(Deplacement.objects.get(pk=deplacement.pk), deja_enregistre=False)


def modifier_deplacement(
    utilisateur,
    deplacement: Deplacement | int,
    *,
    destination: Site | int,
    lignes: Iterable[tuple[object, object]],
) -> Deplacement:
    """Change la destination et les lignes d'un brouillon (l'origine reste, T825). Les lignes
    données remplacent les anciennes : une ligne gardée garde son id, une quantité changée
    est mise à jour, une ligne absente s'efface ; le journal d'audit le voit (ADR 0005)."""
    exiger_droit(utilisateur, DROIT_PREPARER, "de modifier un déplacement")
    with transaction.atomic():
        lu = _verrouiller(utilisateur, deplacement)
        exiger_site(utilisateur, lu.origine_id)
        controler_brouillon(lu.etat, lu.numero)
        destination_id = _destination(utilisateur, lu.origine_id, destination)
        lues = {ligne.article: ligne.quantite for ligne in _lire_lignes(lignes, lu.origine_id)}

        anciennes = {ligne.article_id: ligne for ligne in lu.lignes.all()}
        retirees = [ligne.pk for article, ligne in anciennes.items() if article not in lues]
        LigneDeplacement.objects.filter(pk__in=retirees).delete()
        for article, quantite in lues.items():
            ancienne = anciennes.get(article)
            if ancienne is None:
                LigneDeplacement.objects.create(
                    deplacement=lu, article_id=article, quantite=quantite
                )
            elif ancienne.quantite != quantite:
                ancienne.quantite = quantite
                ancienne.save(update_fields=["quantite"])
        lu.destination_id = destination_id
        lu.modifie_le = timezone.now()
        lu.save(update_fields=["destination", "modifie_le"])
    return Deplacement.objects.get(pk=lu.pk)


def rejeter_deplacement(
    utilisateur, deplacement: Deplacement | int, *, motif: object
) -> Deplacement:
    """Rejette un brouillon, avec son motif ; il est gardé, jamais effacé (ADR 0024)."""
    exiger_droit(utilisateur, DROIT_VALIDER, "de rejeter un déplacement")
    motif = lire_motif_de_rejet(motif)
    with transaction.atomic():
        lu = _verrouiller(utilisateur, deplacement)
        exiger_site(utilisateur, lu.origine_id)
        controler_brouillon(lu.etat, lu.numero)
        lu.etat = REJETE
        lu.validateur = utilisateur
        lu.motif_rejet = motif
        lu.decide_le = timezone.now()
        lu.save(update_fields=["etat", "validateur", "motif_rejet", "decide_le"])
    return Deplacement.objects.get(pk=lu.pk)


def valider_deplacement(
    utilisateur,
    deplacement: Deplacement | int,
    *,
    cle: UUID,
    date_reelle: datetime,
    maintenant: datetime | None = None,
) -> Resultat:
    """Valide un brouillon : écrit l'envoi et sa réception entière, ou lève `RefusMetier`
    (`details["lignes"]` pour une ligne refusée), `SiteNonAutorise`, `CleDejaUtilisee`."""
    _exiger_cle_et_session(utilisateur, cle)
    deja = _validation_deja_faite(utilisateur, cle, deplacement)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT_VALIDER, "de valider un déplacement")
    if not isinstance(date_reelle, datetime):
        raise RefusMetier("La date réelle d'un déplacement est une date et une heure.")

    with transaction.atomic():
        lu = _verrouiller(utilisateur, deplacement)
        # Une même clé envoyée deux fois en même temps attendait ce verrou (ADR 0007).
        deja = _validation_deja_faite(utilisateur, cle, deplacement)
        if deja is not None:
            return deja
        controler_brouillon(lu.etat, lu.numero)
        lignes = list(lu.lignes.order_by("id").values_list("article_id", "quantite"))
        articles = {article for article, _ in lignes}
        sites = {lu.origine_id, lu.destination_id}
        verrouiller_ensemble(sites, articles, {(s, a) for s in sites for a in articles})

        envoi = ecrire_envoi(
            utilisateur,
            site=lu.origine_id,
            site_destination=lu.destination_id,
            date_reelle=date_reelle,
            cle=cle,
            lignes=lignes,
            maintenant=maintenant,
        )
        reception = ecrire_reception(
            utilisateur,
            transfert=envoi.operation.pk,
            site=lu.destination_id,
            avec_deplacement=True,
            date_reelle=envoi.operation.date_reelle,  # la même, relue en base
            cle=uuid.uuid4(),  # geste sans écran : sa clé naît ici (ADR 0007)
            lignes=lignes,  # tout l'envoyé : ni écart ni motif
            maintenant=maintenant,
        )
        lu.etat = VALIDE
        lu.validateur = utilisateur
        lu.decide_le = timezone.now()
        lu.envoi_id = envoi.operation.pk
        lu.save(update_fields=["etat", "validateur", "decide_le", "envoi"])
    return Resultat(
        Deplacement.objects.get(pk=lu.pk),
        deja_enregistre=False,
        stocks=envoi.stocks + reception.stocks,
    )


def deplacements_lisibles(utilisateur):
    """Les déplacements dont l'utilisateur lit l'origine ou la destination (ADR 0009)."""
    sites = sites_en_lecture(utilisateur).values("pk")
    return Deplacement.objects.filter(Q(origine__in=sites) | Q(destination__in=sites))


def _verrouiller(utilisateur, deplacement: Deplacement | int) -> Deplacement:
    """Le déplacement verrouillé (`FOR UPDATE`), s'il est lu par l'utilisateur ; sinon le même
    refus que pour un déplacement inconnu (ADR 0009, T183)."""
    deplacement_id = getattr(deplacement, "pk", deplacement)
    if not isinstance(deplacement_id, int) or isinstance(deplacement_id, bool):
        raise RefusMetier(DEPLACEMENT_INCONNU)
    lu = Deplacement.objects.select_for_update().filter(pk=deplacement_id).first()
    lisibles = set(sites_en_lecture(utilisateur).values_list("pk", flat=True))
    if lu is None or not {lu.origine_id, lu.destination_id} & lisibles:
        raise RefusMetier(DEPLACEMENT_INCONNU)
    return lu


def _exiger_cle_et_session(utilisateur, cle: object) -> None:
    if not isinstance(cle, UUID):
        raise RefusMetier("La clé d'un geste est un UUID.")
    if not utilisateur.is_authenticated or not utilisateur.is_active:
        raise SiteNonAutorise()


def _preparation_deja_faite(utilisateur, cle: UUID) -> Resultat | None:
    deplacement = Deplacement.objects.filter(cle=cle).first()
    if deplacement is None:
        return None
    if deplacement.auteur_id != utilisateur.pk:
        raise CleDejaUtilisee()
    return Resultat(deplacement, deja_enregistre=True)


def _validation_deja_faite(utilisateur, cle: UUID, demande: Deplacement | int) -> Resultat | None:
    """Le déplacement validé sous cette clé, ou `None` ; `CleDejaUtilisee` si la clé est celle
    d'un autre auteur, d'une opération qui n'est pas l'envoi d'un déplacement, ou de la
    validation d'un autre déplacement que celui demandé (T823)."""
    operation = Operation.objects.filter(cle=cle).first()
    if operation is None:
        return None
    deplacement = Deplacement.objects.filter(envoi_id=operation.pk).first()
    if (
        deplacement is None
        or operation.nature != Nature.ENVOI
        or operation.auteur_id != utilisateur.pk
        or deplacement.pk != getattr(demande, "pk", demande)
    ):
        raise CleDejaUtilisee()
    return Resultat(deplacement, deja_enregistre=True)


def _destination(utilisateur, origine: int, destination: object) -> int:
    """L'id d'une destination existante et ouverte, autre que l'origine, ou `RefusMetier`."""
    destination_id = id_de_site(destination)
    site = sites_en_lecture(utilisateur).filter(pk=destination_id).first()
    if site is None:
        raise RefusMetier(
            "Site de destination inconnu.", champs={"destination": "Site de destination inconnu."}
        )
    controler_sites(origine, site.pk)
    try:
        controler_utilisable(site.archive, str(site))
        # Un magasin qui ne vend pas son stock ne reçoit rien (ADR 0023) : dit dès le
        # brouillon ; le service unique le refuse encore à la validation (T804).
        controler_stock_propre(str(site), site.nature, site.vend_son_stock)
    except RefusMetier as refus:
        raise RefusMetier(refus.message, champs={"destination": refus.message}) from None
    return site.pk


def _lire_lignes(lignes: Iterable[tuple[object, object]], origine: int) -> list[Ligne]:
    """Les lignes saisies (`lire_lignes`), un article archivé refusé à son rang."""
    lues = lire_lignes(lignes, lire_quantite, AUCUNE_LIGNE, origine)
    articles = Article.objects.in_bulk({ligne.article for ligne in lues})
    refus = []
    for rang, ligne in enumerate(lues, start=1):
        article = articles[ligne.article]
        try:
            controler_utilisable(article.archive, str(article))
        except RefusMetier as erreur:
            refus.append(_refus(rang, article, origine, erreur.message))
    if refus:
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)
    return lues


def _contrainte(erreur: IntegrityError) -> str | None:
    diagnostic = getattr(erreur.__cause__, "diag", None)
    return getattr(diagnostic, "constraint_name", None)
