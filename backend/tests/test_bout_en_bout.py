"""Test global de bout en bout : un scénario complet joué par les vrais gestes.

Mise en place : deux magasins (M1, M2), un dépôt D1 rattaché à M1 (sites par l'ORM :
aucun import ni service ne les crée) ; articles, clients et stocks initiaux des trois
sites par les routes d'import, comme l'écran, avec des `.xlsx` faits en mémoire ;
utilisateurs mis dans les groupes par `initialiser_groupes`, avec leurs sites autorisés :
- le chef (groupe Chef, pas superutilisateur : tous les sites par le droit) ;
- awa (Gestionnaire de magasin, M1), binta (Gestionnaire de magasin, M2) ;
- dia (Gestionnaire d'entrepôt, D1).

Enchaînement (jours de novembre 2026, heures de Bamako ; chaque geste est daté
`moment` et jugé avec `maintenant=moment`, comme saisi le jour même : aucun droit
d'antidater n'entre en jeu ; `date_saisie`, posée par la base, reste l'heure réelle) :
- J1 : imports des articles, des clients (7 h) et des stocks initiaux (8 h) par le chef,
  entrée sur M1 (awa), commande sur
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
- J3 après-midi, par le compte d'awa (ADR 0015, 0022) : seconde commande de M1, créée par le
  service (l'API ne saisit pas encore le site des lignes, A-19) : riz 110 à M1 et 60 à D1,
  mil 30 à M1 et 65 à D1 ; emplacements lus par l'API, un geste refusé faute de stock sur
  M1 et sur D1, puis un geste qui la sert depuis le site de chaque ligne (une `Livraison`
  par site) ; elle reste ouverte (riz 10 à M1, mil 25 à D1) ;
- J4 : retour client de 5 riz sur la livraison de D1, remis à D1 (awa, API, ADR 0016) ;
  correction sur M1 (chef).
Gestes anciens par leurs services ; gestes neufs (imports, livraison depuis plusieurs
sites, retour au dépôt) par l'API, horloge des routes figée à l'heure du geste (T390).
Chaque valeur attendue est écrite à la main, avec son calcul en commentaire.
"""

import copy
import hashlib
import io
import json
import uuid
from datetime import date, datetime
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import transaction
from django.db.models import Count, Sum
from django.test import Client as Navigateur
from django.test import override_settings
from openpyxl import Workbook
from restes import restes_par_article

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.models import Annulation, Commande, LigneCommande, Livraison, Retour
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, changer_quantite, creer_commande
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.dates import FUSEAU
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site, Unite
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
        chef=membre(django_user_model, "chef", "Chef"),
        awa=membre(django_user_model, "awa", "Gestionnaire de magasin", m1),
        binta=membre(django_user_model, "binta", "Gestionnaire de magasin", m2),
        dia=membre(django_user_model, "dia", "Gestionnaire d'entrepôt", d1),
    )


# Par l'API, comme l'écran. Les routes datent un geste sans date par `config.horloge` :
# cette horloge, et elle seule, est figée à l'heure du geste (T390).

HORLOGE = SimpleNamespace(now=None)


def a_l_heure(moment):
    HORLOGE.now = lambda: moment


def navigateur(utilisateur):
    n = Navigateur()
    n.force_login(utilisateur)
    return n


def poster(nav, chemin, donnees, moment):
    a_l_heure(moment)
    return nav.post(
        f"/api{chemin}",
        json.dumps(donnees),
        content_type="application/json",
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )


def deposer(nav, chemin, nom, contenu, moment):
    """Envoi d'un fichier en `multipart/form-data`, champ `fichier` (avec une clé, que
    seule la validation du stock initial lit)."""
    a_l_heure(moment)
    return nav.post(
        f"/api{chemin}",
        {"fichier": SimpleUploadedFile(nom, contenu)},
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )


def lire(nav, chemin, moment=None):
    if moment is not None:
        a_l_heure(moment)
    return nav.get(f"/api{chemin}")


