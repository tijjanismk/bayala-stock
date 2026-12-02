"""A-4, puis A-23 : lecture des transferts (liste et détail lus des deux côtés ; T199) et
destinations (ADR 0014).

Depuis l'ADR 0024 (A-23), un envoi et sa réception ne s'écrivent plus par l'API, mais par la
validation d'un déplacement : les données de ces tests passent par les services. Les routes
d'écriture retirées et leurs tests sont dans `test_api_deplacements.py` (404, clé, saisie,
refus par ligne) ; écart et retour à l'expéditeur restent testés sur les services
(`test_transferts.py`).

Les gestes sont datés à l'heure du serveur (aucun « maintenant − n minutes », qui tombe
la veille juste après minuit à Bamako)."""

import json
import uuid

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from unites import unite

from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.transferts import ENVOI_INCONNU, envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db

ENVOI = "stock.envoyer_transfert"
RECEPTION = "stock.recevoir_transfert"


def compte(*sites, droits=()):
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    for s in sites:
        SiteAutorise.objects.create(utilisateur=u, site=s)
    for droit in droits:
        app_label, _, codename = droit.partition(".")
        u.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return Utilisateur.objects.get(pk=u.pk)


def connecte(utilisateur):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur


def poster(navigateur, chemin, donnees, cle="nouvelle"):
    """POST JSON avec une clé d'idempotence ; repris par les tests des commandes et retours."""
    entetes = {}
    if cle == "nouvelle":
        entetes["Idempotency-Key"] = str(uuid.uuid4())
    elif cle is not None:
        entetes["Idempotency-Key"] = cle
    return navigateur.post(
        f"/api{chemin}", json.dumps(donnees), content_type="application/json", headers=entetes
    )


def lire(navigateur, chemin):
    return navigateur.get(f"/api{chemin}")


@pytest.fixture
def a():
    return Site.objects.create(code="MAGA", nom="Magasin A", nature="magasin")


@pytest.fixture
def b():
    return Site.objects.create(code="MAGB", nom="Magasin B", nature="magasin")


@pytest.fixture
def c():
    return Site.objects.create(code="MAGC", nom="Magasin C", nature="magasin")


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def stock_a(chef, a, riz):
    saisir_entree(
        chef, site=a, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "50")]
    )


def envoi_par_service(chef, origine, destination, *lignes):
    return envoyer_transfert(
        chef,
        site=origine,
        site_destination=destination,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
    ).operation.pk


def reception_par_service(chef, envoi, site, article, q, motif=""):
    recevoir_transfert(
        chef,
        transfert=envoi,
        site=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, q)],
        motif=motif,
    )


@pytest.fixture
def envoi(stock_a, chef, a, b, riz):
    return envoi_par_service(chef, a, b, (riz, "10"))


def ids(reponse):
    assert reponse.status_code == 200, reponse.json()
    return [t["id"] for t in reponse.json()["elements"]]


def test_a_voit_ses_envois_b_ses_arrivees_un_tiers_rien(envoi, a, b, c):
    de_a = connecte(compte(a))
    de_b = connecte(compte(b))
    de_c = connecte(compte(c))
    assert ids(lire(de_a, "/transferts?sens=envois")) == [envoi]
    assert ids(lire(de_a, "/transferts?sens=arrivees")) == []
    assert ids(lire(de_b, "/transferts?sens=arrivees")) == [envoi]
    assert ids(lire(de_b, "/transferts?sens=envois")) == []
    assert ids(lire(de_b, "/transferts")) == [envoi]
    assert ids(lire(de_c, "/transferts?etat=tous")) == []
    assert lire(de_c, "/transferts?etat=tous").json()["total"] == 0


def test_la_liste_suit_l_etat_et_le_site(envoi, chef, a, b, riz):
    de_b = connecte(compte(b))
    reception_par_service(chef, envoi, b, riz, "10")
    assert ids(lire(de_b, "/transferts")) == []  # en cours par défaut
    assert ids(lire(de_b, "/transferts?etat=recus")) == [envoi]
    assert ids(lire(de_b, "/transferts?etat=tous")) == [envoi]
    assert ids(lire(de_b, f"/transferts?etat=tous&site={b.pk}")) == [envoi]
    assert ids(lire(de_b, f"/transferts?etat=tous&site={a.pk}")) == []  # hors périmètre


def test_la_liste_se_pagine(stock_a, chef, a, b, riz):
    premier = envoi_par_service(chef, a, b, (riz, "1"))
    second = envoi_par_service(chef, a, b, (riz, "1"))
    lecteur = connecte(compte(a))
    page1 = lire(lecteur, "/transferts?par_page=1").json()
    page2 = lire(lecteur, "/transferts?par_page=1&page=2").json()
    assert page1["total"] == page2["total"] == 2
    assert [page1["elements"][0]["id"], page2["elements"][0]["id"]] == [second, premier]


