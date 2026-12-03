"""A-25 : bilan de période par article, en JSON et en Excel.

Scénario qui joue toutes les natures qui écrivent du stock (stock initial, entrée, correction,
livraison, retour, déplacement envoyé et reçu, une entrée remplacée) ; chaque colonne est comparée
au calcul fait à la main sur les seuls documents vivants (A-21 : ni l'original remplacé ni sa
contre-passation, T940) ; début + colonnes = fin ; la fin égale le stock à la date de fin.
"""

import uuid
from datetime import date
from decimal import Decimal as D

import pytest
from gestes_rapports import (
    a,
    commande,
    correction,
    deplacement,
    entree,
    feuille_de,
    json_de,
    lire,
    livraison,
    remplacer,
    retour,
    stock_initial,
    toutes_les_pages,
)

from comptes.models import SiteAutorise, Utilisateur
from rapports.bilan import COLONNES_BILAN, NATURES
from referentiels.models import Article, Client, Site
from stock.models import Nature
from stock.requetes import stock_a_date

pytestmark = pytest.mark.django_db

PERIODE = "depuis=2026-09-10&jusqua=2026-09-20"
TOUT_SEPTEMBRE = "depuis=2026-09-01&jusqua=2026-09-20"
CODES = [code for code, _ in NATURES]


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature=Site.Nature.MAGASIN)


@pytest.fixture
def depot(magasin):
    return Site.objects.create(
        code="DEP1", nom="Entrepôt 1", nature=Site.Nature.DEPOT, magasin=magasin
    )


@pytest.fixture
def articles():
    return {
        code: Article.objects.create(code=code, nom=f"Article {code}")
        for code in ("RIZ", "SUC", "SEL", "MIL", "THE")
    }


@pytest.fixture
def scenario(chef, magasin, depot, articles):
    riz, suc, sel, mil = (articles[c] for c in ("RIZ", "SUC", "SEL", "MIL"))
    client = Client.objects.create(nom="Boutique Koné")
    # Avant la période (stock au début).
    stock_initial(chef, magasin, a(1), (riz, "100"), (suc, "20"), (sel, "7"))
    stock_initial(chef, depot, a(1), (riz, "50"))
    entree(chef, magasin, a(2), (riz, "10"))
    entree(chef, magasin, a(3), (mil, "5"))
    correction(chef, magasin, a(4), (mil, "-5"))
    # Dans la période, du 10 au 20.
    entree(chef, magasin, a(10), (riz, "30"))
    cmd = commande(chef, client, magasin, a(11), (riz, "25", magasin))
    livree = livraison(chef, cmd, magasin, a(11, 11), (riz, "25"))
    retour(chef, livree, magasin, a(12), (riz, "5"))
    correction(chef, magasin, a(13), (riz, "-2"))
    deplacement(chef, depot, magasin, a(14), (riz, "15"))
    deplacement(chef, magasin, depot, a(15), (suc, "4"))
    original = entree(chef, magasin, a(16), (suc, "6"))
    remplacer(chef, original, (suc, "8"))  # au 16 : seul le corrigé compte (A-21, T940)
    # Après la période : hors du bilan.
    entree(chef, magasin, a(25), (riz, "1000"))


def attendu(debut, fin, **natures):
    sommes = {code: D(natures.get(code, "0")) for code in CODES}
    return D(debut), sommes, D(fin)


def lu(ligne):
    return (
        D(ligne["stock_debut"]),
        {code: D(q) for code, q in ligne["natures"].items()},
        D(ligne["stock_fin"]),
    )


def par_article(corps):
    return {ligne["article_code"]: ligne for ligne in corps["elements"]}


# Chaque colonne égale le calcul fait à la main


def test_chaque_colonne_egale_le_calcul_fait_a_la_main(chef, scenario, magasin):
    lignes = par_article(json_de(chef, f"/rapports/bilan?site={magasin.pk}&{PERIODE}"))
    assert set(lignes) == {"RIZ", "SUC", "SEL"}
    assert lu(lignes["RIZ"]) == attendu(
        "110", "133", entree="30", livraison="-25", retour="5", correction="-2", reception="15"
    )
    assert lu(lignes["SUC"]) == attendu("20", "24", entree="8", envoi="-4")
    assert lu(lignes["SEL"]) == attendu("7", "7")


