"""A-2 : routes des entrées, des corrections, du stock, de la fiche article et du détail
d'une opération (T184 à T190)."""

import json
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from plancher import creuser

from comptes.models import SiteAutorise, Utilisateur
from metier.dates import FUSEAU, jour_a_bamako
from referentiels.models import Article, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Operation, Solde
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db

ENTREE = "stock.saisir_entree"
CORRECTION = "stock.corriger_stock"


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


def a(jour, heure=10):
    return datetime(2026, 9, jour, heure, tzinfo=FUSEAU)


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def depot(magasin):
    return Site.objects.create(code="DEP1", nom="Dépôt 1", nature="depot", magasin=magasin)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


def entree(utilisateur, site, moment, article, q):
    return saisir_entree(
        utilisateur,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q)],
        maintenant=moment,
    ).operation


def correction(utilisateur, site, moment, article, q, motif="Casse"):
    return corriger_stock(
        utilisateur,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q)],
        motif=motif,
        maintenant=moment,
    ).operation


def envoi(utilisateur, origine, destination, moment, article, q):
    return envoyer_transfert(
        utilisateur,
        site=origine,
        site_destination=destination,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q)],
        maintenant=moment,
    ).operation


# Quantités


@pytest.mark.parametrize("quantite", [5, 5.5, True])
def test_une_quantite_en_nombre_json_est_refusee(magasin, riz, quantite):
    navigateur = connecte(compte(magasin, droits=[ENTREE]))

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": quantite}]},
    )

    assert reponse.status_code == 422
    assert "quantite" in reponse.json()["champs"]
    assert not Operation.objects.exists()


def test_une_quantite_en_chaine_decimale_est_acceptee(magasin, riz):
    navigateur = connecte(compte(magasin, droits=[ENTREE]))

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "12.5"}]},
    )

    assert reponse.status_code == 201
    assert reponse.json()["lignes"][0]["quantite"] == "12.500"
    assert Solde.objects.get(site=magasin, article=riz).quantite == D("12.5")


def test_une_chaine_qui_n_est_pas_une_quantite_est_refusee_par_ligne(magasin, riz):
    navigateur = connecte(compte(magasin, droits=[ENTREE]))

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "1,5"}]},
    )

    assert reponse.status_code == 422
    assert reponse.json()["lignes"][0]["article_id"] == riz.pk


# Stock négatif (M-25, ADR 0027) : plus de refus de stock ; le refus de ligne qui reste


def test_une_correction_au_dela_du_stock_passe_et_laisse_un_stock_negatif(chef, magasin, riz):
    """Avant M-25 : 422 avec l'article, le disponible et le manque."""
    entree(chef, magasin, timezone.now() - timedelta(minutes=5), riz, "3")
    navigateur = connecte(chef)

    reponse = poster(
        navigateur,
        "/stock/corrections",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "-10"}], "motif": "Vol"},
    )

    assert reponse.status_code == 201, reponse.json()
    assert Solde.objects.get(site=magasin, article=riz).quantite == D("-7")


def test_un_refus_de_ligne_repond_422_avec_l_article_et_son_rang(chef, magasin, riz):
    entree(chef, magasin, timezone.now() - timedelta(minutes=5), riz, "3")
    creuser(chef, magasin, riz)
    navigateur = connecte(chef)

    reponse = poster(
        navigateur,
        "/stock/corrections",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "-10"}], "motif": "Vol"},
    )

    assert reponse.status_code == 422
    ligne = reponse.json()["lignes"][0]
    assert (ligne["rang"], ligne["article_id"], ligne["code"]) == (1, riz.pk, "RIZ")
    assert "ne descend pas sous" in ligne["message"]
    assert ligne["manque"] is None and ligne["disponible"] is None


def test_une_correction_est_refusee_meme_avec_l_ancien_droit(magasin, riz):
    navigateur = connecte(compte(magasin, droits=[CORRECTION]))
    reponse = poster(
        navigateur,
        "/stock/corrections",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "1"}], "motif": "Casse"},
    )
    assert reponse.status_code == 403
    assert reponse.json()["droit"] == "superutilisateur"
    assert not Operation.objects.exists()


def test_une_correction_sans_motif_est_refusee(chef, magasin, riz):
    navigateur = connecte(chef)

    reponse = poster(
        navigateur,
        "/stock/corrections",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "2"}], "motif": " "},
    )

    assert reponse.status_code == 422
    assert reponse.json()["detail"] == "Une correction porte un motif."


# Idempotence (ADR 0007, B6)


