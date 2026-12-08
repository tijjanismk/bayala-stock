"""A-11 : ce que les écrans du stock et des fiches demandent à l'API.

Fichiers Excel du stock et de la fiche (même requête que le JSON), compteurs et
recherche du stock (T258), unité, « pour ou depuis » et commande d'une opération
(T259), lecture d'un article ou d'un client (T260), fiche du plus récent au plus
ancien (T260), noms des fichiers (T261).
"""

import re
import uuid
from datetime import datetime
from decimal import Decimal as D
from io import BytesIO

import pytest
from django.db import connection
from django.test import Client as Navigateur
from django.test.utils import CaptureQueriesContext
from openpyxl import load_workbook
from unites import unite

from commandes.livraisons import livrer
from commandes.models import Commande, Livraison, Retour
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from metier.dates import FUSEAU
from rapports import export
from rapports.export import TYPE_XLSX
from referentiels.models import Article, Client, Site
from stock import api as api_stock
from stock import requetes
from stock.models import Operation, Reception, Transfert
from stock.transferts import envoyer_transfert, recevoir_transfert
from tests.test_api_stock import a, compte, connecte, correction, entree, envoi

pytestmark = pytest.mark.django_db


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def depot(magasin):
    return Site.objects.create(code="DEP1", nom="Dépôt 1", nature="depot", magasin=magasin)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg", unite_id=unite("sac"))


@pytest.fixture
def sucre():
    return Article.objects.create(code="SUC", nom="Sucre en poudre", unite_id=unite("sac"))


@pytest.fixture
def huile():
    return Article.objects.create(code="HUI", nom="Huile 20 L", unite_id=unite("bidon"))


@pytest.fixture
def chef():
    from comptes.models import Utilisateur

    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def client_():
    return Client.objects.create(
        nom="Kiosque Coulibaly", telephone="76000000", quartier="Hamdallaye"
    )


def recevoir(chef, envoi_, site, moment, article, q, motif=""):
    return recevoir_transfert(
        chef,
        transfert=envoi_.pk,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q)],
        motif=motif,
        maintenant=moment,
    ).operation


def livraison_de(chef, magasin, client, article, q, moment):
    commande = creer_commande(
        chef,
        client=client,
        magasin=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite=q)],
        maintenant=moment,
    ).commande
    livraison = livrer(
        chef,
        commande,
        site=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q)],
        maintenant=moment,
    ).livraison
    return commande, livraison


def feuille(reponse):
    assert reponse.status_code == 200, reponse.content
    assert reponse["Content-Type"] == TYPE_XLSX
    return list(load_workbook(BytesIO(reponse.content)).active.iter_rows(values_only=True))


# Stock : compteurs, recherche, unité (T258)


@pytest.fixture
def scenario(chef, magasin, depot, riz, sucre, huile):
    """Au dépôt : riz 10 en stock et 1 en transit ; sucre à zéro (entré puis corrigé) ;
    huile 2 en transit seulement ; deux envois en route. Au magasin : riz 9, huile 3."""
    entree(chef, depot, a(1), riz, "10")
    entree(chef, depot, a(1), sucre, "3")
    correction(chef, depot, a(2), sucre, "-3")
    entree(chef, magasin, a(1), riz, "10")
    entree(chef, magasin, a(1), huile, "5")
    premier = envoi(chef, magasin, depot, a(3), riz, "1")
    second = envoi(chef, magasin, depot, a(5), huile, "2")
    return premier, second


def compteurs(page):
    return page["en_stock"], page["en_transit"], page["envois"], page["a_zero"]


def test_les_compteurs_du_stock_d_un_site_portent_sur_toutes_les_lignes(scenario, depot):
    navigateur = connecte(compte(depot))
    chemin = f"/api/stock/sites/{depot.pk}"

    tout = navigateur.get(chemin).json()
    une_page = navigateur.get(chemin, {"par_page": 1, "page": 2}).json()
    cherche = navigateur.get(chemin, {"recherche": "riz"}).json()

    # riz en stock ; riz et huile en transit, deux envois ; sucre et huile à zéro.
    assert compteurs(tout) == (1, 2, 2, 2)
    assert compteurs(une_page) == compteurs(cherche) == (1, 2, 2, 2)
    assert (tout["total"], une_page["total"], cherche["total"]) == (3, 3, 1)
    assert [e["code"] for e in une_page["elements"]] == ["RIZ"]


