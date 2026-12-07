"""A-26 et A-27 : journal des mouvements enrichi.

A-26 : document d'origine de chaque nature, aucune fuite hors du périmètre des commandes,
« saisi après coup », document remplacé, filtres commande, référence, saisis après coup.
A-27 : entrée et sortie, totaux, stock après, filtre « magasin et ses entrepôts », liste des
auteurs lisibles.
"""

import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.utils import timezone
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
from lire_pdf import pages, plat

from comptes.models import SiteAutorise, Utilisateur
from rapports.mouvements import COLONNES_CORRECTIONS, COLONNES_JOURNAL
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.inventaires import compter_ligne, ouvrir_inventaire
from stock.models import Solde

pytestmark = pytest.mark.django_db

TOUT = "depuis=2026-09-01"
COLONNES_CORRECTIONS_D_AVANT = [
    "Date réelle",
    "Site",
    "Nom du site",
    "Article",
    "Nom de l'article",
    "Quantité",
    "Numéro",
    "Auteur",
    "Date de saisie",
    "Motif",
    "Référence",
]


def compte(*sites):
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    for s in sites:
        SiteAutorise.objects.create(utilisateur=u, site=s)
    return Utilisateur.objects.get(pk=u.pk)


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
def magasin2():
    return Site.objects.create(code="MAG2", nom="Magasin 2", nature=Site.Nature.MAGASIN)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def sucre():
    return Article.objects.create(code="SUC", nom="Sucre 1 kg")


@pytest.fixture
def client_():
    return Client.objects.create(nom="Boutique Koné", telephone="76001122", quartier="Bagadadji")


@pytest.fixture
def scenario(chef, magasin, depot, magasin2, riz, sucre, client_):
    """Toutes les natures sur MAG1 et son entrepôt ; une entrée sur MAG2."""
    s = {}
    s["initial"] = stock_initial(chef, depot, a(1), (riz, "50"), (sucre, "10"))
    s["entree"] = entree(chef, magasin, a(2), (riz, "40"), reference="BL-77")
    entree(chef, magasin2, a(2, 11), (riz, "9"))
    # La commande de MAG1 est livrée depuis son entrepôt.
    s["commande"] = commande(chef, client_, magasin, a(3), (riz, "12", depot))
    s["livraison"] = livraison(chef, s["commande"], depot, a(4), (riz, "12"))
    s["retour"] = retour(chef, s["livraison"], depot, a(5), (riz, "2"), motif="Sac déchiré")
    s["correction"] = correction(chef, magasin, a(6), (riz, "-1"), motif="Casse")
    s["deplacement"] = deplacement(chef, depot, magasin, a(7), (sucre, "3"))
    original = entree(chef, magasin, a(8), (sucre, "6"))
    s["remplacement"] = remplacer(chef, original, (sucre, "8"), motif="Six au lieu de huit")
    return s


def lignes(utilisateur, filtres=""):
    elements, _ = toutes_les_pages(utilisateur, f"/rapports/mouvements?{TOUT}&{filtres}", 50)
    return elements


def de_l_operation(elements, operation_id):
    return [e for e in elements if e["operation_id"] == operation_id]


@pytest.mark.parametrize("format", ["a4", "a5"])
def test_pdf_du_journal_filtre_trie_et_groupe(chef, scenario, depot, format):
    racine = f"/rapports/mouvements?{TOUT}&site={depot.pk}&groupe=site&tri=date_reelle&sens=asc"
    ecran, _ = toutes_les_pages(chef, racine, 50)
    reponse = lire(chef, f"{racine.replace('mouvements?', 'mouvements.pdf?')}&format={format}")
    assert reponse.status_code == 200
    assert reponse["Content-Type"] == "application/pdf"
    assert reponse["Content-Disposition"].startswith("inline;")
    pdf = pages(reponse.content)
    assert pdf[0].largeur > pdf[0].hauteur
    assert round(pdf[0].largeur) == (842 if format == "a4" else 595)
    texte = plat(" ".join(p.texte for p in pdf))
    assert "Sous-totaux" in texte and "Entrepôt 1" in texte and "Sac déchiré" in texte
    assert "Casse" not in texte
    numeros = list(dict.fromkeys(ligne["numero"] for ligne in ecran))
    assert [texte.index(f"Numéro : {n}") for n in numeros] == sorted(
        texte.index(f"Numéro : {n}") for n in numeros
    )
    assert (
        lire(
            compte(depot), f"/rapports/mouvements.pdf?site={scenario['entree'].site_id}"
        ).status_code
        == 403
    )


