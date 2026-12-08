"""Gestes « envoi » et « réception » d'un transfert (H11, H12, H33, H37 ; M-10).

Envoi : opération `envoi` sur le site d'origine A ; (A, −q) puis (B, +q, en
transit) ; puis le détail `Transfert`. Réception : opération `reception` sur B,
ou sur A pour un retour à l'expéditeur (H33) ; (B, −envoyé, en transit) pour
chaque article de l'envoi, puis (site qui reçoit, +reçu) si le reçu est positif ;
puis le détail `Reception`. L'écart (envoyé − reçu) quitte ainsi le stock total,
avec un motif (H37). Un retour à l'expéditeur porte toujours un motif, et son
écart exige aussi `corriger_stock` (H60), jugé sous le verrou du transfert.

Ordre (`stock/gestes.py`, T75) : rejeu de la clé, droit du geste, lignes, puis
les contrôles propres ; un seul `atomic` contient l'appel au service et le
détail (jamais d'envoi sans `Transfert`, ADR 0003). La réception verrouille son
transfert (`FOR UPDATE`) avant les verrous du service : transfert, puis sites,
articles et soldes (T98) ; un site qui n'est ni l'origine ni la destination lit
« Envoi inconnu. », comme pour un envoi qui n'existe pas (ADR 0009). Le transit
d'un envoi ne devient jamais négatif : une seule réception par envoi (verrou,
puis index unique en base), qui sort exactement l'envoyé de chaque article (H37,
T96).

Depuis l'ADR 0024, la validation d'un déplacement (`stock/deplacements.py`) est la seule à
écrire un envoi et sa réception entière, par `ecrire_envoi` et `ecrire_reception` : les
mêmes gestes, sans leur droit propre, jugé par `stock.valider_deplacement`.
"""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from django.db import transaction

from comptes.perimetre import exiger_site
from metier.dates import controler_ordre
from metier.erreurs import RefusMetier
from metier.numeros import numero_operation
from metier.quantites import lire_quantite, lire_quantite_ou_zero
from metier.transferts import controler_reception
from referentiels.models import Article, Site

from .gestes import _refus, exiger_droit, lire_lignes, rejeu
from .models import Mouvement, Nature, Operation, Reception, Transfert
from .services import Enregistrement, Ligne, enregistrer_operation

DROIT_ENVOI = "stock.envoyer_transfert"
DROIT_RECEPTION = "stock.recevoir_transfert"
DROIT_CORRIGER = "stock.corriger_stock"  # écart d'un retour à l'expéditeur (H60)
ENVOI_INCONNU = "Envoi inconnu."


def envoyer_transfert(
    utilisateur,
    *,
    site: Site | int,
    site_destination: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    maintenant: datetime | None = None,
) -> Enregistrement:
    """Envoie de `site` vers `site_destination`, ou lève `RefusMetier`, `SiteNonAutorise`,
    `CleDejaUtilisee`.

    Le site de destination n'a pas à être dans le périmètre de l'utilisateur (T73).
    Les refus de ligne du service sont ramenés au rang de la saisie (sortie de
    l'origine comme transit vers la destination).
    """
    deja = rejeu(utilisateur, cle, Nature.ENVOI)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT_ENVOI, "d'envoyer un transfert")
    return ecrire_envoi(
        utilisateur,
        site=site,
        site_destination=site_destination,
        date_reelle=date_reelle,
        cle=cle,
        lignes=lignes,
        maintenant=maintenant,
    )


def ecrire_envoi(
    utilisateur,
    *,
    site: Site | int,
    site_destination: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    maintenant: datetime | None = None,
) -> Enregistrement:
    """L'envoi sans le jugement du droit du geste : `envoyer_transfert` après son droit, ou la
    validation d'un déplacement après le sien (ADR 0024, T820). Périmètre, lignes et stock
    restent jugés ici et par le service."""
    lues = lire_lignes(lignes, lire_quantite, "Un envoi porte au moins un article.", site)
    origine = exiger_site(utilisateur, site).pk  # résolu : « 3 » et 3 sont le même site
    destination = controler_destination(origine, site_destination)

    lignes_du_service, rangs = lignes_de_l_envoi(lues, destination)
    with transaction.atomic():
        enregistrement = au_rang_de_la_saisie(
            rangs,
            utilisateur,
            nature=Nature.ENVOI,
            site=origine,
            date_reelle=date_reelle,
            cle=cle,
            lignes=lignes_du_service,
            maintenant=maintenant,
        )
        if not enregistrement.deja_enregistree:
            Transfert.objects.create(
                operation=enregistrement.operation, site_destination_id=destination
            )
    return enregistrement


