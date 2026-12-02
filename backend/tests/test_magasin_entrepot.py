"""M-22 (ADR 0023) : un magasin naît avec son premier entrepôt, en garde toujours un, et dit
s'il vend son propre stock (`Site.vend_son_stock`).

À « non » : le service unique du stock refuse toute écriture sur le magasin, pour chaque
nature ; une ligne de commande ne le porte pas (service et base) ; une ligne sans site va à
son seul entrepôt, sinon elle est refusée. Le réglage ne change que par le superutilisateur,
magasin vide et sans ligne ouverte, et va au journal d'audit. Un magasin à « oui » se
comporte comme avant : c'est la suite existante, qui ne crée que des magasins à « oui ».
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from unites import unite

from audit.models import JournalAudit
from commandes.models import LigneCommande
from commandes.services import (
    LigneDemandee,
    ajouter_ligne,
    changer_site,
    creer_commande,
)
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from referentiels.services import changer_reglage, creer_magasin, nom_du_premier_depot
from stock.entrees import saisir_entree
from stock.models import Nature, Operation
from stock.services import Ligne, enregistrer_operation

pytestmark = pytest.mark.django_db

MOTIF_STOCK = "ne vend pas son propre stock"


@pytest.fixture(autouse=True)
def soldes_sans_ecart(db):
    """`verifier_soldes` sans écart après chaque scénario (ADR 0004)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


@pytest.fixture
def chef(django_user_model):
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def gerant(django_user_model):
    """Tous les sites et les droits des sites et des commandes, sans être superutilisateur."""
    utilisateur = django_user_model.objects.create_user("gerant", password="essai-local")
    from django.contrib.auth.models import Permission

    utilisateur.user_permissions.add(
        *Permission.objects.filter(
            codename__in=["acces_tous_sites", "gerer_sites", "saisir_commande"]
        )
    )
    return type(utilisateur).objects.get(pk=utilisateur.pk)


@pytest.fixture
def magasin_sans_stock():
    """Magasin à « non » et son seul entrepôt."""
    magasin = Site.objects.create(
        code="M1", nom="Magasin de Faladié", nature="magasin", vend_son_stock=False
    )
    Site.objects.create(code="D1", nom="Entrepôt de Faladié", nature="depot", magasin=magasin)
    return magasin


@pytest.fixture
def depot(magasin_sans_stock):
    return magasin_sans_stock.depots.get()


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg", unite_id=unite("sac"))


@pytest.fixture
def client_awa():
    return Client.objects.create(nom="Awa Traoré")


def maintenant():
    return timezone.now() - timedelta(seconds=30)


def entree(utilisateur, site, article, quantite):
    return saisir_entree(
        utilisateur,
        site=site,
        date_reelle=maintenant(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def commander(utilisateur, client, magasin, *lignes):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=magasin,
        date_reelle=maintenant(),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(*ligne) for ligne in lignes],
    ).commande


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


# Le réglage en base


def test_un_magasin_d_avant_ou_sans_reglage_vend_son_stock():
    magasin = Site.objects.create(code="M9", nom="Magasin d'avant", nature="magasin")
    assert Site.objects.get(pk=magasin.pk).vend_son_stock is True


def test_un_entrepot_n_a_pas_le_reglage(magasin_sans_stock):
    with (
        pytest.raises(IntegrityError, match="referentiels_site_reglage_selon_nature"),
        transaction.atomic(),
    ):
        sql(
            "INSERT INTO referentiels_site (code, nom, nature, magasin_id, vend_son_stock, "
            "archive) VALUES ('DX', 'Entrepôt X', 'depot', %s, true, false)",
            magasin_sans_stock.pk,
        )
    with pytest.raises(ValidationError, match="Un entrepôt n'a pas ce réglage"):
        Site(
            nom="Entrepôt Y", nature="depot", magasin=magasin_sans_stock, vend_son_stock=True
        ).full_clean()


def test_un_magasin_a_toujours_le_reglage_en_base():
    sql(
        "INSERT INTO referentiels_site (code, nom, nature, archive) "
        "VALUES ('MX', 'Magasin X', 'magasin', false)"
    )
    assert Site.objects.get(code="MX").vend_son_stock is True  # défaut tenu par la base
    with (
        pytest.raises(IntegrityError, match="referentiels_site_reglage_selon_nature"),
        transaction.atomic(),
    ):
        sql("UPDATE referentiels_site SET vend_son_stock = NULL WHERE code = 'MX'")


