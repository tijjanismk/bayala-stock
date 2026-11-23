"""S-4 : journal d'audit tenu par la base, auteur posé par le middleware (ADR 0005, T60 à T64)."""

import json
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group, Permission
from django.db import IntegrityError, InterfaceError, connection, transaction
from django.http import HttpResponse
from django.test import Client as DjangoClient
from django.test import RequestFactory
from django.urls import path
from test_connexion import compte, connecter
from test_perimetre import _donnees_du_formulaire as donnees_du_formulaire

from audit import middleware
from audit.middleware import AuteurMiddleware
from audit.models import JournalAudit
from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Client, Site

pytestmark = pytest.mark.django_db

# `tgtype` de PostgreSQL : FOR EACH ROW (1), INSERT (4), DELETE (8), UPDATE (16) ;
# AFTER faute du bit BEFORE (2).
APRES_TOUT_GESTE = 1 + 4 + 8 + 16

# Tables suivies de l'ADR 0005 et type de leur déclencheur. Celles qui
# n'existent pas encore (commandes en M-6, jeton MCP en A-8) sont vérifiées dès
# que leur table apparaît ; une table peut avoir son type propre (M-6 pourrait
# ne pas journaliser les INSERT).
TABLES_SUIVIES = {
    "referentiels_site": APRES_TOUT_GESTE,
    "referentiels_article": APRES_TOUT_GESTE,
    "referentiels_client": APRES_TOUT_GESTE,
    "comptes_utilisateur": APRES_TOUT_GESTE,
    "comptes_utilisateur_groups": APRES_TOUT_GESTE,
    "comptes_utilisateur_user_permissions": APRES_TOUT_GESTE,
    "auth_group": APRES_TOUT_GESTE,
    "auth_group_permissions": APRES_TOUT_GESTE,
    "comptes_siteautorise": APRES_TOUT_GESTE,
    "commandes_commande": APRES_TOUT_GESTE,
    "commandes_lignecommande": APRES_TOUT_GESTE,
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


# Ce qui ne l'est pas (T60, T64)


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


def test_un_changement_de_mot_de_passe_seul_n_ecrit_rien(awa):
    avant = JournalAudit.objects.count()

    awa.set_password("autre mot de passe solide")
    awa.save()

    assert JournalAudit.objects.count() == avant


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

    # Les 9 tables de S-4 existent toutes : la restriction ne les dispense pas.
    assert set(TABLES_SUIVIES) - tables_presentes <= {
        "commandes_commande",
        "commandes_lignecommande",
        "assistant_jetonmcp",
    }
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
