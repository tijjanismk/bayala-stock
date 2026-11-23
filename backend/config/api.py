"""API JSON de Bayala Stock (django-ninja), servie sous /api.

Le schéma OpenAPI de cette API est la source des types du navigateur
(frontend/src/api/) : après tout changement, lancer « npm run api » dans
frontend/ (T11).
"""

from typing import Literal

from django.conf import settings
from django.db import DatabaseError, connection
from ninja import NinjaAPI, Schema, Status
from ninja.errors import AuthenticationError

from comptes.api import MESSAGE_NON_CONNECTE, session_requise
from comptes.api import router as router_comptes
from comptes.perimetre import SiteNonAutorise

# Défaut sûr (T67) : ninja exempte ses vues du CSRF de Django ; toute route
# exige la session et le jeton CSRF, sauf celles qui déclarent `auth=None`.
api = NinjaAPI(
    auth=session_requise,
    title="Bayala Stock",
    version="0.1.0",
    docs_url="/docs" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)


@api.exception_handler(SiteNonAutorise)
def site_non_autorise(request, exc: SiteNonAutorise):
    """Site hors du périmètre (ADR 0002) : 403, message en français."""
    return api.create_response(request, {"detail": exc.message}, status=403)


@api.exception_handler(AuthenticationError)
def non_connecte(request, exc: AuthenticationError):
    """Route qui exige une session, appelée sans : 401, message en français."""
    return api.create_response(request, {"detail": MESSAGE_NON_CONNECTE}, status=401)


api.add_router("", router_comptes)


class Sante(Schema):
    etat: Literal["ok", "base injoignable"]


@api.get(
    "/sante",
    auth=None,  # route publique : sonde
    response={200: Sante, 503: Sante},
    operation_id="sante",
    summary="Sonde : le serveur et la base répondent",
)
def sante(request):
    try:
        with connection.cursor() as curseur:
            curseur.execute("SELECT 1")
    except DatabaseError:
        return Status(503, {"etat": "base injoignable"})
    return {"etat": "ok"}
