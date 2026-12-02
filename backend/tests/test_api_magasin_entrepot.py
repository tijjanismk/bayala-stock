"""A-22 (ADR 0023) : l'API du magasin, de son premier entrepôt et de son réglage.

- `POST /sites` d'un magasin exige `vend_son_stock`, prend le nom de son premier entrepôt
  (proposé par défaut) et rend les deux sites ; 422 si ce nom est pris, rien d'écrit.
- `vend_son_stock` se lit dans `GET /sites` et dans les sorties de `POST` et `PATCH /sites`.
- `PATCH /sites/{id}` change le réglage : 403 sans superutilisateur, 422 avec du stock.
- `GET /magasins/{id}/emplacements` : un magasin à « non » n'y est pas, son seul entrepôt y
  est même à zéro ; un magasin à « oui » y est toujours.
- Le refus du site par défaut (« indiquez l'entrepôt ») revient en 422, sur sa ligne.
"""

import uuid
from decimal import Decimal as D

import pytest
from django.utils import timezone
from unites import unite

from audit.models import JournalAudit
from comptes.models import Utilisateur
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from tests.test_api_transferts import compte, connecte, lire, poster

pytestmark = pytest.mark.django_db

SITES = ("referentiels.gerer_sites",)
MAGASIN = ("commandes.saisir_commande",)


def envoyer(navigateur, methode, chemin, donnees):
    import json

    return getattr(navigateur, methode)(
        f"/api{chemin}", json.dumps(donnees), content_type="application/json"
    )


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def gerant():
    """Le droit des sites sans être superutilisateur."""
    return compte(droits=SITES)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg", unite_id=unite("sac"))


@pytest.fixture
def magasin_non():
    """Magasin à « non » et son seul entrepôt."""
    magasin = Site.objects.create(
        code="MAGN", nom="Magasin de Faladié", nature="magasin", vend_son_stock=False
    )
    Site.objects.create(code="DEPN", nom="Entrepôt de Faladié", nature="depot", magasin=magasin)
    return magasin


@pytest.fixture
def magasin_oui():
    magasin = Site.objects.create(code="MAGO", nom="Magasin de Médina", nature="magasin")
    Site.objects.create(code="DEPO", nom="Entrepôt de Médina", nature="depot", magasin=magasin)
    return magasin


def entree(chef, site, article, quantite):
    saisir_entree(
        chef,
        site=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


# Création d'un magasin : deux sites rendus


def test_creation_d_un_magasin_rend_le_magasin_et_son_entrepot(chef):
    reponse = poster(
        connecte(chef),
        "/sites",
        {
            "nom": "Magasin de Badalabougou",
            "nature": "magasin",
            "vend_son_stock": False,
            "nom_depot": "Hangar de Badalabougou",
        },
    )

    assert reponse.status_code == 201, reponse.json()
    corps = reponse.json()
    depot = corps.pop("depot")
    assert corps == {
        "id": corps["id"],
        "code": corps["code"],
        "nom": "Magasin de Badalabougou",
        "nature": "magasin",
        "magasin": None,
        "vend_son_stock": False,
        "archive": False,
    }
    assert corps["code"].startswith("MAG-") and depot["code"].startswith("DEP-")
    assert depot == {
        "id": depot["id"],
        "code": depot["code"],
        "nom": "Hangar de Badalabougou",
        "nature": "depot",
        "magasin": corps["id"],
        "vend_son_stock": None,
        "archive": False,
    }
    for site in (corps["id"], depot["id"]):  # au journal, avec leur auteur
        trace = JournalAudit.objects.get(
            table_suivie="referentiels_site", objet_id=site, action=JournalAudit.Action.CREATION
        )
        assert trace.auteur_id == chef.pk


def test_le_nom_du_premier_entrepot_est_propose_par_defaut(chef):
    reponse = poster(
        connecte(chef),
        "/sites",
        {"nom": "Magasin de Kalaban", "nature": "magasin", "vend_son_stock": True},
    )

    assert reponse.status_code == 201, reponse.json()
    assert reponse.json()["depot"]["nom"] == "Entrepôt Magasin de Kalaban"


def test_creation_d_un_entrepot_rend_un_seul_site(chef, magasin_oui):
    reponse = poster(
        connecte(chef),
        "/sites",
        {"nom": "Entrepôt bis", "nature": "depot", "magasin": magasin_oui.pk},
    )

    assert reponse.status_code == 201, reponse.json()
    assert reponse.json()["depot"] is None and reponse.json()["vend_son_stock"] is None


@pytest.mark.parametrize("nom_depot", ["Entrepôt de Faladié", "Magasin neuf"])
def test_creation_422_si_le_nom_de_l_entrepot_est_pris(chef, magasin_non, nom_depot):
    avant = Site.objects.count()

    reponse = poster(
        connecte(chef),
        "/sites",
        {
            "nom": "Magasin neuf",
            "nature": "magasin",
            "vend_son_stock": True,
            "nom_depot": nom_depot,
        },
    )

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"nom_depot": "Ce nom existe déjà."}
    assert Site.objects.count() == avant  # ni le magasin ni l'entrepôt


