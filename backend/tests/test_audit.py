"""S-4 et S-8 : journal d'audit tenu par la base (ADR 0005, T60 à T63, T135 à T138)."""

import json
from decimal import Decimal

import pytest
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, InterfaceError, connection, transaction
from django.http import HttpResponse
from django.test import Client as DjangoClient
from django.test import RequestFactory
from django.urls import path
from test_connexion import MOT_DE_PASSE, compte, connecter
from test_perimetre import _donnees_du_formulaire as donnees_du_formulaire

from audit import middleware
from audit.middleware import AuteurMiddleware
from audit.models import JournalAudit
from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Client, Site, Unite

pytestmark = pytest.mark.django_db

# `tgtype` de PostgreSQL : FOR EACH ROW (1), INSERT (4), DELETE (8), UPDATE (16) ;
# AFTER faute du bit BEFORE (2).
APRES_TOUT_GESTE = 1 + 4 + 8 + 16

# Tables suivies de l'ADR 0005 et type de leur déclencheur. Celles qui
# n'existent pas encore (jeton MCP en A-8) sont vérifiées dès que leur table
# apparaît ; une table peut avoir son type propre. Les commandes (M-6) gardent
# l'INSERT : c'est la fonction qui écarte la création et ses premières lignes (T80).
TABLES_SUIVIES = {
    "referentiels_site": APRES_TOUT_GESTE,
    "referentiels_article": APRES_TOUT_GESTE,
    "referentiels_client": APRES_TOUT_GESTE,
    "referentiels_unite": APRES_TOUT_GESTE,  # M-16 (ADR 0017)
    "comptes_utilisateur": APRES_TOUT_GESTE,
    "comptes_utilisateur_groups": APRES_TOUT_GESTE,
    "comptes_utilisateur_user_permissions": APRES_TOUT_GESTE,
    "auth_group": APRES_TOUT_GESTE,
    "auth_group_permissions": APRES_TOUT_GESTE,
    "comptes_siteautorise": APRES_TOUT_GESTE,
    "auth_permission": APRES_TOUT_GESTE,  # S-8
    "commandes_commande": APRES_TOUT_GESTE,
    "commandes_lignecommande": APRES_TOUT_GESTE,
    "stock_deplacement": APRES_TOUT_GESTE,  # M-23 (ADR 0024)
    "stock_lignedeplacement": APRES_TOUT_GESTE,
    "stock_inventaire": APRES_TOUT_GESTE,  # M-24 (ADR 0025)
    "stock_ligneinventaire": APRES_TOUT_GESTE,
    "assistant_jetonmcp": APRES_TOUT_GESTE,
}


def vue_en_erreur(request):
    raise ValueError("panne de la vue")


def vue_qui_cree_un_client(request):
    Client.objects.create(nom="Awa Traoré", telephone="70000000", quartier="Badalabougou")
    return HttpResponse("ok")


# Le test s'en sert comme ROOT_URLCONF.
urlpatterns = [
    path("erreur/", vue_en_erreur),
    path("client/", vue_qui_cree_un_client),
]


def auteur_en_session():
    with connection.cursor() as curseur:
        curseur.execute("SELECT current_setting('bayala.auteur_id', true)")
        return curseur.fetchone()[0]


def lignes(table):
    return list(JournalAudit.objects.filter(table_suivie=table).order_by("id"))


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ25", nom="Riz 25 kg")


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


@pytest.fixture
def awa():
    return Utilisateur.objects.create_user("awa", password="mot de passe solide 2026")


# Ce qui est écrit


def test_article_modifie_dans_l_admin_auteur_avant_et_apres(admin_client, admin_user, riz):
    Unite.objects.create(nom="sac")
    reponse = admin_client.post(
        f"/admin/referentiels/article/{riz.id}/change/",
        {"nom": "Riz brisé 25 kg", "unite": "sac"},
    )

    assert reponse.status_code == 302
    [ligne] = JournalAudit.objects.filter(
        table_suivie="referentiels_article", action=JournalAudit.Action.MODIFICATION
    )
    assert ligne.auteur == admin_user
    assert ligne.objet_id == riz.id
    assert (ligne.avant["nom"], ligne.avant["unite"]) == ("Riz 25 kg", "pièce")
    assert (ligne.apres["nom"], ligne.apres["unite"]) == ("Riz brisé 25 kg", "sac")
    assert ligne.apres["code"] == "RIZ25"
    assert ligne.quand is not None


