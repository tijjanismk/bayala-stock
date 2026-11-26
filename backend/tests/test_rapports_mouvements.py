"""A-5 : rapports des mouvements, des corrections et des ruptures, en JSON et en Excel.

L'écran et le fichier sortent de la même requête (test qui compare toutes les lignes) ;
filtres et périmètre (ADR 0009, T206) ; dates des filtres (T207) ; période par défaut
et plafond (T208).
"""

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal as D
from io import BytesIO

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from openpyxl import load_workbook

from commandes.annulations import annuler_non_livre
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise, Utilisateur
from metier.dates import FUSEAU, jour_a_bamako
from rapports import export
from rapports.commun import aujourdhui
from rapports.mouvements import COLONNES_CORRECTIONS, COLONNES_JOURNAL, COLONNES_RUPTURES
from referentiels.models import Article, Client, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db

TOUT = "depuis=2000-01-01"


def a(jour, heure=10, minute=0):
    return datetime(2026, 9, jour, heure, minute, tzinfo=FUSEAU)


def compte(*sites, droits=()):
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    for s in sites:
        SiteAutorise.objects.create(utilisateur=u, site=s)
    for droit in droits:
        app_label, _, codename = droit.partition(".")
        u.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return Utilisateur.objects.get(pk=u.pk)


def lire(utilisateur, chemin):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur.get(f"/api{chemin}")


def json_de(utilisateur, chemin):
    reponse = lire(utilisateur, chemin)
    assert reponse.status_code == 200, reponse.content
    return reponse.json()


def feuille_de(utilisateur, chemin):
    reponse = lire(utilisateur, chemin)
    assert reponse.status_code == 200, reponse.content
    assert reponse["Content-Type"] == export.TYPE_XLSX
    return load_workbook(BytesIO(reponse.content)).active


def toutes_les_pages(utilisateur, chemin, par_page=3):
    elements, page = [], 1
    while True:
        corps = json_de(utilisateur, f"{chemin}&page={page}&par_page={par_page}")
        elements += corps["elements"]
        if page * par_page >= corps["total"]:
            return elements, corps["total"]
        page += 1


def en_cellule(colonne, valeur):
    """La valeur JSON telle qu'elle doit se relire dans le fichier (texte vide : cellule vide)."""
    if valeur is None or valeur == "":
        return None
    if colonne.genre == "quantite":
        return D(valeur)
    if colonne.genre == "date_heure":
        moment = datetime.fromisoformat(valeur).astimezone(FUSEAU)
        return moment.replace(tzinfo=None, microsecond=0)
    if colonne.genre == "oui_non":
        return "oui" if valeur else "non"
    return valeur


def comparer(elements, feuille, colonnes):
    """Chaque ligne de l'écran, dans l'ordre, est la ligne du fichier (critère de A-5)."""
    assert [c.value for c in feuille[1]] == [c.titre for c in colonnes]
    lignes = list(feuille.iter_rows(min_row=2, values_only=True))
    assert len(lignes) == len(elements)
    for element, ligne in zip(elements, lignes, strict=True):
        attendu = tuple(en_cellule(c, element[c.cle]) for c in colonnes)
        relu = tuple(
            D(str(v)) if c.genre == "quantite" and v is not None else v
            for c, v in zip(colonnes, ligne, strict=True)
        )
        assert relu == attendu


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def magasin2():
    return Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")


@pytest.fixture
def troisieme():
    return Site.objects.create(code="MAG3", nom="Magasin 3", nature="magasin")


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def sucre():
    return Article.objects.create(code="SUC", nom="Sucre 1 kg")


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


def entree(auteur, site, moment, *lignes, reference=""):
    return saisir_entree(
        auteur,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
        reference=reference,
        maintenant=moment + timedelta(minutes=1),
    ).operation


def correction(auteur, site, moment, *lignes, motif="Casse au déchargement"):
    return corriger_stock(
        auteur,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
        motif=motif,
        maintenant=moment + timedelta(minutes=1),
    ).operation


