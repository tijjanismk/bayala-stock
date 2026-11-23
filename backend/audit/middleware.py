"""Auteur des changements journalisés (ADR 0005, T61).

Pour un utilisateur connecté, le middleware pose `bayala.auteur_id` dans la
session PostgreSQL, que lit `audit_journaliser()`, et le vide à la fin de la
requête, même en erreur : avec des connexions persistantes (`CONN_MAX_AGE`),
un auteur oublié signerait la requête suivante. Si le vidage échoue
(connexion cassée), la connexion est fermée et le réglage meurt avec elle.

Pour une requête anonyme, le middleware ne fait aucun SQL : sans cookie de
session, la requête n'en fait aucun avant la vue (la sonde répond 503 base
arrêtée) ; avec un cookie, `request.user` lit déjà la session en base. Toute
requête qui pose l'auteur l'a vidé en partant.

`set_config(..., false)` vaut pour la session ; une transaction annulée
l'annulerait aussi, mais le middleware tourne hors de la transaction de la
vue (même `ATOMIC_REQUESTS` n'enveloppe que la vue) : l'auteur est posé avant
elle et vidé après.
"""

from django.db import Error, connection

REGLAGE = "bayala.auteur_id"


def poser_auteur(auteur_id: int | None) -> None:
    """Pose (ou vide, avec None) l'auteur des écritures de cette connexion."""
    valeur = "" if auteur_id is None else str(auteur_id)
    with connection.cursor() as curseur:
        curseur.execute("SELECT set_config(%s, %s, false)", [REGLAGE, valeur])


class AuteurMiddleware:
    """À placer juste après `AuthenticationMiddleware`."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        utilisateur = getattr(request, "user", None)
        if utilisateur is None or not utilisateur.is_authenticated:
            return self.get_response(request)

        poser_auteur(utilisateur.pk)
        try:
            return self.get_response(request)
        finally:
            try:
                poser_auteur(None)
            except Error:  # DatabaseError comme InterfaceError (connexion fermée)
                connection.close()
