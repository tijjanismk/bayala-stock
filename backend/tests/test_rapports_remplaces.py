"""A-21 : rapports et listes sans les originaux remplacés (ADR 0020).

Un scénario commun remplace une entrée, une livraison, une annulation, un retour et une
correction. Critères de la ligne A-21 : chaque cumul égale le calcul fait à la main sur les seuls
documents vivants ; une liste ne rend plus l'original comme document courant, et dit son
remplaçant ; Excel et écran : mêmes lignes. Le journal des mouvements reste un journal : il
montre tout, originaux et contre-passations (ADR 0020).

Chaque valeur attendue est écrite à la main dans le test, depuis les seuls documents vivants.
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal as D

import pytest
from gestes_rapports import (
    _apres,
    a,
    commande,
    correction,
    entree,
    feuille_de,
    json_de,
    livraison,
    remplacer,
    retour,
    stock_initial,
    toutes_les_pages,
)

from commandes.annulations import annuler_non_livre
from commandes.remplacement import remplacer_annulation, remplacer_livraison, remplacer_retour
from comptes.models import Utilisateur
from metier.numeros import numero_operation
from rapports.bilan import COLONNES_BILAN
from rapports.commandes import COLONNES_CLIENT, COLONNES_CLIENTS, COLONNES_COMMANDES
from rapports.mouvements import COLONNES_CORRECTIONS, COLONNES_RUPTURES
from referentiels.models import Article, Client, Site
from stock.api import COLONNES_FICHE
from stock.models import Nature, Operation, Solde
from stock.remplacement_transferts import remplacer_transfert
from stock.transferts import envoyer_transfert

pytestmark = pytest.mark.django_db

SEPTEMBRE = "depuis=2026-09-01&jusqua=2026-09-30"


@dataclass
class Scenario:
    magasin: Site
    riz: Article
    suc: Article
    client: Client
    cmd1: object
    cmd2: object
    entree: tuple[Operation, Operation]  # original, corrigé
    livraison: tuple[Operation, Operation]
    annulation: tuple[Operation, Operation]
    retour: tuple[Operation, Operation]
    correction: tuple[Operation, Operation]


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


def _cle():
    return uuid.uuid4()


@pytest.fixture
def scenario(chef):
    magasin = Site.objects.create(code="MAG1", nom="Magasin 1", nature=Site.Nature.MAGASIN)
    riz = Article.objects.create(code="RIZ", nom="Riz 50 kg")
    suc = Article.objects.create(code="SUC", nom="Sucre 25 kg")
    client = Client.objects.create(nom="Boutique Koné", quartier="Médina Coura")
    stock_initial(chef, magasin, a(1), (riz, "100"), (suc, "50"))

    # Une entrée de 10, remplacée par 7.
    entree_10 = entree(chef, magasin, a(2), (riz, "10"))
    # Commande 1 : 20 riz ; livrée 12, remplacée par 10 ; annulée 4 (rupture), remplacée par 6.
    cmd1 = commande(chef, client, magasin, a(3), (riz, "20", magasin))
    livree_12 = livraison(chef, cmd1, magasin, a(4), (riz, "12"))
    annulee_4 = annuler_non_livre(
        chef,
        cmd1.pk,
        date_reelle=a(5),
        cle=_cle(),
        cause="rupture",
        motif="Plus de riz",
        lignes=[(riz.pk, "4")],
        maintenant=_apres(a(5)),
    ).annulation
    # Commande 2 : 15 riz, livrés ; 5 rendus par le client, remplacés par 3.
    cmd2 = commande(chef, client, magasin, a(6), (riz, "15", magasin))
    livree_15 = livraison(chef, cmd2, magasin, a(7), (riz, "15"))
    rendu_5 = retour(chef, livree_15, magasin, a(8), (riz, "5"))
    # Une correction de −1 sucre, remplacée par −2 (N1 de la relecture d'A-18).
    correction_1 = correction(chef, magasin, a(9), (suc, "-1"))

    motif = "Quantité mal saisie"
    entree_7 = remplacer(chef, entree_10, (riz, "7")).corrige
    livree_10 = remplacer_livraison(
        chef, original=livree_12.operation, cle=_cle(), motif=motif, lignes=[(riz.pk, "10")]
    ).livraison.corrige
    annulee_6 = remplacer_annulation(
        chef, original=annulee_4.operation, cle=_cle(), motif=motif, lignes=[(riz.pk, "6")]
    ).corrige
    rendu_3 = remplacer_retour(
        chef, original=rendu_5.operation, cle=_cle(), motif=motif, lignes=[(riz.pk, "3")]
    ).corrige
    correction_2 = remplacer(chef, correction_1, (suc, "-2")).corrige
    return Scenario(
        magasin=magasin,
        riz=riz,
        suc=suc,
        client=client,
        cmd1=cmd1,
        cmd2=cmd2,
        entree=(entree_10, entree_7),
        livraison=(livree_12.operation, livree_10),
        annulation=(annulee_4.operation, annulee_6),
        retour=(rendu_5.operation, rendu_3),
        correction=(correction_1, correction_2),
    )


def numero(operation: Operation) -> str:
    return numero_operation(operation.nature, operation.pk)


def quantites(ligne, *cles):
    return tuple(D(ligne[cle]) for cle in cles)


# Rapport des commandes et du reste à livrer (T626)

CUMULS = ("commandee", "livre", "annule", "retourne", "reste")


def test_rapport_des_commandes_compte_les_seuls_documents_vivants(chef, scenario):
    s = scenario
    corps = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&etat=toutes")
    lignes = {ligne["commande_id"]: ligne for ligne in corps["elements"]}
    # Commande 1 : 20 commandés, livrés 10 (pas 12, pas 22), annulés 6 (pas 4, pas 10).
    assert quantites(lignes[s.cmd1.pk], *CUMULS) == (D(20), D(10), D(6), D(0), D(20 - 10 - 6))
    # Commande 2 : 15 livrés, 3 rendus par le client (pas 5, pas 8) ; rien à livrer.
    assert quantites(lignes[s.cmd2.pk], *CUMULS) == (D(15), D(15), D(0), D(3), D(0))
    assert lignes[s.cmd1.pk]["sites_livraison"] == "MAG1"
    assert (lignes[s.cmd1.pk]["soldee"], lignes[s.cmd2.pk]["soldee"]) == (False, True)


def test_sous_total_des_commandes_par_article(chef, scenario):
    corps = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&etat=toutes&groupe=article")
    (riz,) = corps["sous_totaux"]
    assert quantites(riz["quantites"], *CUMULS) == (
        D(20 + 15),
        D(10 + 15),
        D(6),
        D(3),
        D(4),
    )


def test_detail_d_une_commande_compte_les_seuls_documents_vivants(chef, scenario):
    (ligne,) = json_de(chef, f"/commandes/{scenario.cmd1.pk}")["lignes"]
    assert quantites(ligne, "quantite", "livre", "annule", "repris", "reste") == (
        D(20),
        D(10),
        D(6),
        D(0),
        D(4),
    )


# Rapports d'un client et des clients (T626)


def test_rapport_d_un_client_compte_les_seuls_documents_vivants(chef, scenario):
    corps = json_de(chef, f"/rapports/client?client={scenario.client.pk}&{SEPTEMBRE}")
    (ligne,) = corps["elements"]
    assert (ligne["magasin_code"], ligne["article_code"], ligne["commandes"]) == ("MAG1", "RIZ", 2)
    assert quantites(ligne, *CUMULS) == (D(35), D(25), D(6), D(3), D(4))


def test_rapport_des_clients_compte_les_lignes_encore_a_livrer(chef, scenario):
    (ligne,) = json_de(chef, f"/rapports/clients?{SEPTEMBRE}")["elements"]
    assert (ligne["commandes"], ligne["commandes_ouvertes"], ligne["lignes_a_livrer"]) == (2, 1, 1)


def test_ruptures_comptent_l_annulation_corrigee_seule(chef, scenario):
    (ligne,) = json_de(chef, f"/rapports/ruptures?{SEPTEMBRE}")["elements"]
    assert (D(ligne["quantite"]), ligne["annulations"]) == (D(6), 1)


# Bilan de période (A-25, T940, T941)


def test_bilan_compte_les_seuls_documents_vivants(chef, scenario):
    corps = json_de(chef, f"/rapports/bilan?site={scenario.magasin.pk}&{SEPTEMBRE}")
    assert Nature.CONTRE_PASSATION not in [c["cle"] for c in corps["colonnes"]]
    lignes = {ligne["article_code"]: ligne for ligne in corps["elements"]}
    riz, suc = lignes["RIZ"], lignes["SUC"]
    # Riz : 100 au départ ; entrée 7 (pas 10, pas 17) ; livré 10 + 15 ; rendu 3.
    assert riz["natures"] == {
        **dict.fromkeys(riz["natures"], "0.000"),
        "stock_initial": "100.000",
        "entree": "7.000",
        "livraison": "-25.000",
        "retour": "3.000",
    }
    assert D(riz["stock_fin"]) == D(100 + 7 - 25 + 3)
    # Sucre : 50, corrigé de −2 seulement (pas −3).
    assert suc["natures"]["correction"] == "-2.000"
    assert D(suc["stock_fin"]) == D(48)
    # Et la fin reste le stock présent : la paire écartée s'annulait.
    for article in (scenario.riz, scenario.suc):
        present = Solde.objects.get(site=scenario.magasin, article=article).quantite
        assert D(lignes[article.code]["stock_fin"]) == present


# Corrections (N1 de la relecture d'A-18, T942)


def test_corrections_rendent_le_corrige_seul_qui_dit_ce_qu_il_remplace(chef, scenario):
    original, corrige = scenario.correction
    corps = json_de(chef, f"/rapports/corrections?{SEPTEMBRE}")
    assert [ligne["operation_id"] for ligne in corps["elements"]] == [corrige.pk]
    (ligne,) = corps["elements"]
    assert D(ligne["quantite"]) == D(-2)
    assert (ligne["remplace_operation_id"], ligne["remplace_numero"]) == (
        original.pk,
        numero(original),
    )


def test_sous_total_des_corrections_ne_double_pas_la_correction_remplacee(chef, scenario):
    corps = json_de(chef, f"/rapports/corrections?{SEPTEMBRE}&groupe=article")
    (sucre,) = corps["sous_totaux"]
    assert D(sucre["quantites"]["quantite"]) == D(-2)  # et non −1 −2 = −3


# Le journal reste un journal (ADR 0020)


def test_le_journal_montre_encore_l_original_et_sa_contre_passation(chef, scenario):
    original, corrige = scenario.entree
    corps = json_de(chef, f"/rapports/mouvements?{SEPTEMBRE}&article={scenario.riz.pk}")
    etats = {ligne["operation_id"]: ligne for ligne in corps["elements"]}
    assert etats[original.pk]["document_etat"] == "remplacé"
    assert etats[original.pk]["remplacant_numero"] == numero(corrige)
    contre = Operation.objects.get(annule=original)
    assert etats[contre.pk]["annule_numero"] == numero(original)


# Listes : l'original n'est plus courant, et dit son remplaçant


def test_livraisons_d_une_commande_marquent_l_original_et_son_remplacant(chef, scenario):
    original, corrige = scenario.livraison
    corps = json_de(chef, f"/commandes/{scenario.cmd1.pk}/livraisons")
    lues = {livraison["operation_id"]: livraison for livraison in corps["elements"]}
    assert set(lues) == {original.pk, corrige.pk}
    assert (lues[original.pk]["remplacee_par_id"], lues[original.pk]["remplacee_par_numero"]) == (
        corrige.pk,
        numero(corrige),
    )
    assert lues[corrige.pk]["remplace_numero"] == numero(original)
    assert lues[corrige.pk]["remplacee_par_id"] is None


def test_fiche_article_dit_remplace_et_remplace_par(chef, scenario):
    s = scenario
    corps = json_de(chef, f"/stock/articles/{s.riz.pk}?site={s.magasin.pk}&{SEPTEMBRE}")
    par_operation = {ligne["operation_id"]: ligne for ligne in corps["elements"]}
    for original, corrige in (s.entree, s.livraison, s.retour):
        assert par_operation[original.pk]["remplacee_par_numero"] == numero(corrige)
        assert par_operation[corrige.pk]["remplace_numero"] == numero(original)
        assert par_operation[corrige.pk]["remplacee_par_numero"] is None
    # La fiche montre tout : le stock après sa dernière ligne reste le stock présent.
    dernier = corps["elements"][0]
    present = Solde.objects.get(site=s.magasin, article=s.riz).quantite
    assert D(dernier["stock_apres"]) == present == D(100 + 7 - 25 + 3)


@pytest.fixture
def envoi_remplace(chef):
    """Un envoi d'avant l'ADR 0024, non reçu, remplacé par le service de M-20 (aucune route)."""
    origine = Site.objects.create(code="MAG2", nom="Magasin 2", nature=Site.Nature.MAGASIN)
    destination = Site.objects.create(code="MAG3", nom="Magasin 3", nature=Site.Nature.MAGASIN)
    mil = Article.objects.create(code="MIL", nom="Mil 100 kg")
    stock_initial(chef, origine, a(1), (mil, "20"))
    original = envoyer_transfert(
        chef,
        site=origine,
        site_destination=destination,
        date_reelle=a(2),
        cle=_cle(),
        lignes=[(mil.pk, "5")],
        maintenant=_apres(a(2)),
    ).operation
    corrige = remplacer_transfert(
        chef, original=original, cle=_cle(), motif="Quatre sacs", lignes=[(mil.pk, "4")]
    ).envoi.corrige
    return original, corrige


def test_transferts_en_cours_sans_l_envoi_remplace(chef, envoi_remplace):
    original, corrige = envoi_remplace
    corps = json_de(chef, "/transferts?etat=en_cours")
    assert [t["id"] for t in corps["elements"]] == [corrige.pk]
    assert corps["total"] == 1
    assert corps["elements"][0]["remplace_numero"] == numero(original)


def test_tous_les_transferts_marquent_l_original_de_son_remplacant(chef, envoi_remplace):
    original, corrige = envoi_remplace
    corps = json_de(chef, "/transferts?etat=tous")
    lus = {t["id"]: t for t in corps["elements"]}
    assert set(lus) == {original.pk, corrige.pk}
    assert (lus[original.pk]["remplacee_par_id"], lus[original.pk]["remplacee_par_numero"]) == (
        corrige.pk,
        numero(corrige),
    )
    detail = json_de(chef, f"/transferts/{original.pk}")
    assert detail["remplacee_par_numero"] == numero(corrige)


# Excel et écran : mêmes lignes


def _valeur_ecran(colonne, valeur):
    """La valeur de l'écran comme le fichier la relit (un texte vide se relit vide) ; les dates
    ne se comparent pas ici."""
    if valeur is None or valeur == "":
        return None
    if colonne.genre == "quantite":
        return D(valeur)
    if colonne.genre == "oui_non":
        return "oui" if valeur else "non"
    return valeur


def _valeur_fichier(colonne, valeur):
    if valeur is None:
        return None
    return D(str(valeur)) if colonne.genre == "quantite" else valeur


RAPPORTS = {
    "commandes": (f"commandes?{SEPTEMBRE}&etat=toutes", COLONNES_COMMANDES),
    "client": (f"client?{SEPTEMBRE}&client={{client}}", COLONNES_CLIENT),
    "clients": (f"clients?{SEPTEMBRE}", COLONNES_CLIENTS),
    "ruptures": (f"ruptures?{SEPTEMBRE}", COLONNES_RUPTURES),
    "corrections": (f"corrections?{SEPTEMBRE}", COLONNES_CORRECTIONS),
    "bilan": (f"bilan?{SEPTEMBRE}&site={{site}}", COLONNES_BILAN),
}


@pytest.mark.parametrize("nom", sorted(RAPPORTS))
def test_l_excel_et_l_ecran_ont_les_memes_lignes(chef, scenario, nom):
    modele, colonnes = RAPPORTS[nom]
    filtres = modele.format(client=scenario.client.pk, site=scenario.magasin.pk)
    chemin, requete = filtres.split("?", 1)
    elements, _ = toutes_les_pages(chef, f"/rapports/{chemin}?{requete}", par_page=1)
    feuille = feuille_de(chef, f"/rapports/{chemin}.xlsx?{requete}")
    assert [c.value for c in feuille[1]] == [c.titre for c in colonnes]
    lignes = list(feuille.iter_rows(min_row=2, values_only=True))
    assert len(lignes) == len(elements) >= 1
    comparees = [c for c in colonnes if c.genre not in ("date_heure", "jour")]
    for element, ligne in zip(elements, lignes, strict=True):
        valeurs = {**element, **element.get("natures", {})}
        relues = dict(zip((c.cle for c in colonnes), ligne, strict=True))
        assert {c.cle: _valeur_fichier(c, relues[c.cle]) for c in comparees} == {
            c.cle: _valeur_ecran(c, valeurs[c.cle]) for c in comparees
        }


def test_fiche_article_excel_et_ecran_ont_les_memes_lignes(chef, scenario):
    s = scenario
    filtres = f"site={s.magasin.pk}&{SEPTEMBRE}"
    corps = json_de(chef, f"/stock/articles/{s.riz.pk}?{filtres}&par_page=200")
    feuille = feuille_de(chef, f"/stock/articles/{s.riz.pk}.xlsx?{filtres}")
    titres = [c.value for c in feuille[1]]
    assert titres == [c.titre for c in COLONNES_FICHE]
    cles = ("numero", "quantite", "remplacee_par_numero", "remplace_numero")
    rangs = [titres.index(c.titre) for c in COLONNES_FICHE if c.cle in cles]
    relues = [
        tuple(ligne[r] for r in rangs) for ligne in feuille.iter_rows(min_row=2, values_only=True)
    ]
    ecran = [
        (e["numero"], D(e["quantite"]), e["remplacee_par_numero"], e["remplace_numero"])
        for e in corps["elements"]
    ]
    assert [(n, D(str(q)), par, rem) for n, q, par, rem in relues] == ecran
    assert any(par is not None for _, _, par, _ in ecran)  # le scénario a des remplacés