# Le service unique du stock refuse toute écriture sur un magasin à « non »

NATURES_HORS_TRANSIT = [
    (Nature.STOCK_INITIAL, D("5"), ""),
    (Nature.ENTREE, D("5"), ""),
    (Nature.CORRECTION, D("5"), "inventaire"),
    (Nature.CORRECTION, D("-5"), "inventaire"),
    (Nature.LIVRAISON, D("-5"), ""),
    (Nature.RETOUR, D("5"), "rendu par le client"),
]


@pytest.mark.parametrize(("nature", "quantite", "motif"), NATURES_HORS_TRANSIT)
def test_ecriture_refusee_sur_un_magasin_a_non_pour_chaque_nature(
    chef, magasin_sans_stock, riz, nature, quantite, motif
):
    with pytest.raises(RefusMetier, match=MOTIF_STOCK) as refus:
        enregistrer_operation(
            chef,
            nature=nature,
            site=magasin_sans_stock,
            date_reelle=maintenant(),
            cle=uuid.uuid4(),
            motif=motif,
            lignes=[Ligne(riz.pk, quantite)],
        )
    (ligne,) = refus.value.details["lignes"]
    assert ligne["site_id"] == magasin_sans_stock.pk
    assert "entrepôt" in ligne["message"]
    assert not Operation.objects.exists()


def test_arrivee_d_un_transfert_refusee_sur_un_magasin_a_non(chef, magasin_sans_stock, depot, riz):
    """L'envoi vers le magasin écrit son transit sur lui : refusé dès l'envoi ; la réception
    (transit retiré, stock posé) l'est aussi."""
    entree(chef, depot, riz, "10")
    with pytest.raises(RefusMetier, match=MOTIF_STOCK) as refus:
        enregistrer_operation(
            chef,
            nature=Nature.ENVOI,
            site=depot,
            date_reelle=maintenant(),
            cle=uuid.uuid4(),
            lignes=[
                Ligne(riz.pk, D("-4")),
                Ligne(riz.pk, D("4"), site=magasin_sans_stock.pk, en_transit=True),
            ],
        )
    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [2]
    with pytest.raises(RefusMetier, match="2 lignes refusées") as refus:
        enregistrer_operation(
            chef,
            nature=Nature.RECEPTION,
            site=magasin_sans_stock,
            date_reelle=maintenant(),
            cle=uuid.uuid4(),
            lignes=[
                Ligne(riz.pk, D("-4"), en_transit=True),
                Ligne(riz.pk, D("4")),
            ],
        )
    assert all(MOTIF_STOCK in ligne["message"] for ligne in refus.value.details["lignes"])
    assert Operation.objects.filter(nature=Nature.ENTREE).count() == Operation.objects.count()


def test_le_geste_d_entree_dit_le_refus(chef, magasin_sans_stock, depot, riz):
    with pytest.raises(RefusMetier, match=MOTIF_STOCK):
        entree(chef, magasin_sans_stock, riz, "3")
    entree(chef, depot, riz, "3")  # l'entrepôt, lui, reçoit


# Lignes de commande


def test_ligne_de_commande_sur_un_magasin_a_non_refusee_par_le_service(
    chef, client_awa, magasin_sans_stock, depot, riz
):
    with pytest.raises(RefusMetier, match="une ligne se prend dans l'un de ses entrepôts") as refus:
        commander(chef, client_awa, magasin_sans_stock, (riz.pk, "2", magasin_sans_stock.pk))
    assert refus.value.details["lignes"][0]["rang"] == 1
    commande = commander(chef, client_awa, magasin_sans_stock, (riz.pk, "2", depot.pk))
    with pytest.raises(RefusMetier, match="une ligne se prend dans l'un de ses entrepôts"):
        ajouter_ligne(chef, commande, article=riz.pk, quantite="1", site=magasin_sans_stock.pk)
    with pytest.raises(RefusMetier, match="une ligne se prend dans l'un de ses entrepôts"):
        changer_site(chef, commande, article=riz.pk, vers=magasin_sans_stock.pk)
    assert list(LigneCommande.objects.values_list("site_id", flat=True)) == [depot.pk]


