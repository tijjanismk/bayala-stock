"""A-19 : les lignes de commande par site dans l'API (ADR 0022, T640 à T644).

Une ligne est (article, site) : création, lecture et modification la portent ; la livraison
part du site des lignes ; l'annulation du non-livré désigne la ligne ; les emplacements ne
rendent que les sites qui ont du stock ; les rapports donnent le site de la ligne.
"""

import json
import uuid
from decimal import Decimal as D
from io import BytesIO

import pytest
from django.utils import timezone
from openpyxl import load_workbook
from plancher import CREUX, creuser

from commandes.models import Livraison
from commandes.services import LigneDemandee, creer_commande
from comptes.models import Utilisateur
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Nature, Operation, Solde
from tests.test_api_transferts import compte, connecte, lire, poster

pytestmark = pytest.mark.django_db

MAGASIN = (
    "commandes.saisir_commande",
    "commandes.livrer",
    "commandes.recevoir_retour",
    "commandes.annuler_non_livre",
)


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def depot(magasin):
    return Site.objects.create(code="DEP1", nom="Dépôt 1", nature="depot", magasin=magasin)


@pytest.fixture
def depot2(magasin):
    return Site.objects.create(code="DEP2", nom="Dépôt 2", nature="depot", magasin=magasin)


@pytest.fixture
def ailleurs():
    magasin = Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")
    return Site.objects.create(code="DEP9", nom="Dépôt 9", nature="depot", magasin=magasin)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg")


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def vendeur(magasin):
    return compte(magasin, droits=MAGASIN)


@pytest.fixture
def client_():
    return Client.objects.create(nom="Boutique Diarra")


@pytest.fixture
def commande(chef, client_, magasin, depot, riz, mil):
    """Riz au magasin (4) et au dépôt (6), mil au magasin (4)."""
    return creer_commande(
        chef,
        client=client_,
        magasin=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(article=riz.pk, quantite="4", site=magasin.pk),
            LigneDemandee(article=riz.pk, quantite="6", site=depot.pk),
            LigneDemandee(article=mil.pk, quantite="4", site=magasin.pk),
        ],
    ).commande


def entree(chef, site, *lignes):
    saisir_entree(
        chef,
        site=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    )


def solde(site, article):
    trouve = Solde.objects.filter(site=site, article=article).first()
    return trouve.quantite if trouve else D("0")


def envoyer(navigateur, methode, chemin, donnees=None, cle=None):
    entetes = {} if cle is None else {"Idempotency-Key": cle}
    return getattr(navigateur, methode)(
        f"/api{chemin}", json.dumps(donnees or {}), content_type="application/json", headers=entetes
    )


def ligne_a_livrer(article, site, quantite, depuis=None):
    corps = {"article": article.pk, "site": site.pk, "quantite": quantite}
    return corps if depuis is None else {**corps, "depuis": depuis.pk}


def livrer(navigateur, commande, *lignes, motif=None, cle="nouvelle"):
    corps = {"lignes": list(lignes)}
    if motif is not None:
        corps["motif"] = motif
    return poster(navigateur, f"/commandes/{commande.pk}/livraisons/sites", corps, cle)


def lignes_de(corps):
    """{(code de l'article, code du site): ligne} d'un détail de commande."""
    return {(x["article_code"], x["site_code"]): x for x in corps["lignes"]}


# Critère : création, lecture et modification portent le site


def test_la_creation_porte_le_site_de_chaque_ligne_et_le_rend(
    vendeur, client_, magasin, depot, riz, mil
):
    corps = {
        "client": client_.pk,
        "magasin": magasin.pk,
        "lignes": [
            {"article": riz.pk, "quantite": "4", "site": magasin.pk},
            {"article": riz.pk, "quantite": "6", "site": depot.pk},
            {"article": mil.pk, "quantite": "2"},
        ],
    }

    reponse = poster(connecte(vendeur), "/commandes", corps)

    assert reponse.status_code == 201, reponse.json()
    lignes = lignes_de(reponse.json())
    assert set(lignes) == {("RIZ", "MAG1"), ("RIZ", "DEP1"), ("MIL", "MAG1")}  # mil : le magasin
    depot_riz = lignes[("RIZ", "DEP1")]
    assert (depot_riz["site_id"], depot_riz["site_nom"]) == (depot.pk, "Dépôt 1")
    assert (depot_riz["quantite"], depot_riz["reste"]) == ("6.000", "6.000")
    assert len({x["id"] for x in reponse.json()["lignes"]}) == 3  # chaque ligne a son id


