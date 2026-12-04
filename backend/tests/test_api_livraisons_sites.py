"""A-13 : livrer, reprendre et lire par site, dans le magasin et ses dépôts (ADR 0015, 0016).

Le compte du magasin n'est rattaché qu'au magasin (`SiteAutorise`) ; il livre depuis les
dépôts du magasin et y reçoit le retour d'une telle livraison, rien d'autre (T360, T361).
"""

import uuid
from decimal import Decimal as D

import pytest
from django.utils import timezone
from plancher import CREUX, creuser

from commandes.models import Livraison
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise
from comptes.perimetre import (
    SiteArchive,
    SiteNonAutorise,
    exiger_site_de_livraison,
    sites_de_livraison,
)
from referentiels.models import Article, Client, Site
from stock.corrections import DROIT as DROIT_CORRECTION
from stock.entrees import DROIT as DROIT_ENTREE
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.services import enregistrer_operation
from stock.transferts import DROIT_ENVOI
from tests.test_api_transferts import compte, connecte, lire, poster

pytestmark = pytest.mark.django_db

MAGASIN = ("commandes.saisir_commande", "commandes.livrer", "commandes.recevoir_retour")


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def depot(magasin):
    return Site.objects.create(code="DEP1", nom="Dépôt 1", nature="depot", magasin=magasin)


@pytest.fixture
def autre_magasin():
    return Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")


@pytest.fixture
def depot_ailleurs(autre_magasin):
    return Site.objects.create(code="DEP2", nom="Dépôt 2", nature="depot", magasin=autre_magasin)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg")


@pytest.fixture
def chef():
    from comptes.models import Utilisateur

    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def vendeur(magasin):
    """Compte du groupe Magasin, rattaché au seul magasin (ADR 0015 B1)."""
    return compte(magasin, droits=MAGASIN)


def entree(chef, site, *lignes):
    saisir_entree(
        chef,
        site=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    )


@pytest.fixture
def commande(chef, magasin, depot, riz, mil):
    """4 riz et 4 mil au magasin, 6 riz au dépôt, pour un client du magasin : chaque ligne
    se livre depuis son site (ADR 0022)."""
    return creer_commande(
        chef,
        client=Client.objects.create(nom="Boutique Diarra"),
        magasin=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(article=riz.pk, quantite="4", site=magasin.pk),
            LigneDemandee(article=riz.pk, quantite="6", site=depot.pk),
            LigneDemandee(article=mil.pk, quantite="4", site=magasin.pk),
        ],
    ).commande


def envoi(site, *lignes):
    return {"site": site.pk, "lignes": [{"article": a.pk, "quantite": q} for a, q in lignes]}


def livrer_sites(navigateur, commande, *envois, cle="nouvelle"):
    return poster(
        navigateur, f"/commandes/{commande.pk}/livraisons/sites", {"envois": list(envois)}, cle
    )


def solde(site, article):
    trouve = Solde.objects.filter(site=site, article=article).first()
    return trouve.quantite if trouve else D("0")


# Critère : livraison d'une ligne depuis deux sites en une transaction, deux `Livraison`


def test_une_ligne_livree_depuis_deux_sites_cree_deux_livraisons(
    chef, vendeur, commande, magasin, depot, riz
):
    entree(chef, magasin, (riz, "4"))
    entree(chef, depot, (riz, "6"))

    reponse = livrer_sites(
        connecte(vendeur), commande, envoi(depot, (riz, "6")), envoi(magasin, (riz, "4"))
    )

    assert reponse.status_code == 201, reponse.json()
    livraisons = reponse.json()["livraisons"]
    assert [(x["site_id"], x["site_code"]) for x in livraisons] == sorted(
        [(magasin.pk, "MAG1"), (depot.pk, "DEP1")]
    )
    assert {x["site_id"]: x["lignes"] for x in livraisons} == {
        magasin.pk: [
            {"article_id": riz.pk, "site_id": magasin.pk, "site_code": "MAG1", "quantite": "4.000"}
        ],
        depot.pk: [
            {"article_id": riz.pk, "site_id": depot.pk, "site_code": "DEP1", "quantite": "6.000"}
        ],
    }
    assert Livraison.objects.filter(commande=commande).count() == 2
    assert solde(magasin, riz) == 0 and solde(depot, riz) == 0


