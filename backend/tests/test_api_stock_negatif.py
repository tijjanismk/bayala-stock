"""A-30 : l'API du stock négatif (ADR 0027 : B2 avertir sans bloquer, C2 filtre des négatifs).

Critères de la ligne A-30 du plan :
- avertissement rendu par ligne : chaque route d'écriture dit, sur ses lignes, le stock écrit
  après le geste quand il est négatif (`stock_negatif`), et ne dit rien sinon ; rien au
  rejeu d'une clé (T1043, T1063) ; le site lu est celui de l'opération (T1060), les deux
  sites d'un déplacement (T1061), le corrigé puis la contre-passation d'un remplacement (T1062) ;
- filtre des négatifs (`negatifs`) : mêmes lignes à l'écran et dans l'Excel, pour un site,
  pour le total et à une date (T1065) ; les compteurs ne changent pas ;
- bilan et journal (« stock après ») lus avec des stocks négatifs, écran et Excel.
"""

import json
import uuid
from datetime import timedelta
from decimal import Decimal as D
from io import BytesIO

import pytest
from django.test import Client as Navigateur
from django.utils import timezone
from openpyxl import load_workbook

from commandes.livraisons import livrer
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from metier.dates import jour_a_bamako
from rapports.bilan import COLONNES_BILAN
from referentiels.models import Article, Client, Site
from stock.avertissement import stocks_negatifs
from stock.corrections import corriger_stock
from stock.deplacements import preparer_deplacement
from stock.entrees import saisir_entree
from stock.models import Solde
from stock.services import StockApres
from stock.stock_initial import importer_stock_initial

pytestmark = pytest.mark.django_db


# Données


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature="magasin")


@pytest.fixture
def depot(magasin):
    return Site.objects.create(code="D1", nom="Kalaban", nature="depot", magasin=magasin)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg")


@pytest.fixture
def sucre():
    return Article.objects.create(code="SUC", nom="Sucre 25 kg")


@pytest.fixture
def client_():
    return Client.objects.create(nom="Awa Traoré")


@pytest.fixture
def chef(django_user_model):
    return django_user_model.objects.create_superuser("chef")


@pytest.fixture
def navigateur(chef):
    navigateur = Navigateur()
    navigateur.force_login(chef)
    return navigateur


def il_y_a(**duree):
    return timezone.now() - timedelta(**duree)


def poster(navigateur, chemin, donnees, cle=None):
    reponse = navigateur.post(
        f"/api{chemin}",
        json.dumps(donnees),
        content_type="application/json",
        headers={"Idempotency-Key": cle or str(uuid.uuid4())},
    )
    assert reponse.status_code == 201, reponse.content
    return reponse.json()


def lire(navigateur, chemin, **filtres):
    reponse = navigateur.get(f"/api{chemin}", filtres)
    assert reponse.status_code == 200, reponse.content
    return reponse


def correction(chef, site, *lignes, moment=None):
    return corriger_stock(
        chef,
        site=site,
        date_reelle=moment or il_y_a(hours=2),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
        motif="Essai",
    ).operation


def entree(chef, site, *lignes, moment=None):
    return saisir_entree(
        chef,
        site=site,
        date_reelle=moment or il_y_a(hours=2),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    ).operation


def commande(chef, client, magasin, *lignes):
    """Lignes : (article, quantité) sur le magasin, ou (article, quantité, site)."""
    return creer_commande(
        chef,
        client=client,
        magasin=magasin,
        date_reelle=il_y_a(hours=1),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(
                article=x[0].pk, quantite=D(x[1]), site=(x[2] if len(x) > 2 else magasin).pk
            )
            for x in lignes
        ],
    ).commande


def livraison(chef, cmd, site, *lignes):
    return livrer(
        chef,
        cmd.pk,
        site=site,
        date_reelle=il_y_a(minutes=50),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    ).livraison


def retour(chef, livree, site, *lignes):
    return recevoir_retour(
        chef,
        livree,
        site=site,
        date_reelle=il_y_a(minutes=40),
        cle=uuid.uuid4(),
        cause="client",
        motif="Sacs mouillés",
        lignes=[(a.pk, q) for a, q in lignes],
    ).retour