def test_les_compteurs_a_une_date_passee(scenario, depot):
    navigateur = connecte(compte(depot))
    chemin = f"/api/stock/sites/{depot.pk}"

    avant_le_second = navigateur.get(chemin, {"jour": "2026-09-04"}).json()
    avant_tout = navigateur.get(chemin, {"jour": "2026-09-01"}).json()

    assert compteurs(avant_le_second) == (1, 1, 1, 1)  # le sucre, corrigé le 2
    assert compteurs(avant_tout) == (2, 0, 0, 0)


def test_une_reception_fait_baisser_le_nombre_d_envois(scenario, chef, depot, riz):
    premier, _ = scenario
    recevoir(chef, premier, depot, a(6), riz, "1")

    page = connecte(compte(depot)).get(f"/api/stock/sites/{depot.pk}").json()

    # Le riz reçu n'est plus en transit ; reste l'envoi d'huile. Sucre et huile à zéro.
    assert compteurs(page) == (1, 1, 1, 2)


def test_les_compteurs_du_stock_total(scenario, magasin, depot):
    page = connecte(compte(magasin, depot)).get("/api/stock/total").json()

    # Riz 9 + 10 + 1 ; huile 3 + 2 en transit ; sucre 0 : le transit est compté au total.
    assert compteurs(page) == (2, 2, 2, 1)


def test_les_compteurs_du_total_ne_suivent_ni_la_page_ni_la_recherche(scenario, magasin, depot):
    navigateur = connecte(compte(magasin, depot))

    une_page = navigateur.get("/api/stock/total", {"par_page": 1, "page": 3}).json()
    cherche = navigateur.get("/api/stock/total", {"recherche": "sucre"}).json()

    assert compteurs(une_page) == compteurs(cherche) == (2, 2, 2, 1)
    assert [e["code"] for e in une_page["elements"]] == ["SUC"]
    assert ([e["code"] for e in cherche["elements"]], cherche["total"]) == (["SUC"], 1)


def test_un_envoi_de_plusieurs_articles_compte_pour_un(chef, magasin, depot, riz, huile):
    entree(chef, magasin, a(1), riz, "10")
    entree(chef, magasin, a(1), huile, "10")
    envoyer_transfert(
        chef,
        site=magasin,
        site_destination=depot,
        date_reelle=a(2),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "3"), (huile.pk, "2")],
        maintenant=a(2),
    )

    page = connecte(compte(depot)).get(f"/api/stock/sites/{depot.pk}").json()

    assert (page["en_transit"], page["envois"]) == (2, 1)


