"""A-1 : balayage de toutes les routes de l'API (ADR 0002), et preuve qu'il attrape les défauts.

Les essais sur une API factice montrent que le balayage échoue pour une route sans
porte, sans le droit qui passe, ou sur un site non autorisé qui passe : aucune route
de A-1 ne porte de site, mais celles de A-2 à A-7 en porteront.
"""

import pytest
from django.http import Http404
from ninja import NinjaAPI, Schema

from comptes.perimetre import exiger_site, sites_en_lecture
from comptes.portes import (
    GLOBALE,
    OBJET,
    PERIMETRE,
    Porte,
    SessionRequise,
    porte,
    porte_publique,
    session_requise,
)
from config import erreurs
from config.api import api
from tests.balayage import EXEMPLES, Appel, Balayage, creer_monde, routes

pytestmark = pytest.mark.django_db


def test_toutes_les_routes_de_l_api_passent_le_balayage():
    assert Balayage(api, creer_monde()).defauts() == []


def test_le_balayage_voit_toutes_les_routes_enregistrees():
    vues = {(r.methode, r.chemin) for r in routes(api)}
    assert vues == set(EXEMPLES)


def test_aucune_route_delete_et_aucun_put_ni_patch_hors_des_referentiels():
    modifiantes = {(r.methode, r.chemin) for r in routes(api) if r.methode != "GET"}
    assert not {m for m in modifiantes if m[0] in ("DELETE", "PUT")}
    assert {m for m in modifiantes if m[0] == "PATCH"} == {
        ("PATCH", "/articles/{article_id}"),
        ("PATCH", "/clients/{client_id}"),
        ("PATCH", "/commandes/{commande_id}"),  # A-17 : la référence (ADR 0019)
        ("PATCH", "/commandes/{commande_id}/lignes/{article_id}"),  # A-3
        ("PATCH", "/sites/{site_id}"),  # A-14 : nom et archivage
        ("PATCH", "/deplacements/{deplacement_id}"),  # A-23 : un brouillon (ADR 0024)
    }


# API factice : le balayage doit trouver chaque défaut


class Corps(Schema):
    site: int


def api_factice(nom: str) -> NinjaAPI:
    essai = NinjaAPI(auth=session_requise, urls_namespace=f"essai-{nom}")
    erreurs.installer(essai)
    return essai


def balayer(essai, exemples):
    return Balayage(essai, creer_monde(), exemples=exemples).defauts()


def test_une_route_sans_porte_fait_echouer_le_balayage():
    essai = api_factice("sans-porte")

    @essai.get("/oubli")
    def oubli(request):
        return {}

    assert balayer(essai, {("GET", "/oubli"): lambda m: Appel("/oubli")}) == [
        "GET /oubli : aucune porte déclarée (auth=porte(...), comptes/portes.py)"
    ]


def test_une_route_sans_exemple_fait_echouer_le_balayage():
    essai = api_factice("sans-exemple")

    @essai.get("/liste", auth=porte(site=GLOBALE))
    def liste(request):
        return {}

    assert balayer(essai, {}) == ["GET /liste : aucun exemple d'appel dans tests/balayage.py"]


def test_une_porte_publique_non_listee_fait_echouer_le_balayage():
    essai = api_factice("publique")

    @essai.get("/ouverte", auth=porte_publique())
    def ouverte(request):
        return {}

    assert balayer(essai, {("GET", "/ouverte"): lambda m: Appel("/ouverte")}) == [
        "GET /ouverte : porte publique hors de PUBLIQUES"
    ]


def test_delete_et_patch_non_listes_font_echouer_le_balayage():
    essai = api_factice("modification")

    @essai.delete("/operations/{op}", auth=porte("stock.saisir_entree", site=OBJET))
    def effacer(request, op: int):
        return {}

    @essai.patch("/operations/{op}", auth=porte("stock.saisir_entree", site=OBJET))
    def changer(request, op: int):
        return {}

    defauts = balayer(essai, {})
    assert len(defauts) == 2
    assert "DELETE /operations/{op} : route DELETE" in defauts[0]
    assert "PATCH /operations/{op} : PUT ou PATCH hors de MODIFIABLES" in defauts[1]


