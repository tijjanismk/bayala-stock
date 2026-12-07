"""A-6 : rapports des commandes et des clients, en JSON et en Excel.

Totaux d'un scénario calculés à la main, colonne par colonne ; un client commun à deux
magasins apparaît une fois, avec les deux (H26) ; une reprise pour erreur diminue le
livré et n'est pas un retour du client (B12, H42) ; le reste du rapport est celui de
`restes_a_livrer` ; périmètre (ADR 0002, 0009) ; période (T212, T213).
"""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest
from restes import restes_par_article
from unites import unite

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.models import Commande, LigneCommande
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from comptes.models import Utilisateur
from metier.dates import FUSEAU
from rapports.commandes import COLONNES_CLIENT, COLONNES_CLIENTS, COLONNES_COMMANDES
from rapports.commun import aujourdhui
from referentiels.models import Article, Client, Site
from tests.test_rapports_mouvements import (
    a,
    comparer,
    compte,
    entree,
    feuille_de,
    feuille_des_sous_totaux,
    json_de,
    lire,
    toutes_les_pages,
)

pytestmark = pytest.mark.django_db

SEPTEMBRE = "depuis=2026-09-01&jusqua=2026-09-30"


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def magasin2():
    return Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg", unite_id=unite("sac"))


@pytest.fixture
def sucre():
    return Article.objects.create(code="SUC", nom="Sucre 1 kg", unite_id=unite("carton"))


@pytest.fixture
def kone():
    return Client.objects.create(nom="Boutique Koné", telephone="76001122", quartier="Bagadadji")


@pytest.fixture
def diallo():
    return Client.objects.create(nom="Ets Diallo", telephone="66334455", quartier="Medina Coura")


def commande(chef, magasin, client, moment, *lignes):
    return creer_commande(
        chef,
        client=client,
        magasin=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite=D(q)) for article, q in lignes],
        maintenant=moment + timedelta(minutes=1),
    ).commande


def livraison(chef, cmd, moment, *lignes):
    return livrer(
        chef,
        cmd.pk,
        site=cmd.magasin_id,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
        maintenant=moment + timedelta(minutes=1),
    ).livraison


def retour(chef, livree, moment, cause, *lignes):
    recevoir_retour(
        chef,
        livree,
        site=livree.commande.magasin_id,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause=cause,
        motif="Sac déchiré" if cause == "client" else "Livraison saisie en trop",
        lignes=[(article.pk, q) for article, q in lignes],
        maintenant=moment + timedelta(minutes=1),
    )


def annulation(chef, cmd, moment, *lignes):
    annuler_non_livre(
        chef,
        cmd.pk,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause="rupture",
        motif="Plus de stock",
        lignes=[(article.pk, q) for article, q in lignes],
        maintenant=moment + timedelta(minutes=1),
    )


@pytest.fixture
def scenario(chef, magasin, magasin2, riz, sucre, kone, diallo):
    """Koné commande à MAG1 et à MAG2 en septembre, et à MAG1 en mai ; Diallo à MAG1.

    À la main, Koné en septembre :
    - MAG1, riz : commandé 10, livré 6, retour du client 1, annulé 3 → reste 1 ;
    - MAG1, sucre : commandé 5, livré 5 puis 2 repris pour erreur → livré 3, reste 2 ;
    - MAG2, riz : commandé 4, livré 4 → reste 0, commande soldée.
    """
    entree(chef, magasin, a(1, 8), (riz, "100"), (sucre, "100"))
    entree(chef, magasin2, a(1, 8), (riz, "100"))
    c1 = commande(chef, magasin, kone, a(1), (riz, "10"), (sucre, "5"))
    l1 = livraison(chef, c1, a(2), (riz, "6"), (sucre, "5"))
    retour(chef, l1, a(3), "client", (riz, "1"))
    retour(chef, l1, a(3, 11), "erreur_saisie", (sucre, "2"))
    annulation(chef, c1, a(4), (riz, "3"))
    c2 = commande(chef, magasin2, kone, a(2), (riz, "4"))
    livraison(chef, c2, a(3), (riz, "4"))
    c3 = commande(chef, magasin, diallo, a(5), (sucre, "1.5"))
    mai = datetime(2026, 5, 10, 10, tzinfo=FUSEAU)
    entree(chef, magasin, mai - timedelta(hours=1), (riz, "5"))
    c4 = commande(chef, magasin, kone, mai, (riz, "2"))
    return {"c1": c1, "c2": c2, "c3": c3, "c4": c4}