def classeur(en_tete, *rangees) -> bytes:
    livre = Workbook()
    feuille = livre.active
    feuille.append(list(en_tete))
    for rangee in rangees:
        feuille.append(list(rangee))
    tampon = io.BytesIO()
    livre.save(tampon)
    return tampon.getvalue()


def ok(reponse, statut):
    """Le statut attendu, sinon le corps de la réponse dans le message d'échec."""
    assert reponse.status_code == statut, reponse.content.decode()
    return reponse.json()


def envoi(site, *paires):
    return {
        "site": site.pk,
        "lignes": [{"article": article.pk, "quantite": q} for article, q in paires],
    }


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
    return restes_par_article(commande), commande.soldee_le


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
def scenario_du_module(django_db_setup, django_db_blocker, tmp_path_factory):
    """Le scénario joué une fois pour tout le module (T123), comme `setUpTestData` de Django :
    dans une transaction annulée à la fin du module. Chaque test tourne dans son point de
    sauvegarde (`db`), annulé à sa fin : ce qu'un test écrit ne se voit pas dans les autres.
    Pendant tout le module, l'horloge des routes est `HORLOGE` et les fichiers importés
    sont gardés dans un dossier temporaire.
    """
    with (
        django_db_blocker.unblock(),
        transaction.atomic(),
        override_settings(DOSSIER_IMPORTS=tmp_path_factory.mktemp("imports")),
        pytest.MonkeyPatch.context() as patch,
    ):
        patch.setattr("config.horloge.timezone", HORLOGE)
        yield jouer_scenario(construire_monde())
        transaction.set_rollback(True)


@pytest.fixture
def scenario(scenario_du_module, db):
    """Une copie des objets du scénario par test : un test qui les modifie en mémoire ne
    change pas ceux des autres."""
    return copy.deepcopy(scenario_du_module)


FICHIERS_STOCK_INITIAL = {
    # M1 : une colonne « nom » en plus, ignorée et signalée.
    "M1": classeur(("code", "quantité", "nom"), ("RIZ50", 100, "riz"), ("MIL", 40, "mil")),
    # M2 : la case du mil est vide : vaut zéro, comptée à part, n'écrit rien (H61).
    "M2": classeur(("code", "quantité"), ("RIZ50", 30), ("MIL", None)),
    "D1": classeur(("code", "quantité"), ("RIZ50", 200), ("MIL", 60)),
}


def importer_les_referentiels_et_les_stocks(w):
    """J1 : le chef importe articles et clients à 7 h, le stock initial de chaque site à
    8 h, chaque fois aperçu puis validation, comme l'écran."""
    chef = navigateur(w.chef)
    w.imports = {}
    Unite.objects.create(nom="sac")  # ajoutée dans l'admin avant l'import (M-16)
    fichier = classeur(
        ("code", "nom", "unité"), ("RIZ50", "Riz brisé 50 kg", "sac"), ("MIL", "Mil 100 kg", "sac")
    )
    w.imports["articles"] = (
        ok(deposer(chef, "/imports/articles/apercu", "articles.xlsx", fichier, a(J1, 7)), 200),
        ok(deposer(chef, "/imports/articles", "articles.xlsx", fichier, a(J1, 7)), 201),
    )
    fichier = classeur(
        ("nom", "téléphone", "quartier"),
        ("Boutique Keita", "70000000", "Bozola"),
        ("Quincaillerie Traoré", "76000000", "Badalabougou"),
    )
    w.imports["clients"] = (
        ok(deposer(chef, "/imports/clients/apercu", "clients.xlsx", fichier, a(J1, 7, 5)), 200),
        ok(deposer(chef, "/imports/clients", "clients.xlsx", fichier, a(J1, 7, 5)), 201),
    )
    w.riz = Article.objects.get(code="RIZ50")
    w.mil = Article.objects.get(code="MIL")
    w.client = Client.objects.get(nom="Boutique Keita")
    w.client_sites = Client.objects.get(nom="Quincaillerie Traoré")
    for site in (w.m1, w.m2, w.d1):
        fichier, nom = FICHIERS_STOCK_INITIAL[site.code], f"ouverture-{site.code}.xlsx"
        chemin = f"/imports/stock-initial/{site.pk}"
        w.imports[site.code] = (
            ok(deposer(chef, f"{chemin}/apercu", nom, fichier, a(J1, 8)), 200),
            ok(deposer(chef, chemin, nom, fichier, a(J1, 8)), 201),
        )


