"""Test global de bout en bout : un scénario complet joué par les vrais gestes.

Mise en place : deux magasins (M1, M2), un dépôt D1 rattaché à M1, deux articles,
un client (référentiels par l'ORM : aucun service n'existe pour eux) ; utilisateurs
mis dans les groupes par `initialiser_groupes`, avec leurs sites autorisés :
- le chef (groupe Chef, pas superutilisateur : tous les sites par le droit) ;
- awa (Gestionnaire de magasin, M1), binta (Gestionnaire de magasin, M2) ;
- dia (Gestionnaire de dépôt, D1).

Enchaînement (jours de novembre 2026, heures de Bamako ; chaque geste est daté
`moment` et jugé avec `maintenant=moment`, comme saisi le jour même : aucun droit
d'antidater n'entre en jeu ; `date_saisie`, posée par la base, reste l'heure réelle) :
- J1 : stocks initiaux des trois sites (chef), entrée sur M1 (awa), commande sur
  M1 puis changement de quantité (awa), première livraison partielle (awa) ;
- J2 : seconde livraison partielle (awa) ; annulation du mil restant (rupture, par le
  chef, seul à annuler : H59), la commande reste ouverte sur 10 riz ; seconde commande
  annulée en entier par le chef, soldée ;
- J2 encore : livraison des 10 riz restants (commande soldée) ; reprise pour erreur de
  3 riz sur cette livraison, datée du même jour (T117 : le reste rouvre, la commande
  n'est plus soldée) ; relivraison des 3 riz (soldée de nouveau) ; retour client de
  2 riz sur la première livraison (la commande reste soldée, à la même date) ;
- J2 : envoi D1 -> M1 (dia) et envoi M1 -> M2 (awa) : deux transits ouverts le soir ;
- J3 : réception complète par M1 (awa), réception partielle par M2 avec écart et
  motif (binta) ;
- J4 : correction sur M1 (chef).
Chaque valeur attendue est écrite à la main, avec son calcul en commentaire.
"""

import copy
import hashlib
import io
import uuid
from datetime import date, datetime
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.db import transaction

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.models import Annulation, Commande, LigneCommande, Livraison, Retour
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, changer_quantite, creer_commande, restes_a_livrer
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.dates import FUSEAU
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.requetes import fiche_article, stock_a_date, stock_present, stock_total, transit
from stock.stock_initial import importer_stock_initial
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db

J1, J2, J3, J4 = date(2026, 11, 2), date(2026, 11, 3), date(2026, 11, 4), date(2026, 11, 5)