def test_la_lecture_rend_le_site_et_le_reste_de_chaque_ligne(vendeur, commande, riz):
    corps = lire(connecte(vendeur), f"/commandes/{commande.pk}").json()

    assert {k: (v["quantite"], v["reste"]) for k, v in lignes_de(corps).items()} == {
        ("RIZ", "MAG1"): ("4.000", "4.000"),
        ("RIZ", "DEP1"): ("6.000", "6.000"),
        ("MIL", "MAG1"): ("4.000", "4.000"),
    }


def test_la_creation_refuse_le_meme_article_au_meme_site_et_un_site_d_ailleurs(
    vendeur, client_, magasin, depot, ailleurs, riz
):
    navigateur = connecte(vendeur)
    double = [{"article": riz.pk, "quantite": "1", "site": depot.pk}] * 2
    reponse = poster(
        navigateur, "/commandes", {"client": client_.pk, "magasin": magasin.pk, "lignes": double}
    )
    assert reponse.status_code == 422
    assert [x["rang"] for x in reponse.json()["lignes"]] == [2]

    autre = [{"article": riz.pk, "quantite": "1", "site": ailleurs.pk}]
    reponse = poster(
        navigateur, "/commandes", {"client": client_.pk, "magasin": magasin.pk, "lignes": autre}
    )
    assert reponse.status_code == 422
    assert [(x["rang"], x["site_id"]) for x in reponse.json()["lignes"]] == [(1, ailleurs.pk)]


def test_la_modification_se_precise_par_le_site_de_la_ligne(
    vendeur, commande, magasin, depot, depot2, riz, mil
):
    navigateur = connecte(vendeur)
    chemin = f"/commandes/{commande.pk}/lignes"

    sans_site = envoyer(navigateur, "patch", f"{chemin}/{riz.pk}", {"quantite": "5"})
    assert sans_site.status_code == 422  # le riz est sur deux lignes : le site est exigé

    change = envoyer(navigateur, "patch", f"{chemin}/{riz.pk}?site={depot.pk}", {"quantite": "7.5"})
    assert change.status_code == 200, change.json()
    assert lignes_de(change.json())[("RIZ", "DEP1")]["quantite"] == "7.500"
    assert lignes_de(change.json())[("RIZ", "MAG1")]["quantite"] == "4.000"

    ajout = envoyer(
        navigateur, "post", chemin, {"article": mil.pk, "quantite": "1", "site": depot2.pk}
    )
    assert ajout.status_code == 201, ajout.json()
    assert ("MIL", "DEP2") in lignes_de(ajout.json())
    double = envoyer(
        navigateur, "post", chemin, {"article": mil.pk, "quantite": "1", "site": depot2.pk}
    )
    assert double.status_code == 422

    retrait = envoyer(navigateur, "post", f"{chemin}/{mil.pk}/retrait?site={depot2.pk}")
    assert retrait.status_code == 200 and ("MIL", "DEP2") not in lignes_de(retrait.json())
    ambigu = envoyer(navigateur, "post", f"{chemin}/{riz.pk}/retrait")
    assert ambigu.status_code == 422 and len(lignes_de(retrait.json())) == 3


def test_le_site_d_une_ligne_se_change_tant_que_la_commande_n_est_pas_figee(
    chef, vendeur, commande, magasin, depot, depot2, riz
):
    navigateur = connecte(vendeur)
    chemin = f"/commandes/{commande.pk}/lignes/{riz.pk}/site"

    deplacee = envoyer(navigateur, "post", f"{chemin}?site={depot.pk}", {"vers": depot2.pk})
    assert deplacee.status_code == 200, deplacee.json()
    assert set(lignes_de(deplacee.json())) == {("RIZ", "MAG1"), ("RIZ", "DEP2"), ("MIL", "MAG1")}

    occupe = envoyer(navigateur, "post", f"{chemin}?site={depot2.pk}", {"vers": magasin.pk})
    assert occupe.status_code == 422  # le riz est déjà au magasin : H36

    entree(chef, magasin, (riz, "1"))
    livrer(navigateur, commande, ligne_a_livrer(riz, magasin, "1"))
    figee = envoyer(navigateur, "post", f"{chemin}?site={depot2.pk}", {"vers": depot.pk})
    assert figee.status_code == 409


