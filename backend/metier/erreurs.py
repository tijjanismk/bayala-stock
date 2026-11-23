"""L'erreur unique des règles métier (T40)."""


class RefusMetier(Exception):
    """Une règle refuse la saisie ; `message` se montre tel quel à l'utilisateur."""

    def __init__(self, message: str, **details: object) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
