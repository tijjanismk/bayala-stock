"""Geste « annuler et remplacer » d'un transfert : envoi et réception (ADR 0020, M-20).

Même geste que M-18 (`stock/remplacement.py`), réservé au superutilisateur actif : rien de
validé ne change ni ne s'efface ; le serveur écrit, dans une seule transaction, les
contre-passations des originaux (mêmes mouvements, signes inverses, transit compris, date
réelle de l'original) et les documents corrigés, passés par le service unique de M-3.

Un envoi non reçu se remplace seul : contre-passation de l'envoi, puis nouvel envoi avec son
`Transfert`. Un envoi reçu ne se remplace pas sans sa réception, et une réception ne se
remplace pas sans son envoi : les deux se remplacent ensemble, en quatre écritures
(contre-passation de la réception, de l'envoi ; nouvel envoi ; nouvelle réception), car la
réception d'un envoi est unique (H11, `Reception.transfert`) : la réception corrigée se
rattache à l'envoi corrigé. L'original peut être l'envoi ou la réception ; le corrigé reprend
les lignes, le site, la destination et la date de l'envoi remplacé sauf si on les change ; la
réception corrigée est rejugée contre l'envoi corrigé (reçu au plus l'envoyé, écart avec
motif, retour à l'expéditeur, date de la réception après celle de l'envoi : H37, H33, H60).

Ordre (T6xx) : superutilisateur, clé, motif ; original connu, envoi ou réception ; puis, dans
une transaction : verrou du transfert (`FOR UPDATE`, comme la réception, T98), des opérations
remplacées, clé déjà connue (le rejeu rend le remplacement tel quel), originaux pas encore
remplacés, réception présente ou absente d'accord avec l'envoi, lecture et contrôle des
lignes corrigées, verrous des sites, articles et soldes de toutes les écritures pris d'un
coup, puis les écritures : d'abord celles qui ne retirent rien du stock présent (le transit
n'est jamais contrôlé), pour que les autres soient jugées sur l'état final.

Les quatre clés se déduisent de celle du geste, qui est celle de l'envoi corrigé (ADR 0007).
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from metier.dates import controler_ordre
from metier.erreurs import RefusMetier
from metier.numeros import numero_operation
from metier.quantites import lire_quantite, lire_quantite_ou_zero
from referentiels.models import Site

from .gestes import lire_lignes, rejeu
from .models import Mouvement, Nature, Operation, Reception, Transfert
from .remplacement import (
    Remplacement,
    cle_de_la_contre_passation,
    cle_derivee,
    ecrire_contre,
    est_id,
    exiger_non_remplace,
    lignes_inverses,
    lire_geste,
)
from .services import CleDejaUtilisee, Ligne, verrouiller_ensemble
from .transferts import (
    DROIT_CORRIGER,
    au_rang_de_la_saisie,
    controler_destination,
    id_de_site,
    juger_reception,
    lignes_de_l_envoi,
    lignes_de_la_reception,
)

ROLE_CONTRE_RECEPTION = "contre-reception"
ROLE_RECEPTION = "reception"


@dataclass(frozen=True)
class ReceptionCorrigee:
    """La réception corrigée d'un envoi reçu : `lignes` porte chaque article de l'envoi corrigé
    avec sa quantité reçue, zéro compris. Par défaut : le rôle (destination, ou origine pour un
    retour à l'expéditeur), la date et le motif de la réception remplacée."""

    lignes: Iterable[tuple[object, object]]
    site: Site | int | None = None
    date_reelle: datetime | None = None
    motif: str | None = None


@dataclass(frozen=True)
class RemplacementTransfert:
    """Ce que rend le geste : le remplacement de l'envoi, et celui de sa réception s'il y en a
    une ; `deja_enregistre` est vrai pour un rejeu de la clé, qui n'écrit rien."""

    envoi: Remplacement
    reception: Remplacement | None
    deja_enregistre: bool


@dataclass(frozen=True)
class _Ecriture:
    """Une des écritures du geste : ses lignes, et de quoi l'écrire."""

    lignes: list[Ligne]
    site: int
    ecrire: Callable[[], Operation]

    @property
    def retire_du_stock(self) -> bool:
        return any(ligne.quantite < 0 and not ligne.en_transit for ligne in self.lignes)


def remplacer_transfert(
    utilisateur,
    *,
    original: Operation | int,
    cle: UUID,
    motif: str,
    lignes: Iterable[tuple[object, object]] | None = None,
    site: Site | int | None = None,
    site_destination: Site | int | None = None,
    date_reelle: datetime | None = None,
    reception: ReceptionCorrigee | None = None,
    maintenant: datetime | None = None,
) -> RemplacementTransfert:
    """Remplace un envoi (et sa réception), ou lève `RefusMetier`, `SiteNonAutorise`,
    `CleDejaUtilisee`.

    `original` : l'envoi ou la réception, opération ou id. `motif` : pourquoi, obligatoire ;
    écrit sur les contre-passations et sur l'envoi corrigé. `lignes`, `site`, `site_destination`,
    `date_reelle` : ceux de l'envoi remplacé par défaut. `reception` : obligatoire si l'envoi est
    reçu, refusée sinon.
    """
    motif = lire_geste(utilisateur, cle, motif)
    maintenant = maintenant or timezone.now()
    pk = getattr(original, "pk", original)
    lu = Operation.objects.filter(pk=pk).first() if est_id(pk) else None
    if lu is None:
        raise RefusMetier("Document inconnu.")
    transfert_id = _transfert_de(lu)
    if date_reelle is not None and not isinstance(date_reelle, datetime):
        raise RefusMetier("La date réelle d'un envoi est une date et une heure.")

    with transaction.atomic():
        # Le verrou du transfert d'abord, comme la réception (T98) : une réception et un
        # remplacement du même envoi s'attendent ; puis les opérations remplacées, par id.
        envoi = (
            Transfert.objects.select_for_update(of=("self",))
            .select_related("operation")
            .filter(pk=transfert_id)
            .first()
        )
        if envoi is None:
            raise RefusMetier("Document inconnu.")
        recue = Reception.objects.select_related("operation").filter(transfert=envoi).first()
        e1 = envoi.operation
        r1 = recue.operation if recue is not None else None
        locked = {e1.pk} | ({r1.pk} if r1 is not None else set())
        list(Operation.objects.select_for_update(of=("self",)).filter(pk__in=locked).order_by("pk"))

        deja = rejeu(utilisateur, cle, Nature.ENVOI)
        if deja is not None:
            return _rejeu(e1, r1, deja.operation)
        exiger_non_remplace(e1)
        if r1 is not None:
            exiger_non_remplace(r1)
        _exiger_reception_d_accord(e1, r1, reception)

        origine = e1.site_id if site is None else _site(site, "Site d'origine inconnu.")
        destination = controler_destination(
            origine, envoi.site_destination_id if site_destination is None else site_destination
        )
        date_envoi = e1.date_reelle if date_reelle is None else date_reelle
        lues = _lignes_de_l_envoi_corrige(e1, lignes, origine)

        ecritures: list[_Ecriture] = []
        corrige_envoi: dict = {}
        corrige_reception: dict = {}
        contre_envoi: dict = {}
        contre_reception: dict = {}

        lignes_envoi, rangs_envoi = lignes_de_l_envoi(lues, destination)

        def ecrire_envoi() -> Operation:
            enregistrement = au_rang_de_la_saisie(
                rangs_envoi,
                utilisateur,
                nature=Nature.ENVOI,
                site=origine,
                date_reelle=date_envoi,
                cle=cle,
                lignes=lignes_envoi,
                motif=motif,
                maintenant=maintenant,
                remplace=e1.pk,
                date_libre=True,
            )
            corrige_envoi["operation"] = enregistrement.operation
            return enregistrement.operation

        def ecrire_contre_envoi() -> Operation:
            contre_envoi["operation"] = ecrire_contre(
                utilisateur,
                e1,
                cle_de_la_contre_passation(cle),
                lignes_inverses(e1, avec_transit=True),
                motif,
                maintenant,
            ).operation
            return contre_envoi["operation"]

        ecritures.append(_Ecriture(lignes_envoi, origine, ecrire_envoi))
        ecritures.append(
            _Ecriture(lignes_inverses(e1, avec_transit=True), e1.site_id, ecrire_contre_envoi)
        )

        if r1 is not None:
            site_r, date_r, motif_r, lues_r = _reception_corrigee(
                utilisateur, reception, r1, e1, origine, destination, date_envoi, lues
            )
            envoye = {ligne.article: ligne.quantite for ligne in sorted(lues, key=_par_article)}
            lignes_r, rangs_r = lignes_de_la_reception(envoye, lues_r, destination)

            def ecrire_reception() -> Operation:
                enregistrement = au_rang_de_la_saisie(
                    rangs_r,
                    utilisateur,
                    nature=Nature.RECEPTION,
                    site=site_r,
                    date_reelle=date_r,
                    cle=cle_derivee(cle, ROLE_RECEPTION),
                    lignes=lignes_r,
                    motif=motif_r,
                    maintenant=maintenant,
                    remplace=r1.pk,
                    date_libre=True,
                )
                corrige_reception["operation"] = enregistrement.operation
                return enregistrement.operation

            def ecrire_contre_reception() -> Operation:
                contre_reception["operation"] = ecrire_contre(
                    utilisateur,
                    r1,
                    cle_derivee(cle, ROLE_CONTRE_RECEPTION),
                    lignes_inverses(r1, avec_transit=True),
                    motif,
                    maintenant,
                ).operation
                return contre_reception["operation"]

            ecritures.append(_Ecriture(lignes_r, site_r, ecrire_reception))
            ecritures.append(
                _Ecriture(
                    lignes_inverses(r1, avec_transit=True), r1.site_id, ecrire_contre_reception
                )
            )

        _verrouiller(ecritures)
        for ecriture in sorted(ecritures, key=lambda e: e.retire_du_stock):  # stable
            ecriture.ecrire()

        nouvel_envoi = Transfert.objects.create(
            operation=corrige_envoi["operation"], site_destination_id=destination
        )
        if r1 is not None:
            Reception.objects.create(
                operation=corrige_reception["operation"], transfert=nouvel_envoi
            )

    envoi_remplace = Remplacement(e1, contre_envoi["operation"], corrige_envoi["operation"], False)
    reception_remplacee = (
        Remplacement(r1, contre_reception["operation"], corrige_reception["operation"], False)
        if r1 is not None
        else None
    )
    return RemplacementTransfert(envoi_remplace, reception_remplacee, deja_enregistre=False)


def _transfert_de(original: Operation) -> int:
    """L'envoi d'un envoi ou d'une réception ; les autres documents ne se remplacent pas ici."""
    if original.nature == Nature.CONTRE_PASSATION:
        raise RefusMetier("Une contre-passation ne se remplace pas : elle défait l'original.")
    if original.nature == Nature.ENVOI:
        return original.pk
    if original.nature == Nature.RECEPTION:
        transfert_id = (
            Reception.objects.filter(operation=original)
            .values_list("transfert_id", flat=True)
            .first()
        )
        if transfert_id is None:
            raise RefusMetier("Document inconnu.")
        return transfert_id
    raise RefusMetier(
        f"« {Nature(original.nature).label} » ne se remplace pas par ce geste : "
        "seuls l'envoi et la réception d'un transfert le permettent (M-20)."
    )


def _exiger_reception_d_accord(e1: Operation, r1: Operation | None, reception) -> None:
    """Un envoi reçu ne se remplace pas sans sa réception, ni un envoi non reçu avec une."""
    if r1 is not None and reception is None:
        raise RefusMetier(
            f"{numero_operation(e1.nature, e1.pk)} a déjà sa réception "
            f"{numero_operation(r1.nature, r1.pk)} : un envoi reçu ne se remplace pas sans sa "
            "réception ; remplacez-les ensemble, avec les quantités reçues (ADR 0020).",
            reception=r1.pk,
        )
    if r1 is None and reception is not None:
        raise RefusMetier(
            f"{numero_operation(e1.nature, e1.pk)} n'est pas encore reçu : "
            "il n'y a pas de réception à remplacer (ADR 0020)."
        )


def _site(site: object, inconnu: str) -> int:
    identifiant = id_de_site(site)
    if identifiant is None:
        raise RefusMetier(inconnu)
    return identifiant


def _par_article(ligne: Ligne) -> int:
    return ligne.article


def _lignes_de_l_envoi_corrige(
    e1: Operation, lignes: Iterable[tuple[object, object]] | None, origine: int
) -> list[Ligne]:
    """Les lignes lues comme un envoi (quantités positives) ; par défaut, celles de l'original."""
    if lignes is not None:
        return lire_lignes(lignes, lire_quantite, "Un envoi porte au moins un article.", origine)
    envoyees = Mouvement.objects.filter(operation=e1, en_transit=True).order_by("article_id")
    return [Ligne(article=m.article_id, quantite=m.quantite) for m in envoyees]


def _reception_corrigee(
    utilisateur,
    reception: ReceptionCorrigee,
    r1: Operation,
    e1: Operation,
    origine: int,
    destination: int,
    date_envoi: datetime,
    lues: list[Ligne],
):
    """Site, date, motif et lignes de la réception corrigée, jugés contre l'envoi corrigé."""
    retour_avant = r1.site_id == e1.site_id  # la réception remplacée était un retour (H33)
    if reception.site is None:
        site_r = origine if retour_avant else destination
    else:
        site_r = _site(reception.site, "Site de réception inconnu.")
    if site_r not in (origine, destination):
        raise RefusMetier("Ce site n'est ni l'origine ni la destination de l'envoi corrigé.")
    date_r = r1.date_reelle if reception.date_reelle is None else reception.date_reelle
    if not isinstance(date_r, datetime):
        raise RefusMetier("La date réelle d'une réception est une date et une heure.")
    motif_r = r1.motif if reception.motif is None else reception.motif
    if not isinstance(motif_r, str):
        raise RefusMetier("Le motif d'une réception est un texte.")
    motif_r = motif_r.strip()
    lues_r = lire_lignes(
        reception.lignes,
        lire_quantite_ou_zero,
        "Une réception porte chaque article de l'envoi.",
        site_r,
    )
    controler_ordre(date_r, date_envoi, geste="réception", parent="envoi")
    envoye = {ligne.article: ligne.quantite for ligne in sorted(lues, key=_par_article)}
    retour = site_r == origine
    juger_reception(
        envoye,
        [(ligne.article, ligne.quantite) for ligne in lues_r],
        motif_r,
        site_r,
        retour=retour,
        peut_corriger=retour and utilisateur.has_perm(DROIT_CORRIGER),
    )
    return site_r, date_r, motif_r, [(ligne.article, ligne.quantite) for ligne in lues_r]


def _verrouiller(ecritures: list[_Ecriture]) -> None:
    """Sites, articles et soldes de toutes les écritures, d'un coup, avant la première (T70,
    T477) ; le transit n'a pas de solde."""
    verrouiller_ensemble(
        {ecriture.site for ecriture in ecritures}
        | {ligne.site for ecriture in ecritures for ligne in ecriture.lignes if ligne.site},
        {ligne.article for ecriture in ecritures for ligne in ecriture.lignes},
        {
            (ligne.site if ligne.site is not None else ecriture.site, ligne.article)
            for ecriture in ecritures
            for ligne in ecriture.lignes
            if not ligne.en_transit
        },
    )


def _rejeu(e1: Operation, r1: Operation | None, corrige: Operation) -> RemplacementTransfert:
    """La clé est déjà celle d'un remplacement de cet envoi : rien n'est écrit."""
    if corrige.remplace_id != e1.pk:
        raise CleDejaUtilisee()
    envoi = Remplacement(e1, Operation.objects.get(annule=e1), corrige, deja_enregistre=True)
    if r1 is None:
        return RemplacementTransfert(envoi, None, deja_enregistre=True)
    reception = Remplacement(
        r1,
        Operation.objects.get(annule=r1),
        Operation.objects.get(remplace=r1),
        deja_enregistre=True,
    )
    return RemplacementTransfert(envoi, reception, deja_enregistre=True)
