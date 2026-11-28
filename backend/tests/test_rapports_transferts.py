"""A-7 : rapports du transit et des écarts des transferts, en JSON et en Excel.

Un scénario de cinq envois, aux quantités calculées à la main ; le périmètre de l'ADR 0009
(origine et destination voient les mêmes lignes, un troisième site rien, T219) ; la période
(T220) ; le fichier Excel sort de la même requête que l'écran.
"""

import uuid
from datetime import datetime
from decimal import Decimal as D
from io import BytesIO

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from openpyxl import load_workbook

from comptes.models import SiteAutorise, Utilisateur
from metier.dates import FUSEAU
from rapports import export
from rapports.transferts import COLONNES_ECARTS, COLONNES_TRANSIT, ecarts
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.models import Transfert
from stock.requetes import lignes_du_transfert
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db

TOUT = "depuis=2000-01-01"


def a(jour, heure=10):
    return datetime(2026, 9, jour, heure, 0, tzinfo=FUSEAU)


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


def resume(elements, *cles):
    return [tuple(e[c] for c in ("transfert_id", "article_code", *cles)) for e in elements]


@pytest.fixture
def scenario():
    """A, B, C trois magasins ; X, Y, Z trois articles, 100 de chaque sur A et 10 de X sur B.

    - t1, A→B le 1er : X 10, Y 5, Z 2 ; reçu par B le 2 : X 10, Y 3, Z 0 (écarts Y 2, Z 2) ;
    - t2, A→B le 3 : X 4, Z 6 ; jamais reçu (transit) ;
    - t3, B→A le 4 : X 2 ; retourné à l'expéditeur B le 5, reçu 1 (écart X 1, H33, H60) ;
    - t4, A→B le 6 : Y 1 ; reçu en entier le 7 (ni transit ni écart) ;
    - t5, A→C le 8 : X 1 ; jamais reçu (transit que B ne voit pas).
    """
    chef = Utilisateur.objects.create_superuser(f"chef{uuid.uuid4().hex[:8]}")
    sites = [
        Site.objects.create(code=code, nom=f"Magasin {code}", nature=Site.Nature.MAGASIN)
        for code in ("TA", "TB", "TC")
    ]
    sa, sb, sc = sites
    x, y, z = [Article.objects.create(code=code, nom=f"Article {code}") for code in "XYZ"]

    def entree(site, lignes):
        saisir_entree(
            chef,
            site=site,
            date_reelle=a(1, 7),
            cle=uuid.uuid4(),
            lignes=lignes,
            maintenant=a(1, 8),
        )

    def envoi(origine, destination, jour, lignes):
        return envoyer_transfert(
            chef,
            site=origine,
            site_destination=destination,
            date_reelle=a(jour),
            cle=uuid.uuid4(),
            lignes=[(art.pk, q) for art, q in lignes],
            maintenant=a(jour, 11),
        ).operation.pk

    def reception(transfert, site, jour, lignes, motif=""):
        recevoir_transfert(
            chef,
            transfert=transfert,
            site=site,
            date_reelle=a(jour),
            cle=uuid.uuid4(),
            lignes=[(art.pk, q) for art, q in lignes],
            motif=motif,
            maintenant=a(jour, 11),
        )

    entree(sa, [(x.pk, "100"), (y.pk, "100"), (z.pk, "100")])
    entree(sb, [(x.pk, "10")])
    t1 = envoi(sa, sb, 1, [(x, "10"), (y, "5"), (z, "2")])
    reception(t1, sb, 2, [(x, "10"), (y, "3"), (z, "0")], motif="cartons abîmés")
    t2 = envoi(sa, sb, 3, [(x, "4"), (z, "6")])
    t3 = envoi(sb, sa, 4, [(x, "2")])
    reception(t3, sb, 5, [(x, "1")], motif="perdu en route")
    t4 = envoi(sa, sb, 6, [(y, "1")])
    reception(t4, sb, 7, [(y, "1")])
    t5 = envoi(sa, sc, 8, [(x, "1")])
    return {
        "chef": chef,
        "sites": sites,
        "articles": (x, y, z),
        "t": (t1, t2, t3, t4, t5),
        "a": compte(sa),
        "b": compte(sb),
        "c": compte(sc),
        "c_tous": compte(sc, droits=["comptes.voir_stock_tous_sites"]),
    }


