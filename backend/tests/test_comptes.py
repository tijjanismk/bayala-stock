"""S-7 : comptes jamais supprimés, gérés par les superutilisateurs (ADR 0010, T128, T129)."""

import json
from uuid import uuid4

import pytest
from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import Client

from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Site
from stock.models import Operation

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


def test_creation_du_compte_attribue_les_roles_et_le_site_en_un_enregistrement(client):
    client.force_login(superutilisateur())
    site = magasin()
    second = magasin("M2")
    depot = Site.objects.create(code="D1", nom="Dépôt D1", nature=Site.Nature.DEPOT, magasin=site)
    groupe = Group.objects.create(name="Gestionnaire de magasin")
    autre_groupe = Group.objects.create(name="Lecture locale")
    droit = Permission.objects.get(content_type__app_label="commandes", codename="livrer")
    groupe.permissions.add(droit)

    adresse = "/admin/comptes/utilisateur/add/"
    page = client.get(adresse)
    assert page.status_code == 200
    formulaire = page.context["adminform"].form
    assert formulaire.fields["groups"].label == "Rôles attribués"
    assert "is_superuser" not in formulaire.fields
    assert list(formulaire.fields["magasins"].queryset) == [site, second]
    assert not page.context["inline_admin_formsets"]

    donnees = {
        "username": "awa",
        "first_name": "Awa",
        "last_name": "Traoré",
        "groups": [groupe.pk, autre_groupe.pk],
        "usable_password": "true",
        "password1": MOT_DE_PASSE,
        "password2": MOT_DE_PASSE,
    }
    refus = client.post(adresse, {**donnees, "magasins": [site.pk, depot.pk]})
    assert "magasins" in refus.context["adminform"].form.errors
    assert not Utilisateur.objects.filter(username="awa").exists()

    reponse = client.post(adresse, {**donnees, "magasins": [site.pk, second.pk]})
    assert reponse.status_code == 302, reponse.context and reponse.context["errors"]
    utilisateur = Utilisateur.objects.get(username="awa")
    assert utilisateur.check_password(MOT_DE_PASSE)
    assert set(utilisateur.groups.all()) == {groupe, autre_groupe}
    assert utilisateur.has_perm("commandes.livrer")
    assert set(utilisateur.rattachements.values_list("site_id", flat=True)) == {site.pk, second.pk}
    assert utilisateur.is_active and not utilisateur.is_staff and not utilisateur.is_superuser


def test_liste_des_comptes_filtre_par_role_et_montre_les_affectations(client):
    site = magasin()
    awa = compte("awa", site, first_name="Awa", last_name="Traoré")
    role = Group.objects.create(name="Gestionnaire de magasin")
    awa.groups.add(role)
    compte("binta", is_active=False)
    client.force_login(superutilisateur())

    page = client.get("/admin/comptes/utilisateur/", {"groups__id__exact": role.pk})
    assert list(page.context["cl"].result_list) == [awa]
    texte = page.content.decode()
    for libelle in ("Gérer les rôles", "Awa Traoré", role.name, "Magasins autorisés", site.code):
        assert libelle in texte

    liste_roles = client.get("/admin/auth/group/")
    assert liste_roles.context["title"] == "Rôles"
    [groupe] = liste_roles.context["cl"].result_list
    assert groupe == role and groupe.nombre_membres == 1
    assert (
        f'href="/admin/comptes/utilisateur/?groups__id__exact={role.pk}"'
        in liste_roles.content.decode()
    )


def test_droits_individuels_sans_double_liste_et_anciens_depots_visibles(client):
    site = magasin()
    depot = Site.objects.create(code="D1", nom="Dépôt D1", nature=Site.Nature.DEPOT, magasin=site)
    awa = compte("awa", site, depot)
    client.force_login(superutilisateur())
    page = client.get(f"/admin/comptes/utilisateur/{awa.pk}/change/")
    assert page.status_code == 200
    formulaire = page.context["adminform"].form
    assert formulaire["magasins"].value() == [site.pk]
    html = formulaire["user_permissions"].as_widget()
    assert '<input type="checkbox"' in html and "<select" not in html
    assert "Droits métier" in html and "Autres droits Django" in html
    [inline] = page.context["inline_admin_formsets"]
    assert list(inline.formset.get_queryset().values_list("site_id", flat=True)) == [depot.pk]
    assert not inline.has_add_permission


def test_le_magasin_courant_de_la_session_limite_les_operations(client):
    premier, second, autre = magasin("M1"), magasin("M2"), magasin("M3")
    depot = Site.objects.create(code="D2", nom="Dépôt D2", nature=Site.Nature.DEPOT, magasin=second)
    awa = compte("awa", premier, second)
    awa.user_permissions.add(
        Permission.objects.get(content_type__app_label="stock", codename="saisir_entree")
    )
    article = Article.objects.create(code="A1", nom="Article A1")
    assert client.login(username=awa.username, password=MOT_DE_PASSE)
    assert client.get("/api/moi").json()["magasin_courant"] == premier.pk
    assert {site["id"] for site in client.get("/api/sites").json()} == {premier.pk}

    def entrer(site):
        return client.post(
            "/api/stock/entrees",
            {"site": site.pk, "lignes": [{"article": article.pk, "quantite": "1"}]},
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        )

    def choisir(site):
        return client.post(
            "/api/magasin-courant", {"magasin": site.pk}, content_type="application/json"
        )

    assert entrer(second).status_code == 403
    assert not Operation.objects.exists()
    assert choisir(autre).status_code == choisir(depot).status_code == 403
    assert choisir(second).json()["magasin_courant"] == second.pk
    assert client.get("/api/moi").json()["magasin_courant"] == second.pk
    assert {site["id"] for site in client.get("/api/sites").json() if site["ecriture"]} == {
        second.pk,
        depot.pk,
    }
    assert entrer(depot).status_code == 201
    assert entrer(premier).status_code == 403
    assert Operation.objects.get().site_id == depot.pk


def test_le_superutilisateur_consulte_tout_et_ecrit_dans_le_magasin_choisi(client):
    premier, second = magasin("M1"), magasin("M2")
    article = Article.objects.create(code="A1", nom="Article A1")
    client.force_login(superutilisateur())

    def entrer(site):
        return client.post(
            "/api/stock/entrees",
            {"site": site.pk, "lignes": [{"article": article.pk, "quantite": "1"}]},
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid4()),
        )

    assert {site["id"] for site in client.get("/api/moi").json()["sites"]} == {
        premier.pk,
        second.pk,
    }
    assert entrer(second).status_code == 403
    assert entrer(premier).status_code == 201
    changement = client.post(
        "/api/magasin-courant", {"magasin": second.pk}, content_type="application/json"
    )
    assert changement.json()["magasin_courant"] == second.pk
    assert entrer(premier).status_code == 403
    assert entrer(second).status_code == 201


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