@pytest.fixture
def scenario(chef, magasin, magasin2, riz, sucre):
    """Sept mouvements sur MAG1 (plus de deux pages de trois), deux sur MAG2."""
    entree(chef, magasin, a(1), (riz, "10"), (sucre, "4.5"), reference="BL-1")
    entree(chef, magasin, a(2), (riz, "2.125"))
    entree(chef, magasin2, a(2, 11), (riz, "7"), (sucre, "1"))
    correction(chef, magasin, a(3), (riz, "-1.5"), motif="=SOMME(A1:A9) casse")
    entree(chef, magasin, a(4), (sucre, "3"))
    correction(chef, magasin, a(5), (sucre, "0.250"))
    entree(chef, magasin, a(6), (riz, "1"))


# Même requête pour l'écran et le fichier


def test_le_journal_et_son_fichier_ont_les_memes_lignes(chef, scenario):
    elements, total = toutes_les_pages(chef, f"/rapports/mouvements?{TOUT}")
    assert total == 9
    assert [e["date_reelle"] for e in elements] == sorted(e["date_reelle"] for e in elements)
    comparer(elements, feuille_de(chef, f"/rapports/mouvements.xlsx?{TOUT}"), COLONNES_JOURNAL)


def test_memes_lignes_sous_filtres(chef, scenario, magasin, riz):
    filtres = f"{TOUT}&site={magasin.pk}&article={riz.pk}"
    elements, total = toutes_les_pages(chef, f"/rapports/mouvements?{filtres}")
    assert total == 4
    comparer(elements, feuille_de(chef, f"/rapports/mouvements.xlsx?{filtres}"), COLONNES_JOURNAL)


def test_le_fichier_relu_quantites_dates_en_tetes_et_motif(chef, scenario, magasin):
    feuille = feuille_de(chef, f"/rapports/mouvements.xlsx?{TOUT}&site={magasin.pk}")
    assert feuille["A1"].value == "Date réelle" and feuille["A1"].font.bold
    assert feuille["A2"].value == datetime(2026, 9, 1, 10, 0)
    assert feuille["A2"].number_format == "dd/mm/yyyy hh:mm"
    quantite = feuille["F3"]
    assert quantite.data_type == "n" and quantite.number_format == "0.000"
    assert D(str(quantite.value)) == D("4.5")
    motifs = [c.value for c in feuille["L"]]
    assert "=SOMME(A1:A9) casse" in motifs
    assert all(c.data_type == "s" for c in feuille["L"] if c.value)


def test_json_quantites_en_chaines_et_dates_a_bamako(chef, scenario, magasin):
    premier = json_de(chef, f"/rapports/mouvements?{TOUT}&site={magasin.pk}")["elements"][0]
    assert premier["quantite"] == "10.000"
    assert premier["date_reelle"] == "2026-09-01T10:00:00Z"
    assert premier["nature"] == "entree" and premier["nature_libelle"] == "entrée"
    assert premier["reference"] == "BL-1" and premier["auteur"] == "chef"


# Filtres


def test_filtre_par_nature(chef, scenario):
    corps = json_de(chef, f"/rapports/mouvements?{TOUT}&nature=correction")
    assert corps["total"] == 2
    assert {e["nature"] for e in corps["elements"]} == {"correction"}


def test_filtre_par_auteur(chef, scenario, magasin, riz):
    autre = Utilisateur.objects.create_superuser(username="awa")
    entree(autre, magasin, a(7), (riz, "1"))
    corps = json_de(chef, f"/rapports/mouvements?{TOUT}&auteur={autre.pk}")
    assert [e["auteur"] for e in corps["elements"]] == ["awa"]


def test_filtre_par_periode_jours_compris_a_bamako(chef, magasin, riz):
    entree(chef, magasin, datetime(2026, 9, 2, 0, 0, tzinfo=FUSEAU), (riz, "1"))
    entree(chef, magasin, datetime(2026, 9, 3, 23, 59, tzinfo=FUSEAU), (riz, "2"))
    entree(chef, magasin, datetime(2026, 9, 4, 0, 0, tzinfo=FUSEAU), (riz, "3"))
    entree(chef, magasin, datetime(2026, 9, 1, 23, 59, tzinfo=FUSEAU), (riz, "4"))
    corps = json_de(chef, "/rapports/mouvements?depuis=2026-09-02&jusqua=2026-09-03")
    assert [e["quantite"] for e in corps["elements"]] == ["1.000", "2.000"]
    assert (corps["depuis"], corps["jusqua"]) == ("2026-09-02", "2026-09-03")