def test_une_reception_avec_ecart_eteint_l_envoi(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    premier = envoi(chef, magasin, depot, a(2), riz, "3")
    recevoir(chef, premier, depot, a(3), riz, "2", "Un sac manquant")  # écart de 1

    page = connecte(compte(depot)).get(f"/api/stock/sites/{depot.pk}").json()

    assert compteurs(page) == (1, 0, 0, 0)
    assert [(e["disponible"], e["transit"]) for e in page["elements"]] == [("2.000", "0.000")]


def test_voir_stock_tous_sites_donne_les_compteurs_d_un_autre_site(scenario, magasin, depot):
    lecteur = compte(magasin, droits=["comptes.voir_stock_tous_sites"])

    page = connecte(lecteur).get(f"/api/stock/sites/{depot.pk}").json()

    assert compteurs(page) == (1, 2, 2, 2)


@pytest.mark.parametrize("mot", ["riz", "RIZ", "50 kg", " Riz "])
def test_la_recherche_lit_le_code_ou_le_nom_sans_la_casse(scenario, depot, mot):
    page = connecte(compte(depot)).get(f"/api/stock/sites/{depot.pk}", {"recherche": mot}).json()

    assert [e["code"] for e in page["elements"]] == ["RIZ"]


def test_une_recherche_trop_longue_rend_422(depot):
    reponse = connecte(compte(depot)).get(f"/api/stock/sites/{depot.pk}", {"recherche": "x" * 101})

    assert reponse.status_code == 422


def test_chaque_ligne_de_stock_porte_l_unite(scenario, magasin, depot):
    navigateur = connecte(compte(magasin, depot))

    du_site = navigateur.get(f"/api/stock/sites/{depot.pk}").json()
    total = navigateur.get("/api/stock/total", {"jour": "2026-09-05"}).json()

    attendu = {"HUI": "bidon", "RIZ": "sac", "SUC": "sac"}
    assert {e["code"]: e["unite"] for e in du_site["elements"]} == attendu
    assert {e["code"]: e["unite"] for e in total["elements"]} == attendu


# Fichiers Excel du stock (point 1)


def test_le_fichier_du_stock_d_un_site_rend_les_lignes_du_json(scenario, depot):
    navigateur = connecte(compte(depot))
    filtres = {"jour": "2026-09-05", "recherche": "u"}  # « Sucre », « Huile »

    json_ = navigateur.get(f"/api/stock/sites/{depot.pk}", filtres).json()
    reponse = navigateur.get(f"/api/stock/sites/{depot.pk}.xlsx", filtres)
    lignes = feuille(reponse)

    assert lignes[0] == ("Code", "Article", "Unité", "Disponible", "En transit", "Total")
    assert lignes[1:] == [
        (e["code"], e["nom"], e["unite"], D(e["disponible"]), D(e["transit"]), D(e["total"]))
        for e in json_["elements"]
    ]
    assert [ligne[0] for ligne in lignes[1:]] == ["HUI", "SUC"]
    assert reponse["Content-Disposition"] == 'attachment; filename="stock_DEP1_2026-09-05.xlsx"'


def test_le_fichier_du_stock_total_rend_les_lignes_du_json(scenario, magasin, depot):
    navigateur = connecte(compte(magasin, depot))

    rien = {"jour": "2026-09-05", "recherche": "sac"}  # aucun code ni nom ne le contient
    deux = {"jour": "2026-09-05", "recherche": "i"}  # « Riz », « Huile »

    for demande, codes in [(rien, []), (deux, ["HUI", "RIZ"])]:
        json_ = navigateur.get("/api/stock/total", demande).json()
        lignes = feuille(navigateur.get("/api/stock/total.xlsx", demande))
        assert lignes[1:] == [
            (e["code"], e["nom"], e["unite"], D(e["disponible"]), D(e["transit"]), D(e["total"]))
            for e in json_["elements"]
        ]
        assert [ligne[0] for ligne in lignes[1:]] == codes
    reponse = navigateur.get("/api/stock/total.xlsx", {"jour": "2026-09-05"})
    assert len(feuille(reponse)) == 4  # en-têtes et trois articles
    assert reponse["Content-Disposition"] == 'attachment; filename="stock_total_2026-09-05.xlsx"'


def test_les_fichiers_du_stock_ferment_leur_porte(scenario, magasin, depot, riz):
    autre = connecte(compte(depot))

    assert statut_sans_session(f"/api/stock/sites/{depot.pk}.xlsx") == 401
    assert statut_sans_session("/api/stock/total.xlsx") == 401
    assert statut_sans_session(f"/api/stock/articles/{riz.pk}.xlsx") == 401
    assert autre.get(f"/api/stock/sites/{magasin.pk}.xlsx").status_code == 403
    assert autre.get(f"/api/stock/articles/{riz.pk}.xlsx", {"site": magasin.pk}).status_code == 403
    inconnu = autre.get("/api/stock/articles/999999.xlsx")
    assert (inconnu.status_code, inconnu.json()) == (404, {"detail": "Article inconnu."})


def statut_sans_session(chemin):
    return Navigateur().get(chemin).status_code


def a_la_seconde(texte):
    """Une date du JSON comme Excel la relit : à Bamako, sans fuseau, à la seconde."""
    return datetime.fromisoformat(texte).astimezone(FUSEAU).replace(tzinfo=None, microsecond=0)


def test_les_trois_fichiers_refusent_au_dela_du_plafond(scenario, magasin, depot, riz, monkeypatch):
    monkeypatch.setattr(export, "MAX_LIGNES", 1)
    lues = []
    vraie = api_stock.fiche_article

    def espion(*args, **options):
        lignes = vraie(*args, **options)
        lues.append((options["limite"], len(lignes)))
        return lignes

    monkeypatch.setattr(api_stock, "fiche_article", espion)
    navigateur = connecte(compte(magasin, depot))

    for chemin in (
        f"/api/stock/sites/{depot.pk}.xlsx",
        "/api/stock/total.xlsx",
        f"/api/stock/articles/{riz.pk}.xlsx?site={magasin.pk}",
    ):
        reponse = navigateur.get(chemin)
        assert reponse.status_code == 422, chemin
        assert reponse.json()["detail"] == export.MESSAGE_TROP_DE_LIGNES
    # La fiche du magasin a 3 mouvements : n'en sont lus que le plafond plus un.
    assert lues == [(2, 2)]


# Fiche : ordre, unité, site, pour ou depuis (T259, T260)


def test_la_page_1_de_la_fiche_rend_les_mouvements_les_plus_recents(chef, magasin, riz):
    for jour, q in [(1, "10"), (2, "5"), (3, "2")]:
        entree(chef, magasin, a(jour), riz, q)
    correction(chef, magasin, a(4), riz, "-4")
    navigateur = connecte(compte(magasin))
    chemin = f"/api/stock/articles/{riz.pk}"

    fiche = navigateur.get(chemin, {"site": magasin.pk}).json()
    premiere = navigateur.get(chemin, {"site": magasin.pk, "par_page": 2}).json()
    seconde = navigateur.get(chemin, {"site": magasin.pk, "par_page": 2, "page": 2}).json()

    # Même « stock après » qu'avant l'inversion : celui de chaque mouvement.
    assert [(e["quantite"], e["stock_apres"]) for e in fiche["elements"]] == [
        ("-4.000", "13.000"),
        ("2.000", "17.000"),
        ("5.000", "15.000"),
        ("10.000", "10.000"),
    ]
    assert premiere["elements"] + seconde["elements"] == fiche["elements"]
    assert (fiche["unite"], fiche["code"], fiche["total"]) == ("sac", "RIZ", 4)


def test_la_fiche_dit_le_site_et_le_client_d_une_livraison_et_d_un_retour(
    chef, magasin, riz, client_
):
    entree(chef, magasin, a(1), riz, "10")
    commande, livraison = livraison_de(chef, magasin, client_, riz, "4", a(2))
    recevoir_retour(
        chef,
        livraison=livraison,
        site=magasin,
        date_reelle=a(3),
        cle=uuid.uuid4(),
        cause="client",
        motif="Sacs mouillés",
        lignes=[(riz.pk, "1")],
        maintenant=a(3),
    )

    fiche = (
        connecte(compte(magasin)).get(f"/api/stock/articles/{riz.pk}", {"site": magasin.pk}).json()
    )

    retour_, livre, entre = fiche["elements"]
    attendu = (client_.pk, "Kiosque Coulibaly", "Hamdallaye", None)
    for ligne in (retour_, livre):
        assert (
            ligne["client_id"],
            ligne["client_nom"],
            ligne["client_quartier"],
            ligne["autre_site_id"],
        ) == attendu
    assert (retour_["nature"], livre["nature"]) == ("retour", "livraison")
    assert (entre["client_id"], entre["autre_site_id"]) == (None, None)
    assert (entre["site_code"], entre["site_nom"]) == ("MAG1", "Magasin 1")
    assert "76000000" not in str(fiche)  # jamais le téléphone (T215)


def autre_site(ligne):
    return ligne["site_id"], ligne["en_transit"], ligne["autre_site_id"], ligne["autre_site_nom"]


# Les dates d'`a()` sont fixes (septembre 2026) : sans période, la fiche tous sites ne lit que
# les 90 derniers jours (T189) et les perdrait avec le temps (T667).
DEPUIS = {"depuis": "2026-09-01"}


def test_la_fiche_dit_l_autre_site_d_un_envoi_et_de_sa_reception(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    premier = envoi(chef, magasin, depot, a(2), riz, "3")
    recevoir(chef, premier, depot, a(3), riz, "3")

    fiche = connecte(compte(magasin, depot)).get(f"/api/stock/articles/{riz.pk}", DEPUIS).json()

    lignes = [(e["nature"], *autre_site(e)) for e in fiche["elements"] if e["nature"] != "entree"]
    assert sorted(lignes) == sorted(
        [
            ("envoi", magasin.pk, False, depot.pk, "Dépôt 1"),  # vers la destination
            ("envoi", depot.pk, True, magasin.pk, "Magasin 1"),  # depuis l'origine
            ("reception", depot.pk, False, magasin.pk, "Magasin 1"),
            ("reception", depot.pk, True, magasin.pk, "Magasin 1"),
        ]
    )
    assert all(e["client_id"] is None for e in fiche["elements"])


def test_la_fiche_dit_l_autre_site_d_un_retour_a_l_expediteur(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    premier = envoi(chef, magasin, depot, a(2), riz, "3")
    recevoir(chef, premier, magasin, a(3), riz, "3", "Camion en panne")  # retour à l'expéditeur

    fiche = connecte(compte(magasin, depot)).get(f"/api/stock/articles/{riz.pk}", DEPUIS).json()

    receptions = [autre_site(e) for e in fiche["elements"] if e["nature"] == "reception"]
    assert sorted(receptions) == sorted(
        [
            (magasin.pk, False, depot.pk, "Dépôt 1"),  # rentré au magasin, depuis le dépôt
            (depot.pk, True, magasin.pk, "Magasin 1"),  # le transit du dépôt s'éteint
        ]
    )


def test_un_retour_a_l_expediteur_lu_d_un_seul_cote(chef, magasin, depot, riz):
    entree(chef, magasin, a(1), riz, "10")
    premier = envoi(chef, magasin, depot, a(2), riz, "3")
    recevoir(chef, premier, magasin, a(3), riz, "3", "Camion en panne")

    def receptions(*sites, site):
        fiche = connecte(compte(*sites)).get(f"/api/stock/articles/{riz.pk}", {"site": site.pk})
        return sorted(
            (e["site_id"], e["en_transit"], e["autre_site_id"], e["stock_apres"])
            for e in fiche.json()["elements"]
            if e["nature"] == "reception"
        )

    # L'origine lit sa réception et le transit éteint au dépôt, sans son « stock après ».
    assert receptions(magasin, site=magasin) == sorted(
        [(magasin.pk, False, depot.pk, "10.000"), (depot.pk, True, magasin.pk, None)]
    )
    # La destination lit le transit éteint sur son site ; l'autre site est l'origine.
    assert receptions(depot, site=depot) == [(depot.pk, True, magasin.pk, "0.000")]


def test_l_origine_lit_le_code_et_le_nom_du_site_qui_recoit(chef, magasin, depot, riz):
    """Ce qu'un utilisateur voit d'un site qu'il ne lit pas : son id, son code et son nom,
    comme dans `/transferts` (ADR 0009), jamais son « stock après »."""
    entree(chef, magasin, a(1), riz, "10")
    envoi(chef, magasin, depot, a(2), riz, "3")

    fiche = (
        connecte(compte(magasin)).get(f"/api/stock/articles/{riz.pk}", {"site": magasin.pk}).json()
    )

    transit_ = next(e for e in fiche["elements"] if e["en_transit"])
    assert (transit_["site_id"], transit_["site_code"], transit_["site_nom"]) == (
        depot.pk,
        "DEP1",
        "Dépôt 1",
    )
    assert (transit_["autre_site_id"], transit_["stock_apres"]) == (magasin.pk, None)


def test_le_fichier_de_la_fiche_rend_les_lignes_du_json(chef, magasin, depot, riz, client_):
    entree(chef, magasin, a(1), riz, "10")
    livraison_de(chef, magasin, client_, riz, "4", a(2))
    envoi(chef, magasin, depot, a(3), riz, "2")
    navigateur = connecte(compte(magasin))
    filtres = {"site": magasin.pk, "depuis": "2026-09-01", "jusqua": "2026-09-30"}

    json_ = navigateur.get(f"/api/stock/articles/{riz.pk}", filtres).json()
    reponse = navigateur.get(f"/api/stock/articles/{riz.pk}.xlsx", filtres)
    lignes = feuille(reponse)

    assert lignes[0] == (
        "Date du geste",
        "Site",
        "Geste",
        "Numéro",
        "Quantité",
        "En transit",
        "Stock après",
        "Par",
        "Pour ou depuis",
        "Motif",
        "Référence",
        "Date de saisie",
        "Remplacé par",  # A-21 (T944), comme le journal
        "Remplace",
    )
    geste = {"envoi": "envoi", "livraison": "livraison", "entree": "entrée"}
    assert lignes[1:] == [
        (
            a_la_seconde(e["date_reelle"]),
            e["site_nom"],
            geste[e["nature"]],
            e["numero"],
            D(e["quantite"]),
            "oui" if e["en_transit"] else "non",
            None if e["stock_apres"] is None else D(e["stock_apres"]),
            e["auteur"],
            e["client_nom"] or e["autre_site_nom"],
            e["motif"] or None,
            e["reference"] or None,
            a_la_seconde(e["date_saisie"]),
            e["remplacee_par_numero"],
            e["remplace_numero"],
        )
        for e in json_["elements"]
    ]
    assert [(ligne[1], ligne[2], ligne[6], ligne[8]) for ligne in lignes[1:]] == [
        ("Dépôt 1", "envoi", None, "Magasin 1"),
        ("Magasin 1", "envoi", D("4"), "Dépôt 1"),
        ("Magasin 1", "livraison", D("6"), "Kiosque Coulibaly"),
        ("Magasin 1", "entrée", D("10"), None),
    ]
    # Le numéro du serveur (ADR 0018), préfixe de la nature et clé de l'opération (A-15).
    prefixe = {"envoi": "ENV", "livraison": "LIV", "entree": "ENT"}
    assert [ligne[3] for ligne in lignes[1:]] == [
        f"{prefixe[e['nature']]}-{e['operation_id']}" for e in json_["elements"]
    ]
    assert reponse["Content-Disposition"] == (
        'attachment; filename="fiche_RIZ_MAG1_2026-09-01_au_2026-09-30.xlsx"'
    )


# Détail d'une opération : unité, commande et client (T259)


def test_le_detail_d_une_livraison_dit_sa_commande_et_son_client(chef, magasin, riz, client_):
    entree(chef, magasin, a(1), riz, "10")
    commande, livraison = livraison_de(chef, magasin, client_, riz, "4", a(2))
    retour_ = recevoir_retour(
        chef,
        livraison=livraison,
        site=magasin,
        date_reelle=a(3),
        cle=uuid.uuid4(),
        cause="client",
        motif="Sacs mouillés",
        lignes=[(riz.pk, "1")],
        maintenant=a(3),
    ).retour
    navigateur = connecte(compte(magasin))

    livre = navigateur.get(f"/api/operations/{livraison.pk}").json()
    repris = navigateur.get(f"/api/operations/{retour_.pk}").json()

    for detail in (livre, repris):
        assert (
            detail["commande_id"],
            detail["client_id"],
            detail["client_nom"],
            detail["client_quartier"],
        ) == (commande.pk, client_.pk, "Kiosque Coulibaly", "Hamdallaye")
        assert "telephone" not in detail and "76000000" not in str(detail)
    assert livre["lignes"][0]["unite"] == "sac"


def test_le_detail_d_une_livraison_coute_autant_de_requetes_qu_une_entree(
    chef, magasin, riz, client_
):
    operation = entree(chef, magasin, a(1), riz, "10")
    _, livraison = livraison_de(chef, magasin, client_, riz, "4", a(2))
    navigateur = connecte(compte(magasin))
    navigateur.get(f"/api/operations/{operation.pk}")  # session chargée une fois

    nombres = []
    for pk in (operation.pk, livraison.pk):
        with CaptureQueriesContext(connection) as lues:
            assert navigateur.get(f"/api/operations/{pk}").status_code == 200
        nombres.append(len(lues))

    assert nombres[0] == nombres[1]  # commande et client dans la requête de l'opération


def test_le_detail_d_une_entree_n_a_ni_commande_ni_client(chef, magasin, riz):
    operation = entree(chef, magasin, a(1), riz, "10")

    detail = connecte(compte(magasin)).get(f"/api/operations/{operation.pk}").json()

    assert (detail["commande_id"], detail["client_id"], detail["client_nom"]) == (None, None, None)


# Un article, un client (T260)


def test_un_article_et_un_client_se_lisent_seuls_archives_compris(magasin):
    article = Article.objects.create(code="ARC", nom="Ancien", unite_id=unite("sac"), archive=True)
    client = Client.objects.create(nom="Ancien client", quartier="Médine", archive=True)
    navigateur = connecte(compte())  # aucun site : la lecture est globale

    lu = navigateur.get(f"/api/articles/{article.pk}")
    client_lu = navigateur.get(f"/api/clients/{client.pk}")

    assert (lu.status_code, lu.json()) == (
        200,
        {"id": article.pk, "code": "ARC", "nom": "Ancien", "unite": "sac", "archive": True},
    )
    assert client_lu.status_code == 200
    assert (client_lu.json()["nom"], client_lu.json()["archive"]) == ("Ancien client", True)


def test_un_article_ou_un_client_inconnu_rend_404_et_sans_session_401():
    navigateur = connecte(compte())

    article = navigateur.get("/api/articles/999999")
    client = navigateur.get("/api/clients/999999")

    assert (article.status_code, article.json()) == (404, {"detail": "Article inconnu."})
    assert (client.status_code, client.json()) == (404, {"detail": "Client inconnu."})
    assert statut_sans_session("/api/articles/1") == 401
    assert statut_sans_session("/api/clients/1") == 401


def test_un_identifiant_hors_des_bornes_rend_404_et_non_500():
    navigateur = connecte(compte())

    for chemin in ("/api/articles/", "/api/clients/"):
        for pk in (2**63, -(2**63) - 1, 10**30):
            reponse = navigateur.get(f"{chemin}{pk}")
            assert reponse.status_code == 404, (chemin, pk, reponse.content)


# Tables que la requête SQL de la fiche lit sans passer par l'ORM (T262)


def test_les_tables_lues_par_la_fiche_sont_celles_des_modeles():
    """`FICHE` lit en SQL brut des tables de `commandes` et de `stock` : un renommage de
    table ou de colonne casserait la fiche à l'exécution seulement ; ce test le dit avant."""
    tables = [
        (Retour, "rt"),
        (Livraison, "l"),
        (Commande, "c"),
        (Client, "cl"),
        (Site, "s"),
        (Reception, "r"),
        (Transfert, "t"),
        (Operation, "o"),
    ]
    for modele, alias in tables:
        assert re.search(rf"\b{modele._meta.db_table} {alias}\b", requetes.FICHE), modele
    colonnes = [
        ("rt", Retour, "operation"),
        ("rt", Retour, "livraison"),
        ("l", Livraison, "operation"),
        ("l", Livraison, "commande"),
        ("c", Commande, "client"),
        ("r", Reception, "operation"),
        ("r", Reception, "transfert"),
        ("t", Transfert, "operation"),
        ("t", Transfert, "site_destination"),
        ("cl", Client, "quartier"),
    ]
    for alias, modele, champ in colonnes:
        texte = f"{alias}.{modele._meta.get_field(champ).column}"
        assert texte in requetes.FICHE, texte
