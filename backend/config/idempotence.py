"""Clé d'idempotence des routes qui créent une opération ou une commande (ADR 0007, T184).

L'écran crée un UUID à l'ouverture du formulaire et le renvoie, tel quel, dans
l'en-tête `Idempotency-Key` de chaque essai. Sans clé, ou avec une clé qui n'est
pas un UUID, la route répond 400 (ADR 0007) : `HttpError`, pas `RefusMetier`
(qui rendrait 422). Le rejeu et le 409 sont l'affaire du service.
"""

import uuid

from ninja.errors import HttpError

ENTETE = "Idempotency-Key"
MESSAGE_CLE_ABSENTE = "La clé d'idempotence manque : en-tête « Idempotency-Key »."
MESSAGE_CLE_INVALIDE = "La clé d'idempotence (en-tête « Idempotency-Key ») doit être un UUID."


def lire_cle(request) -> uuid.UUID:
    """La clé de l'en-tête `Idempotency-Key`, ou `HttpError(400)` en français."""
    valeur = request.headers.get(ENTETE)
    if valeur is None or not valeur.strip():
        raise HttpError(400, MESSAGE_CLE_ABSENTE)
    try:
        return uuid.UUID(valeur.strip())
    except ValueError:
        raise HttpError(400, MESSAGE_CLE_INVALIDE) from None
