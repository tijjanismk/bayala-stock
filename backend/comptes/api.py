"""Connexion, déconnexion et « qui suis-je » (S-5, ADR 0001).

Session par cookie de Django, protégée contre le CSRF ; pas de jeton JWT.
Qui agit vient de la session, jamais d'un paramètre de la requête.
L'écran obtient son jeton CSRF par `GET /api/moi`, même sans session (T68).
"""

from typing import Literal

from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from ninja import Router, Schema, Status
from pydantic import StrictInt

from comptes.connexion import identifiant_bloque, saisie_acceptable
from comptes.perimetre import (
    CLE_MAGASIN_COURANT,
    SiteNonAutorise,
    charger_magasin_courant,
    magasins_de_travail,
    sites_du_magasin_courant,
    sites_en_ecriture,
    sites_en_lecture,
)
from comptes.portes import GLOBALE, exiger_csrf, porte, porte_publique
from config.erreurs import Erreur

MESSAGE_IDENTIFIANTS = "Identifiant ou mot de passe incorrect."
MESSAGE_NON_CONNECTE = "Vous n'êtes pas connecté."
MESSAGE_TROP_D_ESSAIS = "Trop d'essais. Réessayez dans quelques minutes."

router = Router()


class Identifiants(Schema):
    identifiant: str
    mot_de_passe: str


class ChoixMagasin(Schema):
    magasin: StrictInt


class SiteDuPerimetre(Schema):
    id: int
    code: str
    nom: str
    nature: Literal["magasin", "depot"]
    archive: bool
    ecriture: bool
    magasin: int | None = None  # magasin de rattachement d'un dépôt (A-14, T401)
    vend_son_stock: bool | None = None  # magasin : vend son propre stock (ADR 0023) ; nul : dépôt


class MagasinDeTravail(Schema):
    id: int
    nom: str


class Moi(Schema):
    identifiant: str
    nom: str
    droits: list[str]
    sites: list[SiteDuPerimetre]
    magasin_courant: int | None = None
    magasins_autorises: list[MagasinDeTravail] | None = None
    # Superutilisateur actif (ADR 0020) : l'écran ne montre que ce qui lui est réservé ;
    # le serveur juge chaque geste.
    superutilisateur: bool
    administration: bool  # superutilisateur actif avec le statut équipe Django


def sites_du_perimetre(utilisateur, *, magasin_courant=False) -> list[dict]:
    """Sites que l'utilisateur lit, par code, chacun avec `ecriture` (T69).

    Les sites viennent de `comptes.perimetre`, jamais de `rattachements` :
    le chef n'a aucun rattachement, et un site archivé se lit sans s'écrire.
    """
    sites = (
        sites_du_magasin_courant(utilisateur) if magasin_courant else sites_en_ecriture(utilisateur)
    )
    ecriture = set(sites.values_list("pk", flat=True))
    return [
        {
            "id": site.pk,
            "code": site.code,
            "nom": site.nom,
            "nature": site.nature,
            "magasin": site.magasin_id,
            "vend_son_stock": site.vend_son_stock,
            "archive": site.archive,
            "ecriture": site.pk in ecriture,
        }
        for site in sites_en_lecture(utilisateur).order_by("code")
    ]


def decrire(utilisateur) -> dict:
    """Nom, droits (`app.codename`, triés) et sites du périmètre (T69)."""
    superutilisateur = bool(utilisateur.is_superuser and utilisateur.is_active)
    return {
        "identifiant": utilisateur.get_username(),
        "nom": utilisateur.get_full_name() or utilisateur.get_username(),
        "droits": sorted(utilisateur.get_all_permissions()),
        "sites": sites_du_perimetre(utilisateur, magasin_courant=True),
        "magasin_courant": getattr(utilisateur, "magasin_courant_id", None),
        "magasins_autorises": list(magasins_de_travail(utilisateur).values("id", "nom")),
        "superutilisateur": superutilisateur,
        "administration": superutilisateur and utilisateur.is_staff,
    }


@router.post(
    "/connexion",
    auth=porte_publique(),  # T67 : contrôle CSRF fait à la main
    response={200: Moi, 401: Erreur, 403: Erreur, 429: Erreur},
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
        # Bloqué ou non, un identifiant inconnu répond comme un vrai (ADR 0012, T159).
        if identifiant_bloque(identifiants.identifiant):
            return Status(429, {"detail": MESSAGE_TROP_D_ESSAIS})
        return Status(401, {"detail": MESSAGE_IDENTIFIANTS})
    login(request, utilisateur)  # change la clé de session et le jeton CSRF
    charger_magasin_courant(request, initialiser=True)
    return decrire(utilisateur)


@router.post(
    "/deconnexion",
    auth=porte(site=GLOBALE),
    response={204: None, 401: Erreur, 403: Erreur},
    operation_id="deconnexion",
    summary="Ferme la session",
)
def deconnexion(request):
    logout(request)
    return Status(204, None)


@router.get(
    "/moi",
    auth=porte_publique(),  # T67 : doit répondre 401 en posant le cookie CSRF
    response={200: Moi, 401: Erreur},
    operation_id="moi",
    summary="Utilisateur connecté : nom, droits, sites autorisés",
)
def moi(request):
    # Sans auth de ninja : en 401, le corps doit tourner pour poser le cookie CSRF.
    get_token(request)
    if not request.user.is_authenticated:
        return Status(401, {"detail": MESSAGE_NON_CONNECTE})
    charger_magasin_courant(request, initialiser=True)
    return decrire(request.user)


@router.post(
    "/magasin-courant",
    auth=porte(site="magasin"),
    response={200: Moi, 401: Erreur, 403: Erreur, 422: Erreur},
    operation_id="choisir_magasin_courant",
    summary="Choisit le magasin de travail de la session",
)
def choisir_magasin_courant(request, choix: ChoixMagasin):
    utilisateur = request.user
    if not magasins_de_travail(utilisateur).filter(pk=choix.magasin).exists():
        raise SiteNonAutorise()
    request.session[CLE_MAGASIN_COURANT] = choix.magasin
    charger_magasin_courant(request)
    return decrire(utilisateur)