def test_ligne_de_commande_sur_un_magasin_a_non_refusee_par_la_base(
    chef, client_awa, magasin_sans_stock, depot, riz
):
    commande = commander(chef, client_awa, magasin_sans_stock, (riz.pk, "2", depot.pk))
    with pytest.raises(IntegrityError, match="ne vend pas son propre stock"), transaction.atomic():
        sql(
            "INSERT INTO commandes_lignecommande (commande_id, article_id, site_id, quantite) "
            "VALUES (%s, %s, %s, 1)",
            commande.pk,
            riz.pk,
            magasin_sans_stock.pk,
        )
    with pytest.raises(IntegrityError, match="ne vend pas son propre stock"), transaction.atomic():
        sql(
            "UPDATE commandes_lignecommande SET site_id = %s WHERE commande_id = %s",
            magasin_sans_stock.pk,
            commande.pk,
        )


# Site par défaut d'une ligne envoyée sans site (T640)


def test_site_par_defaut_le_magasin_s_il_vend_son_stock(chef, client_awa, riz):
    magasin = Site.objects.create(code="M2", nom="Magasin de Kalaban", nature="magasin")
    Site.objects.create(code="D2", nom="Entrepôt de Kalaban", nature="depot", magasin=magasin)
    commande = commander(chef, client_awa, magasin, (riz.pk, "2"))
    assert commande.lignes.get().site_id == magasin.pk


def test_site_par_defaut_le_seul_entrepot_d_un_magasin_a_non(
    chef, client_awa, magasin_sans_stock, depot, riz
):
    # un entrepôt archivé ne compte pas
    archive = Site.objects.create(
        code="D3", nom="Ancien entrepôt", nature="depot", magasin=magasin_sans_stock
    )
    archive.archive = True
    archive.save()
    commande = commander(chef, client_awa, magasin_sans_stock, (riz.pk, "2"))
    assert commande.lignes.get().site_id == depot.pk
    mil = Article.objects.create(code="MIL", nom="Mil", unite_id=unite("sac"))
    ajoutee = ajouter_ligne(chef, commande, article=mil.pk, quantite="1")
    assert ajoutee.site_id == depot.pk


def test_site_par_defaut_refuse_avec_deux_entrepots(
    chef, client_awa, magasin_sans_stock, depot, riz
):
    autre = Site.objects.create(
        code="D4", nom="Entrepôt du fleuve", nature="depot", magasin=magasin_sans_stock
    )
    with pytest.raises(RefusMetier, match="Indiquez l'entrepôt") as refus:
        commander(chef, client_awa, magasin_sans_stock, (riz.pk, "2"))
    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 1 and ligne["article_id"] == riz.pk and ligne["site_id"] is None
    commande = commander(chef, client_awa, magasin_sans_stock, (riz.pk, "2", autre.pk))
    with pytest.raises(RefusMetier, match="Indiquez l'entrepôt"):
        ajouter_ligne(chef, commande, article=riz.pk, quantite="1")


# Un magasin naît avec son premier entrepôt


def test_magasin_cree_avec_son_entrepot(chef):
    magasin, depot = creer_magasin(chef, nom="Magasin de Badalabougou", vend_son_stock=False)
    assert magasin.code.startswith("MAG-") and depot.code.startswith("DEP-")
    assert magasin.vend_son_stock is False
    assert depot.magasin_id == magasin.pk and depot.vend_son_stock is None
    assert depot.nom == nom_du_premier_depot("Magasin de Badalabougou")
    _, nomme = creer_magasin(
        chef, nom="Magasin de Lafiabougou", vend_son_stock=True, nom_depot="Hangar"
    )
    assert nomme.nom == "Hangar"


@pytest.mark.parametrize(
    ("nom", "nom_depot", "champ"),
    [
        ("Magasin de Faladié", "Hangar neuf", "nom"),  # nom du magasin pris
        ("Magasin neuf", "Entrepôt de Faladié", "nom_depot"),  # nom de l'entrepôt pris
        ("Magasin neuf", "Magasin neuf", "nom_depot"),  # le même nom pour les deux
    ],
)
def test_magasin_et_entrepot_rien_d_ecrit_si_l_un_echoue(
    chef, magasin_sans_stock, nom, nom_depot, champ
):
    avant = Site.objects.count()
    with pytest.raises(ValidationError) as refus:
        creer_magasin(chef, nom=nom, vend_son_stock=True, nom_depot=nom_depot)
    assert champ in refus.value.message_dict
    assert Site.objects.count() == avant


