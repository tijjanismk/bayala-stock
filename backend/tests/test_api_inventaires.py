"""A-24 : routes de l'inventaire d'un site, sans écran (ADR 0025).

Critères de la ligne A-24 : balayage des portes (`test_api_balayage.py`, exemples dans
`tests/exemples_inventaires.py`) ; validation : refus des lignes à recompter dit par ligne,
200 pour le reste ; nature « inventaire » lue dans le journal des mouvements et la fiche de
l'article ; `npm run api` à jour (étape « contrat » du vérificateur) ; aucun écran.
"""

import json
import uuid
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from unites import unite

from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.models import Inventaire, Nature, Operation, Solde

pytestmark = pytest.mark.django_db

SAISIR = "stock.saisir_inventaire"
VALIDER = "stock.valider_inventaire"
TOUS = "comptes.acces_tous_sites"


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


def connecte(utilisateur):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur


def envoyer(navigateur, chemin, donnees=None, cle="nouvelle"):
    entetes = {}
    if cle == "nouvelle":
        entetes["Idempotency-Key"] = str(uuid.uuid4())
    elif cle is not None:
        entetes["Idempotency-Key"] = cle
    corps = json.dumps(donnees) if donnees is not None else None
    if corps is None:
        return navigateur.post(f"/api{chemin}", headers=entetes)
    return navigateur.post(f"/api{chemin}", corps, content_type="application/json", headers=entetes)


def lire(navigateur, chemin):
    return navigateur.get(f"/api{chemin}")


@pytest.fixture
def a():
    return Site.objects.create(code="MAGA", nom="Magasin A", nature="magasin")


@pytest.fixture
def b():
    return Site.objects.create(code="MAGB", nom="Magasin B", nature="magasin")


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg", unite_id=unite("sac"))


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac"))


@pytest.fixture
def admin():
    return Utilisateur.objects.create_superuser("admin")


@pytest.fixture
def stock_a(admin, a, riz, mil):
    for article, quantite in ((riz, "40"), (mil, "10")):
        saisir_entree(
            admin,
            site=a,
            date_reelle=timezone.now() - timedelta(hours=1),
            cle=uuid.uuid4(),
            lignes=[(article.pk, quantite)],
        )


@pytest.fixture
def compteur_a(a):
    """Compte sur A, ne valide pas."""
    return connecte(compte(a, droits=[SAISIR]))


@pytest.fixture
def chef():
    return connecte(compte(droits=[TOUS, SAISIR, VALIDER]))


def ouvrir(navigateur, site):
    reponse = envoyer(navigateur, "/inventaires", {"site": site.pk})
    assert reponse.status_code == 201, reponse.json()
    return reponse.json()


def compter(navigateur, inventaire, article, quantite):
    reponse = envoyer(
        navigateur,
        f"/inventaires/{inventaire['id']}/lignes",
        {"article": article.pk, "quantite": quantite},
        cle=None,
    )
    assert reponse.status_code == 200, reponse.json()
    return reponse.json()


def solde(site, article):
    return Solde.objects.get(site=site, article=article).quantite


# Critères d'A-24


def test_la_validation_dit_par_ligne_les_lignes_a_recompter_et_valide_le_reste(
    admin, stock_a, compteur_a, chef, a, riz, mil
):
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "37")
    compter(compteur_a, inventaire, mil, "12")
    saisir_entree(  # le riz bouge après son comptage
        admin, site=a, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "1")]
    )
    lu = lire(chef, f"/inventaires/{inventaire['id']}").json()
    assert [(ligne["code"], ligne["etat"]) for ligne in lu["lignes"]] == [
        ("RIZ", "a_recompter"),
        ("MIL", "a_valider"),
    ]

    reponse = envoyer(chef, f"/inventaires/{inventaire['id']}/validation")

    assert reponse.status_code == 200
    corps = reponse.json()
    assert [(refus["rang"], refus["code"]) for refus in corps["refusees"]] == [(1, "RIZ")]
    assert "recomptez la ligne" in corps["refusees"][0]["message"]
    assert corps["operation_numero"] == f"INV-{corps['operation_id']}"
    assert [(ligne["code"], ligne["etat"]) for ligne in corps["lignes"]] == [
        ("RIZ", "a_recompter"),
        ("MIL", "validee"),
    ]
    mil_ligne = corps["lignes"][1]
    assert (mil_ligne["stock_lu"], mil_ligne["quantite_comptee"], mil_ligne["ecart"]) == (
        "10.000",
        "12.000",
        "2.000",
    )
    assert mil_ligne["operation_numero"] == corps["operation_numero"]
    assert solde(a, mil) == D("12") and solde(a, riz) == D("41")