# Critère : un compte du magasin livre depuis un de ses dépôts sans `SiteAutorise`


def test_le_compte_du_magasin_livre_depuis_un_depot_sans_y_etre_rattache(
    chef, vendeur, commande, depot, riz
):
    entree(chef, depot, (riz, "10"))
    assert not SiteAutorise.objects.filter(utilisateur=vendeur, site=depot).exists()

    reponse = poster(
        connecte(vendeur),
        f"/commandes/{commande.pk}/livraisons",  # la route d'A-3 accepte aussi le dépôt
        {"site": depot.pk, "lignes": [{"article": riz.pk, "quantite": "3"}]},
    )

    assert reponse.status_code == 201, reponse.json()
    assert (reponse.json()["site_id"], reponse.json()["site_code"]) == (depot.pk, "DEP1")
    assert solde(depot, riz) == D("7")


# Critère (M-25, ADR 0027) : le stock ne refuse plus ; les refus de ligne qui restent sont
# dits par site et par ligne, deux sites refusés tous deux (plancher du stock)


def test_deux_sites_au_dela_de_leur_stock_sont_livres_et_restent_negatifs(
    chef, vendeur, commande, magasin, depot, riz, mil
):
    """Avant M-25 : 422, « 2 lignes refusées, sur 2 sites. », le disponible et le manque."""
    entree(chef, magasin, (riz, "1"), (mil, "4"))
    entree(chef, depot, (riz, "2"))

    reponse = livrer_sites(
        connecte(vendeur),
        commande,
        envoi(magasin, (mil, "4"), (riz, "4")),
        envoi(depot, (riz, "5")),
    )

    assert reponse.status_code == 201, reponse.json()
    assert Livraison.objects.count() == 2
    assert (solde(magasin, mil), solde(magasin, riz), solde(depot, riz)) == (0, -3, -3)


def test_des_lignes_refusees_disent_chaque_site_et_chaque_ligne_sans_rien_ecrire(
    chef, vendeur, commande, magasin, depot, riz, mil
):
    entree(chef, magasin, (riz, "1"), (mil, "4"))
    entree(chef, depot, (riz, "2"))
    creuser(chef, magasin, riz)
    creuser(chef, depot, riz)

    reponse = livrer_sites(
        connecte(vendeur),
        commande,
        envoi(magasin, (mil, "4"), (riz, "4")),
        envoi(depot, (riz, "5")),
    )

    assert reponse.status_code == 422, reponse.json()
    corps = reponse.json()
    assert corps["detail"] == "2 lignes refusées, sur 2 sites."
    assert [
        (x["rang"], x["site_id"], x["article_id"], x["disponible"], x["manque"])
        for x in corps["lignes"]
    ] == [(2, magasin.pk, riz.pk, None, None), (3, depot.pk, riz.pk, None, None)]
    assert "annulation_possible" not in corps
    assert not Livraison.objects.exists()
    assert not Operation.objects.filter(nature=Nature.LIVRAISON).exists()
    assert (solde(magasin, mil), solde(magasin, riz), solde(depot, riz)) == (
        4,
        1 - CREUX,
        2 - CREUX,
    )


def test_un_seul_site_refuse_garde_le_refus_d_un_site(chef, vendeur, commande, magasin, depot, riz):
    """Avant M-25 : le dépôt manquait de stock."""
    entree(chef, magasin, (riz, "4"))
    creuser(chef, depot, riz)

    reponse = livrer_sites(
        connecte(vendeur), commande, envoi(magasin, (riz, "4")), envoi(depot, (riz, "2"))
    )

    assert reponse.status_code == 422
    assert [(x["rang"], x["site_id"]) for x in reponse.json()["lignes"]] == [(2, depot.pk)]
    assert not Livraison.objects.exists() and solde(magasin, riz) == D("4")


