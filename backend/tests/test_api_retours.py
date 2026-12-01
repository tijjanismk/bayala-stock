"""A-4 : retour depuis une livraison et lecture des livraisons d'une commande (T200 à T203).

Les gestes sont datés à l'heure du serveur (aucun « maintenant − n minutes »)."""

import uuid
from datetime import datetime
from decimal import Decimal as D

import pytest
from django.utils import timezone

from commandes.livraisons import livrer
from commandes.models import Retour
from commandes.services import LigneDemandee, creer_commande
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Operation, Solde
from tests.test_api_transferts import compte, connecte, lire, poster

pytestmark = pytest.mark.django_db

RETOUR = "commandes.recevoir_retour"


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def autre_magasin():
    return Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def client_():
    return Client.objects.create(nom="Boutique Diarra")


@pytest.fixture
def chef():
    from comptes.models import Utilisateur

    return Utilisateur.objects.create_superuser(username="chef")


def livraison_sur(chef, magasin, client, article, q="10"):
    maintenant = timezone.now()
    commande = creer_commande(
        chef,
        client=client,
        magasin=magasin,
        date_reelle=maintenant,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite=q)],
    ).commande
    saisir_entree(
        chef, site=magasin, date_reelle=maintenant, cle=uuid.uuid4(), lignes=[(article.pk, q)]
    )
    return livrer(
        chef,
        commande,
        site=magasin,
        date_reelle=maintenant,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q)],
    ).livraison


@pytest.fixture
def livraison(chef, magasin, client_, riz):
    return livraison_sur(chef, magasin, client_, riz)


def retour(site, article, q, *, cause="client", motif="Sacs mouillés", **autres):
    return {
        "site": site.pk,
        "cause": cause,
        "motif": motif,
        "lignes": [{"article": article.pk, "quantite": q}],
        **autres,
    }


@pytest.fixture
def magasinier(magasin):
    return connecte(compte(magasin, droits=[RETOUR]))


def test_un_retour_remet_en_stock_et_rend_son_detail(livraison, magasin, riz, magasinier):
    reponse = poster(magasinier, f"/livraisons/{livraison.pk}/retours", retour(magasin, riz, "3"))
    assert reponse.status_code == 201, reponse.json()
    corps = reponse.json()
    assert corps["livraison_id"] == livraison.pk
    assert corps["commande_id"] == livraison.commande_id
    assert corps["site_id"] == magasin.pk
    assert (corps["cause"], corps["motif"]) == ("client", "Sacs mouillés")
    assert corps["lignes"] == [
        {
            "article_id": riz.pk,
            "site_id": magasin.pk,
            "site_code": magasin.code,
            "quantite": "3.000",
        }
    ]
    assert Solde.objects.get(site=magasin, article=riz).quantite == D("3")


def test_un_retour_au_dela_du_livre_rend_422(livraison, magasin, riz, magasinier):
    reponse = poster(magasinier, f"/livraisons/{livraison.pk}/retours", retour(magasin, riz, "11"))
    assert reponse.status_code == 422
    assert reponse.json()["lignes"][0]["rang"] == 1
    assert not Retour.objects.exists()


def test_un_retour_sans_motif_rend_422(livraison, magasin, riz, magasinier):
    corps = retour(magasin, riz, "1", motif="")
    reponse = poster(magasinier, f"/livraisons/{livraison.pk}/retours", corps)
    assert reponse.status_code == 422
    assert "motif" in reponse.json()["champs"]


@pytest.mark.parametrize("cause", ["client", "erreur_saisie"])
def test_sans_date_reelle_le_retour_prend_l_heure_du_serveur(
    livraison, magasin, riz, magasinier, cause
):
    avant = timezone.now()
    corps = retour(magasin, riz, "2", cause=cause)
    reponse = poster(magasinier, f"/livraisons/{livraison.pk}/retours", corps)
    apres = timezone.now()
    assert reponse.status_code == 201, reponse.json()
    # Lue en base : la date que le serveur a écrite, sans passer par le JSON.
    assert avant <= Operation.objects.get(pk=reponse.json()["operation_id"]).date_reelle <= apres


def test_une_livraison_d_un_autre_site_se_lit_comme_une_inconnue(
    chef, autre_magasin, client_, riz, magasin, magasinier
):
    ailleurs = livraison_sur(chef, autre_magasin, client_, riz)
    autre_site = poster(magasinier, f"/livraisons/{ailleurs.pk}/retours", retour(magasin, riz, "1"))
    inconnue = poster(magasinier, "/livraisons/999999/retours", retour(magasin, riz, "1"))
    assert autre_site.status_code == inconnue.status_code == 404
    assert autre_site.json() == inconnue.json() == {"detail": "Livraison inconnue."}


def test_le_site_saisi_doit_etre_celui_de_la_livraison(livraison, magasin, autre_magasin, riz):
    partout = connecte(compte(magasin, autre_magasin, droits=[RETOUR]))
    reponse = poster(
        partout, f"/livraisons/{livraison.pk}/retours", retour(autre_magasin, riz, "1")
    )
    assert reponse.status_code == 422