@pytest.mark.parametrize("format", ["a4", "a5"])
def test_les_fiches_en_pdf_reprennent_les_lignes_du_serveur(chef, scenario, depot, riz, format):
    inventaire = ouvrir_inventaire(chef, site=depot, cle=uuid.uuid4()).inventaire
    compter_ligne(chef, inventaire.pk, article=riz.pk, quantite="2.5")
    fiches = (
        ("commandes", scenario["commande"].pk, "CMD-", "Reste à livrer"),
        ("deplacements", scenario["deplacement"].pk, "DPL-", "Sucre 1 kg"),
        ("inventaires", inventaire.pk, "CPT-", "2,5"),
    )
    for chemin, identifiant, prefixe, contenu in fiches:
        reponse = lire(chef, f"/{chemin}/{identifiant}.pdf?format={format}")
        assert reponse.status_code == 200, reponse.content
        texte = plat(" ".join(page.texte for page in pages(reponse.content)))
        assert f"{prefixe}{identifiant}" in texte
        assert contenu in texte


def test_pdf_refuse_5001_lignes_et_un_format_inconnu(chef, monkeypatch):
    monkeypatch.setattr(
        "rapports.api_retours.lignes_des_retours",
        lambda *_: (({} for _ in range(5001)), None, None),
    )
    reponse = lire(chef, "/rapports/retours.pdf?format=a5")
    assert reponse.status_code == 422
    assert "5 000" in reponse.json()["detail"] and "Excel" in reponse.json()["detail"]
    assert lire(chef, "/rapports/retours.pdf?format=a3").status_code == 422


@pytest.mark.parametrize("format", ["a4", "a5"])
def test_pdf_retours_masque_les_champs_associes_et_garde_l_identifiant(chef, scenario, format):
    reponse = lire(
        chef,
        f"/rapports/retours.pdf?{TOUT}&format={format}"
        "&colonnes_masquees=motif,client_nom,site_nom,numero",
    )
    assert reponse.status_code == 200
    texte = plat(" ".join(p.texte for p in pages(reponse.content)))
    assert "RET-" in texte and "LIV-" in texte and "Quantité rendue" in texte
    for absent in ("Motif", "Sac déchiré", "Boutique Koné", "Bagadadji", "Entrepôt 1", "DEP1"):
        assert absent not in texte


def test_pdf_journal_masque_une_colonne_chiffree_y_compris_dans_les_sous_totaux(
    chef, scenario, riz
):
    reponse = lire(
        chef,
        f"/rapports/mouvements.pdf?{TOUT}&article={riz.pk}&groupe=jour&format=a5"
        "&colonnes_masquees=sortie",
    )
    assert reponse.status_code == 200
    texte = plat(" ".join(p.texte for p in pages(reponse.content)))
    assert "Sous-totaux" in texte and "Entrée" in texte and "Riz 50 kg" in texte
    assert "Sortie" not in texte


# A-26 : chaque nature rend son document d'origine


def test_livraison_et_retour_rendent_la_commande_et_le_client(chef, scenario, client_):
    elements = lignes(chef)
    cmd = scenario["commande"]
    for document in (scenario["livraison"], scenario["retour"]):
        (ligne,) = de_l_operation(elements, document.operation_id)
        assert ligne["commande_id"] == cmd.pk
        assert ligne["commande_numero"] == f"CMD-{cmd.pk}"
        assert (ligne["client_id"], ligne["client_nom"]) == (client_.pk, "Boutique Koné")
        assert "telephone" not in ligne and "client_telephone" not in ligne
        assert ligne["deplacement_numero"] is None