@pytest.mark.parametrize("cle", [None, "", "pas-un-uuid"])
def test_une_ecriture_sans_cle_valide_repond_400(magasin, riz, cle):
    navigateur = connecte(compte(magasin, droits=[ENTREE]))

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "1"}]},
        cle=cle,
    )

    assert reponse.status_code == 400
    assert "Idempotency-Key" in reponse.json()["detail"]
    assert not Operation.objects.exists()


def test_rejouee_avec_la_meme_cle_une_ecriture_rend_la_meme_operation(magasin, riz):
    navigateur = connecte(compte(magasin, droits=[ENTREE]))
    cle = str(uuid.uuid4())
    corps = {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "40"}]}

    premiere = poster(navigateur, "/stock/entrees", corps, cle=cle)
    seconde = poster(navigateur, "/stock/entrees", corps, cle=cle)

    assert (premiere.status_code, seconde.status_code) == (201, 201)
    assert premiere.json() == seconde.json()
    assert Operation.objects.count() == 1
    assert Solde.objects.get(site=magasin, article=riz).quantite == D("40")


def test_la_cle_d_un_autre_auteur_repond_409(magasin, riz):
    cle = str(uuid.uuid4())
    corps = {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "1"}]}
    poster(connecte(compte(magasin, droits=[ENTREE])), "/stock/entrees", corps, cle=cle)

    reponse = poster(connecte(compte(magasin, droits=[ENTREE])), "/stock/entrees", corps, cle=cle)

    assert reponse.status_code == 409
    assert Operation.objects.count() == 1


# Dates


def test_sans_date_reelle_une_ecriture_prend_l_heure_du_serveur(magasin, riz):
    navigateur = connecte(compte(magasin, droits=[ENTREE]))
    avant = timezone.now()

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "1"}]},
    )

    apres = timezone.now()
    assert reponse.status_code == 201
    assert avant <= Operation.objects.get().date_reelle <= apres


def test_sans_date_reelle_l_horloge_n_est_lue_qu_une_fois(magasin, riz, monkeypatch):
    # Une fraction de seconde avant minuit à Bamako : lue une seconde fois par le service,
    # l'horloge daterait le contrôle du lendemain, et l'entrée serait refusée sans « antidater ».
    veille = datetime.combine(
        jour_a_bamako(timezone.now()) - timedelta(days=1), time(23, 59, 59, 999999), FUSEAU
    )
    # Seule l'horloge des routes est figée : celle du service, s'il la lisait, dirait aujourd'hui.
    monkeypatch.setattr("config.horloge.timezone", SimpleNamespace(now=lambda: veille))
    navigateur = connecte(compte(magasin, droits=[ENTREE]))

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "1"}]},
    )

    assert reponse.status_code == 201, reponse.content
    assert Operation.objects.get().date_reelle == veille


def test_une_date_reelle_hors_du_calendrier_est_refusee_en_422(magasin, riz):
    navigateur = connecte(compte(magasin, droits=[ENTREE, "stock.antidater"]))

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {
            "site": magasin.pk,
            "date_reelle": "0001-01-01T00:00:00+14:00",
            "lignes": [{"article": riz.pk, "quantite": "1"}],
        },
    )

    assert reponse.status_code == 422, reponse.content
    assert "hors du calendrier" in reponse.json()["detail"]
    assert not Operation.objects.exists()


def test_une_date_reelle_donnee_par_le_superutilisateur_est_gardee(chef, magasin, riz):
    navigateur = connecte(chef)
    moment = (timezone.now() - timedelta(minutes=30)).replace(microsecond=0)

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {
            "site": magasin.pk,
            "lignes": [{"article": riz.pk, "quantite": "1"}],
            "date_reelle": moment.isoformat(),
        },
    )

    assert reponse.status_code == 201
    assert Operation.objects.get().date_reelle == moment


def test_aucune_route_ne_transmet_la_date_de_saisie(magasin, riz):
    navigateur = connecte(compte(magasin, droits=[ENTREE]))

    reponse = poster(
        navigateur,
        "/stock/entrees",
        {
            "site": magasin.pk,
            "lignes": [{"article": riz.pk, "quantite": "1"}],
            "date_saisie": timezone.now().isoformat(),
        },
    )

    assert reponse.status_code == 422
    assert "date_saisie" in reponse.json()["champs"]


# Stock d'un site, total


def quantites(reponse):
    return {e["code"]: (e["disponible"], e["transit"], e["total"]) for e in reponse["elements"]}