@pytest.mark.parametrize(
    ("corps", "champ", "message"),
    [
        (
            {"nature": "magasin"},
            "vend_son_stock",
            "Dites si ce magasin vend aussi son propre stock.",
        ),
        (
            {"nature": "depot", "vend_son_stock": True},
            "vend_son_stock",
            "Un entrepôt n'a pas ce réglage : seul un magasin l'a.",
        ),
        (
            {"nature": "depot", "nom_depot": "Hangar"},
            "nom_depot",
            "Seul un magasin nomme son premier entrepôt.",
        ),
    ],
)
def test_creation_422_sur_le_reglage_ou_le_nom_mal_place(chef, magasin_oui, corps, champ, message):
    if corps["nature"] == "depot":
        corps = corps | {"magasin": magasin_oui.pk}
    avant = Site.objects.count()

    reponse = poster(connecte(chef), "/sites", {"nom": "Neuf"} | corps)

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {champ: message}
    assert Site.objects.count() == avant


# Lecture


def test_la_liste_des_sites_dit_le_reglage(chef, magasin_non, magasin_oui):
    sites = {s["code"]: s for s in lire(connecte(chef), "/sites").json()}

    assert sites["MAGN"]["vend_son_stock"] is False
    assert sites["MAGO"]["vend_son_stock"] is True
    assert sites["DEPN"]["vend_son_stock"] is None


# Modification du réglage


def test_reglage_403_sans_superutilisateur(gerant, magasin_oui):
    reponse = envoyer(
        connecte(gerant), "patch", f"/sites/{magasin_oui.pk}", {"vend_son_stock": False}
    )

    assert reponse.status_code == 403
    assert reponse.json()["droit"] == "superutilisateur"
    assert Site.objects.get(pk=magasin_oui.pk).vend_son_stock is True


def test_renommer_sans_toucher_au_reglage_reste_permis_au_gerant(gerant, magasin_oui):
    reponse = envoyer(
        connecte(gerant),
        "patch",
        f"/sites/{magasin_oui.pk}",
        {"nom": "Magasin de Médina-Coura", "vend_son_stock": True},  # même valeur : rien à juger
    )

    assert reponse.status_code == 200, reponse.json()
    assert reponse.json()["vend_son_stock"] is True


def test_reglage_422_avec_du_stock(chef, magasin_oui, riz):
    entree(chef, magasin_oui, riz, "3")

    reponse = envoyer(
        connecte(chef), "patch", f"/sites/{magasin_oui.pk}", {"vend_son_stock": False}
    )

    assert reponse.status_code == 422
    assert "a encore du stock" in reponse.json()["champs"]["vend_son_stock"]
    assert Site.objects.get(pk=magasin_oui.pk).vend_son_stock is True


def test_reglage_change_par_le_superutilisateur(chef, magasin_oui):
    reponse = envoyer(
        connecte(chef), "patch", f"/sites/{magasin_oui.pk}", {"vend_son_stock": False}
    )

    assert reponse.status_code == 200, reponse.json()
    assert reponse.json()["vend_son_stock"] is False
    trace = JournalAudit.objects.filter(
        table_suivie="referentiels_site", objet_id=magasin_oui.pk
    ).latest("pk")
    assert trace.apres["vend_son_stock"] is False and trace.auteur_id == chef.pk


def test_un_entrepot_ne_prend_pas_de_reglage(chef, magasin_oui):
    depot = magasin_oui.depots.get()

    reponse = envoyer(connecte(chef), "patch", f"/sites/{depot.pk}", {"vend_son_stock": True})

    assert reponse.status_code == 422
    assert set(reponse.json()["champs"]) == {"vend_son_stock"}