def test_une_creation_n_a_pas_d_avant_et_une_suppression_pas_d_apres(magasin, awa):
    rattachement = SiteAutorise.objects.create(utilisateur=awa, site=magasin)
    rattachement_id = rattachement.id
    rattachement.delete()

    creation, suppression = lignes("comptes_siteautorise")
    assert (creation.action, creation.avant) == (JournalAudit.Action.CREATION, None)
    assert creation.apres["site_id"] == magasin.id
    assert (suppression.action, suppression.apres) == (JournalAudit.Action.SUPPRESSION, None)
    assert suppression.objet_id == rattachement_id


def test_ajouter_un_utilisateur_a_un_groupe_est_journalise(awa):
    groupe = Group.objects.create(name="Gestionnaire de magasin")

    awa.groups.add(groupe)

    [ligne] = lignes("comptes_utilisateur_groups")
    assert ligne.action == JournalAudit.Action.CREATION
    assert (ligne.apres["utilisateur_id"], ligne.apres["group_id"]) == (awa.id, groupe.id)


def test_les_droits_d_un_groupe_et_d_un_utilisateur_sont_journalises(awa):
    groupe = Group.objects.create(name="Chef")
    droit = Permission.objects.get(codename="voir_journal_audit")

    groupe.permissions.add(droit)
    awa.user_permissions.add(droit)
    groupe.permissions.remove(droit)

    assert [ligne.action for ligne in lignes("auth_group_permissions")] == [
        JournalAudit.Action.CREATION,
        JournalAudit.Action.SUPPRESSION,
    ]
    [ligne] = lignes("comptes_utilisateur_user_permissions")
    assert ligne.apres["permission_id"] == droit.id


def test_rattachement_retire_dans_l_admin_journalise(admin_client, admin_user, magasin, awa):
    rattachement = SiteAutorise.objects.create(utilisateur=awa, site=magasin)
    adresse = f"/admin/comptes/utilisateur/{awa.pk}/change/"
    page = admin_client.get(adresse)
    [en_ligne] = page.context["inline_admin_formsets"]
    formset = en_ligne.formset
    donnees = donnees_du_formulaire(page.context["adminform"].form)
    donnees.update(donnees_du_formulaire(formset.management_form))
    [formulaire] = formset.forms
    donnees.update(donnees_du_formulaire(formulaire))
    donnees[f"{formulaire.prefix}-DELETE"] = "on"

    reponse = admin_client.post(adresse, donnees)

    assert reponse.status_code == 302, reponse.context and reponse.context["errors"]
    assert not SiteAutorise.objects.filter(utilisateur=awa).exists()
    [ligne] = JournalAudit.objects.filter(
        table_suivie="comptes_siteautorise", action=JournalAudit.Action.SUPPRESSION
    )
    assert ligne.auteur == admin_user
    assert ligne.objet_id == rattachement.id
    assert (ligne.avant["utilisateur_id"], ligne.avant["site_id"]) == (awa.id, magasin.id)


# Ce qui ne l'est pas (T60, T136)


def test_le_mot_de_passe_n_apparait_dans_aucun_instantane(awa):
    empreinte_initiale = awa.password
    awa.first_name = "Awa"
    awa.set_password("autre mot de passe solide")
    awa.save()
    awa.delete()

    journal = JournalAudit.objects.filter(table_suivie="comptes_utilisateur")
    assert journal.count() == 3  # création, modification, suppression
    texte = json.dumps([[ligne.avant, ligne.apres] for ligne in journal])
    assert "password" not in texte
    assert empreinte_initiale not in texte
    assert awa.password not in texte


