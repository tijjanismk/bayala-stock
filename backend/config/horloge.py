"""Heure du serveur d'une écriture de l'API (consigne « API »).

Sans date réelle, le serveur prend son heure. L'horloge n'est lue qu'une fois :
la date réelle du geste et l'instant de ses contrôles sont le même. Lue deux
fois, une écriture envoyée une fraction de seconde avant minuit à Bamako serait
datée de la veille au moment du contrôle, et refusée à qui n'a pas « antidater ».
"""

from datetime import datetime

from django.utils import timezone


def dater(date_reelle: datetime | None) -> dict[str, datetime]:
    """Arguments `date_reelle` et `maintenant` d'un geste : `geste(..., **dater(date))`."""
    maintenant = timezone.now()
    return {
        "date_reelle": date_reelle if date_reelle is not None else maintenant,
        "maintenant": maintenant,
    }