def recevoir_transfert(
    utilisateur,
    *,
    transfert: Transfert | int,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    motif: str = "",
    maintenant: datetime | None = None,
) -> Enregistrement:
    """Reçoit l'envoi `transfert` sur `site` (la destination, ou l'origine pour un retour
    à l'expéditeur), ou lève `RefusMetier`, `SiteNonAutorise`, `CleDejaUtilisee`.

    `lignes` : chaque article de l'envoi avec sa quantité reçue, zéro compris (T95).
    """
    deja = rejeu(utilisateur, cle, Nature.RECEPTION)
    if deja is not None:
        return deja
    exiger_droit(utilisateur, DROIT_RECEPTION, "de recevoir un transfert")
    return ecrire_reception(
        utilisateur,
        transfert=transfert,
        site=site,
        date_reelle=date_reelle,
        cle=cle,
        lignes=lignes,
        motif=motif,
        maintenant=maintenant,
    )


def ecrire_reception(
    utilisateur,
    *,
    transfert: Transfert | int,
    site: Site | int,
    date_reelle: datetime,
    cle: UUID,
    lignes: Iterable[tuple[object, object]],
    motif: str = "",
    maintenant: datetime | None = None,
    avec_deplacement: bool = False,
) -> Enregistrement:
    """La réception sans le jugement du droit du geste : `recevoir_transfert` après son droit,
    ou la validation d'un déplacement, qui reçoit tout l'envoyé (ADR 0024, T820)."""
    # Avant de lire l'envoi : rien n'en est dit à qui n'a pas ce site (T99).
    site_reception = exiger_site(utilisateur, site, appliquer_magasin_courant=not avec_deplacement)
    lues = lire_lignes(
        lignes,
        lire_quantite_ou_zero,
        "Une réception porte chaque article de l'envoi.",
        site_reception,
    )
    if not isinstance(motif, str):
        raise RefusMetier("Le motif d'une réception est un texte.")
    motif = motif.strip()
    transfert_id = getattr(transfert, "pk", transfert)
    if not _est_id(transfert_id):
        raise RefusMetier(ENVOI_INCONNU)
    if not isinstance(date_reelle, datetime):
        raise RefusMetier("La date réelle d'une réception est une date et une heure.")

    with transaction.atomic():
        envoi = (
            Transfert.objects.select_for_update(of=("self",))
            .select_related("operation")
            .filter(pk=transfert_id)
            .first()
        )
        # Un site tiers n'apprend rien de l'envoi, pas même son état (ADR 0009) : même
        # refus que pour un envoi inconnu.
        if envoi is None or site_reception.pk not in (
            envoi.operation.site_id,
            envoi.site_destination_id,
        ):
            raise RefusMetier(ENVOI_INCONNU)
        destination = envoi.site_destination_id
        # Une même clé envoyée deux fois en même temps attendait ce verrou (ADR 0007).
        deja = rejeu(utilisateur, cle, Nature.RECEPTION)
        if deja is not None:
            return deja
        remplacant = Operation.objects.filter(remplace=envoi.operation).first()
        if remplacant is not None:  # ADR 0020 : son transit est défait, rien ne le reçoit plus
            raise RefusMetier(
                f"L'envoi n° {envoi.pk} est remplacé par "
                f"{numero_operation(remplacant.nature, remplacant.pk)} : on reçoit le document "
                "corrigé (ADR 0020).",
                remplace_par=remplacant.pk,
            )
        if Reception.objects.filter(transfert_id=envoi.pk).exists():
            raise RefusMetier(f"L'envoi n° {envoi.pk} a déjà sa réception (H11).")
        controler_ordre(date_reelle, envoi.operation.date_reelle, geste="réception", parent="envoi")

        envoye = dict(
            Mouvement.objects.filter(operation_id=envoi.pk, en_transit=True)
            .order_by("article_id")
            .values_list("article_id", "quantite")
        )
        recu = [(ligne.article, ligne.quantite) for ligne in lues]
        retour = site_reception.pk == envoi.operation.site_id  # retour à l'expéditeur (H33)
        juger_reception(
            envoye,
            recu,
            motif,
            site_reception.pk,
            retour=retour,
            peut_corriger=retour and utilisateur.has_perm(DROIT_CORRIGER),
        )

        lignes_service, rangs = lignes_de_la_reception(envoye, recu, destination)
        enregistrement = au_rang_de_la_saisie(
            rangs,
            utilisateur,
            nature=Nature.RECEPTION,
            site=site_reception,
            date_reelle=date_reelle,
            cle=cle,
            lignes=lignes_service,
            motif=motif,
            maintenant=maintenant,
        )
        if not enregistrement.deja_enregistree:
            Reception.objects.create(operation=enregistrement.operation, transfert=envoi)
    return enregistrement


