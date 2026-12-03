"""M-15, M-21 : une commande se livre depuis son magasin et ses dépôts, jamais d'un autre
magasin ; un geste peut écrire une `Livraison` par site touché (ADR 0015, T340). Chaque ligne
se livre depuis son site, pour tous ; un autre site est réservé au superutilisateur, avec un
motif (ADR 0022).

Données, aides et invariants (`livraisons_verifiees_apres_chaque_test`, soldes sans
écart) viennent de `test_livraisons.py`. Le compte qui livre est rattaché au dépôt :
élargir le périmètre du groupe Magasin à ses dépôts est l'affaire d'A-13.
"""

# ruff: noqa: F811 (fixtures de test_livraisons.py, reçues en arguments)

import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from restes import restes_par_article
from test_livraisons import (  # noqa: F401 (fixtures)
    autre_magasin,
    chef,
    client_awa,
    commande,
    comptes,
    entree,
    gestionnaire,
    livraison,
    livraisons_verifiees_apres_chaque_test,
    magasin,
    mil,
    relue,
    riz,
    solde,
    soldes_verifies_apres_chaque_test,
)

from commandes.livraisons import livrer_depuis_sites
from commandes.models import Livraison
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande, restes_a_livrer, sommes_livrees
from comptes.models import SiteAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Site
from stock.models import Mouvement, Nature
from stock.services import enregistrer_operation

pytestmark = pytest.mark.django_db


@pytest.fixture
def depot(magasin, gestionnaire):
    """Dépôt du magasin de la commande ; le gestionnaire y est rattaché."""
    site = Site.objects.create(
        code="D1", nom="Dépôt de Sogoniko", nature=Site.Nature.DEPOT, magasin=magasin
    )
    SiteAutorise.objects.create(utilisateur=gestionnaire, site=site)
    return site


@pytest.fixture
def depot_ailleurs(autre_magasin):
    return Site.objects.create(
        code="D2", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=autre_magasin
    )


def commander_sites(utilisateur, client, magasin, *lignes):
    """Une commande dont chaque ligne a son site : (article, quantité, site)."""
    return creer_commande(
        utilisateur,
        client=client,
        magasin=magasin,
        date_reelle=timezone.now() - timedelta(seconds=10),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q), site=site.pk) for a, q, site in lignes],
    ).commande


def geste(utilisateur, commande, *envois, cle=None):
    """`envois` : (site, [(article, quantité)]) ; un seul geste, une seule date."""
    return livrer_depuis_sites(
        utilisateur,
        commande.pk,
        date_reelle=timezone.now(),
        cle=cle or uuid.uuid4(),
        envois=[(site.pk, [(a.pk, q) for a, q in lignes]) for site, lignes in envois],
    )


# Critère 1 : une livraison depuis le site de la ligne, sans droit particulier


def test_une_livraison_depuis_un_depot_du_magasin_ecrit_ses_mouvements_sur_ce_depot(
    gestionnaire, chef, client_awa, magasin, depot, riz
):
    """La ligne est au dépôt : le gestionnaire, qui n'est pas superutilisateur, la livre."""
    commande = commander_sites(gestionnaire, client_awa, magasin, (riz, "10", depot))
    entree(chef, magasin, (riz, "20"))
    entree(chef, depot, (riz, "10"))

    faite = livraison(gestionnaire, commande, (riz, "6"), site=depot.pk)

    operation = faite.livraison.operation
    assert (operation.nature, operation.site_id) == (Nature.LIVRAISON, depot.pk)
    assert operation.motif == ""  # un geste ordinaire n'a pas de motif
    mouvements = Mouvement.objects.filter(operation=operation)
    assert [(m.site_id, m.article_id, m.quantite) for m in mouvements] == [
        (depot.pk, riz.pk, D("-6"))
    ]
    assert solde(depot, riz) == D("4") and solde(magasin, riz) == D("20")
    assert restes_par_article(commande)[riz.pk] == D("4")
    assert relue(commande).figee_le is not None


# Critère 2 : un dépôt d'un autre magasin est refusé par le métier et par la base