def test_sans_periode_les_90_derniers_jours(chef, magasin, riz):
    maintenant = timezone.now()
    for jours, quantite in ((200, "1"), (91, "2"), (89, "3"), (0, "4")):
        moment = maintenant - timedelta(days=jours, minutes=5)
        entree(chef, magasin, moment, (riz, quantite))
    corps = json_de(chef, "/rapports/mouvements")
    assert [e["quantite"] for e in corps["elements"]] == ["3.000", "4.000"]
    assert corps["depuis"] == (jour_a_bamako(maintenant) - timedelta(days=90)).isoformat()
    assert corps["jusqua"] is None
    assert feuille_de(chef, "/rapports/mouvements.xlsx").max_row == 3
    assert json_de(chef, f"/rapports/mouvements?{TOUT}")["total"] == 4


@pytest.mark.parametrize("chemin", ["mouvements", "corrections.xlsx", "ruptures", "ruptures.xlsx"])
def test_une_periode_inversee_est_refusee_en_422(chef, chemin):
    reponse = lire(chef, f"/rapports/{chemin}?depuis=2026-09-05&jusqua=2026-09-01")
    assert reponse.status_code == 422
    assert reponse.json()["detail"] == (
        "La période est inversée : « depuis » doit précéder « jusqua »."
    )


def test_un_seul_jour_n_est_pas_une_periode_inversee(chef):
    assert lire(chef, "/rapports/mouvements?depuis=2026-09-05&jusqua=2026-09-05").status_code == 200


@pytest.mark.parametrize(
    "requete",
    [
        "depuis=0",
        "depuis=1700000000",
        "depuis=2026-09-01T00:00:00",
        "depuis=01/09/2026",
        "jusqua=2026-13-01",
        "jusqua=9999-12-31",
        "nature=annulation",
        "nature=inconnue",
        "auteur=abc",
        "article=true",
    ],
)
def test_filtres_mal_formes_refuses_en_422(chef, requete):
    for chemin in ("/rapports/mouvements", "/rapports/mouvements.xlsx"):
        reponse = lire(chef, f"{chemin}?{requete}")
        assert reponse.status_code == 422, (chemin, requete, reponse.content)
        assert reponse.json()["detail"]


def test_pagination_bornee(chef):
    assert lire(chef, "/rapports/mouvements?par_page=201").status_code == 422
    assert lire(chef, "/rapports/ruptures?page=0").status_code == 422


def test_le_premier_jour_du_calendrier_est_lisible(chef, scenario):
    assert json_de(chef, "/rapports/mouvements?depuis=0001-01-01")["total"] == 9


# Périmètre (ADR 0009, T206)


def test_un_gestionnaire_ne_lit_que_ses_sites(scenario, magasin, magasin2):
    gerant = compte(magasin2)
    corps = json_de(gerant, f"/rapports/mouvements?{TOUT}")
    assert corps["total"] == 2 and {e["site_code"] for e in corps["elements"]} == {"MAG2"}
    assert feuille_de(gerant, f"/rapports/mouvements.xlsx?{TOUT}").max_row == 3


@pytest.mark.parametrize("chemin", ["mouvements", "mouvements.xlsx", "corrections", "ruptures"])
def test_un_site_hors_lecture_est_refuse_en_403(scenario, magasin, magasin2, chemin):
    gerant = compte(magasin2)
    for site in (magasin.pk, 999_999):
        reponse = lire(gerant, f"/rapports/{chemin}?site={site}")
        assert reponse.status_code == 403
        assert reponse.json()["detail"] == "Ce site ne vous est pas autorisé."


def test_voir_stock_tous_sites_ne_donne_pas_le_journal(scenario, magasin2):
    lecteur = compte(magasin2, droits=["comptes.voir_stock_tous_sites"])
    assert json_de(lecteur, f"/rapports/mouvements?{TOUT}")["total"] == 2


def test_un_site_archive_reste_lisible(chef, troisieme, riz):
    entree(chef, troisieme, a(1), (riz, "2"))
    correction(chef, troisieme, a(2), (riz, "-2"))
    gerant = compte(troisieme)
    Site.objects.filter(pk=troisieme.pk).update(archive=True)
    assert json_de(gerant, f"/rapports/mouvements?{TOUT}&site={troisieme.pk}")["total"] == 2