def servir_depuis_m1_et_d1(w):
    """J3 après-midi, par le compte d'awa (rattaché à M1 seul, ADR 0015 B1)."""
    awa = navigateur(w.awa)
    # Stock à 14 h : M1 riz 107, mil 38 ; D1 riz 150, mil 60 (voir les stocks à J3).
    # Chaque ligne a son site (ADR 0022) ; l'API ne les saisit pas avant A-19 : par le service.
    w.commande_sites = creer_commande(
        w.awa,
        client=w.client_sites,
        magasin=w.m1,
        date_reelle=a(J3, 14),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(w.riz.pk, "110", site=w.m1.pk),
            LigneDemandee(w.riz.pk, "60", site=w.d1.pk),
            LigneDemandee(w.mil.pk, "30", site=w.m1.pk),
            LigneDemandee(w.mil.pk, "65", site=w.d1.pk),
        ],
        maintenant=a(J3, 14),
    ).commande
    w.emplacements = ok(
        lire(awa, f"/magasins/{w.m1.pk}/emplacements?article={w.riz.pk}&article={w.mil.pk}",
             a(J3, 14, 5)),
        200,
    )  # fmt: skip
    # Refusé : M1 riz 110 (107 disponibles) et D1 mil 65 (60 disponibles), dans le reste.
    avant = ecrits()
    reponse = poster(
        awa,
        f"/commandes/{w.commande_sites.pk}/livraisons/sites",
        {"envois": [envoi(w.m1, (w.riz, "110")), envoi(w.d1, (w.mil, "65"))]},
        a(J3, 14, 10),
    )
    w.refus_deux_sites = (reponse.status_code, reponse.json(), avant, ecrits())
    # Servie en partie, chaque ligne depuis son site : riz 100 + 60, mil 30 + 40.
    w.livraison_sites = ok(
        poster(
            awa,
            f"/commandes/{w.commande_sites.pk}/livraisons/sites",
            {"envois": [envoi(w.m1, (w.riz, "100"), (w.mil, "30")),
                        envoi(w.d1, (w.riz, "60"), (w.mil, "40"))]},
            a(J3, 14, 20),
        ),
        201,
    )["livraisons"]  # fmt: skip
    w.livraison_d1 = Livraison.objects.get(operation__site=w.d1)


def reprendre_au_depot(w):
    """J4 8 h 30 : le client rend 5 riz de la livraison de D1 ; remis à D1 (ADR 0016)."""
    w.retour_depot = ok(
        poster(
            navigateur(w.awa),
            f"/livraisons/{w.livraison_d1.pk}/retours",
            {"site": w.d1.pk, "cause": "client", "motif": "cinq sacs de trop",
             "lignes": [{"article": w.riz.pk, "quantite": "5"}]},
            a(J4, 8, 30),
        ),
        201,
    )  # fmt: skip


