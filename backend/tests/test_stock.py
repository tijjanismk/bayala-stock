"""M-2 : opérations, mouvements, soldes ; les règles tenues par la base.

ADR 0003 (insertion seule), 0004 (solde, T53), 0007 (clé) ; B1, B3, B6, B8 ;
T26 (permissions, admin), T54 (règles sur les référentiels), T55 (verifier_soldes).
Le service d'enregistrement vient en M-3 : ici, on écrit directement en base.
"""

import io
import uuid
from decimal import Decimal as D

import psycopg
import pytest
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.db import IntegrityError, OperationalError, connection, transaction
from django.utils import timezone
from fils import EnTransaction, connexion
from unites import unite

from referentiels.models import Article, Site
from stock.models import Mouvement, Operation, Reception, Solde, Transfert

pytestmark = pytest.mark.django_db


# Données


@pytest.fixture
def auteur(django_user_model):
    return django_user_model.objects.create_user("awa", password="essai-local")


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


@pytest.fixture
def depot(magasin):
    return Site.objects.create(
        code="D1", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=magasin
    )


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))


def operation(site, auteur, nature="entree", motif="", cle=None, **champs):
    return Operation.objects.create(
        nature=nature,
        site=site,
        auteur=auteur,
        date_reelle=timezone.now(),
        motif=motif,
        cle=cle or uuid.uuid4(),
        **champs,
    )


def mouvement(op, article, quantite, site=None, en_transit=False):
    cree = Mouvement.objects.create(
        operation=op,
        site=site or op.site,
        article=article,
        quantite=D(quantite),
        en_transit=en_transit,
        date_reelle=op.date_reelle,
    )
    if en_transit:  # le détail que `verifier_soldes` attend du transit (M-10)
        relier_au_transfert(op, cree.site)
    return cree


def relier_au_transfert(op, site):
    """Envoi : son `Transfert` ; réception : le plus ancien envoi non reçu vers ce site."""
    if op.nature == "envoi":
        Transfert.objects.get_or_create(operation=op, defaults={"site_destination": site})
    elif op.nature == "reception" and not Reception.objects.filter(operation=op).exists():
        envoi = (
            Transfert.objects.filter(site_destination=site, reception__isnull=True)
            .order_by("operation")
            .first()
        )
        Reception.objects.create(operation=op, transfert=envoi)


def entree(site, auteur, article, quantite):
    op = operation(site, auteur)
    mouvement(op, article, quantite)
    return op


def solde(site, article):
    return (
        Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True).first()
    )


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(request, db):
    """`verifier_soldes` après chaque scénario (ADR 0004, T55) : un écart fait échouer le test.

    Un test qui provoque un écart exprès demande la fixture `ecart_provoque`.
    """
    yield
    if "ecart_provoque" not in request.fixturenames:
        call_command("verifier_soldes", stdout=io.StringIO())


@pytest.fixture
def ecart_provoque():
    """Désactive la vérification des soldes en fin de test."""


# Insertion seule (ADR 0003, critère « Intégrité »)


@pytest.mark.parametrize(
    "requete",
    [
        "UPDATE stock_operation SET motif = 'changé' WHERE id = %s",
        "DELETE FROM stock_operation WHERE id = %s",
        "UPDATE stock_mouvement SET quantite = 99 WHERE operation_id = %s",
        "DELETE FROM stock_mouvement WHERE operation_id = %s",
    ],
)
def test_modifier_ou_supprimer_une_operation_ou_un_mouvement_est_refuse_en_sql_brut(
    requete, magasin, auteur, riz
):
    op = entree(magasin, auteur, riz, "10")

    with pytest.raises(IntegrityError, match="ne se modifie ni ne s'efface"), transaction.atomic():
        sql(requete, op.id)

    assert Mouvement.objects.get(operation=op).quantite == D("10")
    assert solde(magasin, riz) == D("10")