def solde(site, article):
    return Solde.objects.get(site=site, article=article).quantite


def par_article(lignes, cle="article_id"):
    return {ligne[cle]: ligne for ligne in lignes}


# Avertissement : entrée et correction


def test_une_correction_qui_rend_un_stock_negatif_le_dit_sur_sa_ligne(
    navigateur, magasin, riz, mil
):
    corps = poster(
        navigateur,
        "/stock/corrections",
        {
            "site": magasin.pk,
            "motif": "Casse",
            "lignes": [{"article": riz.pk, "quantite": "-5"}, {"article": mil.pk, "quantite": "2"}],
        },
    )
    lignes = par_article(corps["lignes"])
    assert lignes[riz.pk]["stock_negatif"] == "-5.000"
    assert "stock_negatif" not in lignes[mil.pk]  # stock positif : rien n'est dit
    assert solde(magasin, riz) == D("-5")  # un avertissement, jamais un refus


def test_une_entree_qui_laisse_le_stock_negatif_le_dit_et_un_stock_nul_ne_dit_rien(
    navigateur, chef, magasin, riz, mil
):
    correction(chef, magasin, (riz, "-10"), (mil, "-3"))
    corps = poster(
        navigateur,
        "/stock/entrees",
        {
            "site": magasin.pk,
            "lignes": [{"article": riz.pk, "quantite": "3"}, {"article": mil.pk, "quantite": "3"}],
        },
    )
    lignes = par_article(corps["lignes"])
    assert lignes[riz.pk]["stock_negatif"] == "-7.000"
    assert "stock_negatif" not in lignes[mil.pk]  # zéro n'est pas négatif


def test_le_rejeu_de_la_cle_rend_le_meme_corps_sans_l_avertissement(navigateur, magasin, riz):
    cle = str(uuid.uuid4())
    donnees = {
        "site": magasin.pk,
        "motif": "Casse",
        "lignes": [{"article": riz.pk, "quantite": "-4"}],
    }
    premier = poster(navigateur, "/stock/corrections", donnees, cle)
    rejeu = poster(navigateur, "/stock/corrections", donnees, cle)
    assert premier["lignes"][0]["stock_negatif"] == "-4.000"
    assert "stock_negatif" not in rejeu["lignes"][0]  # le rejeu ne constate rien (T1043)
    del premier["lignes"][0]["stock_negatif"]
    assert rejeu == premier
    assert solde(magasin, riz) == D("-4")  # écrit une fois


def test_la_lecture_d_une_operation_ne_porte_jamais_l_avertissement(navigateur, magasin, riz):
    corps = poster(
        navigateur,
        "/stock/corrections",
        {"site": magasin.pk, "motif": "Casse", "lignes": [{"article": riz.pk, "quantite": "-4"}]},
    )
    lue = lire(navigateur, f"/operations/{corps['id']}").json()
    assert "stock_negatif" not in lue["lignes"][0]


# Avertissement : livraisons et retours


def test_une_livraison_au_dela_du_stock_le_dit_sur_sa_ligne(
    navigateur, chef, magasin, riz, client_
):
    entree(chef, magasin, (riz, "2"))
    cmd = commande(chef, client_, magasin, (riz, "5"))
    corps = poster(
        navigateur,
        f"/commandes/{cmd.pk}/livraisons",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "5"}]},
    )
    assert corps["lignes"][0]["stock_negatif"] == "-3.000"


def test_une_livraison_dans_le_stock_ne_dit_rien(navigateur, chef, magasin, riz, client_):
    entree(chef, magasin, (riz, "5"))
    cmd = commande(chef, client_, magasin, (riz, "5"))
    corps = poster(
        navigateur,
        f"/commandes/{cmd.pk}/livraisons",
        {"site": magasin.pk, "lignes": [{"article": riz.pk, "quantite": "5"}]},
    )
    assert "stock_negatif" not in corps["lignes"][0]