def a(jour, heure, minute=0):
    return datetime(jour.year, jour.month, jour.day, heure, minute, tzinfo=FUSEAU)


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` sans écart à la fin de chaque test (ADR 0004, T55)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


# Mise en place


def membre(django_user_model, nom, groupe, *sites):
    utilisateur = django_user_model.objects.create_user(nom, password="essai-local")
    utilisateur.groups.add(Group.objects.get(name=groupe))
    for site in sites:
        SiteAutorise.objects.create(utilisateur=utilisateur, site=site)
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


def construire_monde():
    django_user_model = get_user_model()
    call_command("initialiser_groupes", stdout=io.StringIO())
    m1 = Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)
    m2 = Site.objects.create(code="M2", nom="Magasin de Lafiabougou", nature=Site.Nature.MAGASIN)
    d1 = Site.objects.create(
        code="D1", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=m1
    )
    return SimpleNamespace(
        m1=m1,
        m2=m2,
        d1=d1,
        riz=Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite="sac"),
        mil=Article.objects.create(code="MIL", nom="Mil 100 kg", unite="sac"),
        client=Client.objects.create(nom="Boutique Keita", telephone="70000000", quartier="Bozola"),
        chef=membre(django_user_model, "chef", "Chef"),
        awa=membre(django_user_model, "awa", "Gestionnaire de magasin", m1),
        binta=membre(django_user_model, "binta", "Gestionnaire de magasin", m2),
        dia=membre(django_user_model, "dia", "Gestionnaire de dépôt", d1),
    )


# Les gestes, chacun par son vrai service


def lignes(*paires):
    return [(article.pk, quantite) for article, quantite in paires]


def initial(utilisateur, site, moment, *paires):
    return importer_stock_initial(
        utilisateur,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=lignes(*paires),
        nom_fichier=f"ouverture-{site.code}.xlsx",
        # Une empreinte par site : le même fichier sur deux sites est refusé (H61).
        empreinte=hashlib.sha256(site.code.encode()).hexdigest(),
        maintenant=moment,
    ).operation


def entree(utilisateur, site, moment, *paires, reference=""):
    return saisir_entree(
        utilisateur,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=lignes(*paires),
        reference=reference,
        maintenant=moment,
    ).operation


def commander(utilisateur, client, magasin, moment, *paires):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article.pk, quantite) for article, quantite in paires],
        maintenant=moment,
    ).commande


def livraison(utilisateur, commande, site, moment, *paires):
    return livrer(
        utilisateur,
        commande,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=lignes(*paires),
        maintenant=moment,
    ).livraison


def annuler(utilisateur, commande, moment, cause, motif, **choix):
    """`choix` : `lignes=[...]` ou `toute_la_commande=True` (T106)."""
    return annuler_non_livre(
        utilisateur,
        commande,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause=cause,
        motif=motif,
        maintenant=moment,
        **choix,
    ).annulation


def retour(utilisateur, livraison, site, moment, cause, motif, *paires):
    return recevoir_retour(
        utilisateur,
        livraison,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause=cause,
        motif=motif,
        lignes=lignes(*paires),
        maintenant=moment,
    ).retour


def etat(commande):
    """(restes à livrer, soldée le) de la commande, relue en base."""
    commande = Commande.objects.get(pk=commande.pk)
    return restes_a_livrer(commande), commande.soldee_le


def envoyer(utilisateur, origine, destination, moment, *paires):
    return envoyer_transfert(
        utilisateur,
        site=origine,
        site_destination=destination,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=lignes(*paires),
        maintenant=moment,
    ).operation


def recevoir(utilisateur, envoi, site, moment, *paires, motif=""):
    return recevoir_transfert(
        utilisateur,
        transfert=envoi.pk,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=lignes(*paires),
        motif=motif,
        maintenant=moment,
    ).operation


def corriger(utilisateur, site, moment, *paires, motif):
    return corriger_stock(
        utilisateur,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=lignes(*paires),
        motif=motif,
        maintenant=moment,
    ).operation


# Le scénario


@pytest.fixture(scope="module")
def scenario_du_module(django_db_setup, django_db_blocker):
    """Le scénario joué une fois pour tout le module (T123), comme `setUpTestData` de Django :
    dans une transaction annulée à la fin du module. Chaque test tourne dans son point de
    sauvegarde (`db`), annulé à sa fin : ce qu'un test écrit ne se voit pas dans les autres.
    """
    with django_db_blocker.unblock(), transaction.atomic():
        yield jouer_scenario(construire_monde())
        transaction.set_rollback(True)


@pytest.fixture
def scenario(scenario_du_module, db):
    """Une copie des objets du scénario par test : un test qui les modifie en mémoire ne
    change pas ceux des autres."""
    return copy.deepcopy(scenario_du_module)


def jouer_scenario(w):
    # J1 : ouverture des sites, entrée, commande.
    initial(w.chef, w.m1, a(J1, 8), (w.riz, "100"), (w.mil, "40"))
    initial(w.chef, w.m2, a(J1, 8), (w.riz, "30"))
    initial(w.chef, w.d1, a(J1, 8), (w.riz, "200"), (w.mil, "60"))
    entree(w.awa, w.m1, a(J1, 10), (w.riz, "20"), (w.mil, "10"), reference="BL 17")
    w.commande = commander(w.awa, w.client, w.m1, a(J1, 15), (w.riz, "30"), (w.mil, "5"))
    changer_quantite(w.awa, w.commande, article=w.riz.pk, quantite="25")

    # Livraisons partielles (M-7) : 10 riz et 2 mil le J1, 5 riz le J2 ; reste 10 riz, 3 mil.
    # Gardées dans le scénario : un retour (M-9) se rattache à une livraison.
    w.livraisons = [
        livraison(w.awa, w.commande, w.m1, a(J1, 17), (w.riz, "10"), (w.mil, "2")),
        livraison(w.awa, w.commande, w.m1, a(J2, 8), (w.riz, "5")),
    ]
    # Annulation du non-livré (M-8), aucun mouvement : le chef, seul à avoir le droit
    # (H59), annule les 3 mil restants (rupture) ; le reste de 10 riz demeure ouvert.
    w.annulations = [
        annuler(w.chef, w.commande, a(J2, 8, 30), "rupture", "plus de mil chez le grossiste",
                lignes=lignes((w.mil, "3"))),
    ]  # fmt: skip
    # Une seconde commande, sans livraison, annulée en entier par le client : soldée.
    w.commande_annulee = commander(w.awa, w.client, w.m1, a(J2, 8, 40), (w.riz, "8"), (w.mil, "4"))
    w.annulations.append(
        annuler(w.chef, w.commande_annulee, a(J2, 8, 45), "client", "le client renonce",
                toute_la_commande=True)
    )  # fmt: skip
    # Retours (M-9), chacun rattaché à une livraison et remis en stock de M1. L'état de la
    # commande est relevé après chaque geste.
    w.etats = []
    # Livraison des 10 riz restants : reste nul, commande soldée.
    w.livraisons.append(livraison(w.awa, w.commande, w.m1, a(J2, 8, 52), (w.riz, "10")))
    w.etats.append(etat(w.commande))
    # Reprise pour erreur sur cette livraison, le même jour (T117) : saisie pour 10,
    # 7 remis ; les 3 reviennent en stock, le reste rouvre, la commande n'est plus soldée.
    w.retours = [
        retour(w.awa, w.livraisons[2], w.m1, a(J2, 8, 55), "erreur_saisie",
               "saisi 10, remis 7", (w.riz, "3")),
    ]  # fmt: skip
    w.etats.append(etat(w.commande))
    # Relivraison des 3 riz rouverts : soldée de nouveau.
    w.livraisons.append(livraison(w.awa, w.commande, w.m1, a(J2, 8, 58), (w.riz, "3")))
    w.etats.append(etat(w.commande))
    # Retour client de 2 riz sur la première livraison, après le re-solde : stock +2 ; ni
    # le reste ni `soldee_le` ne changent (un retour client n'entre pas dans la date, T117).
    w.retours.append(
        retour(w.awa, w.livraisons[0], w.m1, a(J2, 8, 59), "client", "deux sacs abîmés",
               (w.riz, "2"))
    )  # fmt: skip
    w.etats.append(etat(w.commande))

    # J2 : deux envois, deux transits ouverts le soir.
    w.envoi_depot = envoyer(w.dia, w.d1, w.m1, a(J2, 9), (w.riz, "50"))
    w.envoi_m1 = envoyer(w.awa, w.m1, w.m2, a(J2, 11), (w.riz, "40"), (w.mil, "10"))

    # J3 : réception complète par M1, réception partielle par M2 (écart de 3 riz).
    recevoir(w.awa, w.envoi_depot, w.m1, a(J3, 9), (w.riz, "50"))
    recevoir(
        w.binta, w.envoi_m1, w.m2, a(J3, 10), (w.riz, "37"), (w.mil, "10"),
        motif="trois sacs déchirés",
    )  # fmt: skip

    # J4 : correction par le chef.
    corriger(w.chef, w.m1, a(J4, 9), (w.mil, "-2"), motif="deux sacs percés")
    return w


def par_site(lignes_stock):
    return {(x.site_id, x.article_id): (x.disponible, x.transit, x.total) for x in lignes_stock}


def par_article(lignes_stock):
    return {x.article_id: (x.disponible, x.transit, x.total) for x in lignes_stock}


# Stock à une date (quatre dates, calcul à la main)


def test_stock_a_quatre_dates(scenario):
    w = scenario
    m1, m2, d1, r, mi = w.m1.pk, w.m2.pk, w.d1.pk, w.riz.pk, w.mil.pk
    # Fin de J1 : M1 riz 100 + 20 - 10 (livré) = 110, mil 40 + 10 - 2 (livré) = 48 ;
    # M2 riz 30 ; D1 riz 200, mil 60.
    assert par_site(stock_a_date(w.chef, J1)) == {
        (m1, r): (D(110), D(0), D(110)),
        (m1, mi): (D(48), D(0), D(48)),
        (m2, r): (D(30), D(0), D(30)),
        (d1, r): (D(200), D(0), D(200)),
        (d1, mi): (D(60), D(0), D(60)),
    }
    # Fin de J2 : D1 riz 200 - 50 = 150 (50 en transit vers M1) ; M1 riz 110 - 5 (livré)
    # + 2 (retour client) - 10 (livré) + 3 (reprise) - 3 (relivré) - 40 (envoyé) = 57,
    # mil 48 - 10 = 38 ; M2 reçoit en transit riz 40 et mil 10.
    assert par_site(stock_a_date(w.chef, J2)) == {
        (m1, r): (D(57), D(50), D(107)),
        (m1, mi): (D(38), D(0), D(38)),
        (m2, r): (D(30), D(40), D(70)),
        (m2, mi): (D(0), D(10), D(10)),
        (d1, r): (D(150), D(0), D(150)),
        (d1, mi): (D(60), D(0), D(60)),
    }
    # Fin de J3 : M1 riz 57 + 50 = 107 ; M2 riz 30 + 37 = 67, mil 0 + 10 = 10 ; transit soldé.
    assert par_site(stock_a_date(w.chef, J3)) == {
        (m1, r): (D(107), D(0), D(107)),
        (m1, mi): (D(38), D(0), D(38)),
        (m2, r): (D(67), D(0), D(67)),
        (m2, mi): (D(10), D(0), D(10)),
        (d1, r): (D(150), D(0), D(150)),
        (d1, mi): (D(60), D(0), D(60)),
    }
    # Fin de J4 : M1 mil 38 - 2 = 36 ; le reste ne bouge pas.
    assert par_site(stock_a_date(w.chef, J4)) == {
        (m1, r): (D(107), D(0), D(107)),
        (m1, mi): (D(36), D(0), D(36)),
        (m2, r): (D(67), D(0), D(67)),
        (m2, mi): (D(10), D(0), D(10)),
        (d1, r): (D(150), D(0), D(150)),
        (d1, mi): (D(60), D(0), D(60)),
    }


def test_stock_present_egal_au_stock_du_dernier_jour(scenario):
    w = scenario
    presents = {(x.site_id, x.article_id): x.disponible for x in stock_present(w.chef)}
    a_date = {(x.site_id, x.article_id): x.disponible for x in stock_a_date(w.chef, J4)}
    assert presents == a_date


# Stock total avec le transit


def test_stock_total_compte_les_deux_transits_puis_perd_l_ecart(scenario):
    w = scenario
    r, mi = w.riz.pk, w.mil.pk
    # J1 : riz 110 + 30 + 200 = 340 ; mil 48 + 60 = 108 (livrés : 10 riz, 2 mil).
    assert par_article(stock_total(w.chef, J1)) == {
        r: (D(340), D(0), D(340)),
        mi: (D(108), D(0), D(108)),
    }
    # J2 : livrés 5 + 10 + 3, revenus 2 + 3 : 340 - 18 + 5 = 327 ; riz disponible
    # 57 + 30 + 150 = 237, transit 50 + 40 = 90 ; mil disponible 38 + 60 = 98, transit 10.
    assert par_article(stock_total(w.chef, J2)) == {
        r: (D(237), D(90), D(327)),
        mi: (D(98), D(10), D(108)),
    }
    # J3 : l'écart de 3 riz quitte le total, et lui seul : 327 - 3 = 324 ; mil 108.
    assert par_article(stock_total(w.chef, J3)) == {
        r: (D(324), D(0), D(324)),
        mi: (D(108), D(0), D(108)),
    }
    # J4 : la correction sort 2 mil : 108 - 2 = 106 ; riz 107 + 67 + 150 = 324.
    assert par_article(stock_total(w.chef, J4)) == {
        r: (D(324), D(0), D(324)),
        mi: (D(106), D(0), D(106)),
    }


def test_transit_par_site(scenario):
    w = scenario
    assert par_site(transit(w.chef, J2)) == {
        (w.m1.pk, w.riz.pk): (D(0), D(50), D(50)),
        (w.m2.pk, w.riz.pk): (D(0), D(40), D(40)),
        (w.m2.pk, w.mil.pk): (D(0), D(10), D(10)),
    }
    assert transit(w.chef, J3) == []
    assert transit(w.chef) == []


# Fiche article


def test_fiche_du_riz_sur_m1(scenario):
    w = scenario
    fiche = fiche_article(w.awa, w.riz, w.m1)
    # Périmètre : M1, et M2 pour l'envoi de M1 et sa réception (ADR 0009) ; jamais D1.
    assert {x.site_id for x in fiche} == {w.m1.pk, w.m2.pk}
    sur_m1 = [
        (x.nature, x.quantite, x.en_transit, x.stock_apres, x.auteur)
        for x in fiche
        if x.site_id == w.m1.pk
    ]
    assert sur_m1 == [
        (Nature.STOCK_INITIAL, D(100), False, D(100), "chef"),
        (Nature.ENTREE, D(20), False, D(120), "awa"),
        (Nature.LIVRAISON, D(-10), False, D(110), "awa"),
        (Nature.LIVRAISON, D(-5), False, D(105), "awa"),
        (Nature.LIVRAISON, D(-10), False, D(95), "awa"),
        (Nature.RETOUR, D(3), False, D(98), "awa"),  # reprise pour erreur
        (Nature.LIVRAISON, D(-3), False, D(95), "awa"),  # relivraison
        (Nature.RETOUR, D(2), False, D(97), "awa"),  # retour client
        (Nature.ENVOI, D(50), True, D(97), "dia"),  # transit venu de D1 : hors disponible
        (Nature.ENVOI, D(-40), False, D(57), "awa"),  # envoi de M1 vers M2
        (Nature.RECEPTION, D(-50), True, D(57), "awa"),
        (Nature.RECEPTION, D(50), False, D(107), "awa"),
    ]
    assert [x.motif for x in fiche if x.nature == Nature.RETOUR] == [
        "saisi 10, remis 7",
        "deux sacs abîmés",
    ]
    assert [x.reference for x in fiche if x.nature == Nature.ENTREE] == ["BL 17"]
    # L'origine lit aussi son envoi vers M2 et la réception qui le solde, sans stock après
    # (ADR 0009) : transit +40, puis -40 et +37 reçus, motif compris.
    ailleurs = [
        (x.nature, x.quantite, x.stock_apres, x.auteur) for x in fiche if x.site_id == w.m2.pk
    ]
    assert ailleurs == [
        (Nature.ENVOI, D(40), None, "awa"),
        (Nature.RECEPTION, D(-40), None, "binta"),
        (Nature.RECEPTION, D(37), None, "binta"),
    ]
    assert {x.motif for x in fiche if x.nature == Nature.RECEPTION and x.site_id == w.m2.pk} == {
        "trois sacs déchirés"
    }


def test_fiche_du_mil_garde_le_motif_et_l_auteur_de_la_correction(scenario):
    w = scenario
    derniere = fiche_article(w.awa, w.mil, w.m1)[-1]
    assert (derniere.nature, derniere.quantite, derniere.stock_apres) == (
        Nature.CORRECTION,
        D(-2),
        D(36),
    )
    assert (derniere.motif, derniere.auteur) == ("deux sacs percés", "chef")


def test_fiche_du_riz_sur_d1(scenario):
    w = scenario
    # D1 lit son envoi vers M1 et la réception qui le solde, sans stock après ; rien du
    # transfert M1 -> M2.
    assert [
        (x.site_id, x.nature, x.quantite, x.en_transit, x.stock_apres, x.auteur)
        for x in fiche_article(w.dia, w.riz, w.d1)
    ] == [
        (w.d1.pk, Nature.STOCK_INITIAL, D(200), False, D(200), "chef"),
        (w.d1.pk, Nature.ENVOI, D(-50), False, D(150), "dia"),
        (w.m1.pk, Nature.ENVOI, D(50), True, None, "dia"),
        (w.m1.pk, Nature.RECEPTION, D(-50), True, None, "awa"),
        (w.m1.pk, Nature.RECEPTION, D(50), False, None, "awa"),
    ]


def test_stock_apres_jamais_negatif_et_derniere_ligne_egale_au_solde(scenario):
    w = scenario
    for article in (w.riz, w.mil):
        fiche = fiche_article(w.chef, article)
        for site in (w.m1, w.m2, w.d1):
            du_site = [x.stock_apres for x in fiche if x.site_id == site.pk]
            assert du_site and all(q is not None and q >= 0 for q in du_site)
            solde = Solde.objects.get(site=site, article=article).quantite
            assert du_site[-1] == solde


# Commande


def test_reste_a_livrer_au_fil_des_livraisons_annulation_et_retours(scenario):
    w = scenario
    r, mi = w.riz.pk, w.mil.pk
    # Commandé 25 riz (30 changé en 25) et 5 mil ; livré 10 + 5 riz et 2 mil ; annulé
    # 3 mil : riz 25 - 15 = 10, mil 5 - 2 - 3 = 0. Puis, état après chaque geste de M-9 :
    assert w.etats == [
        ({r: D(0), mi: D(0)}, a(J2, 8, 52)),  # 10 livrés : soldée à la date de la livraison
        ({r: D(3), mi: D(0)}, None),  # reprise de 3 : le reste rouvre, plus soldée (B12)
        ({r: D(0), mi: D(0)}, a(J2, 8, 58)),  # relivraison : soldée de nouveau
        # Retour client à 8 h 59 : reste et date de solde inchangés (T117).
        ({r: D(0), mi: D(0)}, a(J2, 8, 58)),
    ]
    commande = Commande.objects.get(pk=w.commande.pk)
    # Figée à la première livraison (heure passée en `maintenant`, T101), jamais défigée.
    assert commande.figee_le == a(J1, 17)
    assert commande.soldee_le == a(J2, 8, 58)
    livraisons = Livraison.objects.filter(commande=w.commande).order_by("operation__date_reelle")
    assert list(livraisons) == w.livraisons
    assert [x.operation.date_reelle for x in livraisons] == [
        a(J1, 17),
        a(J2, 8),
        a(J2, 8, 52),
        a(J2, 8, 58),
    ]
    assert all(x.operation.auteur_id == w.awa.pk for x in livraisons)


def test_les_retours_sont_rattaches_a_leur_livraison(scenario):
    w = scenario
    retours = Retour.objects.order_by("operation__date_reelle")
    assert list(retours) == w.retours
    assert [(x.livraison_id, x.cause, x.operation.nature) for x in retours] == [
        (w.livraisons[2].pk, "erreur_saisie", Nature.RETOUR),
        (w.livraisons[0].pk, "client", Nature.RETOUR),
    ]
    # Remis en stock du magasin qui a livré : +3 puis +2 riz sur M1.
    assert [
        (m.site_id, m.article_id, m.quantite)
        for m in Mouvement.objects.filter(operation__nature=Nature.RETOUR).order_by("id")
    ] == [(w.m1.pk, w.riz.pk, D(3)), (w.m1.pk, w.riz.pk, D(2))]
    # Livraison de 10 qui a déjà 3 retournés : 7 retournables, un retour de 8 est refusé.
    refuse(RefusMetier, retour, w.awa, w.livraisons[2], w.m1, a(J4, 11), "client",
           "essai", (w.riz, "8"))  # fmt: skip
    # Un retour rentre au magasin qui a livré (H32) : le chef ne l'enregistre pas sur M2.
    refus = refuse(RefusMetier, retour, w.chef, w.livraisons[0], w.m2, a(J4, 11), "client",
                   "essai", (w.riz, "1"))  # fmt: skip
    assert refus.details["magasin_id"] == w.m1.pk


def test_la_commande_annulee_en_entier_est_soldee(scenario):
    w = scenario
    commande = Commande.objects.get(pk=w.commande_annulee.pk)
    assert restes_a_livrer(commande) == {w.riz.pk: D(0), w.mil.pk: D(0)}
    # Figée et soldée par l'annulation (ADR 0008, T107) : date de l'annulation.
    assert commande.figee_le == a(J2, 8, 45)
    assert commande.soldee_le == a(J2, 8, 45)
    # Plus rien à annuler : refusé, rien d'écrit.
    refus = refuse(RefusMetier, annuler, w.chef, commande, a(J4, 11), "client", "encore",
                   toute_la_commande=True)  # fmt: skip
    assert refus.message == "Rien à annuler : la commande n'a plus de reste à livrer."


def test_l_annulation_n_ecrit_aucun_mouvement(scenario):
    w = scenario
    annulations = Annulation.objects.order_by("operation__date_reelle")
    assert list(annulations) == w.annulations
    assert [(x.cause, x.operation.nature, x.operation.motif) for x in annulations] == [
        ("rupture", Nature.ANNULATION, "plus de mil chez le grossiste"),
        ("client", Nature.ANNULATION, "le client renonce"),
    ]
    assert not Mouvement.objects.filter(operation__nature=Nature.ANNULATION).exists()
    for article in (w.riz, w.mil):
        assert Nature.ANNULATION not in {x.nature for x in fiche_article(w.chef, article)}
    # Fiche du mil sur M1 : 40, +10 = 50, livré -2 = 48, envoyé -10 = 38, corrigé -2 = 36 ;
    # les 3 mil annulés n'y sont pas (les stocks à quatre dates ne bougent pas non plus).
    assert [
        (x.nature, x.stock_apres) for x in fiche_article(w.awa, w.mil, w.m1) if x.site_id == w.m1.pk
    ] == [
        (Nature.STOCK_INITIAL, D(40)),
        (Nature.ENTREE, D(50)),
        (Nature.LIVRAISON, D(48)),
        (Nature.ENVOI, D(38)),
        (Nature.CORRECTION, D(36)),
    ]


# Droits et périmètre, par les groupes de `initialiser_groupes`


def ecrits():
    return (
        Operation.objects.count(),
        Mouvement.objects.count(),
        Commande.objects.count(),
        LigneCommande.objects.count(),
        Livraison.objects.count(),
        Annulation.objects.count(),
        Retour.objects.count(),
    )


def refuse(erreur, geste, *args, **kwargs):
    """Le geste lève `erreur` et n'écrit rien : opérations, mouvements, commandes."""
    avant = ecrits()
    with pytest.raises(erreur) as refus:
        geste(*args, **kwargs)
    assert ecrits() == avant
    return refus.value


def test_le_chef_vient_du_groupe_et_peut_corriger(scenario):
    w = scenario
    assert not w.chef.is_superuser
    operation = corriger(w.chef, w.d1, a(J4, 10), (w.riz, "-1"), motif="sac mouillé")
    assert operation.nature == Nature.CORRECTION and operation.auteur_id == w.chef.pk
    # D1 : riz 150 - 1 = 149.
    assert Solde.objects.get(site=w.d1, article=w.riz).quantite == D(149)
    assert par_site(stock_a_date(w.chef, J4, sites=[w.d1.pk]))[(w.d1.pk, w.riz.pk)] == (
        D(149),
        D(0),
        D(149),
    )


def test_un_gestionnaire_n_ecrit_pas_sur_l_autre_magasin(scenario):
    w = scenario
    moment = a(J4, 11)
    refuse(SiteNonAutorise, entree, w.awa, w.m2, moment, (w.riz, "1"))
    refuse(SiteNonAutorise, commander, w.awa, w.client, w.m2, moment, (w.riz, "1"))
    refuse(SiteNonAutorise, envoyer, w.awa, w.m2, w.m1, moment, (w.riz, "1"))
    refuse(SiteNonAutorise, envoyer, w.binta, w.m1, w.m2, moment, (w.riz, "1"))
    # Commande de M1 : binta (M2) ne la livre pas (périmètre).
    refuse(SiteNonAutorise, livraison, w.binta, w.commande, w.m1, moment, (w.riz, "1"))
    # Le chef a tous les sites, mais une livraison part du magasin de la commande ou de
    # ses dépôts, jamais d'un autre magasin (ADR 0015). La commande est soldée ici :
    # `magasin_id`, posé par le seul contrôle du site de livraison, montre que le refus
    # vient du site et non du reste nul.
    refus = refuse(RefusMetier, livraison, w.chef, w.commande, w.m2, moment, (w.riz, "1"))
    assert refus.details["magasin_id"] == w.m1.pk
    refuse(SiteNonAutorise, retour, w.binta, w.livraisons[0], w.m2, moment, "client",
           "essai", (w.riz, "1"))  # fmt: skip


def test_les_gestes_sans_le_droit_du_groupe_sont_refuses(scenario):
    w = scenario
    moment = a(J4, 11)
    refus = refuse(RefusMetier, corriger, w.awa, w.m1, moment, (w.riz, "-1"), motif="essai")
    assert refus.details["droit"] == "stock.corriger_stock"
    refus = refuse(RefusMetier, initial, w.awa, w.m1, moment, (w.riz, "1"))
    assert refus.details["droit"] == "stock.importer_stock_initial"
    refus = refuse(RefusMetier, commander, w.dia, w.client, w.m1, moment, (w.riz, "1"))
    assert refus.details["droit"] == "commandes.saisir_commande"
    refus = refuse(RefusMetier, livraison, w.dia, w.commande, w.d1, moment, (w.riz, "1"))
    assert refus.details["droit"] == "commandes.livrer"
    # Annuler le non-livré est au chef seul (H59) : ni le dépôt ni le magasin.
    for gestionnaire in (w.dia, w.awa):
        refus = refuse(RefusMetier, annuler, gestionnaire, w.commande, moment, "rupture",
                       "essai", lignes=lignes((w.riz, "1")))  # fmt: skip
        assert refus.details["droit"] == "commandes.annuler_non_livre"
    refus = refuse(RefusMetier, retour, w.dia, w.livraisons[0], w.d1, moment, "client",
                   "essai", (w.riz, "1"))  # fmt: skip
    assert refus.details["droit"] == "commandes.recevoir_retour"


def test_un_magasin_ne_lit_que_son_site(scenario):
    w = scenario
    assert {x.site_id for x in stock_a_date(w.awa, J4)} == {w.m1.pk}
    with pytest.raises(SiteNonAutorise):
        fiche_article(w.awa, w.riz, w.m2)


def test_le_depot_ne_lit_ni_la_fiche_ni_les_quantites_d_un_magasin(scenario):
    w = scenario
    with pytest.raises(SiteNonAutorise):
        fiche_article(w.dia, w.riz, w.m1)
    with pytest.raises(SiteNonAutorise):
        stock_a_date(w.dia, J4, sites=[w.m1.pk])
    assert {x.site_id for x in stock_a_date(w.dia, J4)} == {w.d1.pk}
    # Son total ne compte que D1 : riz 200 - 50 = 150, mil 60.
    assert par_article(stock_total(w.dia, J4)) == {
        w.riz.pk: (D(150), D(0), D(150)),
        w.mil.pk: (D(60), D(0), D(60)),
    }
    assert fiche_article(w.dia, w.riz, w.d1)[-1].stock_apres is None  # réception lue par M1


def test_avec_voir_stock_tous_sites_le_depot_lit_les_quantites_pas_la_fiche(scenario):
    """T115 : droit donné à part à dia ; le groupe Gestionnaire de dépôt ne l'a pas."""
    w = scenario
    w.dia.user_permissions.add(
        Permission.objects.get(content_type__app_label="comptes", codename="voir_stock_tous_sites")
    )
    dia = type(w.dia).objects.get(pk=w.dia.pk)
    for jour in (J1, J2, J3, J4):
        assert par_site(stock_a_date(dia, jour)) == par_site(stock_a_date(w.chef, jour))
        assert par_article(stock_total(dia, jour)) == par_article(stock_total(w.chef, jour))
    assert par_site(stock_a_date(dia, J4, sites=[w.m1.pk])) == par_site(
        stock_a_date(w.chef, J4, sites=[w.m1.pk])
    )
    with pytest.raises(SiteNonAutorise):
        fiche_article(dia, w.riz, w.m1)
    # Lire les quantités n'ouvre pas l'écriture : pas d'entrée sur M1.
    refuse(SiteNonAutorise, entree, dia, w.m1, a(J4, 11), (w.riz, "1"))