def test_modifier_ou_supprimer_par_l_orm_est_refuse(magasin, auteur, riz):
    op = entree(magasin, auteur, riz, "10")
    mvt = op.mouvements.get()

    op.reference = "changée"
    with pytest.raises(IntegrityError), transaction.atomic():
        op.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        mvt.delete()
    with pytest.raises(IntegrityError), transaction.atomic():
        operation(magasin, auteur).delete()


# Solde tenu par la base (ADR 0004, T53)


def test_les_mouvements_tiennent_le_solde(magasin, auteur, riz):
    entree(magasin, auteur, riz, "10")
    assert solde(magasin, riz) == D("10")

    entree(magasin, auteur, riz, "2.5")
    op = operation(magasin, auteur, nature="correction", motif="sacs mouillés")
    mouvement(op, riz, "-4")  # un retrait légitime passe (T53)

    assert solde(magasin, riz) == D("8.500")


def test_le_transit_n_entre_pas_dans_le_solde(magasin, depot, auteur, riz):
    entree(magasin, auteur, riz, "10")
    envoi = operation(magasin, auteur, nature="envoi")
    mouvement(envoi, riz, "-3")
    mouvement(envoi, riz, "3", site=depot, en_transit=True)

    assert solde(magasin, riz) == D("7")
    assert solde(depot, riz) is None

    reception = operation(depot, auteur, nature="reception")
    mouvement(reception, riz, "-3", en_transit=True)
    mouvement(reception, riz, "3")

    assert solde(depot, riz) == D("3")


def test_un_mouvement_qui_rend_le_solde_negatif_passe_et_le_declencheur_tient_le_solde(
    magasin, auteur, riz
):
    """Avant M-25 : la contrainte `stock_solde_quantite_positive` faisait échouer la
    transaction. `stock/0010` la lève (ADR 0027)."""
    entree(magasin, auteur, riz, "10")

    op = operation(magasin, auteur, nature="correction", motif="casse")
    mouvement(op, riz, "-10.001")

    assert solde(magasin, riz) == D("-0.001")
    assert Operation.objects.count() == 2


def test_un_retrait_sans_aucun_stock_cree_un_solde_negatif(magasin, auteur, riz):
    """Avant M-25 : refusé par la base. Le déclencheur crée le solde à zéro, puis retire."""
    op = operation(magasin, auteur, nature="correction", motif="casse")
    mouvement(op, riz, "-1")

    assert solde(magasin, riz) == D("-1")


def test_un_mouvement_de_quantite_nulle_est_refuse(magasin, auteur, riz):
    op = operation(magasin, auteur)
    with pytest.raises(IntegrityError, match="quantite_non_nulle"), transaction.atomic():
        mouvement(op, riz, "0")


# Opération : nature, motif, stock initial, clé (H5, H9, H13, H34, B6)


def test_une_nature_inconnue_est_refusee(magasin, auteur):
    with pytest.raises(IntegrityError, match="nature_valide"), transaction.atomic():
        operation(magasin, auteur, nature="sortie")


@pytest.mark.parametrize("nature", ["correction", "annulation", "retour"])
@pytest.mark.parametrize("motif", ["", "   "])
def test_une_operation_a_motif_obligatoire_sans_motif_est_refusee(nature, motif, magasin, auteur):
    with pytest.raises(IntegrityError, match="motif_obligatoire"), transaction.atomic():
        operation(magasin, auteur, nature=nature, motif=motif)


def test_une_entree_n_a_pas_besoin_de_motif_et_une_correction_motivee_passe(magasin, auteur):
    operation(magasin, auteur, nature="entree")
    operation(magasin, auteur, nature="correction", motif="inventaire du lundi")

    assert Operation.objects.count() == 2


def test_la_date_de_saisie_est_posee_par_la_base(magasin, auteur):
    avant = timezone.now()
    op = operation(magasin, auteur)

    op.refresh_from_db()
    assert op.date_saisie >= avant - timezone.timedelta(seconds=5)


