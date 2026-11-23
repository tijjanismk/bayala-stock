"""Reste à livrer d'une ligne de commande, reprise pour erreur comprise (ADR 0008, H42, T44).

Reste à livrer = commandé − livré + repris pour erreur − annulé.
Un retour de cause « client » ne change pas le reste ; les retours des deux
causes confondues ne dépassent pas le livré.
Toutes les quantités sont des `Decimal` déjà lus par le serveur ; un flottant,
un zéro ou un négatif là où un geste porte une quantité est refusé.
"""

from decimal import Decimal

from .erreurs import RefusMetier
from .quantites import afficher_quantite, exiger_cumul, exiger_positive


def reste_a_livrer(
    *, commande: Decimal, livre: Decimal, repris_pour_erreur: Decimal, annule: Decimal
) -> Decimal:
    """Le reste à livrer d'une ligne ; refuse des cumuls incohérents."""
    commande = exiger_cumul(commande, "commandé")
    livre = exiger_cumul(livre, "livré")
    repris_pour_erreur = exiger_cumul(repris_pour_erreur, "repris pour erreur")
    annule = exiger_cumul(annule, "annulé")
    if repris_pour_erreur > livre:
        raise RefusMetier("Le repris pour erreur ne dépasse pas le livré.")
    reste = commande - livre + repris_pour_erreur - annule
    if reste < 0:
        raise RefusMetier("Le livré et l'annulé dépassent le commandé.", reste=reste)
    return reste


def controler_livraison(reste: Decimal, quantite: Decimal) -> None:
    """Une livraison ne dépasse pas le reste à livrer de sa ligne."""
    reste = exiger_cumul(reste, "reste à livrer")
    quantite = exiger_positive(quantite, "quantité livrée")
    if quantite > reste:
        raise RefusMetier(
            f"La livraison dépasse le reste à livrer ({afficher_quantite(reste)}).",
            reste=reste,
        )


def controler_annulation(reste: Decimal, quantite: Decimal) -> None:
    """Une annulation du non-livré ne dépasse pas le reste à livrer de sa ligne (H5)."""
    reste = exiger_cumul(reste, "reste à livrer")
    quantite = exiger_positive(quantite, "quantité annulée")
    if quantite > reste:
        raise RefusMetier(
            f"L'annulation dépasse le reste à livrer ({afficher_quantite(reste)}).",
            reste=reste,
        )


def controler_retour(livre: Decimal, deja_retourne: Decimal, quantite: Decimal) -> None:
    """Les retours d'une ligne livrée, causes « client » et « erreur de saisie » confondues,
    ne dépassent pas le livré."""
    livre = exiger_cumul(livre, "livré")
    deja_retourne = exiger_cumul(deja_retourne, "déjà retourné")
    quantite = exiger_positive(quantite, "quantité retournée")
    if deja_retourne > livre:
        raise RefusMetier("Le déjà retourné dépasse le livré : cumuls incohérents.")
    retournable = livre - deja_retourne
    if quantite > retournable:
        raise RefusMetier(
            f"Le retour dépasse ce qui reste à rendre ({afficher_quantite(retournable)}).",
            retournable=retournable,
        )