def test_un_changement_de_mot_de_passe_hors_requete_n_ecrit_rien(awa):
    """Sans auteur, un changement du seul hachage n'écrit rien (T136) : c'est le
    cas du rehachage à la connexion, mais aussi de `changepassword` en console."""
    avant = JournalAudit.objects.count()

    awa.set_password("autre mot de passe solide")
    awa.save()

    assert JournalAudit.objects.count() == avant


# Mot de passe (S-8, T135, T136)


def test_changer_le_mot_de_passe_dans_l_admin_ecrit_auteur_compte_et_date_sans_hachage(
    admin_client, admin_user, awa
):
    empreinte_initiale = awa.password
    adresse = f"/admin/comptes/utilisateur/{awa.pk}/password/"
    formulaire = admin_client.get(adresse).context["form"]
    assert {"password1", "password2"} <= set(formulaire.fields)
    donnees = {"password1": "nouveau mot de passe 2026", "password2": "nouveau mot de passe 2026"}
    if "usable_password" in formulaire.fields:
        donnees["usable_password"] = "true"

    reponse = admin_client.post(adresse, donnees)

    assert reponse.status_code == 302, reponse.context and reponse.context["form"].errors
    awa.refresh_from_db()
    assert awa.password != empreinte_initiale
    [ligne] = JournalAudit.objects.filter(
        table_suivie="comptes_utilisateur", objet_id=awa.id, action=JournalAudit.Action.MODIFICATION
    )
    assert ligne.auteur == admin_user
    assert ligne.quand is not None
    assert ligne.apres["mot_de_passe_modifie"] is True
    assert "mot_de_passe_modifie" not in ligne.avant
    texte = json.dumps([ligne.avant, ligne.apres])
    assert "password" not in texte
    assert empreinte_initiale not in texte
    assert awa.password not in texte


def test_un_changement_sans_le_mot_de_passe_ne_porte_pas_la_cle(awa):
    awa.first_name = "Awa"
    awa.save()

    [_, modification] = lignes("comptes_utilisateur")
    assert "mot_de_passe_modifie" not in modification.apres


MD5_PUIS_PBKDF2 = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]


def hacher_en_pbkdf2(utilisateur, mot_de_passe):
    """Hachage d'un hacheur qui n'est pas le premier : la connexion le refera.
    Une itération seulement, pour la vitesse ; hors requête, rien n'est écrit."""
    utilisateur.password = PBKDF2PasswordHasher().encode(mot_de_passe, "selfixe", iterations=1)
    utilisateur.save(update_fields=["password"])
    return utilisateur.password


def test_une_connexion_avec_rehachage_n_ecrit_rien(client, settings):
    settings.PASSWORD_HASHERS = MD5_PUIS_PBKDF2
    awa = compte("awa", is_staff=True)
    empreinte = hacher_en_pbkdf2(awa, MOT_DE_PASSE)
    avant = JournalAudit.objects.count()

    reponse_admin = client.post("/admin/login/", {"username": "awa", "password": MOT_DE_PASSE})
    awa.refresh_from_db()
    rehache_par_l_admin = awa.password != empreinte
    client.logout()
    empreinte = hacher_en_pbkdf2(awa, MOT_DE_PASSE)
    reponse_api = connecter(DjangoClient(enforce_csrf_checks=True))
    awa.refresh_from_db()

    assert (reponse_admin.status_code, reponse_api.status_code) == (302, 200)
    assert rehache_par_l_admin
    assert awa.password != empreinte and awa.password.startswith("md5$")
    assert JournalAudit.objects.count() == avant


def test_une_reconnexion_avec_rehachage_d_un_compte_connecte_s_ecrit_a_son_nom(client, settings):
    """Cas rare accepté (T136) : l'auteur est posé, le rehachage s'écrit."""
    settings.PASSWORD_HASHERS = MD5_PUIS_PBKDF2
    awa = compte("awa", is_staff=True)
    hacher_en_pbkdf2(awa, MOT_DE_PASSE)  # avant la session, qui retient le hachage
    client.force_login(awa)

    reponse = client.post("/admin/login/", {"username": "awa", "password": MOT_DE_PASSE})

    assert reponse.status_code == 302
    [ligne] = JournalAudit.objects.filter(
        table_suivie="comptes_utilisateur", action=JournalAudit.Action.MODIFICATION
    )
    assert (ligne.auteur, ligne.objet_id) == (awa, awa.id)
    assert ligne.apres["mot_de_passe_modifie"] is True