def saisie_en_sql_brut(site, auteur, date_saisie):
    """Une opération insérée en SQL, avec une date de saisie explicite ; sa date relue."""
    with connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO stock_operation "
            "(nature, site_id, auteur_id, date_reelle, cle, date_saisie) "
            "VALUES ('entree', %s, %s, now(), gen_random_uuid(), %s) RETURNING date_saisie",
            (site.id, auteur.id, date_saisie),
        )
        return curseur.fetchone()[0]


ANCIENNE = timezone.datetime(2020, 1, 1, 8, tzinfo=timezone.UTC)


def test_en_sql_brut_la_date_de_saisie_d_un_auteur_ordinaire_est_l_heure_de_l_insertion(
    magasin, auteur
):
    avant = timezone.now()

    date_saisie = saisie_en_sql_brut(magasin, auteur, ANCIENNE)

    assert date_saisie != ANCIENNE and date_saisie >= avant - timezone.timedelta(seconds=5)


def test_en_sql_brut_la_date_de_saisie_d_un_superutilisateur_est_gardee(magasin, django_user_model):
    chef = django_user_model.objects.create_superuser("chef", password="essai-local")

    assert saisie_en_sql_brut(magasin, chef, ANCIENNE) == ANCIENNE


def test_en_sql_brut_un_superutilisateur_desactive_n_impose_pas_sa_date(magasin, django_user_model):
    chef = django_user_model.objects.create_superuser("chef", password="essai-local")
    chef.is_active = False
    chef.save()

    assert saisie_en_sql_brut(magasin, chef, ANCIENNE) != ANCIENNE


def test_un_mouvement_d_une_autre_date_reelle_que_son_operation_est_refuse(magasin, auteur, riz):
    op = operation(magasin, auteur)

    with pytest.raises(IntegrityError, match="date réelle de son opération"), transaction.atomic():
        sql(
            "INSERT INTO stock_mouvement (operation_id, site_id, article_id, quantite, "
            "date_reelle) VALUES (%s, %s, %s, 5, %s)",
            op.id,
            magasin.id,
            riz.id,
            op.date_reelle - timezone.timedelta(seconds=1),
        )

    mouvement(op, riz, "5")  # la même date : permis
    assert Mouvement.objects.get(operation=op).date_reelle == op.date_reelle


def test_un_second_stock_initial_sur_un_site_est_refuse(magasin, depot, auteur):
    operation(magasin, auteur, nature="stock_initial")
    operation(depot, auteur, nature="stock_initial")  # un autre site : permis
    operation(magasin, auteur, nature="entree")

    with pytest.raises(IntegrityError, match="un_stock_initial_par_site"), transaction.atomic():
        operation(magasin, auteur, nature="stock_initial")


def test_deux_operations_de_meme_cle_la_seconde_est_refusee(magasin, auteur):
    cle = uuid.uuid4()
    operation(magasin, auteur, cle=cle)

    with pytest.raises(IntegrityError, match="stock_operation_cle_unique"), transaction.atomic():
        operation(magasin, auteur, cle=cle)


def test_une_operation_sans_cle_est_refusee(magasin, auteur):
    with pytest.raises(IntegrityError), transaction.atomic():
        sql(
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle) "
            "VALUES ('entree', %s, %s, now())",
            magasin.id,
            auteur.id,
        )


# Un article une fois par opération, site et état (B8)


def test_le_meme_article_deux_fois_dans_une_operation_est_refuse(magasin, auteur, riz):
    op = operation(magasin, auteur)
    mouvement(op, riz, "5")

    with pytest.raises(IntegrityError, match="article_une_fois"), transaction.atomic():
        mouvement(op, riz, "3")