# Critère : livraison d'une ligne depuis un autre site


def test_chaque_ligne_se_livre_depuis_son_site_sans_le_choisir(
    chef, vendeur, commande, magasin, depot, riz, mil
):
    entree(chef, magasin, (riz, "4"), (mil, "4"))
    entree(chef, depot, (riz, "6"))

    reponse = livrer(
        connecte(vendeur),
        commande,
        ligne_a_livrer(riz, depot, "6"),
        ligne_a_livrer(riz, magasin, "4"),
        ligne_a_livrer(mil, magasin, "4"),
    )

    assert reponse.status_code == 201, reponse.json()
    livraisons = {x["site_code"]: x for x in reponse.json()["livraisons"]}
    assert set(livraisons) == {"MAG1", "DEP1"}
    assert [(x["article_id"], x["site_code"]) for x in livraisons["DEP1"]["lignes"]] == [
        (riz.pk, "DEP1")
    ]
    assert Livraison.objects.filter(commande=commande).count() == 2
    assert (solde(magasin, riz), solde(depot, riz), solde(magasin, mil)) == (0, 0, 0)


def test_livrer_d_un_autre_site_est_refuse_a_un_utilisateur_ordinaire_meme_sans_motif(
    chef, vendeur, commande, magasin, depot, riz
):
    entree(chef, magasin, (riz, "10"))
    navigateur = connecte(vendeur)
    ligne = ligne_a_livrer(riz, depot, "2", depuis=magasin)

    sans_motif = livrer(navigateur, commande, ligne)
    avec_motif = livrer(navigateur, commande, ligne, motif="Le dépôt est fermé")

    for reponse in (sans_motif, avec_motif):  # le droit d'abord (T583) : 403, pas 422
        assert reponse.status_code == 403, reponse.json()
        assert reponse.json()["droit"] == "superutilisateur"
    assert not Livraison.objects.exists() and solde(magasin, riz) == D("10")


def test_le_superutilisateur_livre_d_un_autre_site_avec_un_motif(
    chef, commande, magasin, depot, riz
):
    entree(chef, magasin, (riz, "10"))
    navigateur = connecte(chef)
    ligne = ligne_a_livrer(riz, depot, "2", depuis=magasin)

    sans_motif = livrer(navigateur, commande, ligne)
    assert sans_motif.status_code == 422, sans_motif.json()
    assert not Livraison.objects.exists()

    avec = livrer(navigateur, commande, ligne, motif="Le dépôt est fermé")
    assert avec.status_code == 201, avec.json()
    (livraison,) = avec.json()["livraisons"]
    assert livraison["site_code"] == "MAG1"  # d'où la marchandise est partie
    assert [(x["article_id"], x["site_code"]) for x in livraison["lignes"]] == [(riz.pk, "DEP1")]
    assert Operation.objects.get(pk=livraison["operation_id"]).motif == "Le dépôt est fermé"
    assert solde(magasin, riz) == D("8")


def test_une_livraison_porte_soit_des_lignes_soit_des_envois(vendeur, commande, magasin, riz):
    navigateur = connecte(vendeur)
    chemin = f"/commandes/{commande.pk}/livraisons/sites"
    ligne = ligne_a_livrer(riz, magasin, "1")
    envoi = {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "1"}]}

    assert poster(navigateur, chemin, {}).status_code == 422
    assert poster(navigateur, chemin, {"lignes": [ligne], "envois": [envoi]}).status_code == 422
    assert not Livraison.objects.exists()


# Critère : refus de ligne dit par ligne et par site (le stock ne refuse plus, ADR 0027 :
# le refus vient du plancher du stock)