def jouer_scenario(w):
    # J1 : ouverture des sites par les imports, entrée, commande.
    importer_les_referentiels_et_les_stocks(w)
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
    # J3 après-midi : une commande de M1 servie depuis M1 et D1 en un geste (API).
    servir_depuis_m1_et_d1(w)

    # J4 : retour au dépôt (API), puis correction par le chef.
    reprendre_au_depot(w)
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
    # Fin de J3 : M1 riz 57 + 50 (reçu) - 100 (livré depuis M1) = 7, mil 38 - 30 = 8 ;
    # M2 riz 30 + 37 = 67, mil 0 + 10 = 10 ; D1 riz 150 - 60 = 90, mil 60 - 40 = 20 (livrés
    # depuis D1) ; transit soldé. Le geste refusé de 14 h 10 n'a rien écrit.
    assert par_site(stock_a_date(w.chef, J3)) == {
        (m1, r): (D(7), D(0), D(7)),
        (m1, mi): (D(8), D(0), D(8)),
        (m2, r): (D(67), D(0), D(67)),
        (m2, mi): (D(10), D(0), D(10)),
        (d1, r): (D(90), D(0), D(90)),
        (d1, mi): (D(20), D(0), D(20)),
    }
    # Fin de J4 : D1 riz 90 + 5 (retour remis à D1) = 95 ; M1 mil 8 - 2 (correction) = 6.
    assert par_site(stock_a_date(w.chef, J4)) == {
        (m1, r): (D(7), D(0), D(7)),
        (m1, mi): (D(6), D(0), D(6)),
        (m2, r): (D(67), D(0), D(67)),
        (m2, mi): (D(10), D(0), D(10)),
        (d1, r): (D(95), D(0), D(95)),
        (d1, mi): (D(20), D(0), D(20)),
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
    # J3 : l'écart de 3 riz quitte le total : 327 - 3 = 324 ; puis la commande servie
    # depuis M1 et D1 sort 160 riz et 70 mil : riz 324 - 160 = 164 (7 + 67 + 90),
    # mil 108 - 70 = 38 (8 + 10 + 20).
    assert par_article(stock_total(w.chef, J3)) == {
        r: (D(164), D(0), D(164)),
        mi: (D(38), D(0), D(38)),
    }
    # J4 : le retour remet 5 riz à D1 : 164 + 5 = 169 (7 + 67 + 95) ; la correction sort
    # 2 mil : 38 - 2 = 36 (6 + 10 + 20).
    assert par_article(stock_total(w.chef, J4)) == {
        r: (D(169), D(0), D(169)),
        mi: (D(36), D(0), D(36)),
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
        (Nature.LIVRAISON, D(-100), False, D(7), "awa"),  # part de M1 du geste à deux sites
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
        D(6),  # 8 après la livraison depuis M1 (38 - 30), puis - 2
    )
    assert (derniere.motif, derniere.auteur) == ("deux sacs percés", "chef")


def test_fiche_du_riz_sur_d1(scenario):
    w = scenario
    # D1 lit son envoi vers M1 et la réception qui le solde, sans stock après ; rien du
    # transfert M1 -> M2. Puis la livraison faite depuis D1 par awa (150 - 60 = 90) et le
    # retour qui y revient (90 + 5 = 95), écrits sur D1 par le compte du magasin.
    assert [
        (x.site_id, x.nature, x.quantite, x.en_transit, x.stock_apres, x.auteur)
        for x in fiche_article(w.dia, w.riz, w.d1)
    ] == [
        (w.d1.pk, Nature.STOCK_INITIAL, D(200), False, D(200), "chef"),
        (w.d1.pk, Nature.ENVOI, D(-50), False, D(150), "dia"),
        (w.m1.pk, Nature.ENVOI, D(50), True, None, "dia"),
        (w.m1.pk, Nature.RECEPTION, D(-50), True, None, "awa"),
        (w.m1.pk, Nature.RECEPTION, D(50), False, None, "awa"),
        (w.d1.pk, Nature.LIVRAISON, D(-60), False, D(90), "awa"),
        (w.d1.pk, Nature.RETOUR, D(5), False, D(95), "awa"),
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
    assert list(retours)[:2] == w.retours
    assert [(x.livraison_id, x.cause, x.operation.nature) for x in retours] == [
        (w.livraisons[2].pk, "erreur_saisie", Nature.RETOUR),
        (w.livraisons[0].pk, "client", Nature.RETOUR),
        (w.livraison_d1.pk, "client", Nature.RETOUR),  # J4, par l'API
    ]
    # Remis en stock du site qui a livré : +3 puis +2 riz sur M1, +5 riz sur D1.
    assert [
        (m.site_id, m.article_id, m.quantite)
        for m in Mouvement.objects.filter(operation__nature=Nature.RETOUR).order_by("id")
    ] == [(w.m1.pk, w.riz.pk, D(3)), (w.m1.pk, w.riz.pk, D(2)), (w.d1.pk, w.riz.pk, D(5))]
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
    assert restes_par_article(commande) == {w.riz.pk: D(0), w.mil.pk: D(0)}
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
    # Fiche du mil sur M1 : 40, +10 = 50, livré -2 = 48, envoyé -10 = 38, livré depuis M1
    # -30 = 8, corrigé -2 = 6 ; les 3 mil annulés n'y sont pas.
    assert [
        (x.nature, x.stock_apres) for x in fiche_article(w.awa, w.mil, w.m1) if x.site_id == w.m1.pk
    ] == [
        (Nature.STOCK_INITIAL, D(40)),
        (Nature.ENTREE, D(50)),
        (Nature.LIVRAISON, D(48)),
        (Nature.ENVOI, D(38)),
        (Nature.LIVRAISON, D(8)),
        (Nature.CORRECTION, D(6)),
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
    # D1 : riz 95 (150 - 60 livrés + 5 repris) - 1 = 94.
    assert Solde.objects.get(site=w.d1, article=w.riz).quantite == D(94)
    assert par_site(stock_a_date(w.chef, J4, sites=[w.d1.pk]))[(w.d1.pk, w.riz.pk)] == (
        D(94),
        D(0),
        D(94),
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
    # Son total ne compte que D1 : riz 200 - 50 - 60 + 5 = 95, mil 60 - 40 = 20.
    assert par_article(stock_total(w.dia, J4)) == {
        w.riz.pk: (D(95), D(0), D(95)),
        w.mil.pk: (D(20), D(0), D(20)),
    }
    # La réception par M1 se lit sans stock après.
    assert all(
        x.stock_apres is None for x in fiche_article(w.dia, w.riz, w.d1) if x.site_id == w.m1.pk
    )


def test_avec_voir_stock_tous_sites_le_depot_lit_les_quantites_pas_la_fiche(scenario):
    """T115 : droit donné à part à dia ; le groupe Gestionnaire d'entrepôt ne l'a pas."""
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


# Gestes neufs, par l'API : imports, livraison depuis le magasin et son dépôt, retour au
# dépôt (ADR 0015, 0016)


def test_les_referentiels_et_les_stocks_initiaux_entrent_par_les_imports(scenario):
    w = scenario
    apercu, fait = w.imports["articles"]
    assert [(x["code"], x["nom"], x["unite"]) for x in apercu["a_creer"]] == [
        ("RIZ50", "Riz brisé 50 kg", "sac"),
        ("MIL", "Mil 100 kg", "sac"),
    ]
    assert apercu["erreurs"] == [] and (fait["crees"], fait["deja_connus"]) == (2, 0)
    assert (w.riz.nom, w.riz.unite_id, w.mil.nom) == ("Riz brisé 50 kg", "sac", "Mil 100 kg")
    apercu, fait = w.imports["clients"]
    assert [x["nom"] for x in apercu["a_creer"]] == ["Boutique Keita", "Quincaillerie Traoré"]
    assert (fait["crees"], fait["doublons"]) == (2, 0)
    assert (w.client.telephone, w.client.quartier) == ("70000000", "Bozola")

    # Rapport de contrôle de chaque site : celui de l'aperçu, celui de la validation et ce
    # que la base a écrit (mouvements de l'opération) disent la même chose.
    attendus = {
        # M1 : riz 100 + mil 40 = 140 ; colonne « nom » ignorée.
        "M1": ({"lignes": 2, "articles": 2, "zeros": 0, "cases_vides": 0, "total": "140.000"},
               ["nom"]),
        # M2 : riz 30, mil en case vide : un seul article écrit.
        "M2": ({"lignes": 2, "articles": 1, "zeros": 0, "cases_vides": 1, "total": "30.000"},
               []),
        # D1 : riz 200 + mil 60 = 260.
        "D1": ({"lignes": 2, "articles": 2, "zeros": 0, "cases_vides": 0, "total": "260.000"},
               []),
    }  # fmt: skip
    for site in (w.m1, w.m2, w.d1):
        apercu, fait = w.imports[site.code]
        controle, ignorees = attendus[site.code]
        assert apercu["erreurs"] == [] and apercu["colonnes_ignorees"] == ignorees
        assert apercu["site"] == fait["site"] == {"id": site.pk, "nom": site.nom}
        assert apercu["controle"] == fait["fichier"] == controle
        operation = Operation.objects.get(pk=fait["operation_id"])
        assert (operation.nature, operation.site_id, operation.auteur_id) == (
            Nature.STOCK_INITIAL,
            site.pk,
            w.chef.pk,
        )
        assert operation.date_reelle == a(J1, 8)  # l'heure du serveur, figée (T390)
        ecrit = Mouvement.objects.filter(operation=operation).aggregate(
            articles=Count("id"), total=Sum("quantite")
        )
        assert fait["enregistre"] == {
            "articles": ecrit["articles"],
            "total": f"{ecrit['total']:.3f}",
        }
        assert ecrit["articles"] == controle["articles"]
        assert f"{ecrit['total']:.3f}" == controle["total"]
        assert not fait["deja_enregistree"]
    # Un stock initial par site ; M2 n'a aucun mouvement de mil (case vide).
    assert Operation.objects.filter(nature=Nature.STOCK_INITIAL).count() == 3
    assert not Mouvement.objects.filter(
        site=w.m2, article=w.mil, operation__nature=Nature.STOCK_INITIAL
    ).exists()


def test_une_commande_de_m1_est_servie_en_un_geste_depuis_m1_et_d1(scenario):
    w = scenario
    # Avant de livrer, l'écran lit les emplacements : le magasin d'abord, puis son dépôt.
    assert [(x["site_code"], x["article_id"], x["quantite"]) for x in w.emplacements] == [
        ("M1", w.riz.pk, "107.000"),
        ("D1", w.riz.pk, "150.000"),
        ("M1", w.mil.pk, "38.000"),
        ("D1", w.mil.pk, "60.000"),
    ]
    # Une `Livraison` par site, par id de site croissant (T340).
    assert [x["site_code"] for x in w.livraison_sites] == ["M1", "D1"]

    def servie(article, site, quantite):
        code = site.code
        return {
            "article_id": article.pk,
            "site_id": site.pk,
            "site_code": code,
            "quantite": quantite,
        }

    assert {x["site_code"]: x["lignes"] for x in w.livraison_sites} == {
        "M1": [servie(w.riz, w.m1, "100.000"), servie(w.mil, w.m1, "30.000")],
        "D1": [servie(w.riz, w.d1, "60.000"), servie(w.mil, w.d1, "40.000")],
    }
    livraisons = Livraison.objects.filter(commande=w.commande_sites)
    assert {
        (x.operation.site_id, x.operation.auteur_id, x.operation.date_reelle) for x in livraisons
    } == {(w.m1.pk, w.awa.pk, a(J3, 14, 20)), (w.d1.pk, w.awa.pk, a(J3, 14, 20))}
    # awa n'est rattachée qu'à M1 : le dépôt lui est ouvert pour ce seul geste (ADR 0015).
    assert list(SiteAutorise.objects.filter(utilisateur=w.awa).values_list("site", flat=True)) == [
        w.m1.pk
    ]
    # Riz 170 commandés, 100 + 60 livrés : 10 restent à M1 ; mil 95, 30 + 40 livrés : 25 restent
    # à D1. La commande est figée au geste, pas soldée.
    commande = Commande.objects.get(pk=w.commande_sites.pk)
    assert restes_par_article(commande) == {w.riz.pk: D(10), w.mil.pk: D(25)}
    assert commande.figee_le == a(J3, 14, 20) and commande.soldee_le is None
    # L'écran relit les livraisons de la commande avec leur site.
    lues = ok(lire(navigateur(w.awa), f"/commandes/{commande.pk}/livraisons"), 200)
    assert sorted((x["site_code"], x["auteur"]) for x in lues["elements"]) == [
        ("D1", "awa"),
        ("M1", "awa"),
    ]


def test_un_refus_de_stock_sur_deux_sites_dit_les_deux_manques_et_n_ecrit_rien(scenario):
    w = scenario
    statut, corps, avant, apres = w.refus_deux_sites
    assert statut == 422
    assert corps["detail"] == "2 lignes refusées, sur 2 sites."
    # M1 : 110 riz demandés, 107 disponibles, manque 3 ; D1 : 65 mil, 60 disponibles, manque 5.
    assert [
        (x["rang"], x["site_id"], x["article_id"], x["disponible"], x["manque"])
        for x in corps["lignes"]
    ] == [
        (1, w.m1.pk, w.riz.pk, "107.000", "3.000"),
        (2, w.d1.pk, w.mil.pk, "60.000", "5.000"),
    ]
    assert apres == avant
    # Seul le geste servi à 14 h 20 a écrit : deux `Livraison`.
    assert Livraison.objects.filter(commande=w.commande_sites).count() == 2


def test_le_retour_d_une_livraison_faite_depuis_d1_est_remis_a_d1(scenario):
    w = scenario
    assert (w.retour_depot["site_id"], w.retour_depot["livraison_id"]) == (
        w.d1.pk,
        w.livraison_d1.pk,
    )
    assert [
        (m.site_id, m.article_id, m.quantite)
        for m in Mouvement.objects.filter(operation_id=w.retour_depot["operation_id"])
    ] == [(w.d1.pk, w.riz.pk, D(5))]
    operation = Operation.objects.get(pk=w.retour_depot["operation_id"])
    assert (operation.auteur_id, operation.date_reelle, operation.motif) == (
        w.awa.pk,
        a(J4, 8, 30),
        "cinq sacs de trop",
    )
    # Le compte du magasin lit l'opération du retour et celle de la livraison (ADR 0016).
    awa = navigateur(w.awa)
    for operation_id in (w.retour_depot["operation_id"], w.livraison_d1.operation_id):
        assert lire(awa, f"/operations/{operation_id}").status_code == 200
    # D1 : riz 150 - 60 + 5 = 95 ; M1 (7) inchangé par le retour.
    assert Solde.objects.get(site=w.d1, article=w.riz).quantite == D(95)
    assert Solde.objects.get(site=w.m1, article=w.riz).quantite == D(7)
    # Remettre au magasin ce qui est parti du dépôt est refusé, sans rien écrire.
    avant = ecrits()
    reponse = poster(
        awa,
        f"/livraisons/{w.livraison_d1.pk}/retours",
        {"site": w.m1.pk, "cause": "client", "motif": "essai",
         "lignes": [{"article": w.riz.pk, "quantite": "1"}]},
        a(J4, 11),
    )  # fmt: skip
    assert reponse.status_code == 422, reponse.content.decode()
    assert ecrits() == avant


def test_le_compte_de_m2_ne_livre_pas_la_commande_de_m1_ni_ne_lit_ses_emplacements(scenario):
    w = scenario
    binta = navigateur(w.binta)
    avant = ecrits()
    # La commande de M1 lui est inconnue (T183) : 404, même avec le dépôt D1 comme site.
    reponse = poster(
        binta,
        f"/commandes/{w.commande_sites.pk}/livraisons/sites",
        {"envois": [envoi(w.d1, (w.riz, "1"))]},
        a(J4, 11),
    )
    assert reponse.status_code == 404, reponse.content.decode()
    assert ecrits() == avant
    chemin = f"/emplacements?article={w.riz.pk}"
    assert lire(binta, f"/magasins/{w.m1.pk}{chemin}").status_code == 403
    # Ses emplacements ne montrent que M2 : D1 n'est pas un de ses dépôts.
    assert {x["site_code"] for x in ok(lire(binta, f"/magasins/{w.m2.pk}{chemin}"), 200)} == {"M2"}


REFUS_AUTRE_MAGASIN = (
    "Seuls le magasin de la commande, « M2 — Magasin de Lafiabougou », et ses entrepôts "
    "la livrent (ADR 0015)."
)


def livrer_une_commande_de_m2_depuis_d1(w, utilisateur):
    """`utilisateur` saisit une commande de M2 (1 riz), puis la livre depuis D1, dépôt de
    M1. Rend l'id de la commande, la réponse, et les écritures avant et après la livraison."""
    nav = navigateur(utilisateur)
    commande = ok(
        poster(nav, "/commandes", {"client": w.client.pk, "magasin": w.m2.pk,
               "lignes": [{"article": w.riz.pk, "quantite": "1"}]}, a(J4, 11)),
        201,
    )  # fmt: skip
    avant = ecrits()
    reponse = poster(
        nav,
        f"/commandes/{commande['id']}/livraisons/sites",
        {"envois": [envoi(w.d1, (w.riz, "1"))]},
        a(J4, 11, 5),
    )
    return commande["id"], reponse, avant, ecrits()


@pytest.mark.parametrize("qui", ["binta", "chef"])
def test_une_commande_de_m2_ne_se_livre_jamais_depuis_d1(scenario, qui):
    """« Jamais un dépôt d'un autre magasin » est une règle de la commande (ADR 0015) : elle
    vaut pour tout compte, le chef (tous les sites) compris, et se juge avant le périmètre
    du compte (`metier.commandes.controler_site_de_livraison`) : 422, rien d'écrit."""
    w = scenario
    commande_id, reponse, avant, apres = livrer_une_commande_de_m2_depuis_d1(w, getattr(w, qui))
    assert reponse.status_code == 422, reponse.content.decode()
    assert reponse.json()["detail"] == REFUS_AUTRE_MAGASIN
    assert apres == avant
    assert not Livraison.objects.filter(commande_id=commande_id).exists()
    assert Solde.objects.get(site=w.d1, article=w.riz).quantite == D(95)  # inchangé


def test_les_gestes_neufs_aux_trois_dates_avec_le_transit_et_les_soldes(scenario):
    """M1 et D1, touchés par les gestes neufs, avant (J2), le jour du geste (J3) et après le
    retour (J4) ; le total avec le transit ; `verifier_soldes` (aussi en fixture)."""
    w = scenario
    m1, d1, r, mi = w.m1.pk, w.d1.pk, w.riz.pk, w.mil.pk
    attendus = {
        # J2 : M1 riz 57 et 50 en transit venus de D1 ; D1 riz 150, mil 60.
        J2: {(m1, r): (D(57), D(50), D(107)), (m1, mi): (D(38), D(0), D(38)),
             (d1, r): (D(150), D(0), D(150)), (d1, mi): (D(60), D(0), D(60))},
        # J3 : M1 107 - 100 = 7, 38 - 30 = 8 ; D1 150 - 60 = 90, 60 - 40 = 20.
        J3: {(m1, r): (D(7), D(0), D(7)), (m1, mi): (D(8), D(0), D(8)),
             (d1, r): (D(90), D(0), D(90)), (d1, mi): (D(20), D(0), D(20))},
        # J4 : D1 riz 90 + 5 = 95 ; M1 mil 8 - 2 = 6.
        J4: {(m1, r): (D(7), D(0), D(7)), (m1, mi): (D(6), D(0), D(6)),
             (d1, r): (D(95), D(0), D(95)), (d1, mi): (D(20), D(0), D(20))},
    }  # fmt: skip
    for jour, attendu in attendus.items():
        assert par_site(stock_a_date(w.chef, jour, sites=[m1, d1])) == attendu
    # Total des trois sites avec le transit : riz J2 327 (dont 90 en transit), J3 164,
    # J4 169 ; mil 108 (dont 10), 38, 36.
    totaux = {jour: par_article(stock_total(w.chef, jour)) for jour in (J2, J3, J4)}
    assert [(totaux[j][r], totaux[j][mi]) for j in (J2, J3, J4)] == [
        ((D(237), D(90), D(327)), (D(98), D(10), D(108))),
        ((D(164), D(0), D(164)), (D(38), D(0), D(38))),
        ((D(169), D(0), D(169)), (D(36), D(0), D(36))),
    ]
    call_command("verifier_soldes", stdout=io.StringIO())
    assert {
        (s.site_id, s.article_id): (s.quantite, D(0), s.quantite)
        for s in Solde.objects.filter(site__in=[m1, d1])
    } == attendus[J4]