def test_un_deplacement_rend_son_numero_son_origine_et_sa_destination(chef, scenario):
    d = scenario["deplacement"]
    elements = [e for e in lignes(chef) if e["nature"] in ("envoi", "reception")]
    assert len(elements) == 4  # sortie de l'entrepôt, transit +/-, entrée au magasin
    for ligne in elements:
        assert ligne["deplacement_id"] == d.pk
        assert ligne["deplacement_numero"] == f"DPL-{d.pk}"
        assert (ligne["origine_code"], ligne["origine_nom"]) == ("DEP1", "Entrepôt 1")
        assert (ligne["destination_code"], ligne["destination_nom"]) == ("MAG1", "Magasin 1")
        assert ligne["commande_numero"] is None and ligne["client_nom"] is None


def test_les_autres_natures_n_ont_ni_commande_ni_deplacement(chef, scenario):
    for nature in ("stock_initial", "entree", "correction"):
        for ligne in lignes(chef, f"nature={nature}"):
            assert ligne["commande_numero"] is None and ligne["deplacement_numero"] is None
            assert ligne["origine_code"] is None and ligne["annule_numero"] is None


def test_motif_et_reference_rendus(chef, scenario):
    (corr,) = de_l_operation(lignes(chef), scenario["correction"].pk)
    assert corr["motif"] == "Casse"
    (ent,) = de_l_operation(lignes(chef), scenario["entree"].pk)
    assert ent["reference"] == "BL-77"


def test_document_remplace_rend_son_etat_et_son_remplacant(chef, scenario):
    r = scenario["remplacement"]
    elements = lignes(chef)
    (original,) = de_l_operation(elements, r.original.pk)
    assert original["document_etat"] == "remplacé"
    assert original["remplacant_operation_id"] == r.corrige.pk
    assert original["remplacant_numero"] == f"ENT-{r.corrige.pk}"
    (contre,) = de_l_operation(elements, r.contre_passation.pk)
    assert contre["nature"] == "contre_passation"
    assert (contre["annule_operation_id"], contre["annule_numero"]) == (
        r.original.pk,
        f"ENT-{r.original.pk}",
    )
    (corrige,) = de_l_operation(elements, r.corrige.pk)
    assert corrige["document_etat"] is None and corrige["remplacant_numero"] is None
    (ent,) = de_l_operation(elements, scenario["entree"].pk)
    assert ent["document_etat"] is None


# A-26 : rien ne fuit hors du périmètre


def test_une_commande_hors_perimetre_ne_fuit_pas(scenario, depot):
    """Qui lit l'entrepôt sans lire le magasin voit la livraison faite depuis l'entrepôt,
    mais ni la commande du magasin ni son client."""
    gardien = compte(depot)
    elements = lignes(gardien)
    livree = de_l_operation(elements, scenario["livraison"].operation_id)
    assert livree, "le mouvement de l'entrepôt reste lisible"
    for ligne in livree + de_l_operation(elements, scenario["retour"].operation_id):
        assert ligne["commande_id"] is None and ligne["commande_numero"] is None
        assert ligne["client_id"] is None and ligne["client_nom"] is None
    feuille = feuille_de(gardien, f"/rapports/mouvements.xlsx?{TOUT}")
    textes = {c for ligne in feuille.iter_rows(values_only=True) for c in ligne}
    assert "Boutique Koné" not in textes
    assert f"CMD-{scenario['commande'].pk}" not in textes


def test_le_filtre_de_commande_ne_dit_rien_d_une_commande_hors_perimetre(scenario, depot):
    gardien = compte(depot)
    numero = f"CMD-{scenario['commande'].pk}"
    corps = json_de(gardien, f"/rapports/mouvements?{TOUT}&commande={numero}")
    assert corps["total"] == 0
    corps = json_de(gardien, f"/rapports/mouvements?{TOUT}&commande=999999")
    assert corps["total"] == 0