# Liste des droits (S-8, T138)


def test_creer_et_renommer_un_droit_est_journalise():
    type_de_contenu = ContentType.objects.get_for_model(Article)

    droit = Permission.objects.create(
        codename="essai_s8", name="Essai", content_type=type_de_contenu
    )
    droit.name = "Essai renommé"
    droit.save()

    # `migrate` a déjà écrit les droits du projet (T138) : on ne lit que celui-ci.
    creation, modification = JournalAudit.objects.filter(
        table_suivie="auth_permission", objet_id=droit.id
    ).order_by("id")
    assert (creation.action, creation.objet_id) == (JournalAudit.Action.CREATION, droit.id)
    assert creation.apres["codename"] == "essai_s8"
    assert modification.action == JournalAudit.Action.MODIFICATION
    assert (modification.avant["name"], modification.apres["name"]) == ("Essai", "Essai renommé")


def test_une_connexion_qui_ne_change_que_last_login_n_ecrit_rien(client, awa):
    awa.is_staff = True
    awa.save()
    avant = JournalAudit.objects.count()

    assert client.login(username="awa", password="mot de passe solide 2026")
    client.logout()
    reponse = client.post(
        "/admin/login/", {"username": "awa", "password": "mot de passe solide 2026"}
    )

    assert reponse.status_code == 302
    awa.refresh_from_db()
    assert awa.last_login is not None
    assert JournalAudit.objects.count() == avant


def test_une_connexion_par_l_api_avec_jeton_csrf_n_ecrit_rien():
    awa = compte("awa")
    navigateur = DjangoClient(enforce_csrf_checks=True)
    avant = JournalAudit.objects.count()

    reponse = connecter(navigateur)

    assert reponse.status_code == 200
    awa.refresh_from_db()
    assert awa.last_login is not None
    assert JournalAudit.objects.count() == avant


def test_une_mise_a_jour_qui_ne_change_rien_n_ecrit_rien(riz):
    avant = JournalAudit.objects.count()

    riz.save()

    assert JournalAudit.objects.count() == avant


# L'auteur (T61)


def test_un_changement_hors_requete_a_un_auteur_vide():
    Client.objects.create(nom="Moussa Keïta", telephone="76000000", quartier="Hippodrome")

    [ligne] = lignes("referentiels_client")
    assert ligne.auteur is None


def test_une_requete_connectee_signe_ses_ecritures_puis_vide_l_auteur(client, settings, awa):
    settings.ROOT_URLCONF = __name__
    client.force_login(awa)

    assert client.get("/client/").status_code == 200

    [ligne] = lignes("referentiels_client")
    assert ligne.auteur == awa
    assert auteur_en_session() == ""


def test_l_auteur_est_vide_apres_une_requete_en_erreur(client, settings, awa):
    settings.ROOT_URLCONF = __name__
    client.raise_request_exception = False
    client.force_login(awa)

    assert client.get("/erreur/").status_code == 500

    assert auteur_en_session() == ""
    Client.objects.create(nom="Fanta Diallo", telephone="66000000", quartier="Lafiabougou")
    assert lignes("referentiels_client")[-1].auteur is None


def test_le_middleware_vide_l_auteur_meme_quand_la_vue_leve(awa):
    requete = RequestFactory().get("/")
    requete.user = awa

    with pytest.raises(ValueError):
        AuteurMiddleware(vue_en_erreur)(requete)

    assert auteur_en_session() == ""


def test_si_le_vidage_echoue_la_connexion_est_fermee(awa, monkeypatch):
    fermetures = []

    def poser_auteur(auteur_id):
        if auteur_id is None:
            raise InterfaceError("connexion déjà fermée")

    monkeypatch.setattr(middleware, "poser_auteur", poser_auteur)
    monkeypatch.setattr(middleware.connection, "close", lambda: fermetures.append(True))
    requete = RequestFactory().get("/")
    requete.user = awa

    AuteurMiddleware(lambda r: HttpResponse("ok"))(requete)

    assert fermetures == [True]