# Critère : un compte hors du magasin et de ses dépôts reçoit 403 ou 404 (voir aussi le
# balayage, `tests/exemples_commandes.livrer_sites`)


def test_un_compte_du_seul_depot_ou_d_un_autre_magasin_ne_voit_pas_la_commande(
    chef, commande, magasin, depot, autre_magasin, riz
):
    entree(chef, depot, (riz, "10"))
    for sites in ([depot], [autre_magasin]):
        intrus = compte(*sites, droits=MAGASIN)
        reponse = livrer_sites(connecte(intrus), commande, envoi(depot, (riz, "1")))
        assert reponse.status_code == 404, reponse.json()
    assert not Livraison.objects.exists()


def test_un_depot_d_un_autre_magasin_est_refuse_meme_a_qui_y_est_rattache(
    chef, commande, magasin, depot_ailleurs, riz
):
    entree(chef, depot_ailleurs, (riz, "10"))
    vendeur = compte(magasin, depot_ailleurs, droits=MAGASIN)

    reponse = livrer_sites(connecte(vendeur), commande, envoi(depot_ailleurs, (riz, "1")))

    assert reponse.status_code in (403, 422)
    assert not Livraison.objects.exists() and solde(depot_ailleurs, riz) == D("10")


# Le périmètre élargi, seul (ADR 0015, 0016)


def test_le_perimetre_de_livraison_est_le_magasin_et_ses_depots_non_archives(
    vendeur, magasin, depot, depot_ailleurs, autre_magasin
):
    archive = Site.objects.create(
        code="DEP3", nom="Dépôt 3", nature="depot", magasin=magasin, archive=True
    )

    assert set(sites_de_livraison(vendeur, magasin)) == {magasin, depot}
    assert not sites_de_livraison(vendeur, autre_magasin).exists()
    assert not sites_de_livraison(vendeur, depot).exists()  # un dépôt n'est pas un magasin
    assert exiger_site_de_livraison(vendeur, magasin.pk, depot.pk) == depot
    for site in (depot_ailleurs.pk, autre_magasin.pk, "abc", None, True):
        with pytest.raises(SiteNonAutorise) as refus:
            exiger_site_de_livraison(vendeur, magasin.pk, site)
        assert type(refus.value) is SiteNonAutorise
    with pytest.raises(SiteArchive):
        exiger_site_de_livraison(vendeur, magasin.pk, archive.pk)
    with pytest.raises(SiteNonAutorise):
        exiger_site_de_livraison(compte(depot, droits=MAGASIN), magasin.pk, depot.pk)


def test_le_compte_du_magasin_reste_refuse_sur_son_depot_pour_les_autres_gestes(
    chef, magasin, depot, riz
):
    entree(chef, depot, (riz, "10"))
    vendeur = compte(magasin, droits=(*MAGASIN, DROIT_ENTREE, DROIT_CORRECTION, DROIT_ENVOI))
    navigateur = connecte(vendeur)
    lignes = [{"article": riz.pk, "quantite": "1"}]

    assert (
        poster(navigateur, "/stock/entrees", {"site": depot.pk, "lignes": lignes}).status_code
        == 403
    )
    correction = {"site": depot.pk, "lignes": lignes, "motif": "Casse"}
    assert poster(navigateur, "/stock/corrections", correction).status_code == 403
    deplacement = {"origine": depot.pk, "destination": magasin.pk, "lignes": lignes}  # A-23
    assert poster(navigateur, "/deplacements", deplacement).status_code == 403
    assert solde(depot, riz) == D("10")


