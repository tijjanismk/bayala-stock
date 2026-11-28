"""A-4 : routes des transferts (envoi, réception, retour à l'expéditeur, liste et détail lus
des deux côtés ; T198, T199, T201, T202).

Les gestes sont datés à l'heure du serveur (aucun « maintenant − n minutes », qui tombe
la veille juste après minuit à Bamako)."""

import json
import uuid
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from unites import unite

from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.models import Operation, Solde
from stock.transferts import ENVOI_INCONNU

pytestmark = pytest.mark.django_db

ENVOI = "stock.envoyer_transfert"
RECEPTION = "stock.recevoir_transfert"
CORRIGER = "stock.corriger_stock"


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


def envoi_par_api(navigateur, origine, destination, article, q="10"):
    reponse = poster(
        navigateur,
        "/transferts",
        {
            "site": origine.pk,
            "site_destination": destination.pk,
            "lignes": [{"article": article.pk, "quantite": q}],
        },
    )
    assert reponse.status_code == 201, reponse.json()
    return reponse.json()


def reception(site, article, q, *, retour=False, motif=""):
    return {
        "site": site.pk,
        "retour_expediteur": retour,
        "lignes": [{"article": article.pk, "quantite": q}],
        "motif": motif,
    }


@pytest.fixture
def envoi(stock_a, a, b, riz):
    return envoi_par_api(connecte(compte(a, droits=[ENVOI])), a, b, riz)


# Parcours (critère : envoi puis réception avec écart, par l'API)