def quantites(element):
    return tuple(element[c] for c in ("commandee", "livre", "annule", "retourne", "reste"))


# Rapport d'un client


def test_rapport_client_totaux_calcules_a_la_main(chef, scenario, kone):
    corps = json_de(chef, f"/rapports/client?client={kone.pk}&{SEPTEMBRE}")
    assert corps["client"] == {"id": kone.pk, "nom": "Boutique Koné", "quartier": "Bagadadji"}
    assert corps["total"] == 3
    assert [
        (e["magasin_code"], e["article_code"], e["unite"], quantites(e), e["commandes"])
        for e in corps["elements"]
    ] == [
        ("MAG1", "RIZ", "sac", ("10.000", "6.000", "3.000", "1.000", "1.000"), 1),
        ("MAG1", "SUC", "carton", ("5.000", "3.000", "0.000", "0.000", "2.000"), 1),
        ("MAG2", "RIZ", "sac", ("4.000", "4.000", "0.000", "0.000", "0.000"), 1),
    ]


def test_une_reprise_pour_erreur_diminue_le_livre_et_n_est_pas_un_retour(
    chef, scenario, kone, sucre
):
    """B12 : 5 livrés, 2 repris pour erreur → livré 3, retourné 0, reste 2."""
    corps = json_de(chef, f"/rapports/client?client={kone.pk}&{SEPTEMBRE}")
    (sucre_mag1,) = [e for e in corps["elements"] if e["article_id"] == sucre.pk]
    assert (sucre_mag1["livre"], sucre_mag1["retourne"], sucre_mag1["reste"]) == (
        "3.000",
        "0.000",
        "2.000",
    )


def test_le_rapport_client_ne_donne_jamais_le_telephone(chef, scenario, kone):
    for chemin in (
        f"/rapports/client?client={kone.pk}&{SEPTEMBRE}",
        f"/rapports/clients?{SEPTEMBRE}",
        f"/rapports/commandes?{SEPTEMBRE}",
    ):
        assert b"76001122" not in lire(chef, chemin).content
    for chemin in (
        f"/rapports/client.xlsx?client={kone.pk}&{SEPTEMBRE}",
        f"/rapports/clients.xlsx?{SEPTEMBRE}",
    ):
        valeurs = {
            v for ligne in feuille_de(chef, chemin).iter_rows(values_only=True) for v in ligne
        }
        assert "76001122" not in valeurs


def test_rapport_client_par_periode(chef, scenario, kone):
    corps = json_de(chef, f"/rapports/client?client={kone.pk}&depuis=2026-05-01&jusqua=2026-05-31")
    assert [(e["magasin_code"], quantites(e)) for e in corps["elements"]] == [
        ("MAG1", ("2.000", "0.000", "0.000", "0.000", "2.000"))
    ]


def test_client_inconnu_404_et_client_obligatoire(chef, scenario):
    reponse = lire(chef, "/rapports/client?client=999999")
    assert reponse.status_code == 404
    assert reponse.json()["detail"] == "Client inconnu."
    assert lire(chef, "/rapports/client.xlsx?client=999999").status_code == 404
    assert lire(chef, "/rapports/client").status_code == 422
    assert lire(chef, f"/rapports/client?client={2**63}").status_code == 422


# Rapport global des clients (H26)


def test_un_client_de_deux_magasins_apparait_une_fois_avec_les_deux(chef, scenario, kone, diallo):
    elements, total = toutes_les_pages(chef, f"/rapports/clients?{SEPTEMBRE}", par_page=1)
    assert total == 2
    assert [
        (
            e["client_id"],
            e["client_quartier"],
            e["magasins"],
            e["commandes"],
            e["commandes_ouvertes"],
            e["lignes_a_livrer"],
        )
        for e in elements
    ] == [
        (kone.pk, "Bagadadji", "MAG1, MAG2", 2, 1, 2),
        (diallo.pk, "Medina Coura", "MAG1", 1, 1, 1),
    ]
    assert datetime.fromisoformat(elements[0]["derniere_commande"]) == a(2)