def test_qui_lit_le_magasin_voit_la_commande_livree_depuis_l_entrepot(scenario, magasin, depot):
    # Le mouvement se lit par son site (A-5) : il faut lire l'entrepôt pour voir la ligne,
    # et le magasin pour voir la commande.
    vendeur = compte(magasin, depot)
    elements = lignes(vendeur)
    (ligne,) = de_l_operation(elements, scenario["livraison"].operation_id)
    assert ligne["commande_numero"] == f"CMD-{scenario['commande'].pk}"


# A-26 : saisi après coup


def test_saisi_apres_coup_vrai_pour_un_geste_antidate(chef, scenario):
    # Les gestes du scénario sont datés de septembre et saisis aujourd'hui.
    assert all(e["saisi_apres_coup"] for e in lignes(chef))


def test_saisi_apres_coup_faux_pour_un_geste_du_jour(chef, magasin, riz):
    maintenant = timezone.now()
    operation = saisir_entree(
        chef,
        site=magasin,
        date_reelle=maintenant - timedelta(seconds=1),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "1")],
        reference="",
    ).operation
    (ligne,) = json_de(chef, "/rapports/mouvements")["elements"]
    assert ligne["operation_id"] == operation.pk
    assert ligne["saisi_apres_coup"] is False
    assert ligne["date_saisie"] is not None


def test_filtre_saisis_apres_coup(chef, scenario, magasin, riz):
    maintenant = timezone.now()
    saisir_entree(
        chef,
        site=magasin,
        date_reelle=maintenant - timedelta(seconds=1),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "1")],
        reference="",
    )
    du_jour = lignes(chef, "apres_coup=false")
    assert len(du_jour) == 1 and du_jour[0]["saisi_apres_coup"] is False
    apres = lignes(chef, "apres_coup=true")
    assert apres and all(e["saisi_apres_coup"] for e in apres)
    assert len(apres) + 1 == len(lignes(chef))


# A-26 : filtres commande et référence


def test_filtre_par_commande(chef, scenario):
    cmd = scenario["commande"]
    attendues = {scenario["livraison"].operation_id, scenario["retour"].operation_id}
    for numero in (f"CMD-{cmd.pk}", f"cmd-{cmd.pk}", str(cmd.pk)):
        elements = lignes(chef, f"commande={numero}")
        assert {e["operation_id"] for e in elements} == attendues


def test_un_numero_de_commande_mal_forme_rend_422(chef):
    assert lire(chef, f"/rapports/mouvements?{TOUT}&commande=LIV-3").status_code == 422


def test_filtre_par_reference_en_texte(chef, scenario):
    for texte in ("BL-77", "bl-7", " BL-77 "):
        elements = lignes(chef, f"reference={texte}")
        assert {e["operation_id"] for e in elements} == {scenario["entree"].pk}


# A-26 : Excel et écran, mêmes lignes ; corrections inchangées


def test_l_excel_et_l_ecran_ont_les_memes_lignes(chef, scenario):
    from test_rapports_mouvements import comparer

    for filtres in ("", "tri=entree", "groupe=nature", "nature=livraison&sens=asc"):
        elements, _ = toutes_les_pages(chef, f"/rapports/mouvements?{TOUT}&{filtres}", 4)
        feuille = feuille_de(chef, f"/rapports/mouvements.xlsx?{TOUT}&{filtres}")
        comparer(elements, feuille, COLONNES_JOURNAL)


def test_le_rapport_des_corrections_garde_ses_colonnes(chef, scenario):
    assert [c.titre for c in COLONNES_CORRECTIONS] == COLONNES_CORRECTIONS_D_AVANT
    feuille = feuille_de(chef, f"/rapports/corrections.xlsx?{TOUT}")
    assert [c.value for c in feuille[1]] == COLONNES_CORRECTIONS_D_AVANT


