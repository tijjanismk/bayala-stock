"""Connexion, déconnexion et « qui suis-je » (S-5, ADR 0001).

Session par cookie de Django, protégée contre le CSRF ; pas de jeton JWT.
Qui agit vient de la session, jamais d'un paramètre de la requête.
L'écran obtient son jeton CSRF par `GET /api/moi`, même sans session (T68).
"""

from typing import Literal

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from ninja import Router, Schema, Status
from ninja.errors import HttpError
from ninja.security import SessionAuth
from ninja.utils import check_csrf

from comptes.perimetre import sites_en_ecriture, sites_en_lecture

MESSAGE_CSRF = "Jeton CSRF absent ou invalide."
MESSAGE_IDENTIFIANTS = "Identifiant ou mot de passe incorrect."
MESSAGE_NON_CONNECTE = "Vous n'êtes pas connecté."


def saisie_acceptable(texte: str) -> bool:
    """Faux pour un texte que PostgreSQL ou le hachage refuseraient.

    Un caractère nul ou une moitié de paire UTF-16 (« \\ud800 ») ferait
    répondre 500 ; la connexion les traite comme de mauvais identifiants.
    """
    if "\x00" in texte:
        return False
    try:
        texte.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def exiger_csrf(request) -> None:
    """Refuse en 403, message en français, une requête sans jeton CSRF valide."""
    if check_csrf(request) is not None:
        raise HttpError(403, MESSAGE_CSRF)


class SessionRequise(SessionAuth):
    """Session de Django exigée ; le refus CSRF dit son motif en français.

    `SessionAuth` de ninja contrôle déjà le CSRF des méthodes qui écrivent,
    mais répond « CSRF check Failed » ; seul le message change ici.
    """

    def _get_key(self, request):
        if self.csrf and not getattr(request, "_ninja_csrf_exempt", False):
            exiger_csrf(request)
        return request.COOKIES.get(self.param_name)


session_requise = SessionRequise()

router = Router()


class Identifiants(Schema):
    identifiant: str
    mot_de_passe: str


class SiteDuPerimetre(Schema):
    id: int
    code: str
    nom: str
    nature: Literal["magasin", "depot"]
    archive: bool
    ecriture: bool


class Moi(Schema):
    identifiant: str
    nom: str
    droits: list[str]
    sites: list[SiteDuPerimetre]


class Erreur(Schema):
    detail: str


def decrire(utilisateur) -> dict:
    """Nom, droits (`app.codename`, triés) et sites du périmètre (T69).

    Les sites viennent de `comptes.perimetre`, jamais de `rattachements` :
    le chef n'a aucun rattachement, et un site archivé se lit sans s'écrire.
    """
    ecriture = set(sites_en_ecriture(utilisateur).values_list("pk", flat=True))
    sites = [
        {
            "id": site.pk,
            "code": site.code,
            "nom": site.nom,
            "nature": site.nature,
            "archive": site.archive,
            "ecriture": site.pk in ecriture,
        }
        for site in sites_en_lecture(utilisateur).order_by("code")
    ]
    return {
        "identifiant": utilisateur.get_username(),
        "nom": utilisateur.get_full_name() or utilisateur.get_username(),
        "droits": sorted(utilisateur.get_all_permissions()),
        "sites": sites,
    }


@router.post(
    "/connexion",
    auth=None,  # route publique (T67) : contrôle CSRF fait à la main
    response={200: Moi, 401: Erreur, 403: Erreur},
    operation_id="connexion",
    summary="Ouvre une session",
)
def connexion(request, identifiants: Identifiants):
    exiger_csrf(request)
    if not (
        saisie_acceptable(identifiants.identifiant) and saisie_acceptable(identifiants.mot_de_passe)
    ):
        return Status(401, {"detail": MESSAGE_IDENTIFIANTS})
    # Un compte inactif n'est pas authentifié par Django : même réponse (T67).
    utilisateur = authenticate(
        request, username=identifiants.identifiant, password=identifiants.mot_de_passe
    )
    if utilisateur is None:
        return Status(401, {"detail": MESSAGE_IDENTIFIANTS})
    login(request, utilisateur)  # change la clé de session et le jeton CSRF
    return decrire(utilisateur)


@router.post(
    "/deconnexion",  # session et jeton CSRF : auth par défaut de l'API
    response={204: None, 401: Erreur, 403: Erreur},
    operation_id="deconnexion",
    summary="Ferme la session",
)
def deconnexion(request):
    logout(request)
    return Status(204, None)


@router.get(
    "/moi",
    auth=None,  # route publique (T67) : doit répondre 401 en posant le cookie CSRF
    response={200: Moi, 401: Erreur},
    operation_id="moi",
    summary="Utilisateur connecté : nom, droits, sites autorisés",
)
def moi(request):
    # Sans auth de ninja : en 401, le corps doit tourner pour poser le cookie CSRF.
    get_token(request)
    if not request.user.is_authenticated:
        return Status(401, {"detail": MESSAGE_NON_CONNECTE})
    return decrire(request.user)