def test_b_lit_l_envoi_et_a_lit_la_reception_et_son_ecart(envoi, chef, a, b, riz):
    de_b = connecte(compte(b))
    avant = lire(de_b, f"/transferts/{envoi}")
    assert avant.status_code == 200
    assert avant.json()["etat"] == "en_cours"
    assert avant.json()["lignes"] == [
        {
            "article_id": riz.pk,
            "code": "RIZ",
            "nom": "Riz 50 kg",
            "unite": "pièce",
            "envoye": "10.000",
            "recu": None,
            "ecart": None,
        }
    ]
    assert avant.json()["reception"] is None

    reception_par_service(chef, envoi, b, riz, "7", motif="Vol")
    apres = lire(connecte(compte(a)), f"/transferts/{envoi}")
    assert apres.status_code == 200
    corps = apres.json()
    assert (corps["etat"], corps["retour_expediteur"]) == ("recu", False)
    assert (corps["reception"]["site_id"], corps["reception"]["motif"]) == (b.pk, "Vol")
    assert (corps["lignes"][0]["recu"], corps["lignes"][0]["ecart"]) == ("7.000", "3.000")


def test_un_tiers_lit_un_envoi_comme_un_inconnu(envoi, c):
    de_c = connecte(compte(c, droits=[RECEPTION]))
    autre_site = lire(de_c, f"/transferts/{envoi}")
    inconnu = lire(de_c, "/transferts/999999")
    assert autre_site.status_code == inconnu.status_code == 404
    assert autre_site.json() == inconnu.json() == {"detail": ENVOI_INCONNU}


def test_voir_le_stock_de_tous_les_sites_ne_donne_pas_le_detail(envoi, c):
    lecteur = connecte(compte(c, droits=["comptes.voir_stock_tous_sites"]))
    assert lire(lecteur, f"/transferts/{envoi}").status_code == 404
    assert ids(lire(lecteur, "/transferts?etat=tous")) == []


# A-12 : destinations (ADR 0014), unité et nombre d'articles (T263)


def test_un_gestionnaire_d_un_seul_site_lit_toutes_les_destinations_ouvertes(a, b, c):
    depot = Site.objects.create(code="DEPC", nom="Dépôt C", nature="depot", magasin=c)
    Site.objects.create(code="FERME", nom="Fermé", nature="magasin", archive=True)
    gestionnaire = connecte(compte(a, droits=[ENVOI]))

    reponse = lire(gestionnaire, "/transferts/destinations")
    perimetre = lire(gestionnaire, "/sites")

    assert reponse.status_code == 200
    # Tous les sites non archivés, l'origine comprise (l'écran la retire) ; rien d'autre
    # d'un site non lu que son id, son code, son nom et sa nature (ADR 0014).
    assert reponse.json() == [
        {"id": depot.pk, "code": "DEPC", "nom": "Dépôt C", "nature": "depot"},
        {"id": a.pk, "code": "MAGA", "nom": "Magasin A", "nature": "magasin"},
        {"id": b.pk, "code": "MAGB", "nom": "Magasin B", "nature": "magasin"},
        {"id": c.pk, "code": "MAGC", "nom": "Magasin C", "nature": "magasin"},
    ]
    assert [s["id"] for s in perimetre.json()] == [a.pk]  # le périmètre ne change pas


def test_les_destinations_demandent_le_droit_d_envoyer(a):
    sans_le_droit = connecte(compte(a, droits=[RECEPTION]))

    refus = lire(sans_le_droit, "/transferts/destinations")
    sans_session = lire(Navigateur(), "/transferts/destinations")

    assert (refus.status_code, refus.json()["droit"]) == (403, ENVOI)
    assert sans_session.status_code == 401


def test_un_deplacement_vers_une_destination_lue_ainsi_est_accepte(stock_a, a, b, riz):
    """ADR 0024 : la liste des destinations sert la préparation d'un déplacement."""
    gestionnaire = connecte(compte(a, droits=[ENVOI]))
    (destination,) = [
        s for s in lire(gestionnaire, "/transferts/destinations").json() if s["id"] != a.pk
    ]

    reponse = poster(
        gestionnaire,
        "/deplacements",
        {
            "origine": a.pk,
            "destination": destination["id"],
            "lignes": [{"article": riz.pk, "quantite": "3"}],
        },
    )

    assert reponse.status_code == 201, reponse.json()
    assert (reponse.json()["destination_id"], reponse.json()["destination_nom"]) == (
        b.pk,
        "Magasin B",
    )


def test_le_nombre_d_articles_d_un_envoi_dans_la_liste_et_le_detail(chef, a, b, riz):
    huile = Article.objects.create(code="HUI", nom="Huile 20 L", unite_id=unite("bidon"))
    saisir_entree(
        chef,
        site=a,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "10"), (huile.pk, "10")],
    )
    deux = envoi_par_service(chef, a, b, (riz, "2"), (huile, "1"))
    envoi_par_service(chef, a, b, (riz, "1"))
    lecteur = connecte(compte(a))

    detail = lire(lecteur, f"/transferts/{deux}").json()
    liste = lire(lecteur, "/transferts").json()["elements"]

    assert detail["articles"] == 2
    assert sorted(t["articles"] for t in liste) == [1, 2]
    assert {ligne["code"]: ligne["unite"] for ligne in detail["lignes"]} == {
        "HUI": "bidon",
        "RIZ": "pièce",
    }
    assert len(detail["lignes"]) == 2