def test_un_depot_d_un_autre_magasin_est_refuse_par_le_metier(
    chef, commande, autre_magasin, depot_ailleurs, riz
):
    """Le chef a tous les sites : le refus vient de la règle, pas du périmètre."""
    entree(chef, depot_ailleurs, (riz, "10"))
    entree(chef, autre_magasin, (riz, "10"))

    for site in (depot_ailleurs, autre_magasin):
        with pytest.raises(RefusMetier, match="Seuls le magasin de la commande") as refus:
            livraison(chef, commande, (riz, "1"), site=site.pk)
        assert refus.value.details["magasin_id"] == commande.magasin_id

    assert comptes() == (0, 0, 0)
    assert solde(depot_ailleurs, riz) == D("10")
    assert relue(commande).figee_le is None


def _operation_vide(chef, site):
    """Une opération `livraison` sans mouvement, écrite hors du geste."""
    return enregistrer_operation(
        chef, nature=Nature.LIVRAISON, site=site, date_reelle=timezone.now(), cle=uuid.uuid4()
    ).operation


def test_un_depot_d_un_autre_magasin_est_refuse_par_la_base(
    chef, commande, autre_magasin, depot_ailleurs, depot
):
    for site in (depot_ailleurs, autre_magasin):
        # L'opération est défaite avec le refus : aucune ne reste sans son détail.
        with (
            pytest.raises(IntegrityError, match="se livre depuis son magasin ou ses entrepôts"),
            transaction.atomic(),
            connection.cursor() as curseur,
        ):
            operation = _operation_vide(chef, site)
            curseur.execute(
                "INSERT INTO commandes_livraison (operation_id, commande_id) VALUES (%s, %s)",
                [operation.pk, commande.pk],
            )
    assert Livraison.objects.count() == 0

    # Le dépôt du magasin et le magasin lui-même passent (même chemin, en SQL).
    for site in (depot, commande.magasin):
        operation = _operation_vide(chef, site)
        with connection.cursor() as curseur:
            curseur.execute(
                "INSERT INTO commandes_livraison (operation_id, commande_id) VALUES (%s, %s)",
                [operation.pk, commande.pk],
            )
    assert Livraison.objects.count() == 2


# Critère 3 : un article sur deux sites fait deux lignes, chacune avec son reste


@pytest.fixture
def commande_sur_deux_sites(gestionnaire, chef, client_awa, magasin, depot, riz, mil):
    """5 riz au dépôt, 5 riz et 4 mil au magasin (trois lignes) ; du stock aux deux."""
    entree(chef, magasin, (riz, "20"), (mil, "20"))
    entree(chef, depot, (riz, "10"))
    return commander_sites(
        gestionnaire,
        client_awa,
        magasin,
        (riz, "5", depot),
        (riz, "5", magasin),
        (mil, "4", magasin),
    )


def test_un_article_sur_deux_sites_garde_pour_chaque_ligne_un_reste_juste(
    gestionnaire, commande_sur_deux_sites, magasin, depot, riz, mil
):
    commande = commande_sur_deux_sites
    ligne_depot = commande.lignes.get(article=riz, site=depot)
    ligne_magasin = commande.lignes.get(article=riz, site=magasin)

    faites = geste(
        gestionnaire, commande, (depot, [(riz, "5")]), (magasin, [(riz, "3"), (mil, "4")])
    )

    assert not faites.deja_enregistree
    assert [x.operation.site_id for x in faites.livraisons] == sorted([magasin.pk, depot.pk])
    assert all(x.commande_id == commande.pk for x in faites.livraisons)
    restes = restes_a_livrer(commande)
    assert (restes[ligne_depot.pk], restes[ligne_magasin.pk]) == (D("0"), D("2"))
    assert sommes_livrees(commande)[ligne_depot.pk] == D("5")
    assert sommes_livrees(commande)[ligne_magasin.pk] == D("3")
    assert solde(depot, riz) == D("5") and solde(magasin, riz) == D("17")
    assert relue(commande).soldee_le is None

    geste(gestionnaire, commande, (magasin, [(riz, "2")]))

    assert set(restes_a_livrer(commande).values()) == {D("0")}
    assert relue(commande).soldee_le is not None
    assert comptes() == (3, 3, 4)


def test_le_reste_d_une_ligne_se_controle_ligne_par_ligne_sans_rien_ecrire(
    gestionnaire, commande_sur_deux_sites, magasin, depot, riz
):
    """Le dépôt a 5 riz commandés : en livrer 6 dépasse sa ligne, même si l'autre ligne
    du même article a de quoi."""
    with pytest.raises(RefusMetier, match="dépasse le reste à livrer") as refus:
        geste(gestionnaire, commande_sur_deux_sites, (magasin, [(riz, "3")]), (depot, [(riz, "6")]))

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["site_id"], x["article_id"]) for x in lignes] == [(2, depot.pk, riz.pk)]
    assert "(5)" in lignes[0]["message"]
    assert comptes() == (0, 0, 0)
    assert relue(commande_sur_deux_sites).figee_le is None