def test_un_transfert_se_lit_des_deux_cotes_et_pas_d_un_troisieme(
    chef, magasin, magasin2, troisieme, riz
):
    entree(chef, magasin, a(1), (riz, "10"))
    envoi = envoyer_transfert(
        chef,
        site=magasin,
        site_destination=magasin2,
        date_reelle=a(2),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "4")],
        maintenant=a(2, 11),
    ).operation
    recevoir_transfert(
        chef,
        transfert=envoi.transfert,
        site=magasin2,
        date_reelle=a(3),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "4")],
        maintenant=a(3, 11),
    )
    origine, destination, tiers = compte(magasin), compte(magasin2), compte(troisieme)
    vus_origine = json_de(origine, f"/rapports/mouvements?{TOUT}")["elements"]
    vus_destination = json_de(destination, f"/rapports/mouvements?{TOUT}")["elements"]
    transfert = [(e["nature"], e["site_code"], e["quantite"], e["en_transit"]) for e in vus_origine]
    assert transfert == [
        ("entree", "MAG1", "10.000", False),
        ("envoi", "MAG1", "-4.000", False),
        ("envoi", "MAG2", "4.000", True),
        ("reception", "MAG2", "-4.000", True),
        ("reception", "MAG2", "4.000", False),
    ]
    assert [e["nature"] for e in vus_destination] == ["envoi"] * 2 + ["reception"] * 2
    assert json_de(tiers, f"/rapports/mouvements?{TOUT}")["total"] == 0
    # Le filtre `site` garde les mouvements posés sur ce site.
    sur_origine = json_de(origine, f"/rapports/mouvements?{TOUT}&site={magasin.pk}")
    assert {e["site_code"] for e in sur_origine["elements"]} == {"MAG1"}


# Corrections


def test_le_rapport_des_corrections(chef, scenario, magasin):
    elements, total = toutes_les_pages(chef, f"/rapports/corrections?{TOUT}", par_page=1)
    assert total == 2
    assert [e["motif"] for e in elements] == ["=SOMME(A1:A9) casse", "Casse au déchargement"]
    assert [e["quantite"] for e in elements] == ["-1.500", "0.250"]
    feuille = feuille_de(chef, f"/rapports/corrections.xlsx?{TOUT}")
    comparer(elements, feuille, COLONNES_CORRECTIONS)
    assert lire(chef, f"/rapports/corrections?{TOUT}&nature=entree").json()["total"] == 2


# Ruptures (H43, B11)


@pytest.fixture
def client_():
    return Client.objects.create(nom="Boutique Koné")


def commande(chef, magasin, client_, moment, *lignes):
    return creer_commande(
        chef,
        client=client_,
        magasin=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite=D(q)) for article, q in lignes],
        maintenant=moment + timedelta(minutes=1),
    ).commande


def annuler(chef, cmd, moment, cause, *lignes):
    annuler_non_livre(
        chef,
        cmd.pk,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause=cause,
        motif="Plus de stock",
        lignes=[(article.pk, q) for article, q in lignes],
        maintenant=moment + timedelta(minutes=1),
    )


@pytest.fixture
def annulations(chef, magasin, magasin2, client_, riz, sucre):
    c1 = commande(chef, magasin, client_, a(1), (riz, "10"), (sucre, "5"))
    annuler(chef, c1, a(2), "rupture", (riz, "3"))
    annuler(chef, c1, a(3), "rupture", (riz, "1.5"), (sucre, "2"))
    annuler(chef, c1, a(4), "client", (sucre, "1"))
    c2 = commande(chef, magasin2, client_, a(1), (riz, "8"))
    annuler(chef, c2, a(2), "rupture", (riz, "8"))
    c3 = commande(chef, magasin, client_, a(5), (riz, "2"))
    annuler(chef, c3, a(6), "erreur", (riz, "2"))


def test_ruptures_par_magasin_et_par_article_cause_rupture_seule(chef, annulations):
    elements, total = toutes_les_pages(chef, f"/rapports/ruptures?{TOUT}", par_page=2)
    assert total == 3
    assert [
        (e["site_code"], e["article_code"], e["quantite"], e["annulations"]) for e in elements
    ] == [
        ("MAG1", "RIZ", "4.500", 2),
        ("MAG1", "SUC", "2.000", 1),
        ("MAG2", "RIZ", "8.000", 1),
    ]
    comparer(elements, feuille_de(chef, f"/rapports/ruptures.xlsx?{TOUT}"), COLONNES_RUPTURES)