def test_sans_stock_au_debut_le_stock_initial_a_sa_colonne(chef, scenario, magasin):
    lignes = par_article(json_de(chef, f"/rapports/bilan?site={magasin.pk}&{TOUT_SEPTEMBRE}"))
    assert set(lignes) == {"RIZ", "SUC", "SEL", "MIL"}
    assert lu(lignes["RIZ"]) == attendu(
        "0",
        "133",
        stock_initial="100",
        entree="40",
        livraison="-25",
        retour="5",
        correction="-2",
        reception="15",
    )
    assert lu(lignes["SUC"]) == attendu("0", "24", stock_initial="20", entree="8", envoi="-4")
    assert lu(lignes["MIL"]) == attendu("0", "0", entree="5", correction="-5")


def test_l_entrepot_a_son_propre_bilan(chef, scenario, depot):
    lignes = par_article(json_de(chef, f"/rapports/bilan?site={depot.pk}&{PERIODE}"))
    assert lu(lignes["RIZ"]) == attendu("50", "35", envoi="-15")
    assert lu(lignes["SUC"]) == attendu("0", "4", reception="4")


@pytest.mark.parametrize(
    "periode", [PERIODE, TOUT_SEPTEMBRE, "depuis=2026-09-14&jusqua=2026-09-14"]
)
def test_debut_plus_colonnes_egale_fin_pour_chaque_article(chef, scenario, magasin, periode):
    corps = json_de(chef, f"/rapports/bilan?site={magasin.pk}&{periode}")
    assert corps["elements"]
    for ligne in corps["elements"]:
        debut, natures, fin = lu(ligne)
        assert debut + sum(natures.values()) == fin, ligne["article_code"]


@pytest.mark.parametrize("site", ["magasin", "depot"])
def test_la_fin_egale_le_stock_a_la_date_de_fin(chef, scenario, request, site):
    lieu = request.getfixturevalue(site)
    lignes = par_article(json_de(chef, f"/rapports/bilan?site={lieu.pk}&{PERIODE}"))
    stocks = {
        s.article_id: s.disponible
        for s in stock_a_date(chef, date(2026, 9, 20), sites=[lieu.pk])
        if s.disponible
    }
    assert {
        lignes[c]["article_id"]: D(lignes[c]["stock_fin"])
        for c in lignes
        if D(lignes[c]["stock_fin"])
    } == stocks
    # Et le début, le stock à la veille du premier jour.
    veille = {
        s.article_id: s.disponible for s in stock_a_date(chef, date(2026, 9, 9), sites=[lieu.pk])
    }
    for ligne in lignes.values():
        assert D(ligne["stock_debut"]) == veille.get(ligne["article_id"], D(0))


def test_un_article_sans_stock_ni_mouvement_est_absent(chef, scenario, magasin):
    codes = set(par_article(json_de(chef, f"/rapports/bilan?site={magasin.pk}&{PERIODE}")))
    assert "MIL" not in codes  # mouvements avant la période, stock nul au début
    assert "THE" not in codes  # jamais bougé
    assert "SEL" in codes  # du stock au début, aucun mouvement : présent


# Colonnes : une par nature de `Nature.choices`


def test_une_colonne_par_nature_qui_ecrit_du_stock_dans_l_ordre_du_modele(chef, scenario, magasin):
    corps = json_de(chef, f"/rapports/bilan?site={magasin.pk}&{PERIODE}")
    # Sans l'annulation (aucun mouvement) ni la contre-passation (toujours nulle, A-21, T941).
    hors_bilan = (Nature.ANNULATION, Nature.CONTRE_PASSATION)
    attendues = [code for code, _ in Nature.choices if code not in hors_bilan]
    assert [c["cle"] for c in corps["colonnes"]] == attendues
    titres = {c["cle"]: c["titre"] for c in corps["colonnes"]}
    assert titres["envoi"] == "Déplacements envoyés"
    assert titres["reception"] == "Déplacements reçus"
    assert titres["entree"] == "Entrée"
    assert all(list(ligne["natures"]) == attendues for ligne in corps["elements"])
    assert all(not c.titre.lower().count("transfert") for c in COLONNES_BILAN)


