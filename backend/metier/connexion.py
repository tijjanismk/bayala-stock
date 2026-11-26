"""Limite d'essais de connexion : compter les échecs, bloquer, oublier (ADR 0012, T157).

Un compteur par identifiant (sans la casse) : les heures de ses échecs récents,
et la fin de son blocage. Fenêtre glissante : cinq échecs dans n'importe quel
intervalle de quinze minutes bloquent. L'heure présente est donnée par
l'appelant ; aucun accès à la base ni à l'horloge ici.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

SEUIL = 5  # échecs qui déclenchent le blocage
FENETRE = timedelta(minutes=15)  # un échec plus vieux ne compte plus
DUREE_BLOCAGE = timedelta(minutes=15)


@dataclass(frozen=True)
class Compteur:
    echecs: tuple[datetime, ...]  # heures des échecs récents, du plus ancien au plus récent
    bloque_jusqu_a: datetime | None = None


def est_bloque(compteur: Compteur | None, maintenant: datetime) -> bool:
    """Vrai tant que le blocage court : même le bon mot de passe est refusé."""
    return (
        compteur is not None
        and compteur.bloque_jusqu_a is not None
        and maintenant < compteur.bloque_jusqu_a
    )


def est_perime(compteur: Compteur, maintenant: datetime) -> bool:
    """Vrai pour un compteur qui ne compte plus : blocage fini, ou dernier échec trop vieux."""
    if compteur.bloque_jusqu_a is not None:
        return maintenant >= compteur.bloque_jusqu_a
    return not compteur.echecs or maintenant - compteur.echecs[-1] >= FENETRE


def apres_echec(compteur: Compteur | None, maintenant: datetime) -> Compteur:
    """Le compteur après un échec de plus.

    Pendant le blocage, rien ne change : les essais ne le prolongent pas.
    Après un blocage, le compte repart de zéro ; sinon, seuls les échecs de
    moins de quinze minutes restent.
    """
    if est_bloque(compteur, maintenant):
        return compteur
    if compteur is None or compteur.bloque_jusqu_a is not None:
        recents = ()
    else:
        recents = tuple(t for t in compteur.echecs if maintenant - t < FENETRE)
    echecs = (*recents, maintenant)[-SEUIL:]
    bloque_jusqu_a = maintenant + DUREE_BLOCAGE if len(echecs) >= SEUIL else None
    return Compteur(echecs, bloque_jusqu_a)
