"""Test global de bout en bout : un scénario complet joué par les vrais gestes.

Mise en place : deux magasins (M1, M2), un dépôt D1 rattaché à M1, deux articles,
un client (référentiels par l'ORM : aucun service n'existe pour eux) ; utilisateurs
mis dans les groupes par `initialiser_groupes`, avec leurs sites autorisés :
- le chef (groupe Chef, pas superutilisateur : tous les sites par le droit) ;
- awa (Gestionnaire de magasin, M1), binta (Gestionnaire de magasin, M2) ;
- dia (Gestionnaire de dépôt, D1).

Enchaînement (jours de novembre 2026, heures de Bamako ; chaque geste est daté
`moment` et joué avec `maintenant=moment`, donc sans antidatage) :
- J1 : stocks initiaux des trois sites (chef), entrée sur M1 (awa), commande sur
  M1 puis changement de quantité (awa) ;
- [M-7] livraisons partielles de la commande, [M-8] annulation du non-livré,
  [M-9] retour et reprise pour erreur : places marquées dans `scenario`, à remplir
  quand ces gestes seront dans `main` (ni skip ni faux geste en attendant) ;
- J2 : envoi D1 -> M1 (dia) et envoi M1 -> M2 (awa) : deux transits ouverts le soir ;
- J3 : réception complète par M1 (awa), réception partielle par M2 avec écart et
  motif (binta) ;
- J4 : correction sur M1 (chef).
Chaque valeur attendue est écrite à la main, avec son calcul en commentaire.
"""

import io
import uuid
from datetime import date, datetime
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command

from commandes.services import LigneDemandee, changer_quantite, creer_commande, restes_a_livrer
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.dates import FUSEAU
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Nature, Solde
from stock.requetes import fiche_article, stock_a_date, stock_present, stock_total, transit
from stock.stock_initial import importer_stock_initial
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db

J1, J2, J3, J4 = date(2026, 11, 2), date(2026, 11, 3), date(2026, 11, 4), date(2026, 11, 5)
EMPREINTE = "ab" * 32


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


@pytest.fixture
def monde(django_user_model):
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
        empreinte=EMPREINTE,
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


@pytest.fixture
def scenario(monde):
    w = monde
    # J1 : ouverture des sites, entrée, commande.
    initial(w.chef, w.m1, a(J1, 8), (w.riz, "100"), (w.mil, "40"))
    initial(w.chef, w.m2, a(J1, 8), (w.riz, "30"))
    initial(w.chef, w.d1, a(J1, 8), (w.riz, "200"), (w.mil, "60"))
    entree(w.awa, w.m1, a(J1, 10), (w.riz, "20"), (w.mil, "10"), reference="BL 17")
    w.commande = commander(w.awa, w.client, w.m1, a(J1, 15), (w.riz, "30"), (w.mil, "5"))
    changer_quantite(w.awa, w.commande, article=w.riz.pk, quantite="25")

    # [M-7] Livraisons partielles de la commande (awa, sur M1) : à placer ici quand
    #       M-7 sera dans main ; les valeurs à la main de M1 baisseront d'autant.
    # [M-8] Annulation du non-livré (awa, avec motif) : à placer ici après M-8 ;
    #       aucun mouvement, seul le reste à livrer change.
    # [M-9] Retour (cause client) et reprise pour erreur (rouvre le reste) : à placer
    #       ici après M-9 ; le stock de M1 remonte des quantités reprises.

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
    # Fin de J1 : M1 riz 100 + 20 = 120, mil 40 + 10 = 50 ; M2 riz 30 ; D1 riz 200, mil 60.
    assert par_site(stock_a_date(w.chef, J1)) == {
        (m1, r): (D(120), D(0), D(120)),
        (m1, mi): (D(50), D(0), D(50)),
        (m2, r): (D(30), D(0), D(30)),
        (d1, r): (D(200), D(0), D(200)),
        (d1, mi): (D(60), D(0), D(60)),
    }
    # Fin de J2 : D1 riz 200 - 50 = 150 (50 en transit vers M1) ; M1 riz 120 - 40 = 80,
    # mil 50 - 10 = 40 ; M2 reçoit en transit riz 40 et mil 10.
    assert par_site(stock_a_date(w.chef, J2)) == {
        (m1, r): (D(80), D(50), D(130)),
        (m1, mi): (D(40), D(0), D(40)),
        (m2, r): (D(30), D(40), D(70)),
        (m2, mi): (D(0), D(10), D(10)),
        (d1, r): (D(150), D(0), D(150)),
        (d1, mi): (D(60), D(0), D(60)),
    }
    # Fin de J3 : M1 riz 80 + 50 = 130 ; M2 riz 30 + 37 = 67, mil 0 + 10 = 10 ; transit soldé.
    assert par_site(stock_a_date(w.chef, J3)) == {
        (m1, r): (D(130), D(0), D(130)),
        (m1, mi): (D(40), D(0), D(40)),
        (m2, r): (D(67), D(0), D(67)),
        (m2, mi): (D(10), D(0), D(10)),
        (d1, r): (D(150), D(0), D(150)),
        (d1, mi): (D(60), D(0), D(60)),
    }
    # Fin de J4 : M1 mil 40 - 2 = 38 ; le reste ne bouge pas.
    fin = par_site(stock_a_date(w.chef, J4))
    assert fin[(m1, mi)] == (D(38), D(0), D(38))
    assert fin[(m1, r)] == (D(130), D(0), D(130))