def test_magasin_sans_reglage_refuse(chef):
    with pytest.raises(ValidationError, match="Dites si ce magasin vend"):
        creer_magasin(chef, nom="Magasin neuf", vend_son_stock=None)
    assert not Site.objects.exists()


# Le dernier entrepôt


def test_dernier_entrepot_archivage_refuse(chef, magasin_sans_stock, depot):
    depot.archive = True
    with pytest.raises(ValidationError, match="garde toujours un entrepôt"):
        depot.full_clean()
    with (
        pytest.raises(IntegrityError, match="dernier entrepôt de son magasin"),
        transaction.atomic(),
    ):
        sql("UPDATE referentiels_site SET archive = true WHERE id = %s", depot.pk)
    autre_magasin = Site.objects.create(code="M5", nom="Magasin du fleuve", nature="magasin")
    with (
        pytest.raises(IntegrityError, match="dernier entrepôt de son magasin"),
        transaction.atomic(),
    ):
        sql(
            "UPDATE referentiels_site SET magasin_id = %s WHERE id = %s",
            autre_magasin.pk,
            depot.pk,
        )


def test_un_entrepot_sur_deux_s_archive(magasin_sans_stock, depot):
    autre = Site.objects.create(
        code="D6", nom="Entrepôt bis", nature="depot", magasin=magasin_sans_stock
    )
    autre.archive = True
    autre.full_clean()
    autre.save()
    depot.archive = True
    with pytest.raises(ValidationError, match="garde toujours un entrepôt"):
        depot.full_clean()


def test_l_entrepot_d_un_magasin_archive_s_archive(magasin_sans_stock, depot):
    magasin_sans_stock.archive = True
    magasin_sans_stock.save()
    depot.archive = True
    depot.full_clean()
    depot.save()


# Changer le réglage


def magasin_a_oui():
    magasin = Site.objects.create(code="M7", nom="Magasin de Médina", nature="magasin")
    Site.objects.create(code="D7", nom="Entrepôt de Médina", nature="depot", magasin=magasin)
    return magasin


def test_reglage_refuse_sans_superutilisateur(gerant):
    magasin = magasin_a_oui()
    with pytest.raises(RefusMetier) as refus:
        changer_reglage(gerant, magasin, False)
    assert refus.value.details["droit"] == "superutilisateur"
    assert Site.objects.get(pk=magasin.pk).vend_son_stock is True


def test_reglage_refuse_avec_du_stock(chef, riz):
    magasin = magasin_a_oui()
    entree(chef, magasin, riz, "1")
    with pytest.raises(ValidationError, match="a encore du stock"):
        changer_reglage(chef, magasin, False)
    assert Site.objects.get(pk=magasin.pk).vend_son_stock is True


def test_reglage_refuse_avec_une_ligne_ouverte(chef, client_awa, riz):
    magasin = magasin_a_oui()
    commander(chef, client_awa, magasin, (riz.pk, "2"))
    with pytest.raises(ValidationError, match="lignes de commande encore ouvertes"):
        changer_reglage(chef, magasin, False)


def test_reglage_refuse_sans_entrepot(chef):
    magasin = Site.objects.create(code="M8", nom="Magasin seul", nature="magasin")
    with pytest.raises(ValidationError, match="n'a aucun entrepôt"):
        changer_reglage(chef, magasin, False)


def test_reglage_change_et_journalise(chef):
    magasin = magasin_a_oui()
    avant = JournalAudit.objects.filter(
        table_suivie="referentiels_site", objet_id=magasin.pk
    ).count()
    changer_reglage(chef, magasin, False)
    assert Site.objects.get(pk=magasin.pk).vend_son_stock is False
    ligne = JournalAudit.objects.filter(
        table_suivie="referentiels_site", objet_id=magasin.pk
    ).latest("pk")
    assert (
        JournalAudit.objects.filter(table_suivie="referentiels_site", objet_id=magasin.pk).count()
        == avant + 1
    )
    assert ligne.avant["vend_son_stock"] is True and ligne.apres["vend_son_stock"] is False
    assert ligne.auteur_id == chef.pk
    changer_reglage(chef, magasin, True)  # revenir à « oui » est libre
    assert Site.objects.get(pk=magasin.pk).vend_son_stock is True