# Transit et écarts du scénario, calculés à la main


def test_le_transit_du_scenario_est_exact(scenario):
    t1, t2, t3, t4, t5 = scenario["t"]
    corps = json_de(scenario["a"], "/rapports/transit")
    assert corps["depuis"] is None and corps["jusqua"] is None  # sans défaut (T220)
    assert corps["total"] == 3
    assert resume(corps["elements"], "origine_code", "destination_code", "envoye") == [
        (t2, "X", "TA", "TB", "4.000"),
        (t2, "Z", "TA", "TB", "6.000"),
        (t5, "X", "TA", "TC", "1.000"),
    ]
    premiere = corps["elements"][0]
    assert premiere["auteur_envoi"] == scenario["chef"].username
    assert datetime.fromisoformat(premiere["date_envoi"]) == a(3)


def test_les_ecarts_du_scenario_sont_exacts(scenario):
    t1, t2, t3, t4, t5 = scenario["t"]
    corps = json_de(scenario["a"], f"/rapports/ecarts?{TOUT}")
    assert corps["total"] == 3
    assert resume(
        corps["elements"], "envoye", "recu", "ecart", "site_reception_code", "retour_expediteur"
    ) == [
        (t1, "Y", "5.000", "3.000", "2.000", "TB", False),
        (t1, "Z", "2.000", "0.000", "2.000", "TB", False),
        (t3, "X", "2.000", "1.000", "1.000", "TB", True),
    ]
    assert [e["motif_reception"] for e in corps["elements"]] == [
        "cartons abîmés",
        "cartons abîmés",
        "perdu en route",
    ]
    assert datetime.fromisoformat(corps["elements"][2]["date_reception"]) == a(5)


def test_les_ecarts_valent_ceux_du_detail_d_un_transfert(scenario):
    """Même envoyé, reçu et écart que `lignes_du_transfert` (A-4), transfert par transfert."""
    lignes = list(ecarts(scenario["chef"], depuis=None, jusqua=None))
    for transfert_id in {ligne["transfert_id"] for ligne in lignes}:
        detail = lignes_du_transfert(Transfert.objects.get(pk=transfert_id))
        attendu = {(d.code, d.envoye, d.recu, d.ecart) for d in detail if d.ecart}
        obtenu = {
            (ligne["article_code"], ligne["envoye"], ligne["recu"], ligne["ecart"])
            for ligne in lignes
            if ligne["transfert_id"] == transfert_id
        }
        assert obtenu == attendu


# Périmètre (ADR 0009)


def test_origine_et_destination_lisent_les_memes_lignes_un_troisieme_site_rien(scenario):
    t1, t2, t3, t4, t5 = scenario["t"]
    for rapport in ("transit", f"ecarts?{TOUT}"):
        chemin = f"/rapports/{rapport}"
        lignes_a = json_de(scenario["a"], chemin)["elements"]
        lignes_b = json_de(scenario["b"], chemin)["elements"]
        assert [e for e in lignes_a if e["transfert_id"] != t5] == lignes_b
    assert resume(json_de(scenario["c"], "/rapports/transit")["elements"]) == [(t5, "X")]
    assert json_de(scenario["c"], f"/rapports/ecarts?{TOUT}")["total"] == 0


def test_voir_stock_tous_sites_n_ouvre_pas_les_transferts_des_autres(scenario):
    t5 = scenario["t"][4]
    corps = json_de(scenario["c_tous"], "/rapports/transit")
    assert resume(corps["elements"]) == [(t5, "X")]
    assert json_de(scenario["c_tous"], f"/rapports/ecarts?{TOUT}")["total"] == 0


def test_le_filtre_site_garde_les_transferts_de_ce_site_et_refuse_un_site_non_lu(scenario):
    sa, sb, sc = scenario["sites"]
    t5 = scenario["t"][4]
    corps = json_de(scenario["chef"], f"/rapports/transit?site={sc.pk}")
    assert resume(corps["elements"]) == [(t5, "X")]
    for chemin in ("transit", "transit.xlsx", "ecarts", "ecarts.xlsx"):
        assert lire(scenario["b"], f"/rapports/{chemin}?site={sc.pk}").status_code == 403
        assert lire(scenario["b"], f"/rapports/{chemin}?site=999999999").status_code == 403