def test_sans_cle_400_rejeu_meme_corps_autre_livraison_409(
    chef, livraison, magasin, client_, riz, magasinier
):
    chemin = f"/livraisons/{livraison.pk}/retours"
    assert poster(magasinier, chemin, retour(magasin, riz, "1"), cle=None).status_code == 400
    cle = str(uuid.uuid4())
    premier = poster(magasinier, chemin, retour(magasin, riz, "1"), cle=cle)
    second = poster(magasinier, chemin, retour(magasin, riz, "1"), cle=cle)
    assert premier.status_code == second.status_code == 201
    assert premier.json() == second.json()

    autre = livraison_sur(chef, magasin, client_, riz)
    reponse = poster(
        magasinier, f"/livraisons/{autre.pk}/retours", retour(magasin, riz, "1"), cle=cle
    )
    assert reponse.status_code == 409
    assert not Retour.objects.filter(livraison=autre).exists()


@pytest.mark.parametrize(
    ("modifier", "champ"),
    [
        ({"site": True}, "site"),
        ({"site": 1.0}, "site"),
        ({"cause": "rupture"}, "cause"),
        ({"motif": 5}, "motif"),
        ({"date_reelle": 0}, "date_reelle"),
        ({"date_reelle": "1700000000"}, "date_reelle"),
        ({"date_saisie": "2026-11-20T10:00:00+00:00"}, "date_saisie"),
        ({"lignes": [{"article": True, "quantite": "1"}]}, "article"),
        ({"lignes": [{"article": 1, "quantite": 1}]}, "quantite"),
    ],
)
def test_un_retour_refuse_une_saisie_lache(livraison, magasin, riz, magasinier, modifier, champ):
    corps = {**retour(magasin, riz, "1"), **modifier}
    reponse = poster(magasinier, f"/livraisons/{livraison.pk}/retours", corps)
    assert reponse.status_code == 422
    assert champ in reponse.json()["champs"]


# Livraisons d'une commande (T200)


def test_les_livraisons_d_une_commande_disent_le_retournable(livraison, magasin, riz, magasinier):
    poster(magasinier, f"/livraisons/{livraison.pk}/retours", retour(magasin, riz, "4"))
    reponse = lire(magasinier, f"/commandes/{livraison.commande_id}/livraisons")
    assert reponse.status_code == 200, reponse.json()
    corps = reponse.json()
    assert corps["total"] == 1
    (detail,) = corps["elements"]
    assert detail["id"] == livraison.pk
    assert detail["site_id"] == magasin.pk
    # À la microseconde (T204) : la date relue est exactement celle de la livraison.
    assert datetime.fromisoformat(detail["date_reelle"]) == livraison.operation.date_reelle
    assert detail["lignes"] == [
        {
            "site_id": magasin.pk,
            "site_code": magasin.code,
            "article_id": riz.pk,
            "article_code": "RIZ",
            "article_nom": "Riz 50 kg",
            "livre": "10.000",
            "retourne": "4.000",
            "retournable": "6.000",
        }
    ]


def test_les_livraisons_d_une_commande_d_un_autre_site_rendent_404(
    chef, autre_magasin, client_, riz, magasinier
):
    ailleurs = livraison_sur(chef, autre_magasin, client_, riz)
    reponse = lire(magasinier, f"/commandes/{ailleurs.commande_id}/livraisons")
    assert reponse.status_code == 404
    assert reponse.json() == {"detail": "Commande inconnue."}


def test_une_reprise_datee_de_la_livraison_relue_par_l_api(livraison, magasin, riz):
    """T117, T204 : la date de la livraison, lue par l'API puis renvoyée telle quelle pour
    une reprise, n'est pas refusée comme antérieure à la livraison."""
    chef_ = connecte(compte(magasin, droits=[RETOUR, "stock.antidater"]))
    lue = lire(chef_, f"/commandes/{livraison.commande_id}/livraisons").json()
    date_livraison = lue["elements"][0]["date_reelle"]
    assert date_livraison.endswith("Z")  # UTC, comme avant
    corps = retour(magasin, riz, "1", cause="erreur_saisie", date_reelle=date_livraison)
    reponse = poster(chef_, f"/livraisons/{livraison.pk}/retours", corps)
    assert reponse.status_code == 201, reponse.json()
    assert datetime.fromisoformat(reponse.json()["date_reelle"]) == livraison.operation.date_reelle


def test_les_livraisons_d_une_commande_se_paginent(chef, magasin, client_, riz, magasinier):
    maintenant = timezone.now()
    commande = creer_commande(
        chef,
        client=client_,
        magasin=magasin,
        date_reelle=maintenant,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=riz.pk, quantite="10")],
    ).commande
    saisir_entree(
        chef, site=magasin, date_reelle=maintenant, cle=uuid.uuid4(), lignes=[(riz.pk, "10")]
    )
    livraisons = [
        livrer(
            chef,
            commande,
            site=magasin,
            date_reelle=maintenant,
            cle=uuid.uuid4(),
            lignes=[(riz.pk, q)],
        ).livraison.pk
        for q in ("4", "6")
    ]
    pages = [
        lire(magasinier, f"/commandes/{commande.pk}/livraisons?par_page=1&page={n}").json()
        for n in (1, 2)
    ]
    assert [p["total"] for p in pages] == [2, 2]
    assert [p["elements"][0]["id"] for p in pages] == livraisons