def test_le_service_refuse_le_magasin_de_la_commande_pour_une_autre_nature(chef, magasin, depot):
    for nature in (Nature.ENTREE, Nature.CORRECTION, Nature.ANNULATION, Nature.ENVOI):
        with pytest.raises(RuntimeError):
            enregistrer_operation(
                chef,
                nature=nature,
                site=depot,
                date_reelle=timezone.now(),
                cle=uuid.uuid4(),
                magasin_de_la_commande=magasin.pk,
            )


# Critère : retour remis dans le site d'origine (ADR 0016)


def test_le_retour_d_une_livraison_du_depot_revient_au_depot(
    chef, vendeur, commande, magasin, depot, riz
):
    entree(chef, depot, (riz, "10"))
    navigateur = connecte(vendeur)
    livree = livrer_sites(navigateur, commande, envoi(depot, (riz, "6"))).json()["livraisons"][0]

    reponse = poster(
        navigateur,
        f"/livraisons/{livree['id']}/retours",
        {
            "site": depot.pk,
            "cause": "client",
            "motif": "Sacs mouillés",
            "lignes": [{"article": riz.pk, "quantite": "2"}],
        },
    )

    assert reponse.status_code == 201, reponse.json()
    assert reponse.json()["site_id"] == depot.pk
    mouvements = Mouvement.objects.filter(operation_id=reponse.json()["operation_id"])
    assert [(m.site_id, m.quantite) for m in mouvements] == [(depot.pk, D("2"))]
    assert solde(depot, riz) == D("6") and solde(magasin, riz) == 0


def test_le_retour_au_magasin_d_une_livraison_du_depot_est_refuse(
    chef, vendeur, commande, magasin, depot, riz
):
    entree(chef, depot, (riz, "10"))
    navigateur = connecte(vendeur)
    livree = livrer_sites(navigateur, commande, envoi(depot, (riz, "6"))).json()["livraisons"][0]

    reponse = poster(
        navigateur,
        f"/livraisons/{livree['id']}/retours",
        {
            "site": magasin.pk,
            "cause": "client",
            "motif": "Sacs mouillés",
            "lignes": [{"article": riz.pk, "quantite": "2"}],
        },
    )

    assert reponse.status_code == 422
    assert solde(magasin, riz) == 0


# Lecture : livraisons, opérations (ADR 0016)


def test_le_compte_du_magasin_lit_les_operations_de_livraison_et_de_retour_du_depot(
    chef, vendeur, commande, magasin, depot, autre_magasin, riz
):
    entree(chef, depot, (riz, "10"))
    navigateur = connecte(vendeur)
    livree = livrer_sites(navigateur, commande, envoi(depot, (riz, "6"))).json()["livraisons"][0]
    retour = poster(
        navigateur,
        f"/livraisons/{livree['id']}/retours",
        {
            "site": depot.pk,
            "cause": "client",
            "motif": "Casse",
            "lignes": [{"article": riz.pk, "quantite": "1"}],
        },
    ).json()

    for operation_id in (livree["operation_id"], retour["operation_id"]):
        assert lire(navigateur, f"/operations/{operation_id}").status_code == 200
        intrus = connecte(compte(autre_magasin))
        assert lire(intrus, f"/operations/{operation_id}").status_code == 404
    entree_du_depot = Operation.objects.get(site=depot, nature=Nature.ENTREE)
    assert lire(navigateur, f"/operations/{entree_du_depot.pk}").status_code == 404

    detail = lire(navigateur, f"/commandes/{commande.pk}/livraisons").json()["elements"][0]
    assert (detail["site_id"], detail["site_code"], detail["site_nom"]) == (
        depot.pk,
        "DEP1",
        "Dépôt 1",
    )


# Rejeu de la clé d'un geste à plusieurs sites (ADR 0007, T340)