# A-27 : entrée, sortie, totaux


def test_entree_plus_sortie_egale_la_quantite_signee(chef, scenario):
    elements = lignes(chef)
    hors_transit = [e for e in elements if not e["en_transit"]]
    assert hors_transit
    for e in hors_transit:
        entree_, sortie = D(e["entree"]), D(e["sortie"])
        assert entree_ >= 0 >= sortie
        assert entree_ + sortie == D(e["quantite"])
    for e in (e for e in elements if e["en_transit"]):
        assert e["entree"] is None and e["sortie"] is None


def test_totaux_du_jeu_filtre_calcules_a_la_main(chef, scenario, riz, sucre, magasin):
    # Riz : +50 (initial), +40, +9 (MAG2), -12, +2, -1 → entrés 101, sortis -13.
    corps = json_de(chef, f"/rapports/mouvements?{TOUT}&article={riz.pk}&par_page=2")
    assert corps["totaux"] == {"entrees": "101.000", "sorties": "-13.000"}
    # Sucre sur MAG1 : +3 (reçu), +6, -6 (contre-passation), +8 → 17 et -6 ; transit exclu.
    corps = json_de(chef, f"/rapports/mouvements?{TOUT}&article={sucre.pk}&site={magasin.pk}")
    assert corps["totaux"] == {"entrees": "17.000", "sorties": "-6.000"}


def test_sans_article_pas_de_totaux(chef, scenario):
    assert json_de(chef, f"/rapports/mouvements?{TOUT}")["totaux"] is None


def test_sous_totaux_des_groupes_avec_entrees_et_sorties(chef, scenario, riz):
    corps = json_de(chef, f"/rapports/mouvements?{TOUT}&groupe=site&article={riz.pk}")
    par_groupe = {t["groupe"]: t["quantites"] for t in corps["sous_totaux"]}
    assert par_groupe == {
        "DEP1": {"quantite": "40.000", "entree": "52.000", "sortie": "-12.000"},
        "MAG1": {"quantite": "39.000", "entree": "40.000", "sortie": "-1.000"},
        "MAG2": {"quantite": "9.000", "entree": "9.000", "sortie": "0.000"},
    }
    corps = json_de(chef, f"/rapports/mouvements?{TOUT}&groupe=article")
    riz_ = next(t for t in corps["sous_totaux"] if t["groupe"] == "RIZ")
    assert riz_["quantites"] == {"quantite": "88.000", "entree": "101.000", "sortie": "-13.000"}
    # Plusieurs articles par groupe : aucune somme de quantités (T702).
    corps = json_de(chef, f"/rapports/mouvements?{TOUT}&groupe=site")
    assert all(t["quantites"] is None for t in corps["sous_totaux"])


# A-27 : stock après


def test_stock_apres_jamais_negatif_et_la_derniere_ligne_egale_le_stock_present(
    chef, scenario, depot, magasin, riz, sucre
):
    for site, article in ((depot, riz), (magasin, sucre), (magasin, riz), (depot, sucre)):
        elements = lignes(chef, f"site={site.pk}&article={article.pk}&sens=asc")
        assert elements
        apres = [D(e["stock_apres"]) for e in elements]
        assert all(q >= 0 for q in apres)
        present = Solde.objects.get(site=site, article=article).quantite
        assert apres[-1] == present
        # Chaque ligne hors transit : stock d'avant + quantité.
        precedent = D(0)
        for e, q in zip(elements, apres, strict=True):
            assert q == precedent + (0 if e["en_transit"] else D(e["quantite"]))
            precedent = q


def test_stock_apres_juste_sur_une_periode_qui_commence_apres_l_historique(
    chef, scenario, depot, riz
):
    elements = lignes(chef, f"site={depot.pk}&article={riz.pk}&depuis=2026-09-05&sens=asc")
    # Avant le 5 : 50 - 12 = 38 ; le retour du 5 : +2 → 40.
    assert [D(e["stock_apres"]) for e in elements] == [D(40)]