def test_livree_d_un_autre_site_l_avertissement_dit_le_stock_du_site_de_depart(
    navigateur, chef, magasin, depot, riz, client_
):
    entree(chef, magasin, (riz, "100"))  # la ligne est au magasin, qui a du stock
    cmd = commande(chef, client_, magasin, (riz, "4"))
    corps = poster(
        navigateur,
        f"/commandes/{cmd.pk}/livraisons/sites",
        {
            "motif": "Le camion était au dépôt",
            "lignes": [
                {"article": riz.pk, "site": magasin.pk, "quantite": "4", "depuis": depot.pk}
            ],
        },
    )
    (livree,) = corps["livraisons"]
    assert livree["site_id"] == depot.pk
    assert livree["lignes"][0]["site_id"] == magasin.pk  # la ligne de commande servie
    assert livree["lignes"][0]["stock_negatif"] == "-4.000"  # le stock du dépôt (T1060)


def test_livree_depuis_deux_sites_chaque_livraison_dit_son_propre_stock(
    navigateur, chef, magasin, depot, riz, mil, client_
):
    entree(chef, depot, (mil, "10"))
    cmd = commande(chef, client_, magasin, (riz, "3"), (mil, "4", depot))
    corps = poster(
        navigateur,
        f"/commandes/{cmd.pk}/livraisons/sites",
        {
            "lignes": [
                {"article": riz.pk, "site": magasin.pk, "quantite": "3"},
                {"article": mil.pk, "site": depot.pk, "quantite": "4"},
            ]
        },
    )
    par_site = {x["site_id"]: x["lignes"] for x in corps["livraisons"]}
    assert par_site[magasin.pk][0]["stock_negatif"] == "-3.000"
    assert "stock_negatif" not in par_site[depot.pk][0]


def test_une_commande_livree_dans_le_meme_geste_le_dit_sur_sa_livraison(
    navigateur, magasin, riz, mil, client_, chef
):
    entree(chef, magasin, (mil, "9"))
    corps = poster(
        navigateur,
        "/commandes",
        {
            "client": client_.pk,
            "magasin": magasin.pk,
            "livrer_maintenant": True,
            "lignes": [{"article": riz.pk, "quantite": "6"}, {"article": mil.pk, "quantite": "2"}],
        },
    )
    (livree,) = corps["livraisons"]
    lignes = par_article(livree["lignes"])
    assert lignes[riz.pk]["stock_negatif"] == "-6.000"
    assert "stock_negatif" not in lignes[mil.pk]


def test_un_retour_qui_laisse_le_stock_negatif_le_dit(navigateur, chef, magasin, riz, client_):
    cmd = commande(chef, client_, magasin, (riz, "10"))
    livree = livraison(chef, cmd, magasin, (riz, "10"))  # stock : −10
    corps = poster(
        navigateur,
        f"/livraisons/{livree.pk}/retours",
        {
            "site": magasin.pk,
            "cause": "client",
            "motif": "Sacs mouillés",
            "lignes": [{"article": riz.pk, "quantite": "3"}],
        },
    )
    assert corps["lignes"][0]["stock_negatif"] == "-7.000"


# Avertissement : déplacement


def test_un_deplacement_valide_dit_le_stock_de_l_origine_et_de_la_destination(
    navigateur, chef, magasin, depot, riz, mil
):
    correction(chef, magasin, (riz, "-5"))  # la destination est déjà négative
    entree(chef, depot, (mil, "10"))
    brouillon = preparer_deplacement(
        chef,
        origine=depot.pk,
        destination=magasin.pk,
        lignes=[(riz.pk, "2"), (mil.pk, "2")],
        cle=uuid.uuid4(),
    ).deplacement
    cle = str(uuid.uuid4())
    corps = poster(navigateur, f"/deplacements/{brouillon.pk}/validation", {}, cle)
    lignes = par_article(corps["lignes"])
    assert lignes[riz.pk]["stock_negatif_origine"] == "-2.000"
    assert lignes[riz.pk]["stock_negatif_destination"] == "-3.000"
    assert "stock_negatif_origine" not in lignes[mil.pk]
    assert "stock_negatif_destination" not in lignes[mil.pk]

    rejeu = poster(navigateur, f"/deplacements/{brouillon.pk}/validation", {}, cle)
    assert all(set(ligne) == set(lignes[mil.pk]) for ligne in rejeu["lignes"])  # T1063
    lu = lire(navigateur, f"/deplacements/{brouillon.pk}").json()
    assert "stock_negatif_origine" not in lu["lignes"][0]


