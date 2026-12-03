"""A-14 : créer, renommer et archiver un site par l'API ; les règles restent celles de la base."""

import json
import uuid

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone
from unites import unite

from audit.models import JournalAudit
from commandes.services import LigneDemandee, creer_commande
from comptes.models import Utilisateur
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.transferts import envoyer_transfert

pytestmark = pytest.mark.django_db

DROIT = "referentiels.gerer_sites"


def gestionnaire():
    u = Utilisateur.objects.create_user(username=f"g{uuid.uuid4().hex[:8]}")
    u.user_permissions.add(
        Permission.objects.get(content_type__app_label="referentiels", codename="gerer_sites")
    )
    return Utilisateur.objects.get(pk=u.pk)


def navigateur_de(utilisateur):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur


def envoyer(navigateur, methode, chemin, donnees):
    return getattr(navigateur, methode)(
        f"/api{chemin}", json.dumps(donnees), content_type="application/json"
    )


def creer(navigateur, **corps):
    return envoyer(navigateur, "post", "/sites", corps)


def magasin(code="M1"):
    return Site.objects.create(code=code, nom=f"Magasin {code}", nature="magasin")


def depot(code, parent):
    return Site.objects.create(code=code, nom=f"Dépôt {code}", nature="depot", magasin=parent)


# Création


def test_un_magasin_et_un_depot_rattache_se_creent_et_passent_au_journal_d_audit():
    auteur = gestionnaire()
    navigateur = navigateur_de(auteur)

    reponse_m = creer(
        navigateur, nom=" Magasin du Grand Marché ", nature="magasin", vend_son_stock=True
    )
    m1 = reponse_m.json()
    premier_depot = m1.pop("depot")  # créé avec le magasin (ADR 0023, A-22)
    reponse_d = creer(navigateur, nom="Dépôt de Sogoniko", nature="depot", magasin=m1["id"])

    assert reponse_m.status_code == reponse_d.status_code == 201
    assert m1["code"].startswith("MAG-")  # donné par le serveur (M-16)
    assert reponse_d.json()["code"].startswith("DEP-")
    assert m1 == {
        "id": m1["id"],
        "code": m1["code"],
        "nom": "Magasin du Grand Marché",
        "nature": "magasin",
        "magasin": None,
        "vend_son_stock": True,
        "archive": False,
    }
    assert reponse_d.json()["magasin"] == m1["id"] == premier_depot["magasin"]
    assert Site.objects.get(pk=reponse_d.json()["id"]).magasin_id == m1["id"]
    for site in (m1["id"], premier_depot["id"], reponse_d.json()["id"]):
        trace = JournalAudit.objects.get(
            table_suivie="referentiels_site", objet_id=site, action=JournalAudit.Action.CREATION
        )
        assert trace.auteur_id == auteur.pk


def test_la_liste_des_sites_donne_le_magasin_de_chaque_depot():
    m1 = magasin()
    d1 = depot("D1", m1)
    chef = Utilisateur.objects.create_superuser("chef")

    sites = {s["code"]: s for s in navigateur_de(chef).get("/api/sites").json()}

    assert sites["M1"]["magasin"] is None
    assert sites["D1"]["magasin"] == m1.pk == d1.magasin_id


def test_un_depot_sans_magasin_est_refuse_sur_le_champ_magasin():
    reponse = creer(navigateur_de(gestionnaire()), nom="Dépôt", nature="depot")

    assert reponse.status_code == 422
    assert set(reponse.json()["champs"]) == {"magasin"}
    assert not Site.objects.exists()


def test_un_magasin_rattache_a_un_site_est_refuse_sur_le_champ_magasin():
    m1 = magasin()

    reponse = creer(navigateur_de(gestionnaire()), nom="Autre", nature="magasin", magasin=m1.pk)

    assert reponse.status_code == 422
    assert set(reponse.json()["champs"]) == {"magasin"}