def test_rapport_global_filtre_par_magasin(chef, scenario, magasin2, kone):
    corps = json_de(chef, f"/rapports/clients?site={magasin2.pk}&{SEPTEMBRE}")
    assert [(e["client_id"], e["magasins"], e["lignes_a_livrer"]) for e in corps["elements"]] == [
        (kone.pk, "MAG2", 0)
    ]


# Commandes et reste à livrer


def test_le_reste_du_rapport_est_celui_de_restes_par_article(chef, scenario):
    elements, total = toutes_les_pages(chef, "/rapports/commandes?depuis=2000-01-01")
    assert total == LigneCommande.objects.count() == 5
    for e in elements:
        assert D(e["reste"]) == restes_par_article(e["commande_id"])[e["article_id"]]


def test_sans_periode_les_commandes_ouvertes_de_toute_date(chef, scenario):
    corps = json_de(chef, "/rapports/commandes?par_page=50")
    assert (corps["depuis"], corps["jusqua"], corps["etat"]) == (None, None, "ouvertes")
    ouvertes = {scenario[n].pk for n in ("c1", "c3", "c4")}  # c4 date de mai
    assert {e["commande_id"] for e in corps["elements"]} == ouvertes
    assert not any(e["soldee"] for e in corps["elements"])


def test_etat_toutes_sans_periode_les_90_derniers_jours(chef, magasin, riz, kone):
    """Dates tirées du jour du test : le test ne dépend pas du jour où il tourne."""
    midi = datetime.combine(aujourdhui(), datetime.min.time(), tzinfo=FUSEAU) + timedelta(hours=12)
    dedans = commande(chef, magasin, kone, midi - timedelta(days=89), (riz, "1"))
    commande(chef, magasin, kone, midi - timedelta(days=92), (riz, "1"))
    corps = json_de(chef, "/rapports/commandes?etat=toutes&par_page=50")
    assert corps["depuis"] == (aujourdhui() - timedelta(days=90)).isoformat()
    assert corps["etat"] == "toutes"
    assert [e["commande_id"] for e in corps["elements"]] == [dedans.pk]


def test_filtres_client_article_et_etat_soldees(chef, scenario, kone, riz):
    corps = json_de(chef, f"/rapports/commandes?client={kone.pk}&article={riz.pk}&{SEPTEMBRE}")
    assert [(e["magasin_code"], quantites(e), e["soldee"]) for e in corps["elements"]] == [
        ("MAG2", ("4.000", "4.000", "0.000", "0.000", "0.000"), True),  # la plus récente d'abord
        ("MAG1", ("10.000", "6.000", "3.000", "1.000", "1.000"), False),
    ]
    corps = json_de(chef, f"/rapports/commandes?etat=soldees&{SEPTEMBRE}")
    assert [e["commande_id"] for e in corps["elements"]] == [scenario["c2"].pk]


# Périmètre (ADR 0002, 0009)


def test_un_gestionnaire_ne_voit_que_son_magasin_pour_un_client_commun(
    scenario, magasin, magasin2, kone
):
    gestionnaire = compte(magasin)
    corps = json_de(gestionnaire, f"/rapports/client?client={kone.pk}&{SEPTEMBRE}")
    assert {e["magasin_code"] for e in corps["elements"]} == {"MAG1"}
    corps = json_de(gestionnaire, f"/rapports/clients?{SEPTEMBRE}")
    assert [(e["magasins"], e["commandes"]) for e in corps["elements"]] == [
        ("MAG1", 1),
        ("MAG1", 1),
    ]
    corps = json_de(gestionnaire, "/rapports/commandes?depuis=2000-01-01")
    assert {e["magasin_code"] for e in corps["elements"]} == {"MAG1"}


@pytest.mark.parametrize("chemin", ["commandes", "commandes.xlsx", "clients", "clients.xlsx"])
def test_un_magasin_hors_lecture_est_refuse_en_403(scenario, magasin, magasin2, chemin):
    assert lire(compte(magasin), f"/rapports/{chemin}?site={magasin2.pk}").status_code == 403


def test_rapport_client_hors_lecture_403(scenario, magasin, magasin2, kone):
    gestionnaire = compte(magasin)
    chemin = f"/rapports/client?client={kone.pk}&site={magasin2.pk}"
    assert lire(gestionnaire, chemin).status_code == 403
    # le site est jugé avant le client : un client inconnu ne change pas la réponse
    inconnu = f"/rapports/client?client=999999&site={magasin2.pk}"
    assert lire(gestionnaire, inconnu).status_code == 403