# Avertissement : annuler et remplacer (T1062)


def test_une_correction_remplacee_le_dit_sur_le_corrige_pas_sur_l_original(
    navigateur, chef, magasin, riz
):
    entree(chef, magasin, (riz, "5"), moment=il_y_a(hours=3))
    original = correction(chef, magasin, (riz, "-2"))
    corps = poster(
        navigateur,
        f"/stock/corrections/{original.pk}/remplacement",
        {
            "motif": "Mauvaise quantité",
            "date_reelle": original.date_reelle.isoformat(),
            "lignes": [{"article": riz.pk, "quantite": "-8"}],
        },
    )
    assert solde(magasin, riz) == D("-3")
    assert corps["corrige"]["lignes"][0]["stock_negatif"] == "-3.000"
    # La contre-passation et l'original ne redisent pas ce que dit le corrigé.
    assert "stock_negatif" not in corps["contre_passation"]["lignes"][0]
    assert "stock_negatif" not in corps["original"]["lignes"][0]


def test_un_article_que_le_corrige_ne_porte_plus_est_dit_sur_la_contre_passation(
    navigateur, chef, magasin, riz, mil
):
    original = entree(chef, magasin, (riz, "10"), (mil, "4"), moment=il_y_a(hours=3))
    correction(chef, magasin, (mil, "-4"))  # le mil entré est sorti : stock nul
    corps = poster(
        navigateur,
        f"/stock/entrees/{original.pk}/remplacement",
        {
            "motif": "Le mil n'est jamais arrivé",
            "date_reelle": original.date_reelle.isoformat(),
            "lignes": [{"article": riz.pk, "quantite": "10"}],
        },
    )
    assert solde(magasin, mil) == D("-4")
    contre = par_article(corps["contre_passation"]["lignes"])
    assert contre[mil.pk]["stock_negatif"] == "-4.000"
    assert "stock_negatif" not in contre[riz.pk]  # riz : 10, positif
    assert "stock_negatif" not in corps["corrige"]["lignes"][0]


def test_une_livraison_remplacee_avec_son_retour_dit_le_stock_laisse_par_tout_le_geste(
    navigateur, chef, magasin, riz, client_
):
    entree(chef, magasin, (riz, "5"), moment=il_y_a(hours=3))
    cmd = commande(chef, client_, magasin, (riz, "10"))
    livree = livraison(chef, cmd, magasin, (riz, "5"))  # stock : 0
    rendu = retour(chef, livree, magasin, (riz, "1"))  # stock : 1
    corps = poster(
        navigateur,
        f"/livraisons/{livree.pk}/remplacement",
        {
            "motif": "Huit sacs sont partis",
            "date_reelle": livree.operation.date_reelle.isoformat(),
            "lignes": [{"article": riz.pk, "quantite": "8"}],
            "retours": [
                {
                    "retour": rendu.pk,
                    "lignes": [{"article": riz.pk, "quantite": "1"}],
                    "date_reelle": rendu.operation.date_reelle.isoformat(),
                }
            ],
        },
    )
    assert solde(magasin, riz) == D("-2")  # 5 − 8 + 1
    assert corps["corrige"]["lignes"][0]["stock_negatif"] == "-2.000"
    (remplace,) = corps["retours"]
    assert remplace["corrige"]["lignes"][0]["stock_negatif"] == "-2.000"
    assert "stock_negatif" not in corps["contre_passation"]["lignes"][0]
    assert "stock_negatif" not in remplace["contre_passation"]["lignes"][0]
    assert "stock_negatif" not in corps["original"]["lignes"][0]