def test_un_depot_rattache_a_un_depot_est_refuse_avec_le_message_de_la_base():
    d1 = depot("D1", magasin())

    reponse = creer(navigateur_de(gestionnaire()), nom="Sous-dépôt", nature="depot", magasin=d1.pk)

    assert reponse.status_code == 422
    assert reponse.json()["champs"]["magasin"].startswith(
        "Un entrepôt se rattache à un magasin, pas à un entrepôt"
    )
    assert not Site.objects.filter(nom="Sous-dépôt").exists()


def test_un_depot_rattache_a_un_site_inconnu_est_refuse_sur_le_champ_magasin():
    reponse = creer(navigateur_de(gestionnaire()), nom="Dépôt", nature="depot", magasin=999999)

    assert reponse.status_code == 422
    assert set(reponse.json()["champs"]) == {"magasin"}


def test_un_nom_en_double_est_refuse_sur_son_champ():
    magasin("M1")

    reponse = creer(
        navigateur_de(gestionnaire()), nom="Magasin M1", nature="magasin", vend_son_stock=True
    )

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"nom": "Ce nom existe déjà."}
    assert Site.objects.count() == 1


def test_un_code_envoye_a_la_creation_est_refuse():
    reponse = creer(navigateur_de(gestionnaire()), code="M1", nom="Magasin", nature="magasin")

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"code": "Ce champ n'est pas permis."}
    assert not Site.objects.exists()


def test_le_meme_site_envoye_deux_fois_en_cree_un_seul():
    navigateur = navigateur_de(gestionnaire())
    corps = {"nom": "Magasin du Grand Marché", "nature": "magasin", "vend_son_stock": True}

    premier = creer(navigateur, **corps)
    second = creer(navigateur, **corps)

    assert premier.status_code == 201
    assert second.status_code == 422
    assert second.json()["champs"]["nom"] == "Ce nom existe déjà."
    assert Site.objects.count() == 2  # le magasin et son premier entrepôt (ADR 0023)


def manquer_le_premier_controle_d_unicite(monkeypatch):
    """Le premier `validate_unique` ne voit rien : un doublon arrivé entre le contrôle et
    l'écriture, que l'index unique de la base refuse."""
    vrai = Site.validate_unique
    appels = []

    def une_fois_aveugle(self, *args, **kwargs):
        appels.append(1)
        if len(appels) > 1:
            vrai(self, *args, **kwargs)

    monkeypatch.setattr(Site, "validate_unique", une_fois_aveugle)


def test_un_nom_pris_pendant_la_creation_est_refuse_sur_le_champ_nom(monkeypatch):
    magasin("M1")
    manquer_le_premier_controle_d_unicite(monkeypatch)

    reponse = creer(
        navigateur_de(gestionnaire()), nom="Magasin M1", nature="magasin", vend_son_stock=True
    )

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"nom": "Ce nom existe déjà."}
    assert Site.objects.count() == 1


def test_un_nom_pris_pendant_la_modification_est_refuse_sur_le_champ_nom(monkeypatch):
    m1, m2 = magasin("M1"), magasin("M2")
    manquer_le_premier_controle_d_unicite(monkeypatch)

    reponse = envoyer(navigateur_de(gestionnaire()), "patch", f"/sites/{m2.pk}", {"nom": m1.nom})

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"nom": "Ce nom existe déjà."}
    assert Site.objects.get(pk=m2.pk).nom == "Magasin M2"


def test_une_nature_inconnue_ou_un_champ_en_trop_est_refuse():
    navigateur = navigateur_de(gestionnaire())

    nature = creer(navigateur, nom="X", nature="entrepot")
    archive = creer(navigateur, nom="X", nature="magasin", archive=True)

    assert nature.status_code == archive.status_code == 422
    assert set(nature.json()["champs"]) == {"nature"}
    assert set(archive.json()["champs"]) == {"archive"}
    assert not Site.objects.exists()


# Modification


def test_le_nom_d_un_site_se_modifie_et_passe_au_journal():
    m1 = magasin()
    auteur = gestionnaire()

    reponse = envoyer(navigateur_de(auteur), "patch", f"/sites/{m1.pk}", {"nom": "Grand Marché"})

    assert reponse.status_code == 200
    assert reponse.json()["nom"] == "Grand Marché"
    trace = JournalAudit.objects.get(
        table_suivie="referentiels_site", objet_id=m1.pk, action=JournalAudit.Action.MODIFICATION
    )
    assert trace.auteur_id == auteur.pk


