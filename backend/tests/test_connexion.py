"""S-5 : connexion, déconnexion et `/api/moi` (ADR 0001, T67 à T69)."""

import json
from io import StringIO

import pytest
from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import Client
from django.test.utils import override_settings

from comptes.models import SiteAutorise, Utilisateur
from config import settings as reglages_du_projet
from config.api import api
from referentiels.models import Site

pytestmark = pytest.mark.django_db

MOT_DE_PASSE = "essai-s5-long"
IDENTIFIANTS_INCORRECTS = {"detail": "Identifiant ou mot de passe incorrect."}
NON_CONNECTE = {"detail": "Vous n'êtes pas connecté."}
CSRF_REFUSE = {"detail": "Jeton CSRF absent ou invalide."}


@pytest.fixture
def navigateur():
    """Client qui applique le CSRF comme un vrai navigateur."""
    return Client(enforce_csrf_checks=True)


def site(code, nature=Site.Nature.MAGASIN, archive=False, magasin=None):
    return Site.objects.create(
        code=code, nom=f"Site {code}", nature=nature, archive=archive, magasin=magasin
    )


def compte(nom="awa", *sites, droits=(), **champs):
    u = Utilisateur.objects.create_user(username=nom, password=MOT_DE_PASSE, **champs)
    for s in sites:
        SiteAutorise.objects.create(utilisateur=u, site=s)
    for nom_droit in droits:
        app_label, _, codename = nom_droit.partition(".")
        u.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return u


def jeton(client) -> str:
    client.get("/api/moi")
    return client.cookies[settings.CSRF_COOKIE_NAME].value


def poster(client, chemin, donnees=None, avec_jeton=True):
    entetes = {"HTTP_X_CSRFTOKEN": jeton(client)} if avec_jeton else {}
    return client.post(
        chemin, json.dumps(donnees or {}), content_type="application/json", **entetes
    )


def connecter(client, identifiant="awa", mot_de_passe=MOT_DE_PASSE):
    return poster(
        client, "/api/connexion", {"identifiant": identifiant, "mot_de_passe": mot_de_passe}
    )


def resume(s, ecriture):
    return {
        "id": s.pk,
        "code": s.code,
        "nom": s.nom,
        "nature": s.nature,
        "archive": s.archive,
        "ecriture": ecriture,
    }


# Parcours du navigateur