def test_un_retour_remplace_qui_laisse_le_stock_negatif_le_dit_sur_le_corrige(
    navigateur, chef, magasin, riz, client_
):
    cmd = commande(chef, client_, magasin, (riz, "5"))
    livree = livraison(chef, cmd, magasin, (riz, "5"))  # stock : −5
    rendu = retour(chef, livree, magasin, (riz, "1"))  # stock : −4
    corps = poster(
        navigateur,
        f"/retours/{rendu.pk}/remplacement",
        {
            "motif": "Deux sacs sont revenus",
            "date_reelle": rendu.operation.date_reelle.isoformat(),
            "lignes": [{"article": riz.pk, "quantite": "2"}],
        },
    )
    assert corps["corrige"]["lignes"][0]["stock_negatif"] == "-3.000"
    assert "stock_negatif" not in corps["contre_passation"]["lignes"][0]


# Filtre des négatifs : écran et Excel, mêmes lignes (C2)


@pytest.fixture
def stocks_meles(chef, magasin, depot, riz, mil, sucre):
    """Au magasin : riz −3, mil 4, sucre 0. Au dépôt : riz 5, mil −6.
    Total : riz 2, mil −2, sucre 0."""
    entree(chef, magasin, (mil, "4"), (sucre, "2"))
    correction(chef, magasin, (riz, "-3"), (sucre, "-2"))
    entree(chef, depot, (riz, "5"))
    correction(chef, depot, (mil, "-6"))


def codes_de_la_feuille(reponse):
    feuille = load_workbook(BytesIO(reponse.content)).active
    return [
        (ligne[0], D(str(ligne[3]))) for ligne in feuille.iter_rows(min_row=2, values_only=True)
    ]


def codes_du_json(corps):
    return [(ligne["code"], D(ligne["disponible"])) for ligne in corps["elements"]]


def test_le_filtre_des_negatifs_d_un_site_ecran_et_excel_ont_les_memes_lignes(
    navigateur, stocks_meles, magasin
):
    corps = lire(navigateur, f"/stock/sites/{magasin.pk}", negatifs="true").json()
    fichier = lire(navigateur, f"/stock/sites/{magasin.pk}.xlsx", negatifs="true")
    assert codes_du_json(corps) == [("RIZ", D("-3"))]
    assert codes_de_la_feuille(fichier) == codes_du_json(corps)
    assert corps["total"] == 1


def test_sans_le_filtre_toutes_les_lignes_et_les_compteurs_ne_suivent_pas_le_filtre(
    navigateur, stocks_meles, magasin
):
    tout = lire(navigateur, f"/stock/sites/{magasin.pk}").json()
    filtre = lire(navigateur, f"/stock/sites/{magasin.pk}", negatifs="true").json()
    assert [code for code, _ in codes_du_json(tout)] == ["MIL", "RIZ", "SUC"]
    compteurs = ("en_stock", "en_transit", "envois", "a_zero")
    assert {c: filtre[c] for c in compteurs} == {c: tout[c] for c in compteurs}


def test_le_filtre_des_negatifs_du_total_porte_sur_le_disponible_additionne(
    navigateur, stocks_meles
):
    corps = lire(navigateur, "/stock/total", negatifs="true").json()
    fichier = lire(navigateur, "/stock/total.xlsx", negatifs="true")
    assert codes_du_json(corps) == [("MIL", D("-2"))]  # riz : −3 + 5, positif (T1065)
    assert codes_de_la_feuille(fichier) == codes_du_json(corps)


def test_le_filtre_des_negatifs_se_combine_avec_la_recherche(navigateur, stocks_meles, depot):
    vide = lire(navigateur, f"/stock/sites/{depot.pk}", negatifs="true", recherche="riz").json()
    assert vide["elements"] == []
    mil = lire(navigateur, f"/stock/sites/{depot.pk}", negatifs="true", recherche="mil").json()
    assert codes_du_json(mil) == [("MIL", D("-6"))]


