"""M-15 : une commande se livre depuis son magasin et ses dépôts, jamais d'un autre
magasin ; un geste peut écrire une `Livraison` par site touché (ADR 0015, T340).

Données, aides et invariants (`livraisons_verifiees_apres_chaque_test`, soldes sans
écart) viennent de `test_livraisons.py`. Le compte qui livre est rattaché au dépôt :
élargir le périmètre du groupe Magasin à ses dépôts est l'affaire d'A-13.
"""

# ruff: noqa: F811 (fixtures de test_livraisons.py, reçues en arguments)

import uuid
from decimal import Decimal as D

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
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
from commandes.services import restes_a_livrer, sommes_livrees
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


def geste(utilisateur, commande, *envois, cle=None):
    """`envois` : (site, [(article, quantité)]) ; un seul geste, une seule date."""
    return livrer_depuis_sites(
        utilisateur,
        commande.pk,
        date_reelle=timezone.now(),
        cle=cle or uuid.uuid4(),
        envois=[(site.pk, [(a.pk, q) for a, q in lignes]) for site, lignes in envois],
    )


# Critère 1 : une livraison depuis un dépôt du magasin écrit ses mouvements sur ce dépôt


def test_une_livraison_depuis_un_depot_du_magasin_ecrit_ses_mouvements_sur_ce_depot(
    gestionnaire, chef, commande, magasin, depot, riz
):
    entree(chef, depot, (riz, "10"))

    faite = livraison(gestionnaire, commande, (riz, "6"), site=depot.pk)

    operation = faite.livraison.operation
    assert (operation.nature, operation.site_id) == (Nature.LIVRAISON, depot.pk)
    mouvements = Mouvement.objects.filter(operation=operation)
    assert [(m.site_id, m.article_id, m.quantite) for m in mouvements] == [
        (depot.pk, riz.pk, D("-6"))
    ]
    assert solde(depot, riz) == D("4") and solde(magasin, riz) == D("20")
    assert restes_a_livrer(commande)[riz.pk] == D("4")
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
            pytest.raises(IntegrityError, match="se livre depuis son magasin ou ses dépôts"),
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


# Critère 3 : une ligne servie par deux sites garde un reste à livrer juste


def test_une_ligne_servie_par_deux_sites_en_un_geste_garde_un_reste_juste(
    gestionnaire, chef, commande, magasin, depot, riz, mil
):
    entree(chef, depot, (riz, "10"))

    faites = geste(
        gestionnaire, commande, (depot, [(riz, "5")]), (magasin, [(riz, "3"), (mil, "4")])
    )

    assert not faites.deja_enregistree
    assert [x.operation.site_id for x in faites.livraisons] == sorted([magasin.pk, depot.pk])
    assert all(x.commande_id == commande.pk for x in faites.livraisons)
    assert restes_a_livrer(commande) == {riz.pk: D("2"), mil.pk: D("0")}
    ligne_riz = commande.lignes.get(article=riz)
    assert sommes_livrees(commande)[ligne_riz.pk] == D("8")
    assert solde(depot, riz) == D("5") and solde(magasin, riz) == D("17")
    assert relue(commande).soldee_le is None

    geste(gestionnaire, commande, (depot, [(riz, "1")]), (magasin, [(riz, "1")]))

    assert restes_a_livrer(commande) == {riz.pk: D("0"), mil.pk: D("0")}
    assert relue(commande).soldee_le is not None
    assert comptes() == (4, 4, 5)


def test_deux_sites_au_dela_du_reste_sont_refuses_sans_rien_ecrire(
    gestionnaire, chef, commande, magasin, depot, riz
):
    entree(chef, depot, (riz, "10"))

    with pytest.raises(RefusMetier, match="dépasse le reste à livrer") as refus:
        geste(gestionnaire, commande, (magasin, [(riz, "6")]), (depot, [(riz, "6")]))

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["site_id"], x["article_id"]) for x in lignes] == [(2, depot.pk, riz.pk)]
    assert "(4)" in lignes[0]["message"]  # le reste après l'autre site du geste
    assert comptes() == (0, 0, 0)
    assert relue(commande).figee_le is None


def test_stock_insuffisant_sur_un_site_n_ecrit_rien_du_geste(
    gestionnaire, chef, commande, magasin, depot, riz, mil
):
    """Le refus garde le rang de la ligne dans le geste et son site ; le magasin, servi
    en premier (plus petit id), est défait avec le reste."""
    entree(chef, depot, (riz, "2"))

    with pytest.raises(RefusMetier) as refus:
        geste(gestionnaire, commande, (magasin, [(mil, "4"), (riz, "1")]), (depot, [(riz, "5")]))

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["site_id"], x["manque"]) for x in lignes] == [(3, depot.pk, D("3"))]
    assert comptes() == (0, 0, 0)
    assert solde(magasin, mil) == D("20") and solde(depot, riz) == D("2")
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
    gestionnaire, chef, commande, magasin, depot, riz
):
    """T340 : le site au plus petit id garde la clé du geste ; l'autre, `uuid5`."""
    entree(chef, depot, (riz, "10"))
    cle = uuid.uuid4()
    premieres = geste(
        gestionnaire, commande, (depot, [(riz, "2")]), (magasin, [(riz, "3")]), cle=cle
    )

    secondes = geste(gestionnaire, commande, (magasin, [(riz, "9")]), cle=cle)

    assert secondes.deja_enregistree
    assert secondes.livraisons == premieres.livraisons
    premier, second = sorted([magasin.pk, depot.pk])
    cles = {x.operation.site_id: x.operation.cle for x in premieres.livraisons}
    assert cles == {premier: cle, second: uuid.uuid5(cle, f"site-{second}")}
    assert comptes() == (2, 2, 2)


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
    assert restes_a_livrer(commande) == {riz.pk: D("6"), mil.pk: D("4")}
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