def test_stock_apres_absent_sans_site_ou_sans_article(chef, scenario, depot, riz):
    for filtres in ("", f"site={depot.pk}", f"article={riz.pk}"):
        assert all(e["stock_apres"] is None for e in lignes(chef, filtres))


# A-27 : filtre « magasin et ses entrepôts »


def test_filtre_du_magasin_ses_entrepots_compris(chef, scenario, magasin):
    elements = lignes(chef, f"magasin={magasin.pk}")
    assert {e["site_code"] for e in elements} == {"MAG1", "DEP1"}
    assert len(elements) == len(lignes(chef)) - 1  # sans l'entrée de MAG2


def test_filtre_du_magasin_respecte_le_perimetre(scenario, magasin, depot, magasin2):
    vendeur = compte(magasin)  # lit le magasin, pas son entrepôt
    elements = lignes(vendeur, f"magasin={magasin.pk}")
    assert {e["site_code"] for e in elements} == {"MAG1"}
    assert lire(vendeur, f"/rapports/mouvements?magasin={magasin2.pk}").status_code == 403
    assert lire(vendeur, "/rapports/mouvements?magasin=999999").status_code == 403
    gardien = compte(depot)
    assert lire(gardien, f"/rapports/mouvements?magasin={magasin.pk}").status_code == 403
    assert lire(gardien, f"/rapports/mouvements.xlsx?magasin={magasin.pk}").status_code == 403


def test_un_entrepot_n_est_pas_un_magasin(chef, depot):
    reponse = lire(chef, f"/rapports/mouvements?magasin={depot.pk}")
    assert reponse.status_code == 422


# A-27 : liste des auteurs lisibles


def test_liste_des_auteurs_identifiant_seul_et_perimetre(chef, scenario, magasin2, riz):
    awa = Utilisateur.objects.create_superuser(username="awa", email="awa@exemple.ml")
    entree(awa, magasin2, a(9), (riz, "1"))
    corps = json_de(chef, "/rapports/mouvements/auteurs")
    assert corps["elements"] == [
        {"id": awa.pk, "identifiant": "awa"},
        {"id": chef.pk, "identifiant": "chef"},
    ]
    assert corps["total"] == 2
    # Qui ne lit que MAG1 ne voit pas l'auteur qui n'a écrit que sur MAG2.
    vendeur = compte(Site.objects.get(code="MAG1"))
    corps = json_de(vendeur, "/rapports/mouvements/auteurs")
    assert corps["elements"] == [{"id": chef.pk, "identifiant": "chef"}]
    assert all(set(e) == {"id", "identifiant"} for e in corps["elements"])


def test_liste_des_auteurs_vide_sans_site(scenario):
    assert json_de(compte(), "/rapports/mouvements/auteurs") == {"elements": [], "total": 0}


@pytest.mark.parametrize(
    "colonne", ["commande_numero", "client_nom", "origine_code", "stock_apres"]
)
def test_le_document_d_origine_et_le_stock_apres_ne_se_trient_pas(chef, colonne):
    assert lire(chef, f"/rapports/mouvements?tri={colonne}").status_code == 422


def test_un_envoi_d_avant_l_adr_0024_rend_son_origine_sans_numero_de_deplacement(
    chef, magasin, depot, riz
):
    from stock.transferts import envoyer_transfert

    stock_initial(chef, depot, a(1), (riz, "10"))
    envoi = envoyer_transfert(
        chef,
        site=depot,
        site_destination=magasin,
        date_reelle=a(2),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "4")],
        maintenant=a(2, 11),
    ).operation
    elements = de_l_operation(lignes(chef), envoi.pk)
    assert elements
    for ligne in elements:
        assert ligne["deplacement_id"] is None and ligne["deplacement_numero"] is None
        assert (ligne["origine_code"], ligne["destination_code"]) == ("DEP1", "MAG1")