def test_le_filtre_des_negatifs_a_une_date_passee(navigateur, chef, magasin, riz, mil):
    avant = il_y_a(days=3)
    correction(chef, magasin, (riz, "-5"), (mil, "-1"), moment=avant)
    entree(chef, magasin, (riz, "8"), moment=il_y_a(days=1))  # riz : 3 aujourd'hui
    jour = jour_a_bamako(avant).isoformat()
    corps = lire(navigateur, f"/stock/sites/{magasin.pk}", negatifs="true", jour=jour).json()
    fichier = lire(navigateur, f"/stock/sites/{magasin.pk}.xlsx", negatifs="true", jour=jour)
    assert codes_du_json(corps) == [("MIL", D("-1")), ("RIZ", D("-5"))]
    assert codes_de_la_feuille(fichier) == codes_du_json(corps)
    aujourd_hui = lire(navigateur, f"/stock/sites/{magasin.pk}", negatifs="true").json()
    assert codes_du_json(aujourd_hui) == [("MIL", D("-1"))]


def test_le_filtre_des_negatifs_n_accepte_que_vrai_ou_faux(navigateur, magasin):
    reponse = navigateur.get(f"/api/stock/sites/{magasin.pk}", {"negatifs": "peut-etre"})
    assert reponse.status_code == 422
    assert "negatifs" in reponse.json()["champs"]


# Rapports lus avec des stocks négatifs


def test_le_bilan_dit_un_stock_negatif_au_debut_et_a_la_fin_ecran_et_excel(
    navigateur, chef, magasin, riz
):
    correction(chef, magasin, (riz, "-5"), moment=il_y_a(days=3))
    correction(chef, magasin, (riz, "-2"), moment=il_y_a(hours=2))
    filtres = {"site": magasin.pk, "depuis": jour_a_bamako(il_y_a(days=1)).isoformat()}
    (ligne,) = lire(navigateur, "/rapports/bilan", **filtres).json()["elements"]
    assert (D(ligne["stock_debut"]), D(ligne["natures"]["correction"]), D(ligne["stock_fin"])) == (
        D("-5"),
        D("-2"),
        D("-7"),
    )
    feuille = load_workbook(BytesIO(lire(navigateur, "/rapports/bilan.xlsx", **filtres).content))
    (relue,) = feuille.active.iter_rows(min_row=2, values_only=True)
    colonnes = {colonne.cle: valeur for colonne, valeur in zip(COLONNES_BILAN, relue, strict=True)}
    assert (D(str(colonnes["stock_debut"])), D(str(colonnes["stock_fin"]))) == (D("-5"), D("-7"))


def test_le_stock_apres_du_journal_descend_sous_zero_ecran_et_excel(navigateur, chef, magasin, riz):
    entree(chef, magasin, (riz, "2"), moment=il_y_a(hours=3))
    correction(chef, magasin, (riz, "-5"), moment=il_y_a(hours=2))
    filtres = {"site": magasin.pk, "article": riz.pk}
    elements = lire(navigateur, "/rapports/mouvements", **filtres).json()["elements"]
    assert sorted(D(e["stock_apres"]) for e in elements) == [D("-3"), D("2")]
    feuille = load_workbook(
        BytesIO(lire(navigateur, "/rapports/mouvements.xlsx", **filtres).content)
    ).active
    titres = [cellule.value for cellule in feuille[1]]
    colonne = titres.index("Stock après")
    relus = [D(str(x[colonne])) for x in feuille.iter_rows(min_row=2, values_only=True)]
    assert sorted(relus) == [D("-3"), D("2")]


def test_seul_le_dernier_constat_d_un_site_et_d_un_article_compte():
    """Un geste à plusieurs appels du service : un état intermédiaire négatif n'est pas dit,
    le dernier constat de chaque (site, article) l'est, s'il est négatif (T1060, T1062)."""
    stocks = [
        StockApres(1, 1, 7, D("-4.000")),  # intermédiaire, repassé au-dessus de zéro
        StockApres(1, 2, 7, D("3.000")),
        StockApres(1, 1, 7, D("1.000")),
        StockApres(2, 2, 7, D("-2.000")),
        StockApres(1, 1, 8, D("0.000")),
    ]
    assert stocks_negatifs(stocks) == {(2, 7): D("-2.000")}