def test_un_navigateur_neuf_obtient_son_jeton_puis_se_connecte(navigateur):
    compte("awa")

    reponse = navigateur.get("/api/moi")
    assert reponse.status_code == 401
    assert reponse.json() == NON_CONNECTE
    jeton_csrf = navigateur.cookies[settings.CSRF_COOKIE_NAME].value
    assert jeton_csrf

    reponse = navigateur.post(
        "/api/connexion",
        json.dumps({"identifiant": "awa", "mot_de_passe": MOT_DE_PASSE}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=jeton_csrf,
    )
    assert reponse.status_code == 200
    assert reponse.json()["identifiant"] == "awa"
    assert settings.SESSION_COOKIE_NAME in navigateur.cookies

    assert navigateur.get("/api/moi").status_code == 200


# CSRF


def test_une_connexion_sans_jeton_csrf_est_refusee(navigateur):
    compte("awa")

    reponse = navigateur.post(
        "/api/connexion",
        json.dumps({"identifiant": "awa", "mot_de_passe": MOT_DE_PASSE}),
        content_type="application/json",
    )

    assert reponse.status_code == 403
    assert reponse.json() == CSRF_REFUSE
    assert navigateur.get("/api/moi").status_code == 401


def test_une_deconnexion_sans_jeton_csrf_est_refusee_et_la_session_reste(navigateur):
    compte("awa")
    connecter(navigateur)

    reponse = poster(navigateur, "/api/deconnexion", avec_jeton=False)

    assert reponse.status_code == 403
    assert reponse.json() == CSRF_REFUSE
    assert navigateur.get("/api/moi").status_code == 200


def test_un_jeton_csrf_faux_est_refuse(navigateur):
    compte("awa")
    jeton(navigateur)

    reponse = navigateur.post(
        "/api/connexion",
        json.dumps({"identifiant": "awa", "mot_de_passe": MOT_DE_PASSE}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN="x" * 32,
    )

    assert reponse.status_code == 403
    assert reponse.json() == CSRF_REFUSE


# Identifiants


def test_mauvais_identifiant_et_mauvais_mot_de_passe_donnent_le_meme_401(navigateur):
    compte("awa")

    inconnu = connecter(navigateur, identifiant="personne")
    faux = connecter(navigateur, mot_de_passe="pas-le-bon")

    assert inconnu.status_code == faux.status_code == 401
    assert inconnu.json() == faux.json() == IDENTIFIANTS_INCORRECTS
    assert navigateur.get("/api/moi").status_code == 401


def test_un_compte_inactif_est_refuse_avec_le_meme_message(navigateur):
    compte("awa", is_active=False)

    reponse = connecter(navigateur)

    assert reponse.status_code == 401
    assert reponse.json() == IDENTIFIANTS_INCORRECTS
    assert navigateur.get("/api/moi").status_code == 401


def test_un_compte_desactive_apres_la_connexion_perd_sa_session(navigateur):
    u = compte("awa")
    connecter(navigateur)
    u.is_active = False
    u.save()

    assert navigateur.get("/api/moi").status_code == 401


# /api/moi


def test_moi_sans_session_repond_401():
    reponse = Client().get("/api/moi")

    assert reponse.status_code == 401
    assert reponse.json() == NON_CONNECTE


def test_moi_d_un_gestionnaire_donne_ses_droits_et_ses_sites_exacts(navigateur):
    m1 = site("M1")
    d1 = site("D1", nature=Site.Nature.DEPOT, magasin=m1)
    ancien = site("M0", archive=True)
    site("M2")  # non rattaché : absent
    compte(
        "awa",
        m1,
        d1,
        ancien,
        droits=["referentiels.gerer_clients"],
        first_name="Awa",
        last_name="Traoré",
    )

    connecter(navigateur)
    reponse = navigateur.get("/api/moi")

    assert reponse.status_code == 200
    assert reponse.json() == {
        "identifiant": "awa",
        "nom": "Awa Traoré",
        "droits": ["referentiels.gerer_clients"],
        "sites": [resume(d1, True), resume(ancien, False), resume(m1, True)],
    }


def test_moi_du_chef_donne_tous_les_sites_sans_rattachement(navigateur):
    m1, m2 = site("M1"), site("M2")
    ancien = site("M0", archive=True)
    chef = compte("moussa", droits=["comptes.acces_tous_sites"])
    assert not chef.rattachements.exists()

    connecter(navigateur, identifiant="moussa")
    corps = navigateur.get("/api/moi").json()

    assert corps["nom"] == "moussa"
    assert corps["droits"] == ["comptes.acces_tous_sites"]
    assert corps["sites"] == [resume(ancien, False), resume(m1, True), resume(m2, True)]


def test_moi_d_un_superutilisateur_donne_tous_les_droits_et_tous_les_sites(navigateur):
    m1 = site("M1")
    Utilisateur.objects.create_superuser("admin", password=MOT_DE_PASSE)

    connecter(navigateur, identifiant="admin")
    corps = navigateur.get("/api/moi").json()

    assert len(corps["droits"]) == Permission.objects.count()
    assert "comptes.acces_tous_sites" in corps["droits"]
    assert corps["sites"] == [resume(m1, True)]


def test_la_connexion_rend_la_meme_description_que_moi(navigateur):
    m1 = site("M1")
    compte("awa", m1)

    connexion = connecter(navigateur)

    assert connexion.json() == navigateur.get("/api/moi").json()


# Déconnexion


def test_la_deconnexion_ferme_la_session(navigateur):
    compte("awa")
    connecter(navigateur)

    reponse = poster(navigateur, "/api/deconnexion")

    assert reponse.status_code == 204
    assert navigateur.get("/api/moi").status_code == 401


def test_la_deconnexion_sans_session_repond_401(navigateur):
    reponse = poster(navigateur, "/api/deconnexion")

    assert reponse.status_code == 401
    assert reponse.json() == NON_CONNECTE


@pytest.mark.parametrize("champ", ["identifiant", "mot_de_passe"])
@pytest.mark.parametrize("valeur", ["awa\x00", "a\ud800"], ids=["nul", "demi-paire"])
def test_une_saisie_illisible_donne_le_401_des_mauvais_identifiants(navigateur, champ, valeur):
    compte("awa")
    donnees = {"identifiant": "awa", "mot_de_passe": MOT_DE_PASSE, champ: valeur}

    reponse = poster(navigateur, "/api/connexion", donnees)

    assert reponse.status_code == 401
    assert reponse.json() == IDENTIFIANTS_INCORRECTS
    assert navigateur.get("/api/moi").status_code == 401


def test_la_connexion_change_la_cle_de_session(navigateur):
    compte("awa")
    navigateur.session.save()  # session anonyme posée avant la connexion
    avant = navigateur.cookies[settings.SESSION_COOKIE_NAME].value

    connecter(navigateur)

    assert navigateur.cookies[settings.SESSION_COOKIE_NAME].value != avant
    assert navigateur.get("/api/moi").status_code == 200


def test_moi_donne_les_droits_venus_d_un_groupe(navigateur):
    call_command("initialiser_groupes", stdout=StringIO())
    m1 = site("M1")
    u = compte("awa", m1)
    u.groups.add(Group.objects.get(name="Gestionnaire de magasin"))

    connecter(navigateur)
    corps = navigateur.get("/api/moi").json()

    assert corps["droits"] == [
        "commandes.annuler_non_livre",
        "commandes.livrer",
        "commandes.recevoir_retour",
        "commandes.saisir_commande",
        "referentiels.gerer_clients",
        "stock.antidater",
        "stock.envoyer_transfert",
        "stock.recevoir_transfert",
        "stock.saisir_entree",
    ]
    assert corps["sites"] == [resume(m1, True)]


# Défaut sûr (T67)


def test_seules_la_sonde_moi_et_la_connexion_sont_publiques():
    schema = api.get_openapi_schema()
    publiques = {
        operation["operationId"]
        for chemin in schema["paths"].values()
        for operation in chemin.values()
        if not operation.get("security")
    }

    assert publiques == {"sante", "moi", "connexion"}


def test_une_route_sans_auth_declaree_exige_la_session_et_le_jeton(navigateur):
    compte("awa")
    connecter(navigateur)
    route = api.get_openapi_schema()["paths"]["/api/deconnexion"]["post"]

    assert route["security"] == [{"SessionRequise": []}]
    reponse = poster(navigateur, "/api/deconnexion", avec_jeton=False)
    assert reponse.status_code == 403


def test_la_production_hache_les_mots_de_passe_en_argon2():
    """Les tests hachent en MD5 pour aller vite (T121) ; le module de réglages, que lit la
    production, garde Argon2 en premier (T6)."""
    assert reglages_du_projet.PASSWORD_HASHERS[0] == (
        "django.contrib.auth.hashers.Argon2PasswordHasher"
    )
    assert settings.PASSWORD_HASHERS == ["django.contrib.auth.hashers.MD5PasswordHasher"]


def test_une_connexion_reelle_hache_et_verifie_en_argon2(navigateur):
    """Le reste de la suite hache en MD5 (T121) : ce test seul repasse par les réglages du
    projet, pour qu'un Argon2 absent ou cassé (argon2-cffi) fasse échouer la suite."""
    with override_settings(PASSWORD_HASHERS=reglages_du_projet.PASSWORD_HASHERS):
        u = compte("awa")
        u.refresh_from_db()

        assert u.password.startswith("argon2$")
        assert u.check_password(MOT_DE_PASSE)
        assert connecter(navigateur).status_code == 200