def test_stock_insuffisant_sur_un_site_n_ecrit_rien_du_geste(
    gestionnaire, chef, client_awa, magasin, depot, riz, mil
):
    """Le refus garde le rang de la ligne dans le geste et son site ; le magasin, servi
    en premier (plus petit id), est défait avec le reste."""
    entree(chef, magasin, (riz, "20"), (mil, "20"))
    entree(chef, depot, (riz, "2"))
    commande = commander_sites(
        gestionnaire,
        client_awa,
        magasin,
        (mil, "4", magasin),
        (riz, "1", magasin),
        (riz, "5", depot),
    )

    with pytest.raises(RefusMetier) as refus:
        geste(gestionnaire, commande, (magasin, [(mil, "4"), (riz, "1")]), (depot, [(riz, "5")]))

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["site_id"], x["manque"]) for x in lignes] == [(3, depot.pk, D("3"))]
    assert comptes() == (0, 0, 0)
    assert solde(magasin, mil) == D("20") and solde(depot, riz) == D("2")
    assert relue(commande).figee_le is None


def test_une_commande_au_dela_du_stock_s_enregistre_mais_ne_se_livre_pas(
    gestionnaire, chef, client_awa, magasin, depot, riz
):
    """« Notre commande est la source » : 50 riz au dépôt qui en a 8 ; la livraison est
    refusée pour cette ligne et ce site, et la commande reste ouverte (ADR 0022)."""
    entree(chef, depot, (riz, "8"))
    commande = commander_sites(gestionnaire, client_awa, magasin, (riz, "50", depot))
    assert relue(commande).figee_le is None

    with pytest.raises(RefusMetier) as refus:
        livraison(gestionnaire, commande, (riz, "50"), site=depot.pk)

    ligne = refus.value.details["lignes"][0]
    assert (ligne["rang"], ligne["site_id"], ligne["article_id"]) == (1, depot.pk, riz.pk)
    assert ligne["manque"] == D("42")
    assert comptes() == (0, 0, 0) and solde(depot, riz) == D("8")
    assert relue(commande).figee_le is None


def test_lignes_mal_formees_de_deux_sites_refusees_ensemble_avec_leur_rang(
    gestionnaire, commande, magasin, depot, riz
):
    with pytest.raises(RefusMetier) as refus:
        livrer_depuis_sites(
            gestionnaire,
            commande.pk,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            envois=[(magasin.pk, [(riz.pk, "1"), (riz.pk, "0")]), (depot.pk, [(999999, "1")])],
        )
    assert [(x["rang"], x["site_id"]) for x in refus.value.details["lignes"]] == [
        (2, magasin.pk),
        (3, depot.pk),
    ]
    assert comptes() == (0, 0, 0)


def test_un_site_deux_fois_ou_aucun_site_est_refuse(gestionnaire, commande, magasin, riz):
    with pytest.raises(RefusMetier, match="une fois dans un geste"):
        geste(gestionnaire, commande, (magasin, [(riz, "1")]), (magasin, [(riz, "1")]))
    with pytest.raises(RefusMetier, match="au moins un article"):
        geste(gestionnaire, commande)
    assert comptes() == (0, 0, 0)


def test_la_meme_cle_rend_toutes_les_livraisons_du_geste_sans_rien_ecrire(
    gestionnaire, commande_sur_deux_sites, magasin, depot, riz
):
    """T340 : le site au plus petit id garde la clé du geste ; l'autre, `uuid5`."""
    commande = commande_sur_deux_sites
    cle = uuid.uuid4()
    premieres = geste(
        gestionnaire, commande, (depot, [(riz, "2")]), (magasin, [(riz, "3")]), cle=cle
    )

    secondes = geste(gestionnaire, commande, (magasin, [(riz, "1")]), cle=cle)

    assert secondes.deja_enregistree
    assert secondes.livraisons == premieres.livraisons
    premier, second = sorted([magasin.pk, depot.pk])
    cles = {x.operation.site_id: x.operation.cle for x in premieres.livraisons}
    assert cles == {premier: cle, second: uuid.uuid5(cle, f"site-{second}")}
    assert comptes() == (2, 2, 2)