def test_un_client_sans_commande_lisible_donne_un_rapport_vide(scenario, magasin2, diallo):
    corps = json_de(compte(magasin2), f"/rapports/client?client={diallo.pk}&{SEPTEMBRE}")
    assert (corps["client"]["nom"], corps["total"], corps["elements"]) == ("Ets Diallo", 0, [])


# Période et filtres


@pytest.mark.parametrize("chemin", ["/rapports/commandes?", "/rapports/clients?"])
def test_une_periode_inversee_est_refusee_en_422(chef, chemin):
    assert lire(chef, f"{chemin}depuis=2026-09-05&jusqua=2026-09-01").status_code == 422


def test_une_periode_inversee_du_rapport_client_422(chef, kone):
    chemin = f"/rapports/client?client={kone.pk}&depuis=2026-09-05&jusqua=2026-09-01"
    assert lire(chef, chemin).status_code == 422


@pytest.mark.parametrize(
    "requete",
    ["commandes?etat=fermees", "commandes?site=abc", f"clients?site={2**63}", "clients?depuis=0"],
)
def test_filtres_mal_formes_refuses_en_422(chef, requete):
    assert lire(chef, f"/rapports/{requete}").status_code == 422


# Excel : mêmes lignes que l'écran


def test_les_fichiers_ont_les_memes_lignes_que_l_ecran(chef, scenario, kone):
    for chemin, colonnes in (
        ("/rapports/commandes?depuis=2000-01-01", COLONNES_COMMANDES),
        (f"/rapports/client?client={kone.pk}&{SEPTEMBRE}", COLONNES_CLIENT),
        (f"/rapports/clients?{SEPTEMBRE}", COLONNES_CLIENTS),
    ):
        elements, _ = toutes_les_pages(chef, chemin, par_page=2)
        nom, _, filtres = chemin.partition("?")
        comparer(elements, feuille_de(chef, f"{nom}.xlsx?{filtres}"), colonnes)


def test_nom_du_fichier_client_et_texte_jamais_formule(chef, magasin, riz):
    client = Client.objects.create(nom="=SOMME(A1:A9)", quartier="=1+1")
    commande(chef, magasin, client, a(1), (riz, "1"))
    reponse = lire(chef, f"/rapports/client.xlsx?client={client.pk}&{SEPTEMBRE}")
    assert reponse["Content-Disposition"] == (
        f'attachment; filename="client_{client.pk}_2026-09-01_au_2026-09-30.xlsx"'
    )
    feuille = feuille_de(chef, f"/rapports/clients.xlsx?{SEPTEMBRE}")
    nom, quartier = feuille.cell(2, 1), feuille.cell(2, 2)
    assert (nom.value, nom.data_type, quartier.value, quartier.data_type) == (
        "=SOMME(A1:A9)",
        "s",
        "=1+1",
        "s",
    )


def test_des_rapports_vides_s_exportent(chef, kone):
    for chemin in ("commandes.xlsx?", f"client.xlsx?client={kone.pk}&", "clients.xlsx?"):
        feuille = feuille_de(chef, f"/rapports/{chemin}{SEPTEMBRE}")
        assert feuille.max_row == 1


def test_deux_grosses_lignes_du_meme_groupe_ne_debordent_pas(chef, magasin, riz, kone):
    """Chaque ligne tient dans numeric(12,3) ; leur somme peut dépasser 999 999 999,999."""
    commande(chef, magasin, kone, a(1), (riz, "600000000"))
    commande(chef, magasin, kone, a(2), (riz, "600000000.5"))
    corps = json_de(chef, f"/rapports/client?client={kone.pk}&{SEPTEMBRE}")
    assert [(quantites(e), e["commandes"]) for e in corps["elements"]] == [
        (("1200000000.500", "0.000", "0.000", "0.000", "1200000000.500"), 2)
    ]
    feuille = feuille_de(chef, f"/rapports/client.xlsx?client={kone.pk}&{SEPTEMBRE}")
    assert feuille.cell(2, 6).value == 1200000000.5