def test_le_filtre_article(scenario):
    x, y, z = scenario["articles"]
    t1, t2 = scenario["t"][:2]
    assert resume(json_de(scenario["b"], f"/rapports/transit?article={z.pk}")["elements"]) == [
        (t2, "Z")
    ]
    corps = json_de(scenario["b"], f"/rapports/ecarts?{TOUT}&article={y.pk}")
    assert resume(corps["elements"]) == [(t1, "Y")]


# Période (T220)


def test_la_periode_du_transit_porte_sur_l_envoi(scenario):
    t2 = scenario["t"][1]
    corps = json_de(scenario["a"], "/rapports/transit?depuis=2026-09-03&jusqua=2026-09-03")
    assert resume(corps["elements"]) == [(t2, "X"), (t2, "Z")]
    assert json_de(scenario["a"], "/rapports/transit?depuis=2026-09-09")["total"] == 0


def test_la_periode_des_ecarts_porte_sur_la_reception(scenario):
    t3 = scenario["t"][2]
    # t3 est envoyé le 4 et reçu le 5 : seul le jour de réception compte.
    corps = json_de(scenario["a"], "/rapports/ecarts?depuis=2026-09-05&jusqua=2026-09-05")
    assert resume(corps["elements"]) == [(t3, "X")]
    assert (
        json_de(scenario["a"], "/rapports/ecarts?depuis=2026-09-03&jusqua=2026-09-04")["total"] == 0
    )


def test_sans_periode_les_ecarts_portent_sur_les_90_derniers_jours(scenario):
    corps = json_de(scenario["a"], "/rapports/ecarts")
    assert corps["depuis"] is not None and corps["jusqua"] is None


@pytest.mark.parametrize("rapport", ["transit", "transit.xlsx", "ecarts", "ecarts.xlsx"])
def test_une_periode_inversee_est_refusee(scenario, rapport):
    reponse = lire(scenario["a"], f"/rapports/{rapport}?depuis=2026-09-05&jusqua=2026-09-01")
    assert reponse.status_code == 422
    assert "inversée" in reponse.json()["detail"]


# Excel : les mêmes lignes que l'écran


@pytest.mark.parametrize(
    ("rapport", "colonnes", "filtre"),
    [("transit", COLONNES_TRANSIT, ""), ("ecarts", COLONNES_ECARTS, TOUT)],
)
def test_le_fichier_porte_les_lignes_de_l_ecran(scenario, rapport, colonnes, filtre):
    elements = json_de(scenario["a"], f"/rapports/{rapport}?{filtre}")["elements"]
    feuille = feuille_de(scenario["a"], f"/rapports/{rapport}.xlsx?{filtre}")
    lignes = list(feuille.iter_rows(values_only=True))
    assert lignes[0] == tuple(c.titre for c in colonnes)
    assert len(lignes) == len(elements) + 1
    for ligne, element in zip(lignes[1:], elements, strict=True):
        valeurs = dict(zip([c.cle for c in colonnes], ligne, strict=True))
        # Le numéro du serveur, le même à l'écran et dans le fichier (ADR 0018, A-15).
        assert valeurs["transfert_numero"] == element["transfert_numero"]
        assert element["transfert_numero"] == f"ENV-{element['transfert_id']}"
        assert valeurs["article_code"] == element["article_code"]
        assert D(str(valeurs["envoye"])) == D(element["envoye"])
        if rapport == "ecarts":
            assert D(str(valeurs["ecart"])) == D(element["ecart"])
            assert valeurs["reception_numero"] == element["reception_numero"]
            assert element["reception_numero"] == f"REC-{element['reception_id']}"
            assert valeurs["retour_expediteur"] == (
                "oui" if element["retour_expediteur"] else "non"
            )


def test_le_nom_du_fichier_dit_la_periode(scenario):
    reponse = lire(scenario["a"], "/rapports/transit.xlsx?depuis=2026-09-01&jusqua=2026-09-30")
    assert 'filename="transit_2026-09-01_au_2026-09-30.xlsx"' in reponse["Content-Disposition"]