class PorteTrouee(Porte):
    """Déclare un droit mais ne le contrôle pas."""

    def authenticate(self, request, key):
        return SessionRequise.authenticate(self, request, key)


def test_une_porte_qui_laisse_passer_sans_le_droit_fait_echouer_le_balayage():
    essai = api_factice("sans-droit")

    @essai.post("/trouee", auth=PorteTrouee("stock.saisir_entree", GLOBALE))
    def trouee(request):
        return {}

    @essai.post("/gardee", auth=porte("stock.saisir_entree", site=GLOBALE))
    def gardee(request):
        return {}

    exemples = {
        ("POST", "/trouee"): lambda m: Appel("/trouee", {}),
        ("POST", "/gardee"): lambda m: Appel("/gardee", {}),
    }
    assert balayer(essai, exemples) == ["POST /trouee : sans le droit : 200 {} au lieu de 403"]


def test_un_site_non_autorise_qui_passe_fait_echouer_le_balayage():
    essai = api_factice("site")

    @essai.post("/oublie", auth=porte("stock.saisir_entree", site="site"))
    def oublie(request, corps: Corps):
        return {}  # n'exige pas le site

    @essai.post("/garde", auth=porte("stock.saisir_entree", site="site"))
    def garde(request, corps: Corps):
        exiger_site(request.user, corps.site)
        return {}

    exemples = {
        ("POST", "/oublie"): lambda m: Appel("/oublie", {"site": m.site_interdit.pk}),
        ("POST", "/garde"): lambda m: Appel("/garde", {"site": m.site_interdit.pk}),
    }
    assert balayer(essai, exemples) == [
        "POST /oublie : site non autorisé : 200 {} au lieu de (403,)"
    ]


def test_une_route_par_objet_peut_repondre_404_sur_un_site_non_autorise():
    essai = api_factice("objet")

    @essai.get("/objets/{site_id}", auth=porte(site=OBJET))
    def objet(request, site_id: int):
        if not sites_en_lecture(request.user).filter(pk=site_id).exists():
            raise Http404("Objet inconnu.")
        return {}

    @essai.get("/liste", auth=porte(site=PERIMETRE))
    def liste(request):
        return {}

    exemples = {
        ("GET", "/objets/{site_id}"): lambda m: Appel(f"/objets/{m.site_interdit.pk}"),
        ("GET", "/liste"): lambda m: Appel("/liste"),
    }
    assert balayer(essai, exemples) == []


def test_un_exemple_qui_vise_un_objet_inconnu_fait_echouer_le_balayage():
    essai = api_factice("exemple-faux")

    @essai.get("/objets/{site_id}", auth=porte(site=OBJET))
    def objet(request, site_id: int):
        if not sites_en_lecture(request.user).filter(pk=site_id).exists():
            raise Http404("Objet inconnu.")
        return {}

    exemple = {("GET", "/objets/{site_id}"): lambda m: Appel("/objets/999999")}
    assert balayer(essai, exemple) == [
        "GET /objets/{site_id} : exemple refusé même sur un site autorisé : "
        "404 {'detail': 'Objet inconnu.'}"
    ]


def test_un_exemple_transmet_ses_entetes():
    essai = api_factice("entetes")

    @essai.post("/geste", auth=porte(site=GLOBALE))
    def geste(request):
        if request.headers.get("Idempotency-Key") != "cle":
            raise Http404("Sans clé.")
        return {}

    exemple = {("POST", "/geste"): lambda m: Appel("/geste", {}, {"Idempotency-Key": "cle"})}
    assert balayer(essai, exemple) == []