# M-21 : un autre site que celui de la ligne est réservé au superutilisateur, avec un motif


def test_un_utilisateur_ordinaire_ne_livre_pas_une_ligne_d_un_autre_site(
    gestionnaire, chef, commande, magasin, depot, riz
):
    """Les lignes de `commande` sont au magasin ; le dépôt a le stock, mais n'est pas
    leur site : refus 403 (`details["droit"]`), avec ou sans motif, rien d'écrit."""
    entree(chef, depot, (riz, "10"))

    for motif in (None, "Le magasin est vide"):
        with pytest.raises(RefusMetier, match="réservé au superutilisateur") as refus:
            livraison(gestionnaire, commande, (riz, "4"), site=depot.pk, motif=motif)
        assert refus.value.details["droit"] == "superutilisateur"

    assert comptes() == (0, 0, 0) and solde(depot, riz) == D("10")
    assert relue(commande).figee_le is None


def test_le_superutilisateur_sans_motif_est_refuse(chef, commande, depot, riz):
    entree(chef, depot, (riz, "10"))

    for motif in (None, "", "   "):
        with pytest.raises(RefusMetier, match="porte un motif") as refus:
            livraison(chef, commande, (riz, "4"), site=depot.pk, motif=motif)
        assert "droit" not in refus.value.details  # 422, pas 403

    assert comptes() == (0, 0, 0) and solde(depot, riz) == D("10")


def test_le_superutilisateur_livre_d_un_autre_site_avec_un_motif_et_la_commande_ne_change_pas(
    chef, commande, magasin, depot, riz
):
    entree(chef, depot, (riz, "10"))
    avant = list(commande.lignes.values_list("pk", "article_id", "site_id", "quantite"))

    faite = livraison(chef, commande, (riz, "4"), site=depot.pk, motif="  Le magasin est vide ")

    operation = faite.livraison.operation
    assert (operation.site_id, operation.motif) == (depot.pk, "Le magasin est vide")
    assert solde(depot, riz) == D("6") and solde(magasin, riz) == D("20")
    ligne = commande.lignes.get(article=riz)
    assert ligne.site_id == magasin.pk  # la ligne garde son site : la commande ne change pas
    assert restes_par_article(commande)[riz.pk] == D("6")
    assert list(commande.lignes.values_list("pk", "article_id", "site_id", "quantite")) == avant


def test_le_superutilisateur_livre_aussi_depuis_le_site_de_la_ligne_sans_motif(
    chef, commande, magasin, riz
):
    faite = livraison(chef, commande, (riz, "4"))

    assert faite.livraison.operation.site_id == magasin.pk
    assert faite.livraison.operation.motif == ""


def test_un_article_sur_plusieurs_lignes_sans_ligne_a_ce_site_n_est_jamais_devine(
    chef, commande_sur_deux_sites, magasin, depot, riz
):
    """L'article est au dépôt et au magasin ; un second dépôt n'a pas de ligne : laquelle
    des deux servir ? Le geste le refuse au lieu de choisir."""
    second_depot = Site.objects.create(
        code="D3", nom="Dépôt de Badalabougou", nature=Site.Nature.DEPOT, magasin=magasin
    )
    entree(chef, second_depot, (riz, "10"))

    with pytest.raises(RefusMetier, match="plusieurs lignes") as refus:
        livraison(chef, commande_sur_deux_sites, (riz, "1"), site=second_depot.pk, motif="essai")

    assert refus.value.details["lignes"][0]["site_id"] == second_depot.pk
    assert comptes() == (0, 0, 0)


def servir_ligne_depuis(utilisateur, commande, depart, article, quantite, site_de_la_ligne, motif):
    """Un envoi depuis `depart` qui désigne la ligne par son site : (article, quantité, site)."""
    return livrer_depuis_sites(
        utilisateur,
        commande.pk,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        envois=[(depart.pk, [(article.pk, quantite, site_de_la_ligne.pk)])],
        motif=motif,
    )