def test_le_meme_article_en_transit_et_hors_transit_sur_un_site_est_permis(
    magasin, depot, auteur, riz
):
    entree(magasin, auteur, riz, "5")
    envoi = operation(magasin, auteur, nature="envoi")
    mouvement(envoi, riz, "-5")
    mouvement(envoi, riz, "5", site=depot, en_transit=True)
    reception = operation(depot, auteur, nature="reception")
    mouvement(reception, riz, "-5", en_transit=True)
    mouvement(reception, riz, "5")

    assert reception.mouvements.count() == 2


# Unité figée dès le premier mouvement (B1)


def test_changer_l_unite_d_un_article_qui_a_un_mouvement_est_refuse(magasin, auteur, riz):
    entree(magasin, auteur, riz, "1")

    with pytest.raises(IntegrityError, match="unité"), transaction.atomic():
        sql("UPDATE referentiels_article SET unite = 'kg' WHERE id = %s", riz.id)
    riz.unite_id = unite("kg")
    with pytest.raises(IntegrityError, match="unité"), transaction.atomic():
        riz.save()


def test_l_unite_d_un_article_sans_mouvement_se_change_et_le_nom_toujours(magasin, auteur, riz):
    riz.unite_id = unite("kg")
    riz.save()
    entree(magasin, auteur, riz, "1")
    riz.nom = "Riz brisé, sac de 50 kg"
    riz.save()

    riz.refresh_from_db()
    assert (riz.unite_id, riz.nom) == ("kg", "Riz brisé, sac de 50 kg")


# Archivage refusé tant qu'il reste un solde ou du transit (B3, H44, T54)


def test_archiver_un_article_ou_un_site_qui_a_un_solde_est_refuse(magasin, auteur, riz):
    entree(magasin, auteur, riz, "2")

    with pytest.raises(IntegrityError, match="encore du stock"), transaction.atomic():
        sql("UPDATE referentiels_article SET archive = true WHERE id = %s", riz.id)
    with pytest.raises(IntegrityError, match="encore du stock"), transaction.atomic():
        sql("UPDATE referentiels_site SET archive = true WHERE id = %s", magasin.id)


def test_archiver_un_article_ou_un_site_qui_a_du_transit_est_refuse(magasin, depot, auteur, riz):
    entree(magasin, auteur, riz, "2")
    envoi = operation(magasin, auteur, nature="envoi")
    mouvement(envoi, riz, "-2")
    mouvement(envoi, riz, "2", site=depot, en_transit=True)  # le magasin n'a plus de solde

    with pytest.raises(IntegrityError, match="en transit"), transaction.atomic():
        sql("UPDATE referentiels_article SET archive = true WHERE id = %s", riz.id)
    with pytest.raises(IntegrityError, match="en transit"), transaction.atomic():
        sql("UPDATE referentiels_site SET archive = true WHERE id = %s", depot.id)


def test_archiver_sans_solde_ni_transit_est_permis(magasin, depot, auteur, riz):
    entree(magasin, auteur, riz, "2")
    envoi = operation(magasin, auteur, nature="envoi")
    mouvement(envoi, riz, "-2")
    mouvement(envoi, riz, "2", site=depot, en_transit=True)
    reception = operation(depot, auteur, nature="reception")
    mouvement(reception, riz, "-2", en_transit=True)
    mouvement(reception, riz, "2")
    sortie = operation(depot, auteur, nature="correction", motif="sacs percés")
    mouvement(sortie, riz, "-2")  # solde à zéro, transit clos
    # le magasin garde un entrepôt : le dernier ne s'archive pas (ADR 0023)
    Site.objects.create(code="D9", nom="Dépôt de réserve", nature="depot", magasin=magasin)

    riz.archive = True
    riz.save()
    depot.archive = True
    depot.save()

    riz.refresh_from_db()
    depot.refresh_from_db()
    assert riz.archive and depot.archive