# Filtres, tri, périmètre


def test_filtre_par_article(chef, scenario, magasin, articles):
    corps = json_de(
        chef, f"/rapports/bilan?site={magasin.pk}&article={articles['SUC'].pk}&{PERIODE}"
    )
    assert [ligne["article_code"] for ligne in corps["elements"]] == ["SUC"]


def test_tri_par_article_par_defaut_puis_par_une_colonne_de_nature(chef, scenario, magasin):
    corps = json_de(chef, f"/rapports/bilan?site={magasin.pk}&{PERIODE}")
    assert [e["article_code"] for e in corps["elements"]] == ["RIZ", "SEL", "SUC"]
    assert (corps["tri"], corps["sens"]) == ("article_code", "asc")
    corps = json_de(chef, f"/rapports/bilan?site={magasin.pk}&{PERIODE}&tri=entree&sens=desc")
    assert [e["article_code"] for e in corps["elements"]] == ["RIZ", "SUC", "SEL"]
    corps = json_de(chef, f"/rapports/bilan?site={magasin.pk}&{PERIODE}&tri=stock_fin")
    assert [e["article_code"] for e in corps["elements"]] == ["SEL", "SUC", "RIZ"]


def test_une_colonne_de_tri_inconnue_rend_422(chef, magasin):
    assert lire(chef, f"/rapports/bilan?site={magasin.pk}&tri=motif").status_code == 422


def test_le_site_est_obligatoire(chef):
    assert lire(chef, "/rapports/bilan").status_code == 422
    assert lire(chef, "/rapports/bilan.xlsx").status_code == 422


@pytest.mark.parametrize("chemin", ["bilan", "bilan.xlsx"])
def test_un_site_hors_lecture_rend_403(scenario, magasin, depot, chemin):
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    SiteAutorise.objects.create(utilisateur=u, site=depot)
    assert lire(u, f"/rapports/{chemin}?site={magasin.pk}&{PERIODE}").status_code == 403
    assert lire(u, f"/rapports/{chemin}?site=999999&{PERIODE}").status_code == 403
    assert lire(u, f"/rapports/{chemin}?site={depot.pk}&{PERIODE}").status_code == 200


def test_une_periode_inversee_rend_422(chef, magasin):
    reponse = lire(chef, f"/rapports/bilan?site={magasin.pk}&depuis=2026-09-05&jusqua=2026-09-01")
    assert reponse.status_code == 422


# Excel et écran : mêmes lignes


def test_l_excel_et_l_ecran_ont_les_memes_lignes(chef, scenario, magasin):
    filtres = f"site={magasin.pk}&{TOUT_SEPTEMBRE}&tri=stock_fin&sens=desc"
    elements, _ = toutes_les_pages(chef, f"/rapports/bilan?{filtres}")
    feuille = feuille_de(chef, f"/rapports/bilan.xlsx?{filtres}")
    assert [c.value for c in feuille[1]] == [c.titre for c in COLONNES_BILAN]
    lignes = list(feuille.iter_rows(min_row=2, values_only=True))
    assert len(lignes) == len(elements) == 4
    for element, ligne in zip(elements, lignes, strict=True):
        valeurs = {**element, **element["natures"]}
        attendue = tuple(
            D(valeurs[c.cle]) if c.genre == "quantite" else valeurs[c.cle] for c in COLONNES_BILAN
        )
        relue = tuple(
            D(str(v)) if c.genre == "quantite" else v
            for c, v in zip(COLONNES_BILAN, ligne, strict=True)
        )
        assert relue == attendue
    assert feuille["D2"].number_format == "0.000"