def test_un_refus_de_ligne_dit_la_ligne_et_son_site_dans_l_ordre_saisi(
    chef, vendeur, commande, magasin, depot, riz, mil
):
    entree(chef, magasin, (riz, "1"), (mil, "4"))
    entree(chef, depot, (riz, "2"))
    creuser(chef, magasin, riz)
    creuser(chef, depot, riz)

    # Magasin, dépôt, magasin : les envois regroupés par site de départ changeraient le rang.
    reponse = livrer(
        connecte(vendeur),
        commande,
        ligne_a_livrer(riz, magasin, "4"),
        ligne_a_livrer(riz, depot, "6"),
        ligne_a_livrer(mil, magasin, "4"),
    )

    assert reponse.status_code == 422, reponse.json()
    corps = reponse.json()
    assert corps["detail"].startswith("2 lignes refusées, sur 2 sites.")
    assert [
        (x["rang"], x["site_id"], x["article_id"], x["disponible"], x["manque"])
        for x in corps["lignes"]
    ] == [(1, magasin.pk, riz.pk, None, None), (2, depot.pk, riz.pk, None, None)]
    assert not Livraison.objects.exists()
    assert (solde(magasin, riz), solde(magasin, mil), solde(depot, riz)) == (
        1 - CREUX,
        4,
        2 - CREUX,
    )


def test_une_livraison_au_dela_du_stock_de_chaque_site_passe(
    chef, vendeur, commande, magasin, depot, riz, mil
):
    """Avant M-25 : 422, le disponible et le manque de chaque ligne (ADR 0027)."""
    entree(chef, magasin, (riz, "1"), (mil, "4"))
    entree(chef, depot, (riz, "2"))

    reponse = livrer(
        connecte(vendeur),
        commande,
        ligne_a_livrer(riz, magasin, "4"),
        ligne_a_livrer(riz, depot, "6"),
        ligne_a_livrer(mil, magasin, "4"),
    )

    assert reponse.status_code == 201, reponse.json()
    assert (solde(magasin, riz), solde(magasin, mil), solde(depot, riz)) == (-3, 0, -4)


def test_une_ligne_livree_d_un_autre_site_sans_stock_le_laisse_negatif(
    chef, commande, magasin, depot, riz
):
    """Avant M-25 : 422, le refus disait le site où le stock manquait."""
    entree(chef, depot, (riz, "6"))  # le dépôt a le stock, le magasin non

    reponse = livrer(
        connecte(chef), commande, ligne_a_livrer(riz, depot, "6", depuis=magasin), motif="Essai"
    )

    assert reponse.status_code == 201, reponse.json()
    assert solde(magasin, riz) == D("-6") and solde(depot, riz) == D("6")


def test_un_refus_d_un_autre_site_dit_le_site_de_depart(chef, commande, magasin, depot, riz):
    """Le refus d'une ligne livrée d'un autre site que le sien dit le site d'où elle part."""
    entree(chef, depot, (riz, "6"))
    creuser(chef, magasin, riz)

    reponse = livrer(
        connecte(chef), commande, ligne_a_livrer(riz, depot, "6", depuis=magasin), motif="Essai"
    )

    assert reponse.status_code == 422, reponse.json()
    (refus,) = reponse.json()["lignes"]
    assert (refus["rang"], refus["site_id"], refus["article_id"]) == (1, magasin.pk, riz.pk)
    assert solde(depot, riz) == D("6") and solde(magasin, riz) == -CREUX


def test_un_refus_de_quantite_garde_son_rang_et_dit_le_site_de_la_ligne(
    chef, vendeur, commande, magasin, depot, riz, mil
):
    entree(chef, magasin, (riz, "4"), (mil, "4"))
    entree(chef, depot, (riz, "10"))

    # Magasin, dépôt, magasin : la ligne du dépôt dépasse son reste (6), pas le stock.
    reponse = livrer(
        connecte(vendeur),
        commande,
        ligne_a_livrer(riz, magasin, "4"),
        ligne_a_livrer(riz, depot, "7"),
        ligne_a_livrer(mil, magasin, "4"),
    )

    assert reponse.status_code == 422, reponse.json()
    (refus,) = reponse.json()["lignes"]
    # Le rang est celui du client ; le site est celui de la ligne (son reste est en cause).
    assert (refus["rang"], refus["site_id"], refus["article_id"]) == (2, depot.pk, riz.pk)
    assert not Livraison.objects.exists()