def test_ruptures_filtres_et_perimetre(chef, annulations, magasin, magasin2, sucre):
    gerant = compte(magasin2)
    assert [e["site_code"] for e in json_de(gerant, f"/rapports/ruptures?{TOUT}")["elements"]] == [
        "MAG2"
    ]
    par_article = json_de(chef, f"/rapports/ruptures?{TOUT}&article={sucre.pk}")
    assert [e["article_code"] for e in par_article["elements"]] == ["SUC"]
    periode = json_de(chef, "/rapports/ruptures?depuis=2026-09-03&jusqua=2026-09-03")
    assert [(e["article_code"], e["quantite"]) for e in periode["elements"]] == [
        ("RIZ", "1.500"),
        ("SUC", "2.000"),
    ]
    assert json_de(chef, f"/rapports/ruptures?{TOUT}&site={magasin.pk}")["total"] == 2


# Fichier


def test_nom_du_fichier_et_plafond(chef, scenario, monkeypatch):
    reponse = lire(chef, f"/rapports/ruptures.xlsx?{TOUT}")
    assert reponse["Content-Disposition"] == (
        'attachment; filename="ruptures_2000-01-01_au_' + aujourdhui().isoformat() + '.xlsx"'
    )
    borne = lire(chef, "/rapports/mouvements.xlsx?depuis=2026-09-01&jusqua=2026-09-30")
    assert 'filename="mouvements_2026-09-01_au_2026-09-30.xlsx"' in borne["Content-Disposition"]
    haute = lire(chef, "/rapports/corrections.xlsx?jusqua=2026-09-30")
    assert 'filename="corrections_debut_au_2026-09-30.xlsx"' in haute["Content-Disposition"]
    defaut = lire(chef, "/rapports/mouvements.xlsx")
    depuis = (aujourdhui() - timedelta(days=90)).isoformat()
    assert f'filename="mouvements_{depuis}_au_{aujourdhui()}.xlsx"' in defaut["Content-Disposition"]
    monkeypatch.setattr(export, "MAX_LIGNES", 8)
    trop = lire(chef, f"/rapports/mouvements.xlsx?{TOUT}")
    assert trop.status_code == 422 and "réduisez la période" in trop.json()["detail"]


def test_sans_session_401(scenario):
    assert Navigateur().get("/api/rapports/mouvements.xlsx").status_code == 401


@pytest.mark.parametrize("valeur", [10**30, -(10**30), 2**63, -(2**63) - 1])
@pytest.mark.parametrize("filtre", ["site", "article", "auteur"])
def test_un_identifiant_geant_repond_422_jamais_500(chef, filtre, valeur):
    chemins = ["mouvements", "corrections.xlsx"] + (["ruptures"] if filtre != "auteur" else [])
    for chemin in chemins:
        reponse = lire(chef, f"/rapports/{chemin}?{filtre}={valeur}")
        assert reponse.status_code == 422, (chemin, reponse.content)


def test_un_identifiant_inconnu_donne_une_liste_vide_ou_403(chef, scenario):
    assert json_de(chef, f"/rapports/mouvements?{TOUT}&article=999999")["total"] == 0
    assert json_de(chef, f"/rapports/mouvements?{TOUT}&auteur=999999")["total"] == 0
    assert lire(chef, f"/rapports/mouvements?site={2**63 - 1}").status_code == 403
    assert lire(chef, f"/rapports/mouvements?site={-(2**63)}").status_code == 403


def test_un_rapport_vide_s_exporte(chef):
    feuille = feuille_de(chef, f"/rapports/ruptures.xlsx?{TOUT}")
    assert feuille.max_row == 1 and feuille["A1"].value == "Magasin"


def test_au_dela_du_plafond_la_requete_est_comptee_sans_etre_lue(chef, scenario, monkeypatch):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from metier.erreurs import RefusMetier
    from rapports.mouvements import journal_des_mouvements

    monkeypatch.setattr(export, "MAX_LIGNES", 8)
    requete = journal_des_mouvements(chef, depuis=date(2000, 1, 1))
    with CaptureQueriesContext(connection) as requetes, pytest.raises(RefusMetier):
        export.classeur("R", COLONNES_JOURNAL, requete)
    assert len(requetes) == 1 and "COUNT(" in requetes[0]["sql"]
