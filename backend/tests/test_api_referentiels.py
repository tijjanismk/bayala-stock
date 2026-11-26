"""A-1 : routes des articles, des clients et des sites (T177 à T182)."""

import json
import uuid

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone

from audit.models import JournalAudit
from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree

pytestmark = pytest.mark.django_db


def compte(nom="awa", *sites, droits=()):
    u = Utilisateur.objects.create_user(username=nom)
    for s in sites:
        SiteAutorise.objects.create(utilisateur=u, site=s)
    for droit in droits:
        app_label, _, codename = droit.partition(".")
        u.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return Utilisateur.objects.get(pk=u.pk)


def connecte(*droits, sites=()):
    navigateur = Navigateur()
    navigateur.force_login(compte(f"u{uuid.uuid4().hex[:8]}", *sites, droits=droits))
    return navigateur


def envoyer(navigateur, methode, chemin, donnees):
    return getattr(navigateur, methode)(
        f"/api{chemin}", json.dumps(donnees), content_type="application/json"
    )


def magasin(code, archive=False):
    return Site.objects.create(code=code, nom=f"Site {code}", nature="magasin", archive=archive)


# Listes, recherche, archivés


def test_la_recherche_trouve_un_article_par_son_nom_et_par_son_code():
    Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg")
    Article.objects.create(code="HUI5", nom="Huile 5 litres")
    navigateur = connecte()

    par_nom = navigateur.get("/api/articles", {"recherche": "brisé"}).json()
    par_code = navigateur.get("/api/articles", {"recherche": "hui"}).json()

    assert [a["code"] for a in par_nom["elements"]] == ["RIZ50"]
    assert [a["code"] for a in par_code["elements"]] == ["HUI5"]


def test_la_recherche_trouve_un_client_par_son_nom_ou_son_telephone():
    Client.objects.create(nom="Boutique Diarra", telephone="76 00 00 01")
    Client.objects.create(nom="Coulibaly et fils", telephone="66 11 11 11")
    navigateur = connecte()

    par_nom = navigateur.get("/api/clients", {"recherche": "diarra"}).json()
    par_telephone = navigateur.get("/api/clients", {"recherche": "66 11"}).json()

    assert [c["nom"] for c in par_nom["elements"]] == ["Boutique Diarra"]
    assert [c["nom"] for c in par_telephone["elements"]] == ["Coulibaly et fils"]


def test_un_client_archive_est_absent_des_listes_de_saisie_et_present_dans_les_rapports():
    Client.objects.create(nom="Actif")
    Client.objects.create(nom="Parti", archive=True)
    navigateur = connecte()

    saisie = navigateur.get("/api/clients").json()
    rapports = navigateur.get("/api/clients", {"archives": "inclus"}).json()

    assert [c["nom"] for c in saisie["elements"]] == ["Actif"]
    assert [(c["nom"], c["archive"]) for c in rapports["elements"]] == [
        ("Actif", False),
        ("Parti", True),
    ]


def test_un_article_archive_est_absent_des_listes_de_saisie():
    Article.objects.create(code="A1", nom="Actif")
    Article.objects.create(code="A2", nom="Ancien", archive=True)
    navigateur = connecte()

    assert navigateur.get("/api/articles").json() == {
        "elements": [
            {"id": Article.objects.get(code="A1").pk, "code": "A1", "nom": "Actif"}
            | {"unite": "pièce", "archive": False}
        ],
        "total": 1,
    }
    assert navigateur.get("/api/articles", {"archives": "inclus"}).json()["total"] == 2


def test_les_listes_se_paginent_par_page_et_par_par_page():
    for i in range(5):
        Article.objects.create(code=f"P{i}", nom=f"Article {i}")
    navigateur = connecte()

    reponse = navigateur.get("/api/articles", {"page": 2, "par_page": 2}).json()

    assert [a["code"] for a in reponse["elements"]] == ["P2", "P3"]
    assert reponse["total"] == 5


def test_par_page_au_dela_de_200_est_refuse_en_francais_avec_le_champ():
    reponse = connecte().get("/api/articles", {"par_page": 201})

    assert reponse.status_code == 422
    assert reponse.json() == {
        "detail": "« par_page » : Ce champ vaut au plus 200.",
        "champs": {"par_page": "Ce champ vaut au plus 200."},
    }


def test_une_valeur_hors_liste_est_refusee_en_francais():
    reponse = connecte().get("/api/clients", {"archives": "tous"})

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"archives": "Valeurs permises : 'exclus' ou 'inclus'."}


def test_les_listes_demandent_la_session():
    assert Navigateur().get("/api/articles").status_code == 401
    assert Navigateur().get("/api/clients").status_code == 401
    assert Navigateur().get("/api/sites").status_code == 401


# Création et modification