def test_deux_commandes_du_meme_article_au_meme_magasin_s_additionnent(chef, magasin, sucre, kone):
    """À la main : 4 commandés, livrés, 1 rendu par le client ; puis 2,5 commandés, 1
    annulé → commandé 6,5, livré 4, annulé 1, retourné 1, reste 1,5, deux commandes."""
    entree(chef, magasin, a(1, 8), (sucre, "50"))
    premiere = commande(chef, magasin, kone, a(1), (sucre, "4"))
    retour(chef, livraison(chef, premiere, a(2), (sucre, "4")), a(3), "client", (sucre, "1"))
    seconde = commande(chef, magasin, kone, a(4), (sucre, "2.5"))
    annulation(chef, seconde, a(5), (sucre, "1"))
    corps = json_de(chef, f"/rapports/client?client={kone.pk}&{SEPTEMBRE}")
    assert [(e["article_code"], quantites(e), e["commandes"]) for e in corps["elements"]] == [
        ("SUC", ("6.500", "4.000", "1.000", "1.000", "1.500"), 2)
    ]


def test_une_quantite_a_trois_decimales_se_lit_en_chaine(chef, scenario):
    corps = json_de(chef, f"/rapports/commandes?client={scenario['c3'].client_id}&{SEPTEMBRE}")
    assert [(e["commandee"], e["reste"]) for e in corps["elements"]] == [("1.500", "1.500")]


def test_un_client_archive_reste_dans_les_rapports(chef, magasin, riz):
    client = Client.objects.create(nom="Ancien client", quartier="Hippodrome")
    entree(chef, magasin, a(1, 8), (riz, "5"))
    livraison(chef, commande(chef, magasin, client, a(1), (riz, "2")), a(2), (riz, "2"))
    Client.objects.filter(pk=client.pk).update(archive=True)  # commande soldée (H44)
    corps = json_de(chef, f"/rapports/client?client={client.pk}&{SEPTEMBRE}")
    assert [quantites(e) for e in corps["elements"]] == [
        ("2.000", "2.000", "0.000", "0.000", "0.000")
    ]
    corps = json_de(chef, f"/rapports/clients?{SEPTEMBRE}")
    assert [e["client_nom"] for e in corps["elements"]] == ["Ancien client"]


def test_les_deux_jours_de_la_periode_sont_compris_a_bamako(chef, magasin, riz, kone):
    """`depuis` compris dès 00 h 00, `jusqua` compris jusqu'à 23 h 59 (T23)."""
    commande(chef, magasin, kone, a(10, 0, 0), (riz, "1"))
    commande(chef, magasin, kone, a(20, 23, 59), (riz, "2"))
    for periode, attendu in (
        ("depuis=2026-09-10&jusqua=2026-09-20", "3.000"),
        ("depuis=2026-09-11&jusqua=2026-09-20", "2.000"),
        ("depuis=2026-09-10&jusqua=2026-09-19", "1.000"),
    ):
        corps = json_de(chef, f"/rapports/client?client={kone.pk}&{periode}")
        assert [e["commandee"] for e in corps["elements"]] == [attendu], periode


def test_l_etat_et_la_periode_se_lisent_dans_le_nom_du_fichier(chef):
    fichier = 'attachment; filename="commandes_{}_{}_au_{}.xlsx"'
    reponse = lire(chef, "/rapports/commandes.xlsx")
    assert reponse["Content-Disposition"] == fichier.format("ouvertes", "debut", aujourdhui())
    reponse = lire(chef, f"/rapports/commandes.xlsx?etat=soldees&{SEPTEMBRE}")
    assert reponse["Content-Disposition"] == fichier.format(
        "terminees", "2026-09-01", "2026-09-30"
    )
    pdf = lire(chef, f"/rapports/commandes.pdf?etat=soldees&{SEPTEMBRE}&format=a5")
    assert pdf["Content-Disposition"] == (
        'inline; filename="commandes_terminees_2026-09-01_au_2026-09-30.pdf"'
    )


# A-17 : la référence de la commande (ADR 0019)


