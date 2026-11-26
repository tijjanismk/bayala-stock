"""Règles pures d'un transfert : la réception d'un envoi (H11, H33, H37, B8 ; M-10).

Une réception porte chaque article de l'envoi, une seule fois, avec sa quantité
reçue, zéro compris (T95, lue par `metier.quantites.lire_quantite_ou_zero`) : un
manque, même total, est un geste explicite. Le reçu ne dépasse pas l'envoyé ;
la différence est l'écart, qui quitte le stock total et exige un motif (H37).
Un article absent de l'envoi est refusé (B8). Un retour à l'expéditeur (réception
par le site d'origine, H33) porte toujours un motif, et son écart exige en plus le
droit de corriger le stock, comme toute sortie déclarée par un site seul (H60).
"""

from collections.abc import Mapping, Sequence
from decimal import Decimal

from .erreurs import RefusMetier
from .quantites import afficher_quantite


def controler_site_de_reception(
    site: int, origine: int, destination: int, *, retour_expediteur: bool
) -> None:
    """Le drapeau « retour à l'expéditeur » saisi doit dire le même geste que le site qui
    reçoit (consigne A-4, H33, T198) : pour qui a les deux sites, seul le site choisi
    distinguerait une réception d'un retour. Lève `RefusMetier` sinon."""
    if site not in (origine, destination):
        raise RefusMetier("Ce site n'est ni l'origine ni la destination de l'envoi.")
    if retour_expediteur and site != origine:
        raise RefusMetier("Un retour à l'expéditeur se reçoit sur le site d'origine de l'envoi.")
    if not retour_expediteur and site != destination:
        raise RefusMetier(
            "Sur le site d'origine, la réception d'un envoi est un retour à l'expéditeur : "
            "cochez « retour à l'expéditeur »."
        )


def controler_reception(
    envoye: Mapping[int, Decimal],
    recu: Sequence[tuple[int, Decimal]],
    motif: str,
    *,
    retour: bool = False,
    peut_corriger: bool = False,
) -> dict[int, Decimal]:
    """Rend l'écart (envoyé − reçu) de chaque article qui en a un, ou lève `RefusMetier`.

    `envoye` : quantité envoyée par article ; `recu` : paires (article, quantité
    reçue) dans l'ordre de la saisie, chaque article une fois. Les lignes fautives
    sont listées dans `details["lignes"]` (rang à partir de 1, article, message) ;
    les articles de l'envoi sans quantité reçue dans `details["omis"]`. `retour` : la
    réception est faite par le site d'origine ; `peut_corriger` : l'utilisateur a le
    droit de corriger le stock (H60).
    """
    refus = []
    for rang, (article, quantite) in enumerate(recu, start=1):
        if article not in envoye:
            message = "cet article n'est pas dans l'envoi (B8)."
        elif quantite > envoye[article]:
            message = (
                f"le reçu ({afficher_quantite(quantite)}) dépasse l'envoyé "
                f"({afficher_quantite(envoye[article])}) (H37)."
            )
        else:
            continue
        refus.append({"rang": rang, "article_id": article, "message": message})
    if refus:
        message = refus[0]["message"] if len(refus) == 1 else f"{len(refus)} lignes refusées."
        raise RefusMetier(message, lignes=refus)

    omis = sorted(set(envoye) - {article for article, _ in recu})
    if omis:
        raise RefusMetier(
            "Une réception porte chaque article de l'envoi, avec sa quantité reçue, zéro compris.",
            omis=omis,
        )

    ecarts = {
        article: envoye[article] - quantite
        for article, quantite in recu
        if envoye[article] != quantite
    }
    if retour and not motif.strip():
        raise RefusMetier("Un retour à l'expéditeur porte un motif (H60).")
    if ecarts and not motif.strip():
        raise RefusMetier(
            "Une réception avec un écart porte un motif (H37).",
            ecarts={article: str(ecart) for article, ecart in ecarts.items()},
        )
    if retour and ecarts and not peut_corriger:
        raise RefusMetier(
            "Un retour à l'expéditeur avec un écart demande aussi le droit "
            "« corriger le stock » (H60).",
            ecarts={article: str(ecart) for article, ecart in ecarts.items()},
            droit="stock.corriger_stock",
        )
    return ecarts