def test_une_ligne_d_un_article_sur_deux_sites_se_livre_d_un_troisieme_site_en_la_designant(
    gestionnaire, chef, commande_sur_deux_sites, magasin, depot, riz
):
    """Le riz a une ligne au dépôt et une au magasin ; le second dépôt, qui a le stock,
    sert la ligne du dépôt : le superutilisateur le désigne par son site, avec un motif ;
    l'autre ligne ne bouge pas. Un utilisateur ordinaire reçoit le 403."""
    commande = commande_sur_deux_sites
    second_depot = Site.objects.create(
        code="D3", nom="Dépôt de Badalabougou", nature=Site.Nature.DEPOT, magasin=magasin
    )
    entree(chef, second_depot, (riz, "10"))
    ligne_depot = commande.lignes.get(article=riz, site=depot)
    ligne_magasin = commande.lignes.get(article=riz, site=magasin)

    with pytest.raises(RefusMetier, match="réservé au superutilisateur") as refus:
        servir_ligne_depuis(gestionnaire, commande, second_depot, riz, "3", depot, "Dépôt vide")
    assert refus.value.details["droit"] == "superutilisateur"
    with pytest.raises(RefusMetier, match="porte un motif"):
        servir_ligne_depuis(chef, commande, second_depot, riz, "3", depot, None)
    assert comptes() == (0, 0, 0)

    faites = servir_ligne_depuis(chef, commande, second_depot, riz, "3", depot, "Dépôt vide")

    operation = faites.livraisons[0].operation
    assert (operation.site_id, operation.motif) == (second_depot.pk, "Dépôt vide")
    restes = restes_a_livrer(commande)
    assert (restes[ligne_depot.pk], restes[ligne_magasin.pk]) == (D("2"), D("5"))
    assert solde(second_depot, riz) == D("7")
    assert {x.site_id for x in commande.lignes.all()} == {magasin.pk, depot.pk}  # inchangées


def test_une_ligne_designee_par_un_site_ou_l_article_n_a_pas_de_ligne_est_refusee(
    chef, commande_sur_deux_sites, magasin, depot, mil
):
    commande = commande_sur_deux_sites
    entree(chef, magasin, (mil, "5"))

    with pytest.raises(RefusMetier, match="à ce site") as refus:
        servir_ligne_depuis(
            chef, commande, magasin, mil, "1", depot, "essai"
        )  # pas de mil au dépôt

    assert refus.value.details["lignes"][0]["article_id"] == mil.pk
    assert comptes() == (0, 0, 0)


def test_une_ligne_servie_par_son_site_et_par_un_autre_site_est_controlee_sur_la_somme(
    chef, commande, magasin, depot, riz
):
    """Reste de la ligne : 10. Du magasin 6, puis du dépôt (motif) 5 dans le même geste :
    la somme dépasse la ligne, rien n'est écrit."""
    entree(chef, depot, (riz, "10"))

    with pytest.raises(RefusMetier, match="dépasse le reste à livrer"):
        livrer_depuis_sites(
            chef,
            commande.pk,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            envois=[(magasin.pk, [(riz.pk, "6")]), (depot.pk, [(riz.pk, "5")])],
            motif="essai",
        )

    assert comptes() == (0, 0, 0)

    faites = livrer_depuis_sites(
        chef,
        commande.pk,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        envois=[(magasin.pk, [(riz.pk, "6")]), (depot.pk, [(riz.pk, "4")])],
        motif="essai",
    )
    assert len(faites.livraisons) == 2
    assert restes_par_article(commande)[riz.pk] == D("0")


# Critère 4 : les commandes d'avant la migration restent lisibles


def test_une_livraison_au_magasin_d_avant_m15_reste_lisible(
    gestionnaire, chef, commande, magasin, riz, mil
):
    """Avant M-15, chaque livraison partait du magasin de sa commande : la migration
    n'ajoute ni colonne ni donnée, et ce cas reste le même geste, relu de même."""
    cle = uuid.uuid4()
    faite = livraison(gestionnaire, commande, (riz, "4"), cle=cle)

    assert faite.livraison.operation.site_id == magasin.pk
    assert faite.livraison.operation.cle == cle  # un seul site : la clé du geste
    assert restes_par_article(commande) == {riz.pk: D("6"), mil.pk: D("4")}
    relue_par_rejeu = livraison(gestionnaire, commande, (riz, "4"), cle=cle)
    assert relue_par_rejeu.deja_enregistree and relue_par_rejeu.livraison == faite.livraison
    retour = recevoir_retour(
        chef,
        faite.livraison.pk,
        site=magasin.pk,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        cause="client",
        motif="sacs abîmés",
        lignes=[(riz.pk, "1")],
    )
    assert retour.retour.livraison == faite.livraison