def test_toutes_les_lignes_a_recompter_422_par_ligne(admin, stock_a, compteur_a, chef, a, riz):
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "37")
    saisir_entree(
        admin, site=a, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "1")]
    )

    reponse = envoyer(chef, f"/inventaires/{inventaire['id']}/validation")

    assert reponse.status_code == 422
    assert [ligne["code"] for ligne in reponse.json()["lignes"]] == ["RIZ"]
    assert not Operation.objects.filter(nature=Nature.INVENTAIRE).exists()


def test_la_validation_sans_le_droit_rend_403(stock_a, compteur_a, a, riz):
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "37")

    reponse = envoyer(compteur_a, f"/inventaires/{inventaire['id']}/validation")

    assert reponse.status_code == 403
    assert reponse.json()["droit"] == VALIDER


def test_la_nature_inventaire_se_lit_dans_le_journal_et_la_fiche(stock_a, compteur_a, chef, a, riz):
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "37")
    operation = envoyer(chef, f"/inventaires/{inventaire['id']}/validation").json()

    journal = lire(chef, f"/rapports/mouvements?site={a.pk}").json()["elements"]
    (ligne,) = [ligne for ligne in journal if ligne["nature"] == "inventaire"]
    assert ligne["nature_libelle"] == "inventaire"
    assert ligne["numero"] == operation["operation_numero"]
    assert ligne["quantite"] == "-3.000"

    fiche = lire(chef, f"/stock/articles/{riz.pk}?site={a.pk}").json()
    (mouvement,) = [m for m in fiche["elements"] if m["nature"] == "inventaire"]
    assert mouvement["numero"] == operation["operation_numero"]
    assert mouvement["reference"] == inventaire["numero"]  # l'opération cite l'inventaire


def test_le_journal_se_filtre_par_la_nature_inventaire(stock_a, compteur_a, chef, a, riz, mil):
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "37")
    compter(compteur_a, inventaire, mil, "11")
    envoyer(chef, f"/inventaires/{inventaire['id']}/validation")

    reponse = lire(chef, f"/rapports/mouvements?site={a.pk}&nature=inventaire")

    assert reponse.status_code == 200
    elements = reponse.json()["elements"]
    assert sorted((e["nature"], e["quantite"]) for e in elements) == [
        ("inventaire", "-3.000"),
        ("inventaire", "1.000"),
    ]
    entrees = lire(chef, f"/rapports/mouvements?site={a.pk}&nature=entree").json()["elements"]
    assert {e["nature"] for e in entrees} == {"entree"}


def test_aucun_ecran_ni_lien_de_menu_pour_l_inventaire():
    """ADR 0025 : serveur et API seulement ; le navigateur ne nomme que la nature."""
    source = Path(__file__).resolve().parents[2] / "frontend" / "src"
    fichiers = [f for f in source.rglob("*.ts*") if f.name != "schema.d.ts"]
    assert not [f for f in fichiers if "inventaire" in f.name.lower()]
    for nom in ("menu.ts", "App.tsx"):
        (fichier,) = [f for f in fichiers if f.name == nom]
        assert "/inventaires" not in fichier.read_text(encoding="utf-8")


# Routes


def test_ouvrir_lire_lister_et_clore(compteur_a, chef, a, b, riz):
    inventaire = ouvrir(compteur_a, a)
    assert inventaire["numero"] == f"CPT-{inventaire['id']}"
    assert (inventaire["etat"], inventaire["site_code"], inventaire["lignes"]) == (
        "ouvert",
        "MAGA",
        [],
    )
    ailleurs = ouvrir(chef, b)
    compter(compteur_a, inventaire, riz, "0")

    liste = lire(compteur_a, "/inventaires").json()
    assert [i["id"] for i in liste["elements"]] == [inventaire["id"]]  # le périmètre
    assert liste["elements"][0]["articles"] == 1
    assert lire(chef, f"/inventaires?site={b.pk}").json()["total"] == 1
    assert lire(compteur_a, f"/inventaires?site={b.pk}").status_code == 403
    assert lire(compteur_a, f"/inventaires/{ailleurs['id']}").status_code == 404

    clos = envoyer(chef, f"/inventaires/{inventaire['id']}/cloture", cle=None)
    assert clos.status_code == 200 and clos.json()["etat"] == "clos"
    assert lire(chef, "/inventaires?etat=clos").json()["total"] == 1
    assert lire(chef, "/inventaires?etat=ouvert").json()["total"] == 1
    again = envoyer(chef, f"/inventaires/{inventaire['id']}/cloture", cle=None)
    assert again.status_code == 422


