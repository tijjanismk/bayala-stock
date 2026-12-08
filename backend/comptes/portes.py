"""Porte de chaque route de l'API : qui entre, avec quel droit, et d'où vient le site (ADR 0002).

Chaque route déclare la sienne par `auth=` ; le test de balayage
(`tests/balayage.py`) refuse une route qui n'en déclare pas. Quatre formes :
- `porte_publique()` : sans session ; réservée à `sante`, `moi` et `connexion` (T67) ;
- `porte(site=...)` : session et jeton CSRF, sans droit ;
- `porte("app.droit", site=...)` : session, jeton CSRF et ce droit ;
- `porte_superutilisateur()` : session, jeton CSRF et superutilisateur actif, quels que soient
  les droits du compte ; « annuler et remplacer » (ADR 0020, A-18). Le superutilisateur lit
  tous les sites (ADR 0002) : son site est `GLOBALE`.

La porte refuse avant toute lecture du corps : 401 sans session, 403 sans le
droit (`RefusMetier` avec `details["droit"]`, T177). Le site, lui, se lit dans
la requête : la vue l'exige par `comptes.perimetre` ; la porte dit d'où il vient,
pour que le balayage sache quoi essayer :
- `GLOBALE` : la route ne touche aucun site (articles, clients) ;
- `PERIMETRE` : la route rend une liste filtrée par le périmètre, sans site demandé ;
- `OBJET` : le site vient d'un objet désigné par le chemin (une commande…) ; un
  objet d'un autre site répond comme un objet inconnu (404, T183) ;
- tout autre texte : le nom du paramètre qui porte l'id du site (`"site"`…).
"""

from django.contrib.auth.models import Permission
from ninja.errors import HttpError
from ninja.security import SessionAuth
from ninja.utils import check_csrf

from comptes.perimetre import charger_magasin_courant
from metier.erreurs import RefusMetier

GLOBALE = "globale"
PERIMETRE = "perimetre"
OBJET = "objet"

MESSAGE_CSRF = "Jeton CSRF absent ou invalide."
DROIT_SUPERUTILISATEUR = "superutilisateur"  # pas une permission : le drapeau `is_superuser`
MESSAGE_SUPERUTILISATEUR = "Ce geste est réservé au superutilisateur."


def exiger_csrf(request) -> None:
    """Refuse en 403, message en français, une requête sans jeton CSRF valide."""
    if check_csrf(request) is not None:
        raise HttpError(403, MESSAGE_CSRF)


class SessionRequise(SessionAuth):
    """Session de Django exigée ; le refus CSRF dit son motif en français.

    `SessionAuth` de ninja contrôle déjà le CSRF des méthodes qui écrivent,
    mais répond « CSRF check Failed » ; seul le message change ici. C'est aussi
    l'auth par défaut de l'API (T67) : une route sans porte reste fermée, et le
    balayage la refuse.
    """

    def _get_key(self, request):
        if self.csrf and not getattr(request, "_ninja_csrf_exempt", False):
            exiger_csrf(request)
        return request.COOKIES.get(self.param_name)

    def authenticate(self, request, key):
        utilisateur = super().authenticate(request, key)
        if utilisateur is not None:
            charger_magasin_courant(request)
        return utilisateur


session_requise = SessionRequise()


class Porte(SessionRequise):
    """Session, jeton CSRF et, s'il y a lieu, un droit ; dit d'où vient le site."""

    publique = False

    def __init__(self, droit: str | None, site: str) -> None:
        super().__init__()
        self.droit = droit
        self.site = site

    def authenticate(self, request, key):
        utilisateur = super().authenticate(request, key)
        if utilisateur is None:
            return None  # 401 « Vous n'êtes pas connecté. »
        if self.droit and not utilisateur.has_perm(self.droit):
            raise RefusMetier(message_sans_le_droit(self.droit), droit=self.droit)
        return utilisateur


class PorteSuperutilisateur(SessionRequise):
    """Session, jeton CSRF et superutilisateur actif : un compte à qui l'on a donné tous les
    droits n'entre pas pour autant (ADR 0020 : « Superutilisateur seul »)."""

    publique = False
    droit = DROIT_SUPERUTILISATEUR  # rendu dans `droit` du refus 403, comme un droit manquant
    site = GLOBALE

    def authenticate(self, request, key):
        utilisateur = super().authenticate(request, key)
        if utilisateur is None:
            return None  # 401 « Vous n'êtes pas connecté. »
        if not (utilisateur.is_active and utilisateur.is_superuser):
            raise RefusMetier(MESSAGE_SUPERUTILISATEUR, droit=DROIT_SUPERUTILISATEUR)
        return utilisateur


class PortePublique:
    """Route ouverte sans session ; la vue fait elle-même ses contrôles (CSRF de `connexion`)."""

    publique = True
    droit = None
    site = GLOBALE

    def __call__(self, request):
        return True


def porte(droit: str | None = None, *, site: str) -> Porte:
    """Porte d'une route qui exige la session, et `droit` s'il est donné (`app.codename`)."""
    return Porte(droit, site)


def porte_publique() -> PortePublique:
    return PortePublique()


def porte_superutilisateur() -> PorteSuperutilisateur:
    """Porte d'une route réservée au superutilisateur actif (ADR 0020, A-18)."""
    return PorteSuperutilisateur()


def message_sans_le_droit(droit: str) -> str:
    """« Vous n'avez pas le droit : « Créer, modifier, archiver un article ». »"""
    app_label, _, codename = droit.partition(".")
    nom = (
        Permission.objects.filter(content_type__app_label=app_label, codename=codename)
        .values_list("name", flat=True)
        .first()
    )
    return f"Vous n'avez pas le droit : « {nom or droit} »."