def test_la_reference_de_la_commande_est_dans_le_rapport_et_dans_le_fichier(chef, scenario, kone):
    cmd = scenario["c1"]
    Commande.objects.filter(pk=cmd.pk).update(reference="FAC-2026-118")  # figée : permis

    elements, _ = toutes_les_pages(chef, "/rapports/commandes?depuis=2000-01-01", par_page=2)

    du_c1 = [e for e in elements if e["commande_id"] == cmd.pk]
    assert len(du_c1) == 2 and {e["commande_reference"] for e in du_c1} == {"FAC-2026-118"}
    autres = [e for e in elements if e["commande_id"] != cmd.pk]
    assert autres and {e["commande_reference"] for e in autres} == {None}
    feuille = feuille_de(chef, "/rapports/commandes.xlsx?depuis=2000-01-01")
    titres = [c.value for c in feuille[1]]
    rang = titres.index("Référence")
    assert titres[rang - 1] == "Numéro"
    valeurs = [ligne[rang] for ligne in feuille.iter_rows(min_row=2, values_only=True)]
    assert valeurs.count("FAC-2026-118") == 2
    assert valeurs.count(None) == len(valeurs) - 2
    assert any(colonne.cle == "commande_reference" for colonne in COLONNES_COMMANDES)


# A-20 : du plus récent au plus ancien, tri et regroupements


def test_les_commandes_viennent_de_la_plus_recente_a_la_plus_ancienne(chef, scenario):
    corps = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}")
    assert (corps["tri"], corps["sens"], corps["groupe"]) == ("date_reelle", "desc", None)
    # c3 (le 5), c2 (le 2), puis c1 (le 1), dont la ligne de sucre est la plus récente.
    assert [(e["commande_id"], e["article_code"]) for e in corps["elements"]] == [
        (scenario["c3"].pk, "SUC"),
        (scenario["c2"].pk, "RIZ"),
        (scenario["c1"].pk, "SUC"),
        (scenario["c1"].pk, "RIZ"),
    ]
    ancien = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&sens=asc")["elements"]
    assert [e["commande_id"] for e in ancien][0] == scenario["c1"].pk


def test_tri_des_commandes_par_une_quantite_et_l_export_suit(chef, scenario):
    chemin = f"{SEPTEMBRE}&tri=reste&sens=asc"
    elements, _ = toutes_les_pages(chef, f"/rapports/commandes?{chemin}", par_page=3)
    assert [e["reste"] for e in elements] == ["0.000", "1.000", "1.500", "2.000"]
    comparer(elements, feuille_de(chef, f"/rapports/commandes.xlsx?{chemin}"), COLONNES_COMMANDES)
    par_numero = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&tri=commande_numero&sens=asc")
    ids = [e["commande_id"] for e in par_numero["elements"]]
    assert ids == sorted(ids)  # le numéro « CMD-10 » se trie par son identifiant


def test_les_valeurs_vides_viennent_en_dernier_dans_les_deux_sens(chef, magasin, riz, kone):
    sans = commande(chef, magasin, kone, a(1), (riz, "1"))
    avec = creer_commande(
        chef,
        client=kone,
        magasin=magasin,
        date_reelle=a(2),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=riz.pk, quantite=D("1"))],
        reference="BC-7",
        maintenant=a(2, 11),
    ).commande
    for sens in ("asc", "desc"):
        corps = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&tri=commande_reference&sens={sens}")
        assert [e["commande_id"] for e in corps["elements"]] == [avec.pk, sans.pk]


@pytest.mark.parametrize(
    "chemin",
    [
        "/rapports/commandes?tri=reference",
        "/rapports/commandes.xlsx?tri=telephone",
        "/rapports/commandes?groupe=site",
        "/rapports/commandes.xlsx?groupe=quartier",
        "/rapports/client?client=1&tri=client_nom",
        "/rapports/client.xlsx?client=1&sens=plat",
        "/rapports/clients?tri=magasin_code",
        "/rapports/clients.xlsx?tri=telephone",
    ],
)
def test_tri_ou_regroupement_inconnu_des_commandes_et_clients_en_422(chef, chemin):
    assert lire(chef, chemin).status_code == 422


def test_sous_totaux_des_commandes_par_article_somment_les_cinq_quantites(chef, scenario):
    corps = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&groupe=article")
    assert corps["sous_totaux"] == [
        {
            "groupe": "RIZ", "libelle": "RIZ — Riz 50 kg", "lignes": 2, "commandes": 2,
            "quantites": {
                "commandee": "14.000", "livre": "10.000", "annule": "3.000",
                "retourne": "1.000", "reste": "1.000",
            },
        },
        {
            "groupe": "SUC", "libelle": "SUC — Sucre 1 kg", "lignes": 2, "commandes": 2,
            "quantites": {
                "commandee": "6.500", "livre": "3.000", "annule": "0.000",
                "retourne": "0.000", "reste": "3.500",
            },
        },
    ]  # fmt: skip
    assert [e["groupe"] for e in corps["elements"]] == ["RIZ", "RIZ", "SUC", "SUC"]