def test_le_meme_envoi_rejoue_rend_le_meme_corps_et_une_autre_commande_409(
    chef, vendeur, commande, magasin, depot, riz, mil
):
    entree(chef, magasin, (riz, "4"))
    entree(chef, depot, (riz, "6"))
    navigateur = connecte(vendeur)
    cle = str(uuid.uuid4())
    envois = (envoi(magasin, (riz, "4")), envoi(depot, (riz, "6")))

    premier = livrer_sites(navigateur, commande, *envois, cle=cle)
    second = livrer_sites(navigateur, commande, *envois, cle=cle)

    assert premier.status_code == second.status_code == 201
    assert premier.json() == second.json()
    assert Livraison.objects.count() == 2
    autre = creer_commande(
        chef,
        client=commande.client,
        magasin=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=mil.pk, quantite="1")],
    ).commande
    assert livrer_sites(navigateur, autre, envoi(magasin, (mil, "1")), cle=cle).status_code == 409


# Critère : la route des emplacements ne montre que le magasin et ses dépôts


def test_les_emplacements_montrent_le_magasin_et_ses_depots_seulement(
    chef, vendeur, magasin, depot, autre_magasin, depot_ailleurs, riz, mil
):
    Site.objects.create(  # archivé : sans stock (la base le veut), absent de la réponse
        code="DEP0", nom="Dépôt 0", nature="depot", magasin=magasin, archive=True
    )
    entree(chef, magasin, (riz, "3"))
    entree(chef, depot, (riz, "7"), (mil, "2"))
    entree(chef, autre_magasin, (riz, "50"))
    entree(chef, depot_ailleurs, (riz, "50"))

    reponse = lire(
        connecte(vendeur), f"/magasins/{magasin.pk}/emplacements?article={riz.pk}&article={mil.pk}"
    )

    assert reponse.status_code == 200, reponse.json()
    assert sorted(
        (x["site_code"], x["nature"], x["article_id"], x["quantite"]) for x in reponse.json()
    ) == sorted(
        [
            ("MAG1", "magasin", riz.pk, "3.000"),
            ("DEP1", "depot", riz.pk, "7.000"),
            ("MAG1", "magasin", mil.pk, "0.000"),
            ("DEP1", "depot", mil.pk, "2.000"),
        ]
    )
    assert reponse.json()[0]["site_code"] == "MAG1"  # le magasin d'abord


def test_les_emplacements_refusent_hors_du_magasin_ou_sans_le_droit(
    vendeur, magasin, depot, autre_magasin, riz
):
    navigateur = connecte(vendeur)
    chemin = f"/emplacements?article={riz.pk}"
    assert lire(navigateur, f"/magasins/{autre_magasin.pk}{chemin}").status_code == 403
    assert lire(navigateur, f"/magasins/{depot.pk}{chemin}").status_code == 403
    sans_droit = connecte(compte(magasin, droits=("commandes.livrer",)))
    assert lire(sans_droit, f"/magasins/{magasin.pk}{chemin}").status_code == 403
    assert (
        lire(navigateur, f"/magasins/{magasin.pk}/emplacements?article=999999").status_code == 422
    )
    assert lire(navigateur, f"/magasins/{magasin.pk}/emplacements").status_code == 422


# Rapports : le site des lignes livrées


def test_le_rapport_des_commandes_dit_les_sites_de_livraison(
    chef, vendeur, commande, magasin, depot, riz
):
    entree(chef, magasin, (riz, "4"))
    entree(chef, depot, (riz, "6"))
    livrer_sites(connecte(vendeur), commande, envoi(magasin, (riz, "4")), envoi(depot, (riz, "6")))

    elements = lire(connecte(vendeur), "/rapports/commandes?etat=toutes").json()["elements"]

    # Une ligne par (article, site) : le riz a deux lignes, chacune servie depuis son site.
    assert sorted((x["article_code"], x["sites_livraison"]) for x in elements) == [
        ("MIL", ""),
        ("RIZ", "DEP1"),
        ("RIZ", "MAG1"),
    ]
