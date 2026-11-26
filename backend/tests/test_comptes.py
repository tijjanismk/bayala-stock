"""S-7 : comptes jamais supprimés, gérés par les superutilisateurs (ADR 0010, T128, T129)."""

import json

import pytest
from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import Client

from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Site

pytestmark = pytest.mark.django_db

MOT_DE_PASSE = "essai-s7-long"


def compte(nom="awa", *sites, **champs):
    u = Utilisateur.objects.create_user(username=nom, password=MOT_DE_PASSE, **champs)
    for site in sites:
        SiteAutorise.objects.create(utilisateur=u, site=site)
    return u


def magasin(code="M1"):
    return Site.objects.create(code=code, nom=f"Magasin {code}", nature=Site.Nature.MAGASIN)


def superutilisateur():
    return Utilisateur.objects.create_superuser(username="admin", password=MOT_DE_PASSE)


def equipier_avec_tous_les_droits_des_comptes():
    """Équipier qui a tous les droits Django des comptes et des groupes, non superutilisateur."""
    u = compte("moussa", is_staff=True)
    u.user_permissions.add(
        *Permission.objects.filter(content_type__app_label__in=["comptes", "auth"])
    )
    return Utilisateur.objects.get(pk=u.pk)


# Jamais supprimé


def test_l_admin_ne_supprime_pas_un_compte_meme_pour_un_superutilisateur(client):
    awa = compte("awa")
    client.force_login(superutilisateur())
    adresse = f"/admin/comptes/utilisateur/{awa.pk}/delete/"

    assert client.get(adresse).status_code == 403
    assert client.post(adresse, {"post": "yes"}).status_code == 403
    liste = client.get("/admin/comptes/utilisateur/")
    assert liste.status_code == 200
    formulaire = liste.context["action_form"]
    actions = [] if formulaire is None else [n for n, _ in formulaire.fields["action"].choices]
    assert "delete_selected" not in actions
    reponse = client.post(
        "/admin/comptes/utilisateur/",
        {"action": "delete_selected", "_selected_action": [awa.pk], "post": "yes"},
    )
    assert reponse.status_code in (200, 302)
    fiche = client.get(f"/admin/comptes/utilisateur/{awa.pk}/change/")
    assert fiche.context["has_delete_permission"] is False
    assert Utilisateur.objects.filter(pk=awa.pk).exists()


def test_un_compte_rattache_a_un_site_ne_se_supprime_pas_par_django():
    awa = compte("awa", magasin())

    with pytest.raises(ProtectedError):
        awa.delete()
    assert Utilisateur.objects.filter(pk=awa.pk).exists()


def test_un_compte_rattache_a_un_site_ne_se_supprime_pas_en_sql():
    awa = compte("awa", magasin())

    # La clé étrangère est différée au commit : on la rend immédiate pour la voir refuser.
    refus = pytest.raises(IntegrityError, match="comptes_siteautorise")
    with refus, transaction.atomic(), connection.cursor() as curseur:
        curseur.execute("SET CONSTRAINTS ALL IMMEDIATE")
        curseur.execute("DELETE FROM comptes_utilisateur WHERE id = %s", [awa.pk])
    assert Utilisateur.objects.filter(pk=awa.pk).exists()


# Admin des comptes et des groupes : superutilisateurs seuls

ADRESSES_RESERVEES = [
    "/admin/comptes/utilisateur/",
    "/admin/comptes/utilisateur/add/",
    "/admin/comptes/utilisateur/{awa}/change/",
    "/admin/auth/group/",
    "/admin/auth/group/add/",
    "/admin/auth/group/{groupe}/change/",
]


def adresses(awa, groupe):
    return [a.format(awa=awa.pk, groupe=groupe.pk) for a in ADRESSES_RESERVEES]


def test_un_equipier_non_superutilisateur_recoit_403_meme_avec_tous_les_droits(client):
    awa, groupe = compte("awa"), Group.objects.create(name="Chef")
    equipier = equipier_avec_tous_les_droits_des_comptes()
    assert equipier.has_perm("comptes.change_utilisateur")
    assert equipier.has_perm("auth.change_group")
    client.force_login(equipier)

    for adresse in adresses(awa, groupe):
        assert client.get(adresse).status_code == 403, adresse
    reponse = client.post(
        f"/admin/comptes/utilisateur/{equipier.pk}/change/",
        {"username": "moussa", "is_superuser": "on", "is_staff": "on", "is_active": "on"},
    )
    assert reponse.status_code == 403
    equipier.refresh_from_db()
    assert not equipier.is_superuser
    accueil = client.get("/admin/")
    assert accueil.status_code == 200
    applications = {app["app_label"] for app in accueil.context["app_list"]}
    assert not applications & {"comptes", "auth"}


def test_un_superutilisateur_entre_dans_l_admin_des_comptes_et_des_groupes(client):
    awa, groupe = compte("awa"), Group.objects.create(name="Chef")
    client.force_login(superutilisateur())

    for adresse in adresses(awa, groupe):
        assert client.get(adresse).status_code == 200, adresse


def test_un_superutilisateur_desactive_n_entre_plus(client):
    admin = superutilisateur()
    client.force_login(admin)
    admin.is_active = False
    admin.save()

    reponse = client.get("/admin/comptes/utilisateur/")

    assert reponse.status_code == 302  # renvoyé à la page de connexion


# Identifiant sans la casse (T129)


def test_awa_se_connecte_en_tapant_awa_en_majuscules():
    compte("Awa")
    navigateur = Client(enforce_csrf_checks=True)
    navigateur.get("/api/moi")
    jeton = navigateur.cookies[settings.CSRF_COOKIE_NAME].value

    reponse = navigateur.post(
        "/api/connexion",
        json.dumps({"identifiant": "AWA", "mot_de_passe": MOT_DE_PASSE}),
        content_type="application/json",
        HTTP_X_CSRFTOKEN=jeton,
    )

    assert reponse.status_code == 200, reponse.content
    assert reponse.json()["identifiant"] == "Awa"


def test_un_second_compte_awa_est_refuse_par_la_base():
    compte("Awa")

    refus = pytest.raises(IntegrityError, match="utilisateur_identifiant_sans_casse_unique")
    with refus, transaction.atomic():
        Utilisateur.objects.create_user(username="awa", password=MOT_DE_PASSE)
    assert Utilisateur.objects.count() == 1


def test_la_validation_du_modele_dit_que_l_identifiant_existe_deja():
    compte("Awa")

    with pytest.raises(ValidationError, match="Cet identifiant existe déjà"):
        Utilisateur(username="AWA", password="x").validate_constraints()
