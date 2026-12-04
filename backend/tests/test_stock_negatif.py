"""M-25 : le stock peut devenir négatif, partout et à toute date (ADR 0027 : A1).

Chaque critère de la ligne M-25 du plan a son test ici ; les gestes relus (déplacement,
inventaire, remplacement, « livrer maintenant ») ont le leur dans leur fichier, à la place
du refus de stock qu'ils attendaient. Le test de concurrence tient une transaction dans le
fil principal et vérifie que la seconde livraison, dans un autre fil, attend le solde.
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone
from fils import Fil
from unites import unite

from commandes.livraisons import livrer
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise
from metier.erreurs import RefusMetier
from metier.quantites import PLAFOND
from referentiels.models import Article, Client, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.management.commands.verifier_soldes import soldes_negatifs
from stock.models import Mouvement, Nature, Operation, Solde, Transfert
from stock.services import Ligne, StockApres, enregistrer_operation

pytestmark = pytest.mark.django_db


# Données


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


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac"))


@pytest.fixture
def client_awa():
    return Client.objects.create(nom="Awa Traoré")


@pytest.fixture
def chef(django_user_model):
    """Superutilisateur : tous les sites et tous les droits, antidater compris."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def moussa(django_user_model, magasin):
    """Gestionnaire du magasin : saisit une commande et livre, sans autre droit."""
    utilisateur = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    for codename in ("saisir_commande", "livrer"):
        utilisateur.user_permissions.add(Permission.objects.get(codename=codename))
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` sans écart après chaque scénario, négatifs compris (critère de M-25)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


def entree(qui, site, article, quantite, *, il_y_a=timedelta(minutes=30)):
    return saisir_entree(
        qui,
        site=site,
        date_reelle=timezone.now() - il_y_a,
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def correction(qui, site, article, quantite, *, il_y_a=timedelta(0), cle=None):
    return corriger_stock(
        qui,
        site=site,
        date_reelle=timezone.now() - il_y_a,
        cle=cle or uuid.uuid4(),
        lignes=[(article.pk, quantite)],
        motif="essai",
    )


def commander(qui, client, site, *lignes):
    return creer_commande(
        qui,
        client=client,
        magasin=site,
        date_reelle=timezone.now() - timedelta(minutes=10),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q)) for a, q in lignes],
    ).commande


def livraison(qui, commande, *lignes):
    return livrer(
        qui,
        commande.pk,
        site=commande.magasin_id,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    )


def solde(site, article):
    return Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True).get()


def somme_des_mouvements(site, article):
    mouvements = Mouvement.objects.filter(site=site, article=article, en_transit=False)
    return mouvements.aggregate(total=Sum("quantite"))["total"]


# Critères de M-25


def test_une_livraison_au_dela_du_stock_passe_et_laisse_un_solde_negatif(
    chef, moussa, client_awa, magasin, riz
):
    entree(chef, magasin, riz, "3")
    commande = commander(moussa, client_awa, magasin, (riz, "5"))

    faite = livraison(moussa, commande, (riz, "5"))

    assert not faite.deja_enregistree
    assert solde(magasin, riz) == D("-2")
    assert solde(magasin, riz) == somme_des_mouvements(magasin, riz)
    assert list(faite.livraison.lignes.values_list("quantite", flat=True)) == [D("5")]


def test_une_livraison_sans_aucun_stock_ecrit_passe(moussa, client_awa, magasin, riz):
    """Le cas du terrain : la marchandise est là, son entrée n'est pas encore saisie."""
    commande = commander(moussa, client_awa, magasin, (riz, "4"))

    livraison(moussa, commande, (riz, "4"))

    assert solde(magasin, riz) == D("-4") == somme_des_mouvements(magasin, riz)


def test_l_entree_saisie_apres_coup_remonte_le_stock_negatif(
    chef, moussa, client_awa, magasin, riz
):
    commande = commander(moussa, client_awa, magasin, (riz, "4"))
    livraison(moussa, commande, (riz, "4"))

    faite = entree(chef, magasin, riz, "10", il_y_a=timedelta(hours=2))

    assert solde(magasin, riz) == D("6") == somme_des_mouvements(magasin, riz)
    assert faite.stocks == (StockApres(1, magasin.pk, riz.pk, D("6")),)


def test_un_retrait_a_une_date_passee_n_est_plus_refuse(chef, magasin, riz):
    """Stock nul hier, entrée de 10 aujourd'hui : retirer 4 hier était refusé (T71)."""
    entree(chef, magasin, riz, "10", il_y_a=timedelta(minutes=5))

    faite = correction(chef, magasin, riz, "-4", il_y_a=timedelta(days=1))

    assert solde(magasin, riz) == D("6") == somme_des_mouvements(magasin, riz)
    # Le constat est le stock présent écrit, pas le stock à la date du geste (T1042).
    assert faite.stocks == (StockApres(1, magasin.pk, riz.pk, D("6")),)


def test_un_retrait_a_une_date_passee_passe_meme_si_le_stock_present_ne_suffit_pas(
    chef, magasin, riz
):
    entree(chef, magasin, riz, "3", il_y_a=timedelta(minutes=5))

    correction(chef, magasin, riz, "-4", il_y_a=timedelta(days=1))

    assert solde(magasin, riz) == D("-1") == somme_des_mouvements(magasin, riz)


def test_une_correction_laisse_un_stock_negatif(chef, magasin, riz):
    faite = correction(chef, magasin, riz, "-2.5")

    assert solde(magasin, riz) == D("-2.5")
    assert faite.stocks == (StockApres(1, magasin.pk, riz.pk, D("-2.5")),)


def test_verifier_soldes_ne_tient_pas_un_solde_negatif_pour_un_ecart_et_le_compte(
    chef, magasin, riz, mil
):
    sortie = io.StringIO()
    call_command("verifier_soldes", stdout=sortie)
    assert "Stocks négatifs : 0 " in sortie.getvalue()

    entree(chef, magasin, mil, "5")
    correction(chef, magasin, riz, "-2")
    correction(chef, magasin, mil, "-6")
    correction(chef, magasin, mil, "1")  # revenu à zéro : plus négatif

    sortie = io.StringIO()
    call_command("verifier_soldes", stdout=sortie)  # sans écart : ne lève pas

    assert "Aucun écart" in sortie.getvalue()
    assert "Stocks négatifs : 1 " in sortie.getvalue()
    assert soldes_negatifs() == 1


# Le constat rendu avec l'opération (ADR 0027, T1042, T1043)


def test_le_service_rend_le_stock_ecrit_apres_le_geste_par_ligne_recue(chef, magasin, riz, mil):
    entree(chef, magasin, riz, "10")

    faite = enregistrer_operation(
        chef,
        nature=Nature.CORRECTION,
        site=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[Ligne(article=mil.pk, quantite=D("-3")), Ligne(article=riz.pk, quantite=D("-4"))],
        motif="essai",
    )

    assert faite.stocks == (
        StockApres(rang=1, site=magasin.pk, article=mil.pk, quantite=D("-3")),
        StockApres(rang=2, site=magasin.pk, article=riz.pk, quantite=D("6")),
    )
    assert [solde(magasin, a) for a in (mil, riz)] == [D("-3"), D("6")]


def test_une_ligne_en_transit_n_a_pas_de_constat(chef, magasin, depot, riz):
    faite = enregistrer_operation(
        chef,
        nature=Nature.ENVOI,
        site=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[
            Ligne(article=riz.pk, quantite=D("1"), site=depot.pk, en_transit=True),
            Ligne(article=riz.pk, quantite=D("-1")),
        ],
    )
    Transfert.objects.create(operation=faite.operation, site_destination=depot)  # son détail

    assert faite.stocks == (StockApres(2, magasin.pk, riz.pk, D("-1")),)


def test_au_rejeu_de_la_cle_le_constat_est_vide(chef, magasin, riz):
    cle = uuid.uuid4()
    premiere = correction(chef, magasin, riz, "-2", cle=cle)

    rejouee = correction(chef, magasin, riz, "-2", cle=cle)

    assert premiere.stocks == (StockApres(1, magasin.pk, riz.pk, D("-2")),)
    assert rejouee.deja_enregistree and rejouee.stocks == ()
    assert solde(magasin, riz) == D("-2") and Operation.objects.count() == 1


# Les bornes du solde (T1040)


def test_le_stock_ne_descend_pas_sous_le_plancher_de_sa_colonne(chef, magasin, riz):
    grand = D("999999999.99")  # deux décimales au plus (ADR 0017), sous le plafond
    assert grand < PLAFOND < grand + 1
    correction(chef, magasin, riz, f"-{grand}")

    with pytest.raises(RefusMetier, match="ne descend pas sous -999999999,999") as refus:
        correction(chef, magasin, riz, "-1")

    (ligne,) = refus.value.details["lignes"]
    assert (ligne["rang"], ligne["code"], ligne["manque"]) == (1, "RIZ50", None)
    assert solde(magasin, riz) == -grand and Operation.objects.count() == 1


# La base (`stock/0010`)


def test_la_base_accepte_un_solde_negatif_tenu_par_le_declencheur(chef, magasin, riz):
    entree(chef, magasin, riz, "1")
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid = 'stock_solde'::regclass "
            "AND contype = 'c'"
        )
        assert curseur.fetchall() == []
    # Le déclencheur seul écrit le solde : un mouvement posé sans le service le fait
    # passer sous zéro, et la base ne le refuse plus.
    operation = Operation.objects.create(
        nature=Nature.CORRECTION,
        site=magasin,
        auteur=chef,
        date_reelle=timezone.now(),
        motif="casse",
        cle=uuid.uuid4(),
    )
    Mouvement.objects.create(
        operation=operation,
        site=magasin,
        article=riz,
        quantite=D("-3"),
        date_reelle=operation.date_reelle,
    )
    assert solde(magasin, riz) == D("-2")


# Concurrence (deux connexions) : le verrou du solde reste, le refus non


concurrence = pytest.mark.django_db(transaction=True)


@concurrence
def test_deux_livraisons_simultanees_au_dela_du_stock_laissent_des_soldes_justes(
    chef, moussa, client_awa, magasin, riz, mil
):
    """Deux commandes, le même article, 5 en stock : chacune livre 4. La seconde attend le
    solde que la première tient, puis passe : −3, la somme des mouvements, aucun perdu."""
    entree(chef, magasin, riz, "5")
    entree(chef, magasin, mil, "1")
    premiere = commander(moussa, client_awa, magasin, (riz, "4"), (mil, "2"))
    seconde = commander(moussa, client_awa, magasin, (riz, "4"))
    autre = Fil(lambda: livraison(moussa, seconde, (riz, "4")))

    with transaction.atomic():
        livraison(moussa, premiere, (riz, "4"), (mil, "2"))
        assert autre.bloque(insertion="stock_solde")

    fini = autre.fin()
    assert fini.erreur is None and not fini.resultat.deja_enregistree
    assert solde(magasin, riz) == D("-3") == somme_des_mouvements(magasin, riz)
    assert solde(magasin, mil) == D("-1") == somme_des_mouvements(magasin, mil)
    assert Operation.objects.filter(nature=Nature.LIVRAISON).count() == 2
    assert soldes_negatifs() == 2