def test_un_mouvement_sur_un_article_ou_un_site_archive_est_refuse(magasin, depot, auteur, riz):
    sucre = Article.objects.create(code="SUC1", nom="Sucre 1 kg", archive=True)
    Site.objects.create(code="D9", nom="Dépôt de réserve", nature="depot", magasin=magasin)
    depot.archive = True
    depot.save()
    op = operation(magasin, auteur)

    with pytest.raises(IntegrityError, match="archivé"), transaction.atomic():
        mouvement(op, sucre, "1")
    with pytest.raises(IntegrityError, match="archivé"), transaction.atomic():
        mouvement(op, riz, "1", site=depot)


# Admin : le formulaire arrête l'erreur (T37), le stock en lecture seule (T26)


def test_l_admin_refuse_d_archiver_un_article_qui_a_du_stock(admin_client, magasin, auteur, riz):
    entree(magasin, auteur, riz, "2")

    reponse = admin_client.post(
        f"/admin/referentiels/article/{riz.id}/change/",
        {"nom": riz.nom, "unite": riz.unite, "archive": "on"},
    )

    assert reponse.status_code == 200  # formulaire renvoyé avec l'erreur, pas de 500
    assert "a encore du stock" in reponse.content.decode()
    riz.refresh_from_db()
    assert not riz.archive


def test_l_admin_refuse_d_archiver_un_site_qui_a_du_transit(
    admin_client, magasin, depot, auteur, riz
):
    entree(magasin, auteur, riz, "2")
    envoi = operation(magasin, auteur, nature="envoi")
    mouvement(envoi, riz, "-2")
    mouvement(envoi, riz, "2", site=depot, en_transit=True)

    reponse = admin_client.post(
        f"/admin/referentiels/site/{depot.id}/change/",
        {"nom": depot.nom, "magasin": magasin.id, "archive": "on"},
    )

    assert reponse.status_code == 200
    assert "en transit" in reponse.content.decode()
    depot.refresh_from_db()
    assert not depot.archive


def test_l_admin_archive_un_article_sans_stock(admin_client, riz):
    reponse = admin_client.post(
        f"/admin/referentiels/article/{riz.id}/change/",
        {"nom": riz.nom, "unite": riz.unite, "archive": "on"},
    )

    assert reponse.status_code == 302
    riz.refresh_from_db()
    assert riz.archive


def test_l_admin_refuse_de_changer_l_unite_d_un_article_qui_a_un_mouvement(
    admin_client, magasin, auteur, riz
):
    entree(magasin, auteur, riz, "2")
    unite("kg")

    reponse = admin_client.post(
        f"/admin/referentiels/article/{riz.id}/change/",
        {"nom": riz.nom, "unite": "kg"},
    )

    assert reponse.status_code == 200
    assert "est figée" in reponse.content.decode()
    riz.refresh_from_db()
    assert riz.unite_id == "sac"


def test_aucune_permission_ajouter_modifier_supprimer_sur_le_stock():
    # Les droits des gestes (M-4, M-5, M-10) s'ajouteront ; jamais add, change, delete (T26).
    codes = set(
        Permission.objects.filter(content_type__app_label="stock").values_list(
            "codename", flat=True
        )
    )

    assert {"view_operation", "view_mouvement", "view_solde"} <= codes
    assert not [c for c in codes if c.startswith(("add_", "change_", "delete_"))]


def test_l_admin_d_une_operation_a_50_mouvements_borne_ses_requetes(
    admin_client, magasin, auteur, django_assert_max_num_queries
):
    op = operation(magasin, auteur)
    for n in range(50):
        article = Article.objects.create(code=f"ART{n}", nom=f"Article {n}")
        mouvement(op, article, "1")

    with django_assert_max_num_queries(20):
        reponse = admin_client.get(f"/admin/stock/operation/{op.id}/change/")

    assert reponse.status_code == 200


