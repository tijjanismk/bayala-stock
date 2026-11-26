"""Clé d'idempotence d'une route qui crée une opération ou une commande (ADR 0007)."""

import uuid

from ninja.errors import HttpError

MESSAGE_CLE = "L'en-tête « Idempotency-Key » est obligatoire et contient un UUID."


def lire_cle(request) -> uuid.UUID:
    """La clé de l'en-tête `Idempotency-Key` ; absente ou pas un UUID : 400."""
    try:
        return uuid.UUID(request.headers.get("Idempotency-Key", ""))
    except ValueError:
        raise HttpError(400, MESSAGE_CLE) from None