def test_deux_lignes_d_un_article_parties_d_un_meme_site_sont_refusees_sans_rien_ecrire(
    chef, commande, magasin, depot, riz
):
    entree(chef, magasin, (riz, "10"))

    reponse = livrer(
        connecte(chef),
        commande,
        ligne_a_livrer(riz, magasin, "2"),
        ligne_a_livrer(riz, depot, "2", depuis=magasin),
        motif="Dépôt fermé",
    )

    # Un article ne figure qu'une fois par livraison (T120) : à lever par E-24 ou le service.
    assert reponse.status_code == 422, reponse.json()
    assert not Livraison.objects.exists() and solde(magasin, riz) == D("10")


def test_une_commande_inconnue_repond_404_avant_le_controle_du_corps(vendeur):
    reponse = poster(connecte(vendeur), "/commandes/999999/livraisons/sites", {})

    assert reponse.status_code == 404
    assert reponse.json() == {"detail": "Commande inconnue."}


# Critère : annulation par (article, site)


def test_l_annulation_designe_la_ligne_par_son_article_et_son_site(
    vendeur, commande, magasin, depot, riz
):
    navigateur = connecte(vendeur)
    corps = {
        "cause": "client",
        "motif": "Le client renonce",
        "lignes": [{"article": riz.pk, "quantite": "6", "site": depot.pk}],
    }

    reponse = poster(navigateur, f"/commandes/{commande.pk}/annulations", corps)

    assert reponse.status_code == 201, reponse.json()
    assert [(x["article_id"], x["site_code"], x["quantite"]) for x in reponse.json()["lignes"]] == [
        (riz.pk, "DEP1", "6.000")
    ]
    lignes = lignes_de(lire(navigateur, f"/commandes/{commande.pk}").json())
    assert (lignes[("RIZ", "DEP1")]["annule"], lignes[("RIZ", "DEP1")]["reste"]) == (
        "6.000",
        "0.000",
    )
    assert (D(lignes[("RIZ", "MAG1")]["annule"]), lignes[("RIZ", "MAG1")]["reste"]) == (0, "4.000")


def test_l_annulation_sans_site_d_un_article_sur_deux_lignes_est_refusee(vendeur, commande, riz):
    corps = {
        "cause": "client",
        "motif": "Le client renonce",
        "lignes": [{"article": riz.pk, "quantite": "1"}],
    }

    reponse = poster(connecte(vendeur), f"/commandes/{commande.pk}/annulations", corps)

    assert reponse.status_code == 422, reponse.json()
    assert [x["rang"] for x in reponse.json()["lignes"]] == [1]


def test_l_annulation_au_dela_du_reste_d_une_ligne_dit_la_ligne_et_son_site(
    vendeur, commande, depot, riz
):
    corps = {
        "cause": "rupture",
        "motif": "Plus de riz",
        "lignes": [{"article": riz.pk, "quantite": "7", "site": depot.pk}],
    }

    reponse = poster(connecte(vendeur), f"/commandes/{commande.pk}/annulations", corps)

    assert reponse.status_code == 422, reponse.json()
    assert [(x["rang"], x["site_id"]) for x in reponse.json()["lignes"]] == [(1, depot.pk)]


# Critère : emplacements


def test_les_emplacements_ne_montrent_pas_un_site_sans_stock_mais_toujours_le_magasin(
    chef, vendeur, magasin, depot, depot2, riz, mil
):
    entree(chef, depot, (riz, "5"))
    entree(chef, depot2, (riz, "3"))
    sortie = poster(  # le solde du dépôt 2 revient à 0.000 : sa ligne de solde existe encore
        connecte(chef),
        "/stock/corrections",
        {"site": depot2.pk, "motif": "Casse", "lignes": [{"article": riz.pk, "quantite": "-3"}]},
    )
    assert sortie.status_code == 201, sortie.json()
    assert solde(depot2, riz) == 0

    reponse = lire(
        connecte(vendeur), f"/magasins/{magasin.pk}/emplacements?article={riz.pk}&article={mil.pk}"
    )

    assert reponse.status_code == 200, reponse.json()
    assert [(x["site_code"], x["article_id"], x["quantite"]) for x in reponse.json()] == [
        ("MAG1", riz.pk, "0.000"),
        ("DEP1", riz.pk, "5.000"),
        ("MAG1", mil.pk, "0.000"),  # seul le magasin, sans stock : il reste
    ]