@pytest.mark.parametrize("modele", ["operation", "mouvement", "solde"])
def test_l_admin_du_stock_est_en_lecture_seule_meme_pour_un_superutilisateur(
    admin_client, modele, magasin, auteur, riz
):
    op = entree(magasin, auteur, riz, "2")
    ligne = {"operation": op, "mouvement": op.mouvements.get(), "solde": Solde.objects.get()}[
        modele
    ]
    base = f"/admin/stock/{modele}/"

    assert admin_client.get(base).status_code == 200
    assert admin_client.get(f"{base}add/").status_code == 403
    assert admin_client.get(f"{base}{ligne.pk}/delete/").status_code == 403
    page = admin_client.get(f"{base}{ligne.pk}/change/")
    assert page.status_code == 200
    assert 'name="_save"' not in page.content.decode()
    assert admin_client.post(f"{base}{ligne.pk}/change/", {}).status_code == 403


MODELES_DU_STOCK = ["operation", "mouvement", "solde", "transfert", "reception"]


def test_un_compte_de_l_equipe_avec_le_droit_voir_recoit_403_sur_l_admin_du_stock(
    client, django_user_model, magasin, auteur, riz
):
    """ADR 0010, M-12 : le droit « voir » ne suffit pas, même avec l'accès à l'admin."""
    op = entree(magasin, auteur, riz, "2")
    equipier = django_user_model.objects.create_user("moussa", password="essai-local")
    equipier.is_staff = True
    equipier.save()
    equipier.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="stock", codename__startswith="view_")
    )
    equipier = django_user_model.objects.get(pk=equipier.pk)  # sans cache de droits
    assert equipier.has_perm("stock.view_operation")
    client.force_login(equipier)

    for modele in MODELES_DU_STOCK:
        assert client.get(f"/admin/stock/{modele}/").status_code == 403, modele
    assert client.get(f"/admin/stock/operation/{op.id}/change/").status_code == 403
    accueil = client.get("/admin/")
    assert accueil.status_code == 200
    assert "stock" not in {app["app_label"] for app in accueil.context["app_list"]}


def test_un_superutilisateur_voit_chaque_admin_du_stock(admin_client):
    for modele in MODELES_DU_STOCK:
        assert admin_client.get(f"/admin/stock/{modele}/").status_code == 200, modele


# verifier_soldes (ADR 0004, T55)


def test_verifier_soldes_ne_trouve_rien_apres_les_scenarios(magasin, depot, auteur, riz, capsys):
    entree(magasin, auteur, riz, "10")
    envoi = operation(magasin, auteur, nature="envoi")
    mouvement(envoi, riz, "-4")
    mouvement(envoi, riz, "4", site=depot, en_transit=True)
    sql(  # un solde à zéro sans mouvement, comme ceux que créera le service de M-3
        "INSERT INTO stock_solde (site_id, article_id, quantite) VALUES (%s, %s, 0)",
        depot.id,
        riz.id,
    )

    call_command("verifier_soldes")

    assert "Aucun écart" in capsys.readouterr().out


def test_verifier_soldes_trouve_un_solde_modifie_en_sql(
    magasin, auteur, riz, capsys, ecart_provoque
):
    entree(magasin, auteur, riz, "10")
    sql("UPDATE stock_solde SET quantite = 12 WHERE site_id = %s", magasin.id)

    with pytest.raises(CommandError, match="1 écart"):
        call_command("verifier_soldes")

    assert "site M1, article RIZ50 : solde 12.000, mouvements 10.000" in capsys.readouterr().out


def test_verifier_soldes_trouve_des_mouvements_sans_solde(
    magasin, auteur, riz, capsys, ecart_provoque
):
    entree(magasin, auteur, riz, "10")
    sql("DELETE FROM stock_solde WHERE site_id = %s", magasin.id)

    with pytest.raises(CommandError, match="1 écart"):
        call_command("verifier_soldes")

    assert "solde 0, mouvements 10.000" in capsys.readouterr().out


# Les déclencheurs de la base (schéma, « Déclencheurs, en un coup d'œil »)