def test_archiver_le_dernier_entrepot_422(chef, magasin_oui):
    depot = magasin_oui.depots.get()

    reponse = envoyer(connecte(chef), "patch", f"/sites/{depot.pk}", {"archive": True})

    assert reponse.status_code == 422
    assert "garde toujours un entrepôt" in reponse.json()["detail"]


# Emplacements


def emplacements(utilisateur, magasin, *articles):
    filtre = "&".join(f"article={a.pk}" for a in articles)
    reponse = lire(connecte(utilisateur), f"/magasins/{magasin.pk}/emplacements?{filtre}")
    assert reponse.status_code == 200, reponse.json()
    return [(x["site_code"], x["article_id"], x["quantite"]) for x in reponse.json()]


def test_emplacements_un_magasin_a_non_absent_son_seul_entrepot_meme_a_zero(chef, magasin_non, riz):
    vendeur = compte(magasin_non, droits=MAGASIN)

    assert emplacements(vendeur, magasin_non, riz) == [("DEPN", riz.pk, "0.000")]


def test_emplacements_un_magasin_a_non_rend_ses_entrepots_qui_ont_du_stock(chef, magasin_non, riz):
    autre = Site.objects.create(
        code="DEPX", nom="Entrepôt du fleuve", nature="depot", magasin=magasin_non
    )
    mil = Article.objects.create(code="MIL", nom="Mil", unite_id=unite("sac"))
    entree(chef, autre, riz, "4")
    vendeur = compte(magasin_non, droits=MAGASIN)

    # deux entrepôts : sans stock nulle part, aucun site n'est deviné (« indiquez l'entrepôt »)
    assert emplacements(vendeur, magasin_non, riz, mil) == [("DEPX", riz.pk, "4.000")]


def test_emplacements_un_magasin_a_oui_toujours_la(chef, magasin_oui, riz):
    entree(chef, magasin_oui.depots.get(), riz, "2")
    vendeur = compte(magasin_oui, droits=MAGASIN)

    assert emplacements(vendeur, magasin_oui, riz) == [
        ("MAGO", riz.pk, "0.000"),
        ("DEPO", riz.pk, "2.000"),
    ]


# Site par défaut : refus traduit sur sa ligne


def test_ligne_sans_site_422_sur_sa_ligne_quand_l_entrepot_n_est_pas_devine(chef, magasin_non, riz):
    autre = Site.objects.create(
        code="DEPX", nom="Entrepôt du fleuve", nature="depot", magasin=magasin_non
    )
    client = Client.objects.create(nom="Awa Traoré")
    corps = {
        "client": client.pk,
        "magasin": magasin_non.pk,
        "lignes": [
            {"article": riz.pk, "quantite": "2", "site": autre.pk},
            {"article": riz.pk, "quantite": "1"},
        ],
    }

    reponse = poster(connecte(chef), "/commandes", corps)

    assert reponse.status_code == 422
    (ligne,) = reponse.json()["lignes"]
    assert ligne["rang"] == 2 and ligne["message"] == "Indiquez l'entrepôt de cette ligne."


def test_ligne_sans_site_prend_le_seul_entrepot(chef, magasin_non, riz):
    client = Client.objects.create(nom="Awa Traoré")
    reponse = poster(
        connecte(chef),
        "/commandes",
        {
            "client": client.pk,
            "magasin": magasin_non.pk,
            "lignes": [{"article": riz.pk, "quantite": "2"}],
        },
    )

    assert reponse.status_code == 201, reponse.json()
    (ligne,) = reponse.json()["lignes"]
    assert ligne["site_code"] == "DEPN" and D(ligne["quantite"]) == 2


def test_nom_propose_pris_pendant_la_creation_refuse_sur_nom_depot(chef, monkeypatch):
    """Un entrepôt « Entrepôt Magasin neuf » créé entre le contrôle et l'écriture : l'index
    unique refuse, la réponse le dit sur `nom_depot`, rien n'est écrit."""
    magasin = Site.objects.create(code="MAGZ", nom="Magasin Z", nature="magasin")
    Site.objects.create(code="DEPZ", nom="Entrepôt Magasin neuf", nature="depot", magasin=magasin)
    monkeypatch.setattr(Site, "validate_unique", lambda self, *a, **k: None)
    avant = Site.objects.count()

    reponse = poster(
        connecte(chef),
        "/sites",
        {"nom": "Magasin neuf", "nature": "magasin", "vend_son_stock": True},
    )

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"nom_depot": "Ce nom existe déjà."}
    assert Site.objects.count() == avant