def test_une_requete_anonyme_ne_pose_pas_d_auteur(monkeypatch):
    appels = []
    monkeypatch.setattr(middleware, "poser_auteur", appels.append)

    reponse = AuteurMiddleware(lambda r: HttpResponse("ok"))(RequestFactory().get("/"))

    assert reponse.status_code == 200
    assert appels == []


# Le journal ne change jamais, ne se détourne pas, et se relit sans flottant


def test_une_table_temporaire_du_meme_nom_ne_detourne_pas_le_journal():
    with connection.cursor() as curseur:
        curseur.execute("CREATE TEMP TABLE audit_journalaudit (LIKE public.audit_journalaudit)")
        Client.objects.create(nom="Moussa Keïta", telephone="76000000", quartier="Hippodrome")
        curseur.execute("SELECT count(*) FROM pg_temp.audit_journalaudit")
        assert curseur.fetchone()[0] == 0
        curseur.execute(
            "SELECT count(*) FROM public.audit_journalaudit"
            " WHERE table_suivie = 'referentiels_client'"
        )
        assert curseur.fetchone()[0] == 1
        curseur.execute("DROP TABLE pg_temp.audit_journalaudit")


def test_les_nombres_des_instantanes_se_relisent_en_decimal():
    with connection.cursor() as curseur:
        curseur.execute(
            """
            INSERT INTO audit_journalaudit (table_suivie, objet_id, action, apres)
            VALUES ('essai', 1, 'creation', to_jsonb(ROW(12.345::numeric(12, 3))))
            RETURNING id
            """
        )
        ligne_id = curseur.fetchone()[0]

    apres = JournalAudit.objects.get(id=ligne_id).apres
    assert apres == {"f1": Decimal("12.345")}
    assert isinstance(apres["f1"], Decimal)


def test_la_base_refuse_de_modifier_ou_d_effacer_le_journal(riz):
    ligne = JournalAudit.objects.get(table_suivie="referentiels_article")

    for requete in (
        "UPDATE audit_journalaudit SET auteur_id = NULL WHERE id = %s",
        "DELETE FROM audit_journalaudit WHERE id = %s",
    ):
        with (
            pytest.raises(IntegrityError, match="ne se modifie ni ne s'efface"),
            transaction.atomic(),
            connection.cursor() as curseur,
        ):
            curseur.execute(requete, [ligne.id])


# Les déclencheurs présents sont ceux de la liste (ADR 0005, « un oubli ne se
# verrait pas »).


def test_chaque_table_suivie_presente_porte_son_declencheur_d_audit_actif():
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT nom FROM unnest(%s::text[]) AS nom"
            " WHERE to_regclass('public.' || nom) IS NOT NULL",
            [list(TABLES_SUIVIES)],
        )
        tables_presentes = {nom for (nom,) in curseur.fetchall()}
        curseur.execute(
            """
            SELECT c.relname, t.tgname, t.tgtype, t.tgenabled
            FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
            WHERE NOT t.tgisinternal AND t.tgfoid = 'audit_journaliser'::regproc
            """
        )
        presents = {table: (nom, type_, etat) for table, nom, type_, etat in curseur.fetchall()}

    # Les tables de S-4 et de M-6 existent toutes : la restriction ne les dispense pas.
    assert set(TABLES_SUIVIES) - tables_presentes <= {"assistant_jetonmcp"}
    assert presents == {
        table: (f"t_{table}_audit", TABLES_SUIVIES[table], "O") for table in tables_presentes
    }


def test_le_journal_porte_seulement_son_refus_de_modification():
    with connection.cursor() as curseur:
        curseur.execute(
            """
            SELECT t.tgname
            FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
            WHERE NOT t.tgisinternal AND c.relname = 'audit_journalaudit'
            """
        )
        assert [nom for (nom,) in curseur.fetchall()] == ["t_audit_journalaudit_insertion_seule"]