def test_stock_present_egal_au_stock_du_dernier_jour(scenario):
    w = scenario
    presents = {(x.site_id, x.article_id): x.disponible for x in stock_present(w.chef)}
    a_date = {(x.site_id, x.article_id): x.disponible for x in stock_a_date(w.chef, J4)}
    assert presents == a_date


# Stock total avec le transit


def test_stock_total_compte_les_deux_transits_puis_perd_l_ecart(scenario):
    w = scenario
    r, mi = w.riz.pk, w.mil.pk
    # J1 : riz 120 + 30 + 200 = 350 ; mil 50 + 60 = 110.
    assert par_article(stock_total(w.chef, J1)) == {
        r: (D(350), D(0), D(350)),
        mi: (D(110), D(0), D(110)),
    }
    # J2 : riz disponible 80 + 30 + 150 = 260, transit 50 + 40 = 90, total inchangé 350 ;
    # mil disponible 40 + 60 = 100, transit 10, total 110.
    assert par_article(stock_total(w.chef, J2)) == {
        r: (D(260), D(90), D(350)),
        mi: (D(100), D(10), D(110)),
    }
    # J3 : l'écart de 3 riz quitte le total, et lui seul : 350 - 3 = 347 ; mil 110.
    assert par_article(stock_total(w.chef, J3)) == {
        r: (D(347), D(0), D(347)),
        mi: (D(110), D(0), D(110)),
    }
    # J4 : la correction sort 2 mil : 110 - 2 = 108.
    assert par_article(stock_total(w.chef, J4))[mi] == (D(108), D(0), D(108))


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
    sur_m1 = [
        (x.nature, x.quantite, x.en_transit, x.stock_apres) for x in fiche if x.site_id == w.m1.pk
    ]
    assert sur_m1 == [
        (Nature.STOCK_INITIAL, D(100), False, D(100)),
        (Nature.ENTREE, D(20), False, D(120)),
        (Nature.ENVOI, D(50), True, D(120)),  # transit venu de D1 : hors disponible
        (Nature.ENVOI, D(-40), False, D(80)),  # envoi de M1 vers M2
        (Nature.RECEPTION, D(-50), True, D(80)),
        (Nature.RECEPTION, D(50), False, D(130)),
    ]
    # L'origine lit aussi son envoi vers M2 et la réception qui le solde, sans stock après
    # (ADR 0009) : transit +40, puis -40 et +37 reçus, motif compris.
    ailleurs = [(x.nature, x.quantite, x.stock_apres) for x in fiche if x.site_id == w.m2.pk]
    assert ailleurs == [
        (Nature.ENVOI, D(40), None),
        (Nature.RECEPTION, D(-40), None),
        (Nature.RECEPTION, D(37), None),
    ]
    assert {x.motif for x in fiche if x.nature == Nature.RECEPTION and x.site_id == w.m2.pk} == {
        "trois sacs déchirés"
    }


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


def test_reste_a_livrer_de_la_commande(scenario):
    w = scenario
    w.commande.refresh_from_db()
    # Commandé 25 riz (30 changé en 25) et 5 mil ; rien de livré tant que M-7 manque.
    assert restes_a_livrer(w.commande) == {w.riz.pk: D(25), w.mil.pk: D(5)}
    assert w.commande.figee_le is None and w.commande.soldee_le is None


# Droits et périmètre, par les groupes de `initialiser_groupes`


def test_le_chef_vient_du_groupe_et_peut_corriger(scenario):
    w = scenario
    assert not w.chef.is_superuser
    operation = corriger(w.chef, w.d1, a(J4, 10), (w.riz, "-1"), motif="sac mouillé")
    assert operation.nature == Nature.CORRECTION and operation.auteur_id == w.chef.pk


def test_un_gestionnaire_n_ecrit_pas_sur_l_autre_magasin(scenario):
    w = scenario
    moment = a(J4, 11)
    with pytest.raises(SiteNonAutorise):
        entree(w.awa, w.m2, moment, (w.riz, "1"))
    with pytest.raises(SiteNonAutorise):
        commander(w.awa, w.client, w.m2, moment, (w.riz, "1"))
    with pytest.raises(SiteNonAutorise):
        envoyer(w.awa, w.m2, w.m1, moment, (w.riz, "1"))
    with pytest.raises(SiteNonAutorise):
        envoyer(w.binta, w.m1, w.m2, moment, (w.riz, "1"))


def test_les_gestes_sans_le_droit_du_groupe_sont_refuses(scenario):
    w = scenario
    moment = a(J4, 11)
    with pytest.raises(RefusMetier) as refus:
        corriger(w.awa, w.m1, moment, (w.riz, "-1"), motif="essai")
    assert refus.value.details["droit"] == "stock.corriger_stock"
    with pytest.raises(RefusMetier) as refus:
        initial(w.awa, w.m1, moment, (w.riz, "1"))
    assert refus.value.details["droit"] == "stock.importer_stock_initial"
    with pytest.raises(RefusMetier) as refus:
        commander(w.dia, w.client, w.m1, moment, (w.riz, "1"))
    assert refus.value.details["droit"] == "commandes.saisir_commande"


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