# Cas relevés à la relecture


def test_le_rejeu_d_une_commande_livree_rend_ses_livraisons_sans_l_avertissement(
    navigateur, magasin, riz, client_
):
    cle = str(uuid.uuid4())
    donnees = {
        "client": client_.pk,
        "magasin": magasin.pk,
        "livrer_maintenant": True,
        "lignes": [{"article": riz.pk, "quantite": "6"}],
    }
    premier = poster(navigateur, "/commandes", donnees, cle)
    rejeu = poster(navigateur, "/commandes", donnees, cle)
    assert premier["livraisons"][0]["lignes"][0]["stock_negatif"] == "-6.000"
    assert "stock_negatif" not in rejeu["livraisons"][0]["lignes"][0]
    assert solde(magasin, riz) == D("-6")


def test_une_livraison_remplacee_depuis_un_autre_site_dit_les_deux_sites(
    navigateur, chef, magasin, depot, riz, client_
):
    correction(chef, magasin, (riz, "-10"), moment=il_y_a(hours=3))
    cmd = commande(chef, client_, magasin, (riz, "5"))
    livree = livraison(chef, cmd, magasin, (riz, "5"))  # magasin : −15
    corps = poster(
        navigateur,
        f"/livraisons/{livree.pk}/remplacement",
        {
            "motif": "Les sacs sont partis du dépôt",
            "date_reelle": livree.operation.date_reelle.isoformat(),
            "site": depot.pk,
            "lignes": [{"article": riz.pk, "quantite": "5"}],
        },
    )
    assert corps["corrige"]["site_id"] == depot.pk
    assert corps["corrige"]["lignes"][0]["stock_negatif"] == "-5.000"  # le dépôt
    # Le magasin, que le corrigé ne porte plus : dit sur la contre-passation (T1062).
    assert corps["contre_passation"]["lignes"][0]["stock_negatif"] == "-10.000"


def test_un_stock_initial_remplace_avertit_comme_les_autres_remplacements(
    navigateur, chef, magasin, riz
):
    """L'import du stock initial n'avertit pas (T1064) ; son remplacement, qui rend les
    lignes de ses documents, avertit comme une entrée remplacée."""
    original = importer_stock_initial(
        chef,
        site=magasin,
        date_reelle=il_y_a(hours=3),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "10")],
        nom_fichier="stock-M1.xlsx",
        empreinte=uuid.uuid4().hex * 2,
    ).operation
    correction(chef, magasin, (riz, "-8"))  # stock : 2
    corps = poster(
        navigateur,
        f"/stock/stock-initial/{original.pk}/remplacement",
        {
            "motif": "Cinq sacs seulement",
            "date_reelle": original.date_reelle.isoformat(),
            "nom_fichier": "stock-M1-corrige.xlsx",
            "empreinte": uuid.uuid4().hex * 2,
            "lignes": [{"article": riz.pk, "quantite": "5"}],
        },
    )
    assert solde(magasin, riz) == D("-3")
    assert corps["corrige"]["lignes"][0]["stock_negatif"] == "-3.000"  # pas l'état intermédiaire
    assert "stock_negatif" not in corps["contre_passation"]["lignes"][0]


def test_le_filtre_des_negatifs_et_la_recherche_ecran_et_excel_ont_les_memes_lignes(
    navigateur, stocks_meles, depot
):
    filtres = {"negatifs": "true", "recherche": "mil"}
    corps = lire(navigateur, f"/stock/sites/{depot.pk}", **filtres).json()
    fichier = lire(navigateur, f"/stock/sites/{depot.pk}.xlsx", **filtres)
    assert codes_du_json(corps) == [("MIL", D("-6"))]
    assert codes_de_la_feuille(fichier) == codes_du_json(corps)