def test_envoi_puis_reception_avec_ecart(stock_a, a, b, riz):
    envoyeur = connecte(compte(a, droits=[ENVOI]))
    receveur = connecte(compte(b, droits=[RECEPTION]))

    envoye = envoi_par_api(envoyeur, a, b, riz, "10")
    assert envoye["etat"] == "en_cours"
    assert (envoye["origine_id"], envoye["destination_id"]) == (a.pk, b.pk)
    assert envoye["lignes"] == [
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
    assert envoye["reception"] is None

    reponse = poster(
        receveur,
        f"/transferts/{envoye['id']}/reception",
        reception(b, riz, "8", motif="Deux sacs déchirés"),
    )
    assert reponse.status_code == 201, reponse.json()
    recu = reponse.json()
    assert recu["etat"] == "recu"
    assert recu["retour_expediteur"] is False
    assert (recu["lignes"][0]["recu"], recu["lignes"][0]["ecart"]) == ("8.000", "2.000")
    assert recu["reception"]["site_id"] == b.pk
    assert recu["reception"]["motif"] == "Deux sacs déchirés"
    assert Solde.objects.get(site=b, article=riz).quantite == D("8")
    assert Solde.objects.get(site=a, article=riz).quantite == D("40")


def test_un_ecart_sans_motif_est_refuse(envoi, b, riz):
    receveur = connecte(compte(b, droits=[RECEPTION]))
    reponse = poster(receveur, f"/transferts/{envoi['id']}/reception", reception(b, riz, "8"))
    assert reponse.status_code == 422
    assert "motif" in reponse.json()["detail"]


# Vus des deux côtés (critères : A voit ses envois, B ses arrivées, un tiers rien ; B5)


def ids(reponse):
    assert reponse.status_code == 200, reponse.json()
    return [t["id"] for t in reponse.json()["elements"]]


def test_a_voit_ses_envois_b_ses_arrivees_un_tiers_rien(envoi, a, b, c):
    de_a = connecte(compte(a))
    de_b = connecte(compte(b))
    de_c = connecte(compte(c))
    assert ids(lire(de_a, "/transferts?sens=envois")) == [envoi["id"]]
    assert ids(lire(de_a, "/transferts?sens=arrivees")) == []
    assert ids(lire(de_b, "/transferts?sens=arrivees")) == [envoi["id"]]
    assert ids(lire(de_b, "/transferts?sens=envois")) == []
    assert ids(lire(de_b, "/transferts")) == [envoi["id"]]
    assert ids(lire(de_c, "/transferts?etat=tous")) == []
    assert lire(de_c, "/transferts?etat=tous").json()["total"] == 0


def test_la_liste_suit_l_etat_et_le_site(envoi, a, b, riz):
    de_b = connecte(compte(b, droits=[RECEPTION]))
    poster(de_b, f"/transferts/{envoi['id']}/reception", reception(b, riz, "10"))
    assert ids(lire(de_b, "/transferts")) == []  # en cours par défaut
    assert ids(lire(de_b, "/transferts?etat=recus")) == [envoi["id"]]
    assert ids(lire(de_b, "/transferts?etat=tous")) == [envoi["id"]]
    assert ids(lire(de_b, f"/transferts?etat=tous&site={b.pk}")) == [envoi["id"]]
    assert ids(lire(de_b, f"/transferts?etat=tous&site={a.pk}")) == []  # hors périmètre


def test_la_liste_se_pagine(stock_a, a, b, riz):
    envoyeur = connecte(compte(a, droits=[ENVOI]))
    premier, second = envoi_par_api(envoyeur, a, b, riz), envoi_par_api(envoyeur, a, b, riz)
    page1 = lire(envoyeur, "/transferts?par_page=1").json()
    page2 = lire(envoyeur, "/transferts?par_page=1&page=2").json()
    assert page1["total"] == page2["total"] == 2
    assert [page1["elements"][0]["id"], page2["elements"][0]["id"]] == [second["id"], premier["id"]]


def test_b_lit_l_envoi_a_recevoir_et_a_lit_la_reception_et_son_ecart(envoi, a, b, riz):
    de_b = connecte(compte(b, droits=[RECEPTION]))
    avant = lire(de_b, f"/transferts/{envoi['id']}")
    assert avant.status_code == 200
    assert avant.json()["lignes"][0]["envoye"] == "10.000"
    assert avant.json()["auteur"] == envoi["auteur"]

    poster(de_b, f"/transferts/{envoi['id']}/reception", reception(b, riz, "7", motif="Vol"))
    apres = lire(connecte(compte(a)), f"/transferts/{envoi['id']}")
    assert apres.status_code == 200
    corps = apres.json()
    assert corps["reception"]["motif"] == "Vol"
    assert (corps["lignes"][0]["recu"], corps["lignes"][0]["ecart"]) == ("7.000", "3.000")


def test_un_tiers_lit_un_envoi_comme_un_inconnu(envoi, c):
    de_c = connecte(compte(c, droits=[RECEPTION]))
    autre_site = lire(de_c, f"/transferts/{envoi['id']}")
    inconnu = lire(de_c, "/transferts/999999")
    assert autre_site.status_code == inconnu.status_code == 404
    assert autre_site.json() == inconnu.json() == {"detail": ENVOI_INCONNU}
    recu = poster(de_c, f"/transferts/{envoi['id']}/reception", reception(c, Article(pk=1), "1"))
    assert recu.status_code == 404
    assert recu.json() == {"detail": ENVOI_INCONNU}


def test_voir_le_stock_de_tous_les_sites_ne_donne_pas_le_detail(envoi, c):
    lecteur = connecte(compte(c, droits=["comptes.voir_stock_tous_sites"]))
    assert lire(lecteur, f"/transferts/{envoi['id']}").status_code == 404
    assert ids(lire(lecteur, "/transferts?etat=tous")) == []


# Retour à l'expéditeur (H33, H60, T198)


def test_retour_a_l_expediteur_sans_motif_refuse(envoi, a, riz):
    origine = connecte(compte(a, droits=[RECEPTION]))
    reponse = poster(
        origine, f"/transferts/{envoi['id']}/reception", reception(a, riz, "10", retour=True)
    )
    assert reponse.status_code == 422
    assert reponse.json()["detail"] == "Un retour à l'expéditeur porte un motif (H60)."


def test_retour_a_l_expediteur_avec_ecart_sans_corriger_stock_refuse(envoi, a, riz):
    origine = connecte(compte(a, droits=[RECEPTION]))
    corps = reception(a, riz, "9", retour=True, motif="Refusé par B")
    reponse = poster(origine, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 403
    assert reponse.json()["droit"] == CORRIGER


def test_retour_a_l_expediteur_avec_ecart_et_corriger_stock(envoi, a, riz):
    origine = connecte(compte(a, droits=[RECEPTION, CORRIGER]))
    corps = reception(a, riz, "9", retour=True, motif="Refusé par B, un sac perdu")
    reponse = poster(origine, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 201, reponse.json()
    assert reponse.json()["retour_expediteur"] is True
    assert reponse.json()["reception"]["site_id"] == a.pk
    assert Solde.objects.get(site=a, article=riz).quantite == D("49")


def test_retour_a_l_expediteur_sans_ecart_avec_motif(envoi, a, b, riz):
    origine = connecte(compte(a, droits=[RECEPTION]))
    corps = reception(a, riz, "10", retour=True, motif="Envoi erroné")
    reponse = poster(origine, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 201, reponse.json()
    vu_de_b = lire(connecte(compte(b)), f"/transferts/{envoi['id']}").json()
    assert vu_de_b["retour_expediteur"] is True
    assert vu_de_b["reception"]["motif"] == "Envoi erroné"


@pytest.mark.parametrize(
    ("site", "retour", "message"),
    [
        ("a", False, "retour à l'expéditeur"),
        ("b", True, "site d'origine"),
        ("c", False, "ni l'origine ni la destination"),
    ],
)
def test_un_drapeau_contraire_au_site_est_refuse(envoi, a, b, c, riz, site, retour, message):
    sites = {"a": a, "b": b, "c": c}
    partout = connecte(compte(a, b, c, droits=[RECEPTION, CORRIGER]))
    corps = reception(sites[site], riz, "10", retour=retour, motif="Essai")
    reponse = poster(partout, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 422
    assert message in reponse.json()["detail"]


def test_un_site_non_autorise_rend_403_avant_le_drapeau(envoi, a, b, riz):
    # Drapeau contraire au site (retour vers la destination) : 422 s'il était jugé d'abord.
    de_a = connecte(compte(a, droits=[RECEPTION]))
    corps = reception(b, riz, "10", retour=True, motif="Essai")
    reponse = poster(de_a, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 403


# Heure du serveur, clé, saisie stricte


def test_sans_date_reelle_l_envoi_et_la_reception_prennent_l_heure_du_serveur(stock_a, a, b, riz):
    avant = timezone.now()
    envoye = envoi_par_api(connecte(compte(a, droits=[ENVOI])), a, b, riz)
    de_b = connecte(compte(b, droits=[RECEPTION]))
    recu = poster(de_b, f"/transferts/{envoye['id']}/reception", reception(b, riz, "10")).json()
    apres = timezone.now()
    # Lue en base : la date que le serveur a écrite, sans passer par le JSON.
    for operation_id in (envoye["id"], recu["reception"]["id"]):
        assert avant <= Operation.objects.get(pk=operation_id).date_reelle <= apres


def test_sans_cle_400_et_rejeu_rend_le_meme_corps(envoi, b, riz):
    de_b = connecte(compte(b, droits=[RECEPTION]))
    chemin = f"/transferts/{envoi['id']}/reception"
    assert poster(de_b, chemin, reception(b, riz, "10"), cle=None).status_code == 400
    cle = str(uuid.uuid4())
    premier = poster(de_b, chemin, reception(b, riz, "10"), cle=cle)
    second = poster(de_b, chemin, reception(b, riz, "10"), cle=cle)
    assert premier.status_code == second.status_code == 201
    assert premier.json() == second.json()


def test_la_cle_d_une_reception_rejouee_sur_un_autre_envoi_rend_409(stock_a, a, b, riz):
    envoyeur = connecte(compte(a, droits=[ENVOI]))
    premier, second = envoi_par_api(envoyeur, a, b, riz), envoi_par_api(envoyeur, a, b, riz)
    de_b = connecte(compte(b, droits=[RECEPTION]))
    cle = str(uuid.uuid4())
    corps = reception(b, riz, "10")
    assert poster(de_b, f"/transferts/{premier['id']}/reception", corps, cle=cle).status_code == 201
    reponse = poster(de_b, f"/transferts/{second['id']}/reception", corps, cle=cle)
    assert reponse.status_code == 409
    assert lire(de_b, f"/transferts/{second['id']}").json()["etat"] == "en_cours"


def test_rejeu_d_un_envoi_rend_le_meme_corps(stock_a, a, b, riz):
    envoyeur = connecte(compte(a, droits=[ENVOI]))
    corps = {
        "site": a.pk,
        "site_destination": b.pk,
        "lignes": [{"article": riz.pk, "quantite": "3"}],
    }
    cle = str(uuid.uuid4())
    premier = poster(envoyeur, "/transferts", corps, cle=cle)
    second = poster(envoyeur, "/transferts", corps, cle=cle)
    assert premier.status_code == second.status_code == 201
    assert premier.json() == second.json()
    assert Solde.objects.get(site=a, article=riz).quantite == D("47")


@pytest.mark.parametrize(
    ("champ", "valeur"),
    [
        ("site", True),
        ("site", 3.0),
        ("site", "1"),
        ("site_destination", False),
        ("date_reelle", 0),
        ("date_reelle", "0"),
        ("date_reelle", "1700000000"),
        ("date_reelle", "2026-11-20T10:00:00"),  # sans fuseau
        ("date_saisie", "2026-11-20T10:00:00+00:00"),  # jamais transmise (H58)
    ],
)
def test_l_envoi_refuse_une_saisie_lache(stock_a, a, b, riz, champ, valeur):
    corps = {
        "site": a.pk,
        "site_destination": b.pk,
        "lignes": [{"article": riz.pk, "quantite": "1"}],
        champ: valeur,
    }
    reponse = poster(connecte(compte(a, droits=[ENVOI])), "/transferts", corps)
    assert reponse.status_code == 422
    assert champ in reponse.json()["champs"]


@pytest.mark.parametrize(
    ("ligne", "champ"),
    [
        ({"article": True, "quantite": "1"}, "article"),
        ({"article": 1.0, "quantite": "1"}, "article"),
        ({"article": 1, "quantite": 1}, "quantite"),
    ],
)
def test_une_ligne_lache_est_refusee(stock_a, a, b, riz, ligne, champ):
    corps = {"site": a.pk, "site_destination": b.pk, "lignes": [ligne]}
    reponse = poster(connecte(compte(a, droits=[ENVOI])), "/transferts", corps)
    assert reponse.status_code == 422
    assert champ in reponse.json()["champs"]


@pytest.mark.parametrize("drapeau", [None, "oui", 1, "true"])
def test_le_drapeau_est_un_booleen_obligatoire(envoi, b, riz, drapeau):
    corps = reception(b, riz, "10")
    if drapeau is None:
        del corps["retour_expediteur"]
    else:
        corps["retour_expediteur"] = drapeau
    de_b = connecte(compte(b, droits=[RECEPTION]))
    reponse = poster(de_b, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 422
    assert "retour_expediteur" in reponse.json()["champs"]


def test_une_date_avec_fuseau_est_acceptee(envoi, b, riz):
    de_b = connecte(compte(b, droits=[RECEPTION]))
    corps = reception(b, riz, "10")
    corps["date_reelle"] = timezone.localtime().isoformat()
    reponse = poster(de_b, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 201, reponse.json()


def test_une_reception_datee_de_l_envoi_relu_par_l_api(envoi, b, riz):
    """T204 : la date de l'envoi relue par l'API, renvoyée pour la réception, est permise
    (égalité permise, B7) ; avant T204, le JSON la coupait à la milliseconde."""
    de_b = connecte(compte(b, droits=[RECEPTION, "stock.antidater"]))
    corps = reception(b, riz, "10")
    corps["date_reelle"] = lire(de_b, f"/transferts/{envoi['id']}").json()["date_reelle"]
    reponse = poster(de_b, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 201, reponse.json()
    assert reponse.json()["reception"]["date_reelle"] == corps["date_reelle"]


def test_un_motif_de_reception_de_plus_de_500_caracteres_est_refuse(envoi, b, riz):
    de_b = connecte(compte(b, droits=[RECEPTION]))
    corps = reception(b, riz, "9", motif="x" * 501)
    reponse = poster(de_b, f"/transferts/{envoi['id']}/reception", corps)
    assert reponse.status_code == 422
    assert "motif" in reponse.json()["champs"]


def test_un_envoi_sans_stock_rend_422_avec_le_manque(a, b, riz):
    envoyeur = connecte(compte(a, droits=[ENVOI]))
    corps = {
        "site": a.pk,
        "site_destination": b.pk,
        "lignes": [{"article": riz.pk, "quantite": "5"}],
    }
    reponse = poster(envoyeur, "/transferts", corps)
    assert reponse.status_code == 422
    (ligne,) = reponse.json()["lignes"]
    assert ligne["rang"] == 1
    assert not Operation.objects.filter(nature="envoi").exists()


def test_un_recu_superieur_a_l_envoye_rend_422_avec_son_rang(envoi, b, riz):
    de_b = connecte(compte(b, droits=[RECEPTION]))
    reponse = poster(de_b, f"/transferts/{envoi['id']}/reception", reception(b, riz, "11"))
    assert reponse.status_code == 422
    (ligne,) = reponse.json()["lignes"]
    assert ligne["rang"] == 1
    assert "dépasse l'envoyé" in ligne["message"]


# A-12 : destinations d'un envoi (ADR 0014), unité et nombre d'articles (T263)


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


def test_un_envoi_vers_une_destination_lue_ainsi_est_accepte(stock_a, a, b, riz):
    gestionnaire = connecte(compte(a, droits=[ENVOI]))
    (destination,) = [
        s for s in lire(gestionnaire, "/transferts/destinations").json() if s["id"] != a.pk
    ]

    envoye = envoi_par_api(gestionnaire, a, Site.objects.get(pk=destination["id"]), riz, "3")

    assert (envoye["destination_id"], envoye["destination_nom"]) == (b.pk, "Magasin B")


def test_le_nombre_d_articles_d_un_envoi_dans_la_liste_et_le_detail(chef, a, b, riz):
    huile = Article.objects.create(code="HUI", nom="Huile 20 L", unite_id=unite("bidon"))
    saisir_entree(
        chef,
        site=a,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "10"), (huile.pk, "10")],
    )
    gestionnaire = connecte(compte(a, droits=[ENVOI]))
    reponse = poster(
        gestionnaire,
        "/transferts",
        {
            "site": a.pk,
            "site_destination": b.pk,
            "lignes": [
                {"article": riz.pk, "quantite": "2"},
                {"article": huile.pk, "quantite": "1"},
            ],
        },
    )
    envoi_par_api(gestionnaire, a, b, riz, "1")

    detail = reponse.json()
    liste = lire(gestionnaire, "/transferts").json()["elements"]

    assert reponse.status_code == 201
    assert detail["articles"] == 2
    assert sorted(t["articles"] for t in liste) == [1, 2]
    assert {ligne["code"]: ligne["unite"] for ligne in detail["lignes"]} == {
        "HUI": "bidon",
        "RIZ": "pièce",
    }
    relu = lire(gestionnaire, f"/transferts/{detail['id']}").json()
    assert (relu["articles"], len(relu["lignes"])) == (2, 2)