DECLENCHEURS_ATTENDUS = {
    "stock_operation": {
        "t_stock_operation_insertion_seule",
        "t_stock_operation_date_saisie",  # M-12, H58
    },
    "stock_mouvement": {
        "t_stock_mouvement_insertion_seule",
        "t_stock_mouvement_controler",
        "t_stock_mouvement_solde",
        "t_stock_mouvement_date_reelle",  # M-12, ADR 0003
    },
    "stock_solde": set(),
    "stock_transfert": {"t_stock_transfert_insertion_seule"},  # M-10
    "stock_reception": {"t_stock_reception_insertion_seule"},  # M-10
    "stock_deplacement": {"t_stock_deplacement_fige", "t_stock_deplacement_audit"},  # M-23
    "stock_lignedeplacement": {
        "t_stock_lignedeplacement_figee",
        "t_stock_lignedeplacement_audit",
    },
    "stock_inventaire": {"t_stock_inventaire_fige", "t_stock_inventaire_audit"},  # M-24
    "stock_ligneinventaire": {
        "t_stock_ligneinventaire_figee",
        "t_stock_ligneinventaire_audit",
    },
}


def test_les_declencheurs_du_stock_sont_ceux_attendus():
    with connection.cursor() as curseur:
        curseur.execute(
            """
            SELECT c.relname, t.tgname
            FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
            WHERE NOT t.tgisinternal AND c.relname LIKE 'stock\\_%%'
            """
        )
        presents = {table: set() for table in DECLENCHEURS_ATTENDUS}
        for table, nom in curseur.fetchall():
            presents.setdefault(table, set()).add(nom)

    assert presents == DECLENCHEURS_ATTENDUS


# Écritures simultanées (T56) : un archivage ou un changement d'unité attend la
# fin de la transaction d'un mouvement, puis voit ce mouvement.


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("changement", "refus"),
    [("archive = true", "encore du stock"), ("unite = 'kg'", "est figée")],
)
def test_un_changement_d_article_attend_un_mouvement_en_cours(changement, refus, auteur):
    magasin = Site.objects.create(code="M1", nom="Magasin", nature=Site.Nature.MAGASIN)
    riz = Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))
    reglages = connection.settings_dict
    autre = psycopg.connect(
        dbname=reglages["NAME"],
        user=reglages["USER"],
        password=reglages["PASSWORD"],
        host=reglages["HOST"],
        port=reglages["PORT"],
    )
    try:
        with autre.cursor() as curseur:  # premier mouvement, pas encore validé
            curseur.execute(
                "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, cle) "
                "VALUES ('entree', %s, %s, now(), gen_random_uuid()) RETURNING id",
                (magasin.id, auteur.id),
            )
            (operation_id,) = curseur.fetchone()
            curseur.execute(
                "INSERT INTO stock_mouvement (operation_id, site_id, article_id, quantite, "
                "date_reelle) VALUES (%s, %s, %s, 5, now())",
                (operation_id, magasin.id, riz.id),
            )
        modifier = f"UPDATE referentiels_article SET {changement} WHERE id = %s"

        with pytest.raises(OperationalError) as attente, transaction.atomic():
            sql("SET LOCAL lock_timeout = '300ms'")
            sql(modifier, riz.id)  # attend le verrou partagé du mouvement
        assert isinstance(attente.value.__cause__, psycopg.errors.LockNotAvailable)

        autre.commit()
        with pytest.raises(IntegrityError, match=refus), transaction.atomic():
            sql(modifier, riz.id)
    finally:
        autre.close()


def inserer_mouvement(curseur, site_id, auteur_id, article_id, quantite, en_transit=False):
    nature, motif = ("entree", "") if quantite > 0 and not en_transit else ("correction", "essai")
    curseur.execute(
        "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, cle) "
        "VALUES (%s, %s, %s, now(), %s, gen_random_uuid()) RETURNING id",
        (nature, site_id, auteur_id, motif),
    )
    (operation_id,) = curseur.fetchone()
    curseur.execute(
        "INSERT INTO stock_mouvement (operation_id, site_id, article_id, quantite, en_transit, "
        "date_reelle) VALUES (%s, %s, %s, %s, %s, now())",
        (operation_id, site_id, article_id, quantite, en_transit),
    )