# Critère : rapports


def test_le_rapport_des_commandes_donne_le_site_de_la_ligne_et_celui_de_la_livraison(
    chef, commande, magasin, depot, riz
):
    entree(chef, magasin, (riz, "10"))
    navigateur = connecte(chef)
    livree = livrer(
        navigateur, commande, ligne_a_livrer(riz, depot, "2", depuis=magasin), motif="Dépôt fermé"
    )
    assert livree.status_code == 201, livree.json()

    elements = lire(navigateur, "/rapports/commandes?etat=toutes").json()["elements"]

    assert sorted((x["article_code"], x["site_code"], x["sites_livraison"]) for x in elements) == [
        ("MIL", "MAG1", ""),
        ("RIZ", "DEP1", "MAG1"),  # la ligne du dépôt, livrée depuis le magasin
        ("RIZ", "MAG1", ""),
    ]
    depot_riz = next(x for x in elements if x["site_code"] == "DEP1")
    assert (depot_riz["site_id"], depot_riz["site_nom"]) == (depot.pk, "Dépôt 1")
    assert (depot_riz["commandee"], depot_riz["livre"], depot_riz["reste"]) == (
        "6.000",
        "2.000",
        "4.000",
    )

    classeur = load_workbook(
        BytesIO(lire(navigateur, "/rapports/commandes.xlsx?etat=toutes").content)
    )
    entetes = [cellule.value for cellule in next(classeur.active.iter_rows(max_row=1))]
    assert "Site de la ligne" in entetes and "Livré depuis" in entetes
    assert entetes.index("Site de la ligne") < entetes.index("Livré depuis")


def test_le_rapport_d_un_client_somme_les_sites_d_un_article(chef, commande, client_, magasin, riz):
    elements = lire(connecte(chef), f"/rapports/client?client={client_.pk}").json()["elements"]

    par_article = {x["article_code"]: x for x in elements}
    assert len(elements) == 2  # une ligne par magasin et article, tous sites sommés
    assert (par_article["RIZ"]["commandee"], par_article["RIZ"]["reste"]) == ("10.000", "10.000")


def test_les_ruptures_restent_par_article_sommees_sur_les_sites(
    chef, vendeur, commande, magasin, depot, riz
):
    navigateur = connecte(vendeur)
    for site, quantite in ((magasin, "4"), (depot, "6")):
        corps = {
            "cause": "rupture",
            "motif": "Plus de riz",
            "lignes": [{"article": riz.pk, "quantite": quantite, "site": site.pk}],
        }
        reponse = poster(navigateur, f"/commandes/{commande.pk}/annulations", corps)
        assert reponse.status_code == 201, reponse.json()

    elements = lire(connecte(chef), "/rapports/ruptures?depuis=2000-01-01").json()["elements"]

    assert [(x["site_code"], x["article_code"], x["quantite"]) for x in elements] == [
        ("MAG1", "RIZ", "10.000")  # 4 + 6 : le site de la ligne n'y change rien
    ]


# Critère : retour et livraison disent le site de la ligne


def test_la_lecture_des_livraisons_dit_le_site_de_la_ligne_et_celui_de_la_livraison(
    chef, commande, magasin, depot, riz
):
    entree(chef, magasin, (riz, "10"))
    navigateur = connecte(chef)
    livrer(navigateur, commande, ligne_a_livrer(riz, depot, "2", depuis=magasin), motif="Essai")

    (detail,) = lire(navigateur, f"/commandes/{commande.pk}/livraisons").json()["elements"]

    assert detail["site_code"] == "MAG1"
    assert [(x["site_code"], x["livre"]) for x in detail["lignes"]] == [("DEP1", "2.000")]
    assert Operation.objects.filter(nature=Nature.LIVRAISON).count() == 1