def lignes_de_l_envoi(lues: list[Ligne], destination: int) -> tuple[list[Ligne], list[int]]:
    """Les lignes du service d'un envoi (sorties de l'origine, puis transit sur la destination)
    et le rang saisi de chacune : partagé avec « annuler et remplacer » (M-20)."""
    sorties = [Ligne(article=ligne.article, quantite=-ligne.quantite) for ligne in lues]
    transit = [
        Ligne(article=ligne.article, quantite=ligne.quantite, site=destination, en_transit=True)
        for ligne in lues
    ]
    return sorties + transit, list(range(1, len(lues) + 1)) * 2


def lignes_de_la_reception(
    envoye: dict, recu: list, destination: int
) -> tuple[list[Ligne], list[int]]:
    """Les lignes du service d'une réception (transit sorti pour tout l'envoyé, puis le reçu
    positif sur le site qui reçoit) et le rang saisi de chacune (M-20 partage ce calcul)."""
    rang_saisi = {article: rang for rang, (article, _) in enumerate(recu, start=1)}
    lignes = [
        Ligne(article=article, quantite=-quantite, site=destination, en_transit=True)
        for article, quantite in envoye.items()
    ] + [Ligne(article=article, quantite=quantite) for article, quantite in recu if quantite]
    return lignes, [rang_saisi[ligne.article] for ligne in lignes]


def controler_destination(origine: int, site_destination: object) -> int:
    """L'id de la destination d'un envoi, ou `RefusMetier` : inconnue, ou égale à l'origine."""
    destination = id_de_site(site_destination)
    if destination is None:
        raise RefusMetier("Site de destination inconnu.")
    if destination == origine:
        raise RefusMetier("Un transfert va vers un autre site que celui qui envoie (H12).")
    return destination


def au_rang_de_la_saisie(rangs: list[int], utilisateur, **operation) -> Enregistrement:
    """`enregistrer_operation`, ses refus de ligne ramenés au rang de la saisie : `rangs[i]`
    est le rang saisi de la ligne i + 1 du service (comme `stock/stock_initial.py`)."""
    try:
        return enregistrer_operation(utilisateur, **operation)
    except RefusMetier as refus:
        lignes = refus.details.get("lignes", [])
        for ligne in lignes:
            ligne["rang"] = rangs[ligne["rang"] - 1]
        lignes.sort(key=lambda ligne: ligne["rang"])  # stable : la sortie avant le transit
        raise


def juger_reception(
    envoye: dict, recu: list, motif: str, site_id: int, *, retour: bool, peut_corriger: bool
) -> None:
    """`controler_reception`, ses refus de ligne mis à la forme de ceux du service (T74)."""
    try:
        controler_reception(envoye, recu, motif, retour=retour, peut_corriger=peut_corriger)
    except RefusMetier as erreur:
        lignes = erreur.details.get("lignes")
        if not lignes:
            raise
        articles = Article.objects.in_bulk({ligne["article_id"] for ligne in lignes})
        refus = [
            _refus(
                ligne["rang"],
                articles[ligne["article_id"]],
                site_id,
                f"{articles[ligne['article_id']]} : {ligne['message']}",
            )
            for ligne in lignes
        ]
        message = refus[0]["message"] if len(refus) == 1 else erreur.message
        raise RefusMetier(message, lignes=refus) from None


def _est_id(valeur: object) -> bool:
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def id_de_site(site: object) -> int | None:
    valeur = site.pk if isinstance(site, Site) else site
    return valeur if _est_id(valeur) else None
