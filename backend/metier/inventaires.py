"""Règles pures de l'inventaire d'un site (ADR 0025, M-24).

Un inventaire s'ouvre sur un site, reçoit des lignes de comptage (article, quantité comptée,
zéro ou plus), se valide en une ou plusieurs fois, puis se clôt ; clos, il ne change plus.
Une ligne garde le stock lu par le serveur à son enregistrement (`stock_lu`) et l'heure du
comptage ; l'écart est compté moins lu. Elle est « à recompter » dès que l'article a bougé
sur le site depuis : mouvement daté après l'heure du comptage, ou saisi après le relevé du
stock (T870). Le stock s'écrit à la validation, par le service unique, jamais ici (ADR
0004) ; le stock lu peut être négatif (ADR 0027).
"""

from datetime import datetime
from decimal import Decimal

from .erreurs import RefusMetier

OUVERT = "ouvert"
CLOS = "clos"
ETATS = (OUVERT, CLOS)
LIBELLES = {OUVERT: "ouvert", CLOS: "clos"}

# État d'une ligne, dit par le serveur (A-24) ; jamais stocké : il se calcule.
A_VALIDER = "a_valider"
A_RECOMPTER = "a_recompter"
VALIDEE = "validee"
ETATS_DE_LIGNE = (A_VALIDER, A_RECOMPTER, VALIDEE)


def controler_ouvert(etat: str, numero: str) -> None:
    """Refuse tout changement d'un inventaire clos (ADR 0025, T841)."""
    if etat not in ETATS:
        raise RefusMetier("État d'inventaire inconnu.", etat=etat)
    if etat != OUVERT:
        raise RefusMetier(f"L'inventaire {numero} est clos : il ne change plus.", etat=etat)


def controler_non_validee(validee: bool, libelle: str) -> None:
    """Une ligne validée ne se recompte plus (règle 7)."""
    if validee:
        raise RefusMetier(
            f"{libelle} : la ligne est validée, elle ne change plus ; un nouvel inventaire "
            "ou une correction répare une erreur."
        )


def ecart(compte: Decimal, lu: Decimal) -> Decimal:
    """Compté moins lu : ce que la validation écrit (nul : aucun mouvement)."""
    return compte - lu


def a_recompter(
    *,
    compte_le: datetime,
    saisi_le: datetime,
    stock_lu: Decimal,
    solde: Decimal,
    dernier_mouvement_date: datetime | None,
    derniere_saisie: datetime | None,
) -> bool:
    """Vrai si l'article a bougé sur le site depuis le comptage de la ligne (ADR 0025, B1) :
    un mouvement daté après l'heure du comptage, ou saisi après le relevé du stock lu ; ou,
    filet de sûreté, le solde présent n'est plus le stock lu (geste en cours au relevé, T870).
    """
    if solde != stock_lu:
        return True
    if dernier_mouvement_date is not None and dernier_mouvement_date > compte_le:
        return True
    return derniere_saisie is not None and derniere_saisie > saisi_le


def etat_de_ligne(validee: bool, recompter: bool) -> str:
    if validee:
        return VALIDEE
    return A_RECOMPTER if recompter else A_VALIDER