def deux_sites_et_un_article():
    magasin = Site.objects.create(code="M1", nom="Magasin", nature=Site.Nature.MAGASIN)
    depot = Site.objects.create(code="D1", nom="Dépôt", nature=Site.Nature.DEPOT, magasin=magasin)
    # le magasin garde un entrepôt quand D1 s'archive (ADR 0023)
    Site.objects.create(code="D9", nom="Dépôt de réserve", nature="depot", magasin=magasin)
    riz = Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))
    return magasin, depot, riz


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("changement", "refus"),
    [("archive = true", "encore du stock"), ("unite = 'kg'", "est figée")],
)
def test_un_changement_en_attente_reprend_et_voit_le_mouvement_valide(changement, refus, auteur):
    magasin, _, riz = deux_sites_et_un_article()
    premier = connexion()
    try:
        with premier.cursor() as curseur:  # premier mouvement, pas encore validé
            inserer_mouvement(curseur, magasin.id, auteur.id, riz.id, 5)
        changer = EnTransaction(
            lambda c: c.execute(
                f"UPDATE referentiels_article SET {changement} WHERE id = %s", (riz.id,)
            )
        )
        assert changer.bloque(ligne="referentiels_article")

        premier.commit()
        changer.fin()
    finally:
        premier.close()

    assert isinstance(changer.erreur, psycopg.errors.CheckViolation)
    assert refus in str(changer.erreur)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("cible", ["article", "site"])
def test_un_mouvement_en_attente_d_un_archivage_valide_est_refuse(cible, auteur):
    magasin, depot, riz = deux_sites_et_un_article()
    archiveur = connexion()
    try:
        with archiveur.cursor() as curseur:  # archivage, pas encore validé
            table, ident = (
                ("referentiels_article", riz.id)
                if cible == "article"
                else (
                    "referentiels_site",
                    depot.id,
                )
            )
            curseur.execute(f"UPDATE {table} SET archive = true WHERE id = %s", (ident,))
        # (a) un mouvement de l'article ; (b) du transit vers le dépôt
        envoi = EnTransaction(
            lambda c: inserer_mouvement(c, depot.id, auteur.id, riz.id, 5, en_transit=True)
        )
        assert envoi.bloque(ligne=table)

        archiveur.commit()
        envoi.fin()
    finally:
        archiveur.close()

    assert isinstance(envoi.erreur, psycopg.errors.CheckViolation)
    assert "archivé" in str(envoi.erreur)
    assert not Mouvement.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_deux_premiers_mouvements_simultanes_d_un_couple_neuf(auteur):
    magasin, _, riz = deux_sites_et_un_article()
    premier = connexion()
    try:
        with premier.cursor() as curseur:  # +5, crée la ligne de solde, pas encore validé
            inserer_mouvement(curseur, magasin.id, auteur.id, riz.id, 5)
        retrait = EnTransaction(lambda c: inserer_mouvement(c, magasin.id, auteur.id, riz.id, -3))
        # Exception écrite (S-11, T145) : il attend la ligne de solde du premier, dans le
        # déclencheur `t_stock_mouvement_solde` (`INSERT INTO stock_solde … ON CONFLICT`),
        # que PostgreSQL montre sous l'instruction du plus haut niveau, l'insertion du
        # mouvement. Ses propres clés uniques (identifiant, `stock_mouvement_article_une_fois`
        # qui commence par l'opération) ne se disputent pas entre deux opérations.
        assert retrait.bloque(insertion="stock_mouvement")

        premier.commit()
        retrait.fin()
    finally:
        premier.close()

    assert retrait.erreur is None
    assert solde(magasin, riz) == D("2")