def test_sous_totaux_des_commandes_par_client_magasin_et_jour_comptent(
    chef, scenario, kone, diallo
):
    par_client = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&groupe=client")["sous_totaux"]
    assert [
        (t["groupe"], t["libelle"], t["lignes"], t["commandes"], t["quantites"]) for t in par_client
    ] == [
        (str(kone.pk), "Boutique Koné", 3, 2, None),
        (str(diallo.pk), "Ets Diallo", 1, 1, None),
    ]
    par_magasin = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&groupe=magasin")["sous_totaux"]
    assert [(t["groupe"], t["lignes"], t["commandes"]) for t in par_magasin] == [
        ("MAG1", 3, 2),
        ("MAG2", 1, 1),
    ]
    par_jour = json_de(chef, f"/rapports/commandes?{SEPTEMBRE}&groupe=jour")["sous_totaux"]
    assert [(t["groupe"], t["lignes"], t["commandes"]) for t in par_jour] == [
        ("2026-09-05", 1, 1),
        ("2026-09-02", 1, 1),
        ("2026-09-01", 2, 1),
    ]


def test_les_sous_totaux_des_commandes_suivent_les_filtres(chef, scenario, kone):
    corps = json_de(chef, f"/rapports/commandes?etat=soldees&{SEPTEMBRE}&groupe=client")
    assert [(t["libelle"], t["lignes"], t["commandes"]) for t in corps["sous_totaux"]] == [
        ("Boutique Koné", 1, 1)
    ]
    assert json_de(chef, f"/rapports/commandes?{SEPTEMBRE}")["sous_totaux"] is None


def test_l_export_des_commandes_regroupe_porte_les_sous_totaux(chef, scenario):
    lignes = feuille_des_sous_totaux(chef, f"/rapports/commandes.xlsx?{SEPTEMBRE}&groupe=article")
    assert lignes[0] == (
        "Groupe", "Lignes", "Commandes", "Commandé", "Livré", "Annulé", "Retourné",
        "Reste à livrer",
    )  # fmt: skip
    assert [(g, n, c, *[D(str(q)) for q in qs]) for g, n, c, *qs in lignes[1:]] == [
        ("RIZ — Riz 50 kg", 2, 2, D("14"), D("10"), D("3"), D("1"), D("1")),
        ("SUC — Sucre 1 kg", 2, 2, D("6.5"), D("3"), D("0"), D("0"), D("3.5")),
    ]
    par_client = feuille_des_sous_totaux(
        chef, f"/rapports/commandes.xlsx?{SEPTEMBRE}&groupe=client"
    )
    assert par_client[0] == ("Groupe", "Lignes", "Commandes")
    assert par_client[1] == ("Boutique Koné", 3, 2)


def test_le_rapport_d_un_client_et_des_clients_se_trient(chef, scenario, kone):
    corps = json_de(chef, f"/rapports/client?client={kone.pk}&{SEPTEMBRE}&tri=commandee&sens=desc")
    assert (corps["tri"], corps["sens"]) == ("commandee", "desc")
    assert [e["commandee"] for e in corps["elements"]] == ["10.000", "5.000", "4.000"]
    par_defaut = json_de(chef, f"/rapports/client?client={kone.pk}&{SEPTEMBRE}")
    assert (par_defaut["tri"], par_defaut["sens"]) == ("magasin_code", "asc")  # inchangé
    chemin = f"{SEPTEMBRE}&tri=commandes&sens=desc"
    clients = json_de(chef, f"/rapports/clients?{chemin}")
    assert [e["client_nom"] for e in clients["elements"]] == ["Boutique Koné", "Ets Diallo"]
    comparer(
        clients["elements"], feuille_de(chef, f"/rapports/clients.xlsx?{chemin}"), COLONNES_CLIENTS
    )
    assert json_de(chef, f"/rapports/clients?{SEPTEMBRE}")["elements"][0]["client_nom"] == (
        "Boutique Koné"
    )
