"""I-5 : les jeux d'essai de `tests/essai/` passent l'aperçu et l'import d'I-1, I-2 et I-3.

Les classeurs lus sont ceux du dépôt, jamais refaits par le test ; `jeux_essai` tient les
mêmes données en Python, et un test vérifie que les deux disent la même chose.
"""

import uuid
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client as Navigateur
from jeux_essai import ARTICLES, CLIENTS, DOSSIER, SITES, UNITE, classeurs, stock_du_site
from openpyxl import load_workbook

from comptes.models import SiteAutorise, Utilisateur
from imports import articles, clients, stock_initial
from referentiels.models import Article, Client, Site
from stock.models import Solde

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def dossier(settings, tmp_path):
    settings.DOSSIER_IMPORTS = tmp_path
    return tmp_path


def lire(nom: str) -> bytes:
    return (DOSSIER / nom).read_bytes()


def envoyer(navigateur, chemin: str, nom: str, *, cle: bool = False):
    entetes = {"Idempotency-Key": str(uuid.uuid4())} if cle else {}
    return navigateur.post(chemin, {"fichier": SimpleUploadedFile(nom, lire(nom))}, headers=entetes)


def valeur(cellule):
    """Une case lue comme le module l'écrit : nombre en décimal exact, texte tel quel."""
    if isinstance(cellule, int | float):
        return D(str(cellule))
    return cellule


def test_les_classeurs_du_depot_disent_ce_que_dit_le_module():
    attendus = classeurs()
    assert sorted(p.name for p in DOSSIER.glob("*.xlsx")) == sorted(attendus)
    for nom, livre in attendus.items():
        lu = load_workbook(DOSSIER / nom).worksheets[0]
        voulu = livre.active
        lignes_lues = [[valeur(c) for c in ligne] for ligne in lu.iter_rows(values_only=True)]
        lignes_voulues = [[valeur(c) for c in ligne] for ligne in voulu.iter_rows(values_only=True)]
        assert lignes_lues == lignes_voulues, nom


def test_les_en_tetes_sont_ceux_des_gabarits():
    titres = {
        "articles.xlsx": [c.titre for c in articles.COLONNES],
        "clients.xlsx": [c.titre for c in clients.COLONNES],
    }
    for cle, *_ in SITES:
        titres[f"stock-{cle}.xlsx"] = [c.titre for c in stock_initial.COLONNES]
    for nom, voulus in titres.items():
        premiere = next(load_workbook(DOSSIER / nom).worksheets[0].iter_rows(values_only=True))
        assert list(premiere) == voulus, nom


def test_chaque_site_a_un_stock_different_avec_des_demis():
    stocks = [tuple(stock_du_site(cle)) for cle, *_ in SITES]
    assert len(set(stocks)) == len(SITES)  # un même fichier est refusé pour deux sites (H61)
    for lignes in stocks:
        assert any(q % 1 == D("0.5") for _, q in lignes)
        assert all(q > 0 and q == q.quantize(D("0.01")) for _, q in lignes)


def creer_sites() -> dict[str, Site]:
    sites: dict[str, Site] = {}
    for rang, (cle, nom, nature, magasin) in enumerate(SITES, start=1):
        sites[cle] = Site.objects.create(
            code=f"ESSAI-{rang}",
            nom=nom,
            nature=nature,
            magasin=sites[magasin] if magasin else None,
        )
    return sites


def compte(sites) -> Navigateur:
    u = Utilisateur.objects.create_user(username="essai-i5")
    u.user_permissions.add(
        Permission.objects.get(
            content_type__app_label="referentiels", codename="importer_referentiels"
        ),
        Permission.objects.get(content_type__app_label="stock", codename="importer_stock_initial"),
    )
    for site in sites:
        SiteAutorise.objects.create(utilisateur=u, site=site)
    navigateur = Navigateur()
    navigateur.force_login(u)
    return navigateur


def test_les_jeux_passent_l_apercu_puis_l_import_dans_l_ordre_du_demarrage():
    sites = creer_sites()
    navigateur = compte(sites.values())

    # Articles (I-1) : tous à créer, aucune erreur, aucune colonne ignorée.
    vu = envoyer(navigateur, "/api/imports/articles/apercu", "articles.xlsx").json()
    assert vu["erreurs"] == []
    assert vu["deja_connus"] == []
    assert vu["colonnes_ignorees"] == []
    assert len(vu["a_creer"]) == len(ARTICLES)
    assert envoyer(navigateur, "/api/imports/articles", "articles.xlsx").status_code == 201
    assert sorted(Article.objects.values_list("code", flat=True)) == sorted(c for c, _ in ARTICLES)
    assert set(Article.objects.values_list("unite_id", flat=True)) == {UNITE}

    # Clients (I-2) : tous à créer, ni doublon ni erreur.
    vu = envoyer(navigateur, "/api/imports/clients/apercu", "clients.xlsx").json()
    assert vu["erreurs"] == []
    assert vu["doublons"] == []
    assert vu["colonnes_ignorees"] == []
    assert len(vu["a_creer"]) == len(CLIENTS)
    assert envoyer(navigateur, "/api/imports/clients", "clients.xlsx").status_code == 201
    assert Client.objects.count() == len(CLIENTS)

    # Stock initial (I-3) de chaque site : aperçu sans erreur, rapport égal au fichier.
    for cle, site in sites.items():
        nom = f"stock-{cle}.xlsx"
        lignes = stock_du_site(cle)
        total = sum(q for _, q in lignes)
        vu = envoyer(navigateur, f"/api/imports/stock-initial/{site.pk}/apercu", nom).json()
        assert vu["erreurs"] == [], nom
        assert vu["colonnes_ignorees"] == [], nom
        assert vu["controle"]["lignes"] == len(lignes), nom
        assert vu["controle"]["articles"] == len(lignes), nom
        assert vu["controle"]["cases_vides"] == 0, nom
        assert D(vu["controle"]["total"]) == total, nom
        assert any(D(ligne["quantite"]) % 1 == D("0.5") for ligne in vu["lignes"]), nom

        reponse = envoyer(navigateur, f"/api/imports/stock-initial/{site.pk}", nom, cle=True)
        assert reponse.status_code == 201, nom
        assert D(reponse.json()["enregistre"]["total"]) == total, nom
        soldes = dict(Solde.objects.filter(site=site).values_list("article__code", "quantite"))
        assert soldes == dict(lignes), nom