def test_stock_d_un_site_a_une_date(chef, magasin, riz):
    entree(chef, magasin, a(1), riz, "10")
    correction(chef, magasin, a(3), riz, "-4")
    navigateur = connecte(compte(magasin))

    def le(jour):
        return navigateur.get(f"/api/stock/sites/{magasin.pk}", {"jour": jour}).json()

    assert le("2026-08-31")["elements"] == []
    assert quantites(le("2026-09-01")) == {"RIZ": ("10.000", "0.000", "10.000")}
    assert quantites(le("2026-09-02")) == {"RIZ": ("10.000", "0.000", "10.000")}
    assert quantites(le("2026-09-03")) == {"RIZ": ("6.000", "0.000", "6.000")}
    assert le("2026-09-03")["jour"] == "2026-09-03"


def test_stock_total_compte_le_transit_et_le_stock_present_le_montre(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    envoi(chef, magasin, depot, a(2), riz, "3")
    navigateur = connecte(compte(magasin, depot))

    total = navigateur.get("/api/stock/total", {"jour": "2026-09-02"}).json()
    du_depot = navigateur.get(f"/api/stock/sites/{depot.pk}").json()
    du_magasin = navigateur.get(f"/api/stock/sites/{magasin.pk}").json()

    assert quantites(total) == {"RIZ": ("7.000", "3.000", "10.000")}
    assert quantites(du_depot) == {"RIZ": ("0.000", "3.000", "3.000")}
    assert quantites(du_magasin) == {"RIZ": ("7.000", "0.000", "7.000")}
    assert du_magasin["jour"] == jour_a_bamako(timezone.now()).isoformat()


def test_stock_total_ne_compte_que_les_sites_lisibles(chef, magasin, depot, riz):
    autre = Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")
    entree(chef, magasin, a(1), riz, "10")
    entree(chef, autre, a(1), riz, "5")

    total = connecte(compte(magasin)).get("/api/stock/total", {"jour": "2026-09-01"}).json()

    assert quantites(total) == {"RIZ": ("10.000", "0.000", "10.000")}


def test_stock_d_un_site_hors_du_perimetre_repond_403(magasin):
    autre = Site.objects.create(code="M2", nom="Autre magasin", nature="magasin")
    reponse = connecte(compte(magasin)).get(f"/api/stock/sites/{autre.pk}")

    assert reponse.status_code == 403


# Fiche article


def test_fiche_article_filtree_par_site_et_par_periode(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    correction(chef, magasin, a(3), riz, "-4", motif="Sacs percés")
    envoi(chef, magasin, depot, a(5), riz, "2")
    entree(chef, depot, a(4), riz, "8")
    navigateur = connecte(compte(magasin, depot))

    fiche = navigateur.get(
        f"/api/stock/articles/{riz.pk}",
        {"site": magasin.pk, "depuis": "2026-09-02", "jusqua": "2026-09-05"},
    ).json()

    lignes = [
        (e["nature"], e["site_id"], e["quantite"], e["stock_apres"]) for e in fiche["elements"]
    ]
    # Du plus récent au plus ancien (A-11, T260). L'envoi : transit vers le dépôt, lu
    # sans « stock après », puis retrait du magasin.
    assert lignes == [
        ("envoi", depot.pk, "2.000", None),
        ("envoi", magasin.pk, "-2.000", "4.000"),
        ("correction", magasin.pk, "-4.000", "6.000"),
    ]
    assert fiche["elements"][-1]["motif"] == "Sacs percés"
    assert fiche["elements"][-1]["auteur"] == "chef"
    assert (fiche["site_id"], fiche["depuis"], fiche["jusqua"]) == (
        magasin.pk,
        "2026-09-02",
        "2026-09-05",
    )
    assert fiche["total"] == 3


def test_fiche_article_tous_sites_sans_periode_porte_sur_trois_mois(chef, magasin, depot, riz):
    maintenant = timezone.now()
    entree(chef, magasin, maintenant - timedelta(days=100), riz, "10")
    entree(chef, depot, maintenant - timedelta(days=10), riz, "5")
    navigateur = connecte(compte(magasin, depot))

    fiche = navigateur.get(f"/api/stock/articles/{riz.pk}").json()
    du_magasin = navigateur.get(f"/api/stock/articles/{riz.pk}", {"site": magasin.pk}).json()

    assert [(e["site_id"], e["quantite"]) for e in fiche["elements"]] == [(depot.pk, "5.000")]
    assert fiche["depuis"] == (jour_a_bamako(maintenant) - timedelta(days=90)).isoformat()
    assert fiche["jusqua"] is None
    assert du_magasin["depuis"] is None  # un site donné : tout l'historique
    assert [e["quantite"] for e in du_magasin["elements"]] == ["10.000"]


def test_fiche_d_un_article_inconnu_repond_404(magasin):
    reponse = connecte(compte(magasin)).get("/api/stock/articles/999999")

    assert reponse.status_code == 404
    assert reponse.json()["detail"] == "Article inconnu."


def test_l_ancien_droit_global_ne_donne_ni_la_fiche_ni_les_quantites(magasin, depot, riz):
    utilisateur = compte(depot, droits=["comptes.voir_stock_tous_sites"])
    navigateur = connecte(utilisateur)

    fiche = navigateur.get(f"/api/stock/articles/{riz.pk}", {"site": magasin.pk})
    stock = navigateur.get(f"/api/stock/sites/{magasin.pk}")

    assert fiche.status_code == 403
    assert stock.status_code == 403


# Détail d'une opération


def test_le_detail_d_une_operation_donne_nature_site_auteur_dates_motif_lignes(chef, magasin, riz):
    entree(chef, magasin, a(1), riz, "10")
    operation = correction(chef, magasin, a(2), riz, "-1.5", motif="Sac percé")

    detail = connecte(compte(magasin)).get(f"/api/operations/{operation.pk}").json()

    assert detail["id"] == operation.pk
    assert detail["nature"] == "correction"
    assert (detail["site_id"], detail["site_code"], detail["site_nom"]) == (
        magasin.pk,
        "MAG1",
        "Magasin 1",
    )
    assert detail["auteur"] == "chef"
    assert datetime.fromisoformat(detail["date_reelle"]) == a(2)
    # Le JSON garde les microsecondes (T204).
    assert datetime.fromisoformat(detail["date_saisie"]) == operation.date_saisie
    assert (detail["motif"], detail["reference"]) == ("Sac percé", "")
    assert detail["lignes"] == [
        {
            "article_id": riz.pk,
            "code": "RIZ",
            "nom": "Riz 50 kg",
            "unite": "pièce",
            "site_id": magasin.pk,
            "quantite": "-1.500",
            "en_transit": False,
        }
    ]


def test_l_envoi_se_lit_par_la_destination_mais_pas_par_un_troisieme_site(
    chef, magasin, depot, riz
):
    autre = Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")
    entree(chef, magasin, a(1), riz, "10")
    operation = envoi(chef, magasin, depot, a(2), riz, "3")

    par_la_destination = connecte(compte(depot)).get(f"/api/operations/{operation.pk}")
    par_un_autre = connecte(compte(autre)).get(f"/api/operations/{operation.pk}")
    inconnue = connecte(compte(autre)).get("/api/operations/999999")

    assert par_la_destination.status_code == 200
    assert [ligne["en_transit"] for ligne in par_la_destination.json()["lignes"]] == [False, True]
    assert (par_un_autre.status_code, inconnue.status_code) == (404, 404)
    assert par_un_autre.json() == inconnue.json() == {"detail": "Opération inconnue."}


def test_voir_stock_tous_sites_ne_donne_pas_le_detail_des_operations(chef, magasin, depot, riz):
    operation = entree(chef, magasin, a(1), riz, "10")
    utilisateur = compte(depot, droits=["comptes.voir_stock_tous_sites"])

    reponse = connecte(utilisateur).get(f"/api/operations/{operation.pk}")

    assert reponse.status_code == 404


def test_la_reception_se_lit_par_l_origine_de_l_envoi(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    operation = envoi(chef, magasin, depot, a(2), riz, "3")
    reception = recevoir_transfert(
        chef,
        transfert=operation.pk,
        site=depot,
        date_reelle=a(3),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "3")],
        maintenant=a(3),
    ).operation

    reponse = connecte(compte(magasin)).get(f"/api/operations/{reception.pk}")

    assert reponse.status_code == 200
    assert (reponse.json()["nature"], reponse.json()["site_id"]) == ("reception", depot.pk)


def test_le_retour_a_l_expediteur_se_lit_par_la_destination(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    operation = envoi(chef, magasin, depot, a(2), riz, "3")
    retour = recevoir_transfert(
        chef,
        transfert=operation.pk,
        site=magasin,
        date_reelle=a(3),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "3")],
        motif="Camion en panne",
        maintenant=a(3),
    ).operation

    reponse = connecte(compte(depot)).get(f"/api/operations/{retour.pk}")

    assert reponse.status_code == 200
    assert (reponse.json()["nature"], reponse.json()["site_id"]) == ("reception", magasin.pk)