@pytest.mark.parametrize(
    "corps", [{"code": "M9"}, {"nature": "depot"}, {"magasin": None}], ids=lambda c: next(iter(c))
)
def test_le_code_la_nature_et_le_rattachement_ne_se_modifient_pas(corps):
    m1 = magasin()

    reponse = envoyer(navigateur_de(gestionnaire()), "patch", f"/sites/{m1.pk}", corps)

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {next(iter(corps)): "Ce champ n'est pas permis."}
    relu = Site.objects.get(pk=m1.pk)
    assert (relu.code, relu.nature, relu.magasin_id) == ("M1", "magasin", None)


def test_un_nom_deja_pris_est_refuse_sur_le_champ_nom():
    m1, m2 = magasin("M1"), magasin("M2")

    reponse = envoyer(navigateur_de(gestionnaire()), "patch", f"/sites/{m2.pk}", {"nom": m1.nom})

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"nom": "Ce nom existe déjà."}


@pytest.mark.parametrize("site_id", [999999, 2**63])
def test_modifier_un_site_inconnu_rend_404_en_francais(site_id):
    reponse = envoyer(navigateur_de(gestionnaire()), "patch", f"/sites/{site_id}", {"nom": "X"})

    assert reponse.status_code == 404
    assert reponse.json() == {"detail": "Site inconnu."}


# Archivage (B3)


def test_un_site_sans_stock_s_archive_et_se_desarchive():
    m1 = magasin()
    navigateur = navigateur_de(gestionnaire())

    archive = envoyer(navigateur, "patch", f"/sites/{m1.pk}", {"archive": True})
    rouvert = envoyer(navigateur, "patch", f"/sites/{m1.pk}", {"archive": False})

    assert archive.status_code == rouvert.status_code == 200
    assert archive.json()["archive"] is True
    assert rouvert.json()["archive"] is False


def _chef():
    return Utilisateur.objects.create_superuser(f"chef{uuid.uuid4().hex[:8]}")


def _avec_un_solde():
    m1 = magasin()
    riz = Article.objects.create(code="RIZ50", nom="Riz", unite_id=unite("sac"))
    saisir_entree(
        _chef(), site=m1, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "3")]
    )
    return m1


def _avec_du_transit():
    m1, m2 = magasin("M1"), magasin("M2")
    riz = Article.objects.create(code="RIZ50", nom="Riz", unite_id=unite("sac"))
    chef = _chef()
    saisir_entree(
        chef, site=m1, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "3")]
    )
    envoyer_transfert(
        chef,
        site=m1,
        site_destination=m2,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "3")],
    )
    return m2


def _avec_une_commande_non_soldee():
    m1 = magasin()
    riz = Article.objects.create(code="RIZ50", nom="Riz", unite_id=unite("sac"))
    creer_commande(
        _chef(),
        client=Client.objects.create(nom="Boutique Diarra"),
        magasin=m1,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=riz.pk, quantite="2")],
    )
    return m1


@pytest.mark.parametrize(
    ("preparer", "raison"),
    [
        (_avec_un_solde, "a encore du stock"),
        (_avec_du_transit, "a de la marchandise en transit"),
        (_avec_une_commande_non_soldee, "a une commande non soldée"),
    ],
)
def test_archiver_un_site_qui_a_un_solde_du_transit_ou_une_commande_est_refuse_avec_la_raison(
    preparer, raison
):
    site = preparer()

    reponse = envoyer(
        navigateur_de(gestionnaire()), "patch", f"/sites/{site.pk}", {"archive": True}
    )

    assert reponse.status_code == 422
    assert site.code in reponse.json()["detail"]
    assert raison in reponse.json()["detail"]
    assert "champs" not in reponse.json()
    assert not Site.objects.get(pk=site.pk).archive