def test_recompter_remplace_la_ligne(stock_a, compteur_a, a, riz):
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "30")
    lu = compter(compteur_a, inventaire, riz, "31.5")
    (ligne,) = lu["lignes"]
    assert (ligne["quantite_comptee"], ligne["ecart"], ligne["etat"]) == (
        "31.500",
        "-8.500",
        "a_valider",
    )


def test_ouvrir_et_valider_exigent_la_cle(stock_a, compteur_a, chef, a, riz):
    assert envoyer(compteur_a, "/inventaires", {"site": a.pk}, cle=None).status_code == 400
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "30")
    chemin = f"/inventaires/{inventaire['id']}/validation"
    assert envoyer(chef, chemin, cle=None).status_code == 400


def test_rejouer_la_cle_de_validation_rend_la_meme_validation(stock_a, compteur_a, chef, a, riz):
    inventaire = ouvrir(compteur_a, a)
    compter(compteur_a, inventaire, riz, "30")
    cle = str(uuid.uuid4())
    chemin = f"/inventaires/{inventaire['id']}/validation"

    premier = envoyer(chef, chemin, cle=cle).json()
    second = envoyer(chef, chemin, cle=cle).json()

    assert second["deja_enregistree"] and not premier["deja_enregistree"]
    assert second["operation_id"] == premier["operation_id"]
    assert Operation.objects.filter(nature=Nature.INVENTAIRE).count() == 1
    autre = connecte(compte(a, droits=[VALIDER]))
    assert envoyer(autre, chemin, cle=cle).status_code == 409


def test_rejouer_la_cle_d_ouverture(compteur_a, a):
    cle = str(uuid.uuid4())
    premier = envoyer(compteur_a, "/inventaires", {"site": a.pk}, cle=cle).json()
    second = envoyer(compteur_a, "/inventaires", {"site": a.pk}, cle=cle).json()
    assert premier["id"] == second["id"] and Inventaire.objects.count() == 1


@pytest.mark.parametrize(
    ("corps", "champ"),
    [
        ({"article": 0, "quantite": "-1"}, None),
        ({"quantite": "1"}, None),
        ({"article": 1, "quantite": 1}, None),  # un nombre JSON est refusé (T185)
        ({"article": 1, "quantite": "1", "compte_le": "demain"}, None),
        ({"article": 1, "quantite": "1", "code": "X"}, None),  # champ inconnu
    ],
)
def test_une_saisie_mal_formee_est_refusee(compteur_a, a, corps, champ):
    inventaire = ouvrir(compteur_a, a)
    reponse = envoyer(compteur_a, f"/inventaires/{inventaire['id']}/lignes", corps, cle=None)
    assert reponse.status_code in (400, 422)


def test_une_quantite_negative_dit_son_champ(compteur_a, a, riz):
    inventaire = ouvrir(compteur_a, a)
    reponse = envoyer(
        compteur_a,
        f"/inventaires/{inventaire['id']}/lignes",
        {"article": riz.pk, "quantite": "-1"},
        cle=None,
    )
    assert reponse.status_code == 422
    assert "quantite" in reponse.json()["champs"]


def test_un_magasin_qui_ne_vend_pas_son_stock_refuse_l_ouverture(compteur_a, a):
    Site.objects.create(code="ENTA", nom="Entrepôt A", nature="depot", magasin=a)
    Site.objects.filter(pk=a.pk).update(vend_son_stock=False)
    reponse = envoyer(compteur_a, "/inventaires", {"site": a.pk})
    assert reponse.status_code == 422
    assert "site" in reponse.json()["champs"]