def test_creer_un_article_demande_le_droit_gerer_articles():
    sans = envoyer(connecte(), "post", "/articles", {"code": "RIZ50", "nom": "Riz"})
    avec = envoyer(
        connecte("referentiels.gerer_articles"),
        "post",
        "/articles",
        {"code": "RIZ50", "nom": "Riz"},
    )

    assert sans.status_code == 403
    assert sans.json() == {
        "detail": "Vous n'avez pas le droit : « Créer, modifier, archiver un article ».",
        "droit": "referentiels.gerer_articles",
    }
    assert avec.status_code == 201
    assert avec.json() | {"id": 0} == {
        "id": 0,
        "code": "RIZ50",
        "nom": "Riz",
        "unite": "pièce",
        "archive": False,
    }


def test_un_code_d_article_deja_pris_est_refuse_sur_le_champ_code():
    Article.objects.create(code="RIZ50", nom="Riz")

    reponse = envoyer(
        connecte("referentiels.gerer_articles"), "post", "/articles", {"code": "RIZ50", "nom": "X"}
    )

    assert reponse.status_code == 422
    assert reponse.json() == {
        "detail": "« code » : Ce code existe déjà.",
        "champs": {"code": "Ce code existe déjà."},
    }


def test_un_nom_vide_ou_absent_est_refuse_en_francais_avec_le_champ():
    navigateur = connecte("referentiels.gerer_clients")

    vide = envoyer(navigateur, "post", "/clients", {"nom": "   "})
    absent = envoyer(navigateur, "post", "/clients", {"telephone": "76"})

    assert vide.status_code == absent.status_code == 422
    assert vide.json()["champs"] == {"nom": "Ce champ ne peut pas être vide."}
    assert absent.json()["champs"] == {"nom": "Ce champ est obligatoire."}
    assert not Client.objects.exists()


def test_modifier_un_client_passe_au_journal_d_audit_avec_l_auteur_de_la_session():
    client = Client.objects.create(nom="Diarra")
    navigateur = Navigateur()
    auteur = compte("awa", droits=("referentiels.gerer_clients",))
    navigateur.force_login(auteur)

    reponse = envoyer(navigateur, "patch", f"/clients/{client.pk}", {"quartier": "Badalabougou"})

    assert reponse.status_code == 200
    assert reponse.json()["quartier"] == "Badalabougou"
    trace = JournalAudit.objects.get(
        table_suivie="referentiels_client", action=JournalAudit.Action.MODIFICATION
    )
    assert trace.objet_id == client.pk
    assert trace.auteur_id == auteur.pk
    assert trace.apres["quartier"] == "Badalabougou"


def test_archiver_puis_desarchiver_un_client_par_la_modification():
    client = Client.objects.create(nom="Diarra")
    navigateur = connecte("referentiels.gerer_clients")

    archive = envoyer(navigateur, "patch", f"/clients/{client.pk}", {"archive": True})
    rendu = envoyer(navigateur, "patch", f"/clients/{client.pk}", {"archive": False})

    assert archive.json()["archive"] is True
    assert rendu.json()["archive"] is False


def test_archiver_un_article_qui_a_du_stock_est_refuse_en_422_avec_le_message_de_clean():
    m1 = magasin("M1")
    riz = Article.objects.create(code="RIZ50", nom="Riz", unite="sac")
    auteur = compte("chef", m1, droits=("stock.saisir_entree", "referentiels.gerer_articles"))
    saisir_entree(
        auteur, site=m1, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "3")]
    )
    navigateur = Navigateur()
    navigateur.force_login(auteur)

    reponse = envoyer(navigateur, "patch", f"/articles/{riz.pk}", {"archive": True})

    assert reponse.status_code == 422
    assert "RIZ50" in reponse.json()["detail"]
    assert "champs" not in reponse.json()
    assert not Article.objects.get(pk=riz.pk).archive


def test_modifier_un_article_inconnu_rend_404_en_francais():
    reponse = envoyer(connecte("referentiels.gerer_articles"), "patch", "/articles/999999", {})

    assert reponse.status_code == 404
    assert reponse.json() == {"detail": "Article inconnu."}


def test_un_champ_envoye_a_null_est_refuse_et_le_code_ne_se_modifie_pas():
    riz = Article.objects.create(code="RIZ50", nom="Riz")
    navigateur = connecte("referentiels.gerer_articles")

    nul = envoyer(navigateur, "patch", f"/articles/{riz.pk}", {"nom": None})
    code = envoyer(navigateur, "patch", f"/articles/{riz.pk}", {"code": "AUTRE"})

    assert nul.status_code == code.status_code == 422
    assert nul.json()["champs"] == {"nom": "Ce champ ne peut pas être vide."}
    assert code.json()["champs"] == {"code": "Ce champ n'est pas permis."}
    assert Article.objects.get(pk=riz.pk).nom == "Riz"


# Sites


def test_la_liste_des_sites_suit_le_perimetre():
    m1, ferme = magasin("M1"), magasin("M9", archive=True)
    magasin("M2")
    navigateur = connecte(sites=(m1, ferme))

    sites = navigateur.get("/api/sites").json()

    assert [(s["code"], s["ecriture"]) for s in sites] == [("M1", True), ("M9", False)]
