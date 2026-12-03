"""API JSON de Bayala Stock (django-ninja), servie sous /api.

Le schéma OpenAPI de cette API est la source des types du navigateur
(frontend/src/api/) : après tout changement, lancer « npm run api » dans
frontend/ (T11).

Chaque route déclare sa porte (`comptes.portes`, ADR 0002) ; les erreurs sont
traduites en français par `config.erreurs` (T177). Le test de balayage
(`tests/balayage.py`) parcourt toutes les routes enregistrées ici.
"""

from typing import Literal

from django.conf import settings
from django.db import DatabaseError, connection
from ninja import NinjaAPI, Schema, Status
from ninja.errors import AuthenticationError

from commandes.api import router as router_commandes
from commandes.api_remplacement import router as router_remplacement_commandes
from comptes.api import MESSAGE_NON_CONNECTE
from comptes.api import router as router_comptes
from comptes.portes import porte_publique, session_requise
from config import erreurs
from config.rendu import RenduJSON
from imports.api import router as router_imports
from rapports.api import router as router_rapports
from rapports.api_commandes import router as router_rapports_commandes
from rapports.api_retours import router as router_rapports_retours
from rapports.api_transferts_audit import router as router_rapports_transferts_audit
from referentiels.api import router as router_referentiels
from stock.api import router as router_stock
from stock.api_deplacements import router as router_deplacements
from stock.api_inventaires import router as router_inventaires
from stock.api_remplacement import router as router_remplacement_stock

# Défaut sûr (T67) : ninja exempte ses vues du CSRF de Django ; une route sans
# porte exige quand même la session et le jeton CSRF, et le balayage la refuse.
api = NinjaAPI(
    auth=session_requise,
    renderer=RenduJSON(),  # dates à la microseconde (T204)
    title="Bayala Stock",
    version="0.1.0",
    docs_url="/docs" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
)
erreurs.installer(api)


@api.exception_handler(AuthenticationError)
def non_connecte(request, exc: AuthenticationError):
    """Route qui exige une session, appelée sans : 401, message en français."""
    return api.create_response(request, {"detail": MESSAGE_NON_CONNECTE}, status=401)


api.add_router("", router_comptes)
api.add_router("", router_referentiels)
api.add_router("", router_stock)
api.add_router("", router_deplacements)  # A-23 (ADR 0024)
api.add_router("", router_inventaires)  # A-24 (ADR 0025), sans écran
api.add_router("", router_commandes)
api.add_router("", router_rapports)
api.add_router("", router_rapports_commandes)
api.add_router("", router_rapports_retours)  # A-29
api.add_router("", router_rapports_transferts_audit)
api.add_router("", router_imports)
api.add_router("", router_remplacement_stock)  # A-18 (ADR 0020), superutilisateur seul
api.add_router("", router_remplacement_commandes)  # A-18


class Sante(Schema):
    etat: Literal["ok", "base injoignable"]


@api.get(
    "/sante",
    auth=porte_publique(),  # sonde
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
