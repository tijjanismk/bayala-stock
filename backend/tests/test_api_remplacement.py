"""A-18 : routes « annuler et remplacer » (ADR 0020 ; services de M-18 et M-19).

Critères de la ligne A-18 : 403 sans superutilisateur (balayage, et ici un compte à tous les
droits) ; rejeu de la clé sans doublon, sur chaque route ; refus dits par ligne (rang, article,
site), liste imbriquée comprise (B1 de la relecture du 2026-12-02 : `retour`) ; les réponses et
les rapports disent « remplace » et « remplacé par » avec les numéros (ADR 0018).

Chaque statut se compare : `assert reponse.status_code == 201`, jamais `assert reponse.status_code`
seul, toujours vrai (relecture d'A-18, « Non testé »).
"""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.test import Client as Navigateur
from django.utils import timezone

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.models import Commande
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise, Utilisateur
from comptes.portes import PorteSuperutilisateur, porte_superutilisateur
from referentiels.models import Article, Client, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Operation, Solde
from stock.stock_initial import importer_stock_initial
from tests.balayage import Appel
from tests.test_api_balayage import api_factice, balayer
from tests.test_api_transferts import connecte, lire, poster

pytestmark = pytest.mark.django_db


# Données


@dataclass
class Monde:
    magasin: Site
    depot: Site
    riz: Article
    mil: Article
    client: Client
    chef: Utilisateur


@pytest.fixture
def monde(django_user_model):
    magasin = Site.objects.create(code="M1", nom="Magasin du marché", nature="magasin")
    return Monde(
        magasin=magasin,
        depot=Site.objects.create(code="D1", nom="Kalaban", nature="depot", magasin=magasin),
        riz=Article.objects.create(code="RIZ", nom="Riz 50 kg"),
        mil=Article.objects.create(code="MIL", nom="Mil 100 kg"),
        client=Client.objects.create(nom="Awa Traoré"),
        chef=django_user_model.objects.create_superuser("chef"),
    )


@pytest.fixture
def navigateur(monde):
    return connecte(monde.chef)


def il_y_a(minutes):
    return timezone.now() - timedelta(minutes=minutes)


def operations():
    return Operation.objects.count()


def solde(site, article):
    return Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True)[0]


def ligne(article, quantite, **autres):
    return {"article": article.pk, "quantite": quantite, **autres}


def entree(m, *lignes, site=None, minutes=120):
    return saisir_entree(
        m.chef,
        site=site or m.magasin,
        date_reelle=il_y_a(minutes),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    ).operation


def commande(m, *lignes, minutes=100):
    return creer_commande(
        m.chef,
        client=m.client,
        magasin=m.magasin,
        date_reelle=il_y_a(minutes),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=q) for a, q in lignes],
    ).commande


def livraison(m, cmd, *lignes, minutes=90):
    return livrer(
        m.chef,
        cmd,
        site=m.magasin,
        date_reelle=il_y_a(minutes),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    ).livraison


def retour(m, livree, *lignes, minutes=80):
    return recevoir_retour(
        m.chef,
        livree,
        site=m.magasin,
        date_reelle=il_y_a(minutes),
        cle=uuid.uuid4(),
        cause="client",
        motif="Sacs mouillés",
        lignes=[(a.pk, q) for a, q in lignes],
    ).retour


def annulation(m, cmd, *lignes, cause="rupture", minutes=80):
    return annuler_non_livre(
        m.chef,
        cmd,
        date_reelle=il_y_a(minutes),
        cle=uuid.uuid4(),
        cause=cause,
        motif="Plus de riz",
        lignes=[(a.pk, q) for a, q in lignes],
    ).annulation


EMPREINTE = hashlib.sha256(b"stock initial").hexdigest()


def date_de(document) -> str:
    """La date réelle d'un document (opération, livraison, annulation, retour), en ISO 8601 :
    la date du corrigé est obligatoire (T923) ; les scénarios redonnent celle de l'original."""
    operation = getattr(document, "operation", document)
    return operation.date_reelle.isoformat()


# Un scénario par route : le document à remplacer, puis le chemin et un corps valide.


def scenario_entree(m):
    original = entree(m, (m.riz, "10"))
    return f"/stock/entrees/{original.pk}/remplacement", {
        "motif": "Erreur de saisie",
        "date_reelle": date_de(original),
        "lignes": [ligne(m.riz, "8")],
    }


def scenario_correction(m):
    original = corriger_stock(
        m.chef,
        site=m.magasin,
        date_reelle=il_y_a(60),
        cle=uuid.uuid4(),
        lignes=[(m.riz.pk, "2")],
        motif="Comptage",
    ).operation
    return f"/stock/corrections/{original.pk}/remplacement", {
        "motif": "Erreur de saisie",
        "date_reelle": date_de(original),
        "lignes": [ligne(m.riz, "3")],
    }


def stock_initial(m, site):
    return importer_stock_initial(
        m.chef,
        site=site,
        date_reelle=il_y_a(600),
        cle=uuid.uuid4(),
        lignes=[(m.riz.pk, "100")],
        nom_fichier="ouverture.xlsx",
        empreinte=EMPREINTE,
    ).operation


def scenario_stock_initial(m):
    original = stock_initial(m, Site.objects.create(code="M2", nom="Magasin 2", nature="magasin"))
    return f"/stock/stock-initial/{original.pk}/remplacement", {
        "motif": "Fichier corrigé",
        "date_reelle": date_de(original),
        "lignes": [ligne(m.riz, "120")],
        "nom_fichier": "ouverture.xlsx",
        "empreinte": EMPREINTE,
    }


def scenario_livraison(m):
    entree(m, (m.riz, "20"))
    livree = livraison(m, commande(m, (m.riz, "10")), (m.riz, "10"))
    return f"/livraisons/{livree.pk}/remplacement", {
        "motif": "Erreur de saisie",
        "date_reelle": date_de(livree),
        "lignes": [ligne(m.riz, "9")],
    }


def scenario_annulation(m):
    entree(m, (m.riz, "20"))
    cmd = commande(m, (m.riz, "10"))
    livraison(m, cmd, (m.riz, "6"))
    annulee = annulation(m, cmd, (m.riz, "4"))
    return f"/annulations/{annulee.pk}/remplacement", {
        "motif": "Mauvaise cause",
        "date_reelle": date_de(annulee),
        "cause": "client",
        "lignes": [ligne(m.riz, "3")],
    }


def scenario_retour(m):
    entree(m, (m.riz, "20"))
    livree = livraison(m, commande(m, (m.riz, "10")), (m.riz, "10"))
    rendu = retour(m, livree, (m.riz, "2"))
    return f"/retours/{rendu.pk}/remplacement", {
        "motif": "Erreur de saisie",
        "date_reelle": date_de(rendu),
        "lignes": [ligne(m.riz, "3")],
    }


SCENARIOS = {
    "entree": scenario_entree,
    "correction": scenario_correction,
    "stock_initial": scenario_stock_initial,
    "livraison": scenario_livraison,
    "annulation": scenario_annulation,
    "retour": scenario_retour,
}
par_route = pytest.mark.parametrize("nom", sorted(SCENARIOS))


# Les six routes : porte, clé, motif


@par_route
def test_le_superutilisateur_remplace_et_la_reponse_dit_les_liens_avec_les_numeros(
    monde, navigateur, nom
):
    chemin, corps = SCENARIOS[nom](monde)
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    original, contre, corrige = sortie["original"], sortie["contre_passation"], sortie["corrige"]
    assert (original["remplacee_par_id"], original["remplacee_par_numero"]) == (
        corrige["id"],
        corrige["numero"],
    )
    assert (corrige["remplace_id"], corrige["remplace_numero"]) == (
        original["id"],
        original["numero"],
    )
    assert original["remplace_id"] is None and corrige["remplacee_par_id"] is None
    assert corrige["numero"][:3] == original["numero"][:3] != "CTR"
    assert contre["nature"] == "contre_passation"
    assert contre["numero"] == f"CTR-{contre['id']}"
    assert Operation.objects.get(pk=contre["id"]).annule_id == original["id"]


@par_route
def test_le_rejeu_de_la_cle_rend_le_meme_corps_sans_rien_ecrire(monde, navigateur, nom):
    chemin, corps = SCENARIOS[nom](monde)
    cle = str(uuid.uuid4())
    premier = poster(navigateur, chemin, corps, cle=cle)
    assert premier.status_code == 201, premier.json()
    avant = operations()
    second = poster(navigateur, chemin, corps, cle=cle)
    assert second.status_code == 201, second.json()
    assert second.json() == premier.json()
    assert operations() == avant


@par_route
def test_la_cle_rejouee_par_un_second_superutilisateur_rend_409(monde, navigateur, nom):
    chemin, corps = SCENARIOS[nom](monde)
    cle = str(uuid.uuid4())
    assert poster(navigateur, chemin, corps, cle=cle).status_code == 201
    avant = operations()
    autre = connecte(Utilisateur.objects.create_superuser("chef2"))
    reponse = poster(autre, chemin, corps, cle=cle)
    assert reponse.status_code == 409, reponse.json()
    assert operations() == avant


@par_route
def test_un_document_deja_remplace_est_refuse_sans_rien_ecrire(monde, navigateur, nom):
    chemin, corps = SCENARIOS[nom](monde)
    assert poster(navigateur, chemin, corps).status_code == 201
    avant = operations()
    reponse = poster(navigateur, chemin, corps)  # une autre clé
    assert reponse.status_code == 422, reponse.json()
    assert "est déjà remplacée par" in reponse.json()["detail"]
    assert operations() == avant


@par_route
def test_un_compte_a_tous_les_droits_recoit_403_et_sans_session_401(monde, nom):
    chemin, corps = SCENARIOS[nom](monde)
    tous = Utilisateur.objects.create_user(username="tous")
    tous.user_permissions.set(Permission.objects.all())
    for site in Site.objects.all():
        SiteAutorise.objects.create(utilisateur=tous, site=site)
    avant = operations()
    reponse = poster(connecte(Utilisateur.objects.get(pk=tous.pk)), chemin, corps)
    assert reponse.status_code == 403, reponse.json()
    assert reponse.json()["droit"] == "superutilisateur"
    assert poster(Navigateur(), chemin, corps).status_code == 401
    assert operations() == avant


@par_route
@pytest.mark.parametrize("motif", [None, "   "])
def test_un_motif_absent_ou_vide_rend_422_sous_le_champ(monde, navigateur, nom, motif):
    chemin, corps = SCENARIOS[nom](monde)
    del corps["motif"]
    if motif is not None:
        corps["motif"] = motif
    avant = operations()
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    assert "motif" in reponse.json()["champs"]
    assert operations() == avant


@par_route
def test_sans_cle_d_idempotence_400(monde, navigateur, nom):
    chemin, corps = SCENARIOS[nom](monde)
    assert poster(navigateur, chemin, corps, cle=None).status_code == 400


@pytest.mark.parametrize(
    "chemin",
    [
        "/stock/entrees/{}/remplacement",
        "/stock/corrections/{}/remplacement",
        "/stock/stock-initial/{}/remplacement",
        "/livraisons/{}/remplacement",
        "/annulations/{}/remplacement",
        "/retours/{}/remplacement",
    ],
)
def test_un_document_inconnu_rend_404(monde, navigateur, chemin):
    corps = {
        "motif": "Erreur",
        "date_reelle": timezone.now().isoformat(),
        "lignes": [ligne(monde.riz, "1")],
    }
    if "stock-initial" in chemin:
        corps |= {"nom_fichier": "x.xlsx", "empreinte": EMPREINTE}
    reponse = poster(navigateur, chemin.format(999_999), corps)
    assert reponse.status_code == 404, reponse.json()


def test_un_document_d_une_autre_sorte_que_le_chemin_rend_404(monde, navigateur):
    chemin, corps = scenario_entree(monde)
    reponse = poster(navigateur, chemin.replace("entrees", "corrections"), corps)
    assert reponse.status_code == 404
    assert reponse.json()["detail"] == "Correction inconnue."


def test_un_superutilisateur_desactive_n_entre_plus(monde, navigateur):
    chemin, corps = scenario_entree(monde)
    Utilisateur.objects.filter(pk=monde.chef.pk).update(is_active=False)
    avant = operations()
    assert poster(navigateur, chemin, corps).status_code == 401
    assert operations() == avant


# Entrée, correction, stock initial


def test_une_entree_remplacee_a_sa_propre_date_garde_le_stock_juste(monde, navigateur):
    chemin, corps = scenario_entree(monde)  # la date donnée est celle de l'original
    sortie = poster(navigateur, chemin, corps).json()
    assert solde(monde.magasin, monde.riz) == D("8")
    assert [x["quantite"] for x in sortie["contre_passation"]["lignes"]] == ["-10.000"]
    assert sortie["corrige"]["date_reelle"] == sortie["original"]["date_reelle"]
    assert sortie["contre_passation"]["date_reelle"] == sortie["original"]["date_reelle"]
    assert sortie["corrige"]["motif"] == sortie["contre_passation"]["motif"] == "Erreur de saisie"
    lue = lire(navigateur, f"/operations/{sortie['original']['id']}").json()
    assert lue["remplacee_par_numero"] == sortie["corrige"]["numero"]


@par_route
def test_le_corrige_porte_la_date_donnee_l_original_et_la_contre_passation_la_leur(
    monde, navigateur, nom
):
    chemin, corps = SCENARIOS[nom](monde)
    originale = corps["date_reelle"]
    # Une minute après l'original : ni avant sa commande ou sa livraison (B7), ni après un
    # geste qui le suit d'une heure au moins dans chaque scénario.
    donnee = (datetime.fromisoformat(originale) + timedelta(minutes=1)).isoformat()
    corps["date_reelle"] = donnee
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    lue = datetime.fromisoformat
    assert lue(sortie["corrige"]["date_reelle"]) == lue(donnee)
    assert lue(sortie["original"]["date_reelle"]) == lue(originale)
    assert lue(sortie["contre_passation"]["date_reelle"]) == lue(originale)


@par_route
@pytest.mark.parametrize("absente", ["sans le champ", "null"])
def test_sans_date_reelle_422_sous_le_champ_et_rien_d_ecrit(monde, navigateur, nom, absente):
    """T923 (porteur, le 2026-12-03) : la date du corrigé se donne toujours."""
    chemin, corps = SCENARIOS[nom](monde)
    if absente == "null":
        corps["date_reelle"] = None
    else:
        del corps["date_reelle"]
    avant = operations()
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    assert reponse.json()["champs"] == {"date_reelle": "Ce champ est obligatoire."}
    assert operations() == avant


def test_le_detail_d_une_operation_ordinaire_a_des_liens_vides(monde, navigateur):
    original = entree(monde, (monde.riz, "10"))
    lue = lire(navigateur, f"/operations/{original.pk}").json()
    assert {cle: lue[cle] for cle in lue if cle.startswith("rempla")} == {
        "remplace_id": None,
        "remplace_numero": None,
        "remplacee_par_id": None,
        "remplacee_par_numero": None,
    }


def test_une_entree_remplacee_dit_chaque_ligne_refusee_avec_son_rang_et_son_site(monde, navigateur):
    chemin, base = scenario_entree(monde)
    corps = {
        "motif": "Erreur",
        "date_reelle": base["date_reelle"],
        "lignes": [ligne(monde.riz, "8"), {"article": 999_999, "quantite": "1"}],
    }
    corps["lignes"].append(ligne(monde.mil, "abc"))
    avant = operations()
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    lignes = reponse.json()["lignes"]
    assert [(x["rang"], x["article_id"], x["site_id"]) for x in lignes] == [
        (2, None, monde.magasin.pk),
        (3, monde.mil.pk, monde.magasin.pk),
    ]
    assert operations() == avant


def test_une_entree_remplacee_sur_un_autre_site_dit_ce_site_dans_ses_refus(monde, navigateur):
    chemin, base = scenario_entree(monde)
    corps = {
        "motif": "Erreur",
        "date_reelle": base["date_reelle"],
        "site": monde.depot.pk,
        "lignes": [ligne(monde.riz, "-1")],
    }
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    assert [(x["rang"], x["site_id"]) for x in reponse.json()["lignes"]] == [(1, monde.depot.pk)]


def test_une_correction_remplacee_qui_vide_trop_le_stock_passe(monde, navigateur):
    """Avant M-25 : 422 sur la ligne du riz. Le corrigé passe et laisse −40 (ADR 0027)."""
    entree(monde, (monde.riz, "10"), (monde.mil, "5"))
    original = corriger_stock(
        monde.chef,
        site=monde.magasin,
        date_reelle=il_y_a(60),
        cle=uuid.uuid4(),
        lignes=[(monde.riz.pk, "-2")],
        motif="Casse",
    ).operation
    corps = {
        "motif": "Erreur",
        "date_reelle": date_de(original),
        "lignes": [ligne(monde.mil, "-1"), ligne(monde.riz, "-50")],
    }
    reponse = poster(navigateur, f"/stock/corrections/{original.pk}/remplacement", corps)
    assert reponse.status_code == 201, reponse.json()
    assert solde(monde.magasin, monde.riz) == D("-40")  # 10 − 2 + 2 − 50
    assert solde(monde.magasin, monde.mil) == D("4")


def test_une_correction_remplacee_garde_son_propre_motif_si_on_le_donne(monde, navigateur):
    chemin, corps = scenario_correction(monde)
    corps |= {"motif_du_corrige": "Comptage refait"}
    sortie = poster(navigateur, chemin, corps).json()
    assert sortie["corrige"]["motif"] == "Comptage refait"
    assert sortie["contre_passation"]["motif"] == "Erreur de saisie"


def test_un_stock_initial_remplace_dit_le_rang_recu_malgre_un_zero_ignore(monde, navigateur):
    chemin, base = scenario_stock_initial(monde)
    Article.objects.filter(pk=monde.mil.pk).update(archive=True)
    corps = {
        "motif": "Fichier corrigé",
        "date_reelle": base["date_reelle"],
        "lignes": [ligne(monde.riz, "0"), ligne(monde.mil, "5")],
        "nom_fichier": "ouverture.xlsx",
        "empreinte": EMPREINTE,
    }
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    (refusee,) = reponse.json()["lignes"]
    site = Operation.objects.get(pk=int(chemin.split("/")[3])).site_id
    assert (refusee["rang"], refusee["article_id"], refusee["site_id"]) == (2, monde.mil.pk, site)


def test_un_stock_initial_remplace_exige_son_fichier(monde, navigateur):
    chemin, corps = scenario_stock_initial(monde)
    del corps["empreinte"]
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422
    assert "empreinte" in reponse.json()["champs"]


# Livraison et ses retours


@pytest.fixture
def livree_avec_retour(monde):
    """Riz 10 et mil 4 livrés, riz 2 rendus."""
    entree(monde, (monde.riz, "20"), (monde.mil, "10"))
    livree = livraison(
        monde,
        commande(monde, (monde.riz, "10"), (monde.mil, "4")),
        (monde.riz, "10"),
        (monde.mil, "4"),
    )
    return livree, retour(monde, livree, (monde.riz, "2"))


def corrige_de(rendu, *lignes):
    """Un retour corrigé du corps d'une livraison : sa date se donne toujours (A-28, T923)."""
    return {"retour": rendu.pk, "date_reelle": date_de(rendu), "lignes": list(lignes)}


def corps_livraison(monde, livree, *retours, lignes=None):
    return {
        "motif": "Erreur de saisie",
        "date_reelle": date_de(livree),
        "lignes": lignes or [ligne(monde.riz, "9"), ligne(monde.mil, "4")],
        "retours": list(retours),
    }


def test_une_livraison_avec_un_retour_ne_se_remplace_pas_sans_lui(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    avant = operations()
    reponse = poster(
        navigateur, f"/livraisons/{livree.pk}/remplacement", corps_livraison(monde, livree)
    )
    assert reponse.status_code == 422, reponse.json()
    assert f"RET-{rendu.pk}" in reponse.json()["detail"]
    assert operations() == avant


def test_une_livraison_remplacee_avec_son_retour_dit_tous_les_liens(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    corps = corps_livraison(monde, livree, corrige_de(rendu, ligne(monde.riz, "1")))
    reponse = poster(navigateur, f"/livraisons/{livree.pk}/remplacement", corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    corrigee = sortie["corrige"]
    assert sortie["original"]["remplacee_par_numero"] == corrigee["numero"]
    assert corrigee["remplace_numero"] == f"LIV-{livree.pk}"
    (remplacement,) = sortie["retours"]
    assert remplacement["original"]["numero"] == f"RET-{rendu.pk}"
    assert remplacement["original"]["remplacee_par_numero"] == remplacement["corrige"]["numero"]
    assert remplacement["corrige"]["remplace_numero"] == f"RET-{rendu.pk}"
    assert remplacement["corrige"]["livraison_id"] == corrigee["id"]
    assert remplacement["original"]["livraison_id"] == livree.pk
    assert remplacement["contre_passation"]["nature"] == "contre_passation"
    assert solde(monde.magasin, monde.riz) == D("12")  # 20 − 9 + 1


def test_une_ligne_refusee_d_un_retour_dit_son_retour(monde, navigateur, livree_avec_retour):
    """B1 : le rang compte dans les lignes du retour ; `retour` dit lequel."""
    livree, rendu = livree_avec_retour
    retour_corrige = corrige_de(rendu, ligne(monde.riz, "1"), ligne(monde.mil, "abc"))
    avant = operations()
    reponse = poster(
        navigateur,
        f"/livraisons/{livree.pk}/remplacement",
        corps_livraison(monde, livree, retour_corrige),
    )
    assert reponse.status_code == 422, reponse.json()
    (refusee,) = reponse.json()["lignes"]
    assert (refusee["rang"], refusee["article_id"], refusee["retour"]) == (
        2,
        monde.mil.pk,
        rendu.pk,
    )
    assert operations() == avant


def test_un_retour_corrige_au_dela_du_livre_corrige_est_refuse_sur_sa_ligne(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    retour_corrige = corrige_de(rendu, ligne(monde.mil, "1"), ligne(monde.riz, "10"))
    reponse = poster(
        navigateur,
        f"/livraisons/{livree.pk}/remplacement",
        corps_livraison(monde, livree, retour_corrige),
    )
    assert reponse.status_code == 422, reponse.json()
    (refusee,) = reponse.json()["lignes"]
    assert (refusee["rang"], refusee["article_id"], refusee["site_id"], refusee["retour"]) == (
        2,
        monde.riz.pk,
        monde.magasin.pk,
        rendu.pk,
    )
    assert f"RET-{rendu.pk} corrigé" in refusee["message"]


def test_une_ligne_refusee_de_la_livraison_ne_porte_pas_de_retour(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    corps = corps_livraison(
        monde,
        livree,
        corrige_de(rendu, ligne(monde.riz, "1")),
        lignes=[ligne(monde.riz, "9"), ligne(monde.mil, "abc")],
    )
    reponse = poster(navigateur, f"/livraisons/{livree.pk}/remplacement", corps)
    assert reponse.status_code == 422, reponse.json()
    (refusee,) = reponse.json()["lignes"]
    assert (refusee["rang"], refusee["article_id"], refusee["site_id"]) == (
        2,
        monde.mil.pk,
        monde.magasin.pk,
    )
    assert "retour" not in refusee


def test_une_livraison_corrigee_au_dela_du_stock_passe(monde, navigateur):
    """Avant M-25 : 422 sur la ligne du mil, que l'entrepôt n'a pas. Le corrigé part de
    l'entrepôt, qui reste à −4 de mil (ADR 0027)."""
    entree(monde, (monde.riz, "10"), (monde.mil, "4"))
    livree = livraison(
        monde,
        commande(monde, (monde.riz, "10"), (monde.mil, "4")),
        (monde.riz, "5"),
        (monde.mil, "4"),
    )
    entree(monde, (monde.riz, "1"), site=monde.depot)  # du riz à l'entrepôt, pas de mil
    corps = {
        "motif": "Parti de l'entrepôt",
        "date_reelle": date_de(livree),
        "site": monde.depot.pk,
        "lignes": [ligne(monde.riz, "1"), ligne(monde.mil, "4")],
    }
    reponse = poster(navigateur, f"/livraisons/{livree.pk}/remplacement", corps)
    assert reponse.status_code == 201, reponse.json()
    assert solde(monde.depot, monde.mil) == D("-4") and solde(monde.depot, monde.riz) == D("0")
    assert solde(monde.magasin, monde.mil) == D("4") and solde(monde.magasin, monde.riz) == D("10")


def test_la_liste_des_livraisons_dit_les_liens_et_qu_une_remplacee_ne_se_retourne_plus(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    corps = corps_livraison(monde, livree, corrige_de(rendu, ligne(monde.riz, "1")))
    corrigee = poster(navigateur, f"/livraisons/{livree.pk}/remplacement", corps).json()["corrige"]
    elements = lire(navigateur, f"/commandes/{livree.commande_id}/livraisons").json()["elements"]
    par_id = {e["id"]: e for e in elements}
    assert par_id[livree.pk]["remplacee_par_numero"] == corrigee["numero"]
    assert {x["retournable"] for x in par_id[livree.pk]["lignes"]} == {"0.000"}
    assert par_id[corrigee["id"]]["remplace_numero"] == f"LIV-{livree.pk}"
    assert {x["article_id"]: x["retournable"] for x in par_id[corrigee["id"]]["lignes"]} == {
        monde.riz.pk: "8.000",  # 9 livrés, 1 rendu
        monde.mil.pk: "4.000",
    }


def test_le_rapport_des_commandes_ne_dit_plus_le_site_d_une_livraison_remplacee(monde, navigateur):
    entree(monde, (monde.riz, "10"))
    entree(monde, (monde.riz, "10"), site=monde.depot)
    livree = livraison(monde, commande(monde, (monde.riz, "10")), (monde.riz, "10"))
    corps = {
        "motif": "Parti de l'entrepôt",
        "date_reelle": date_de(livree),
        "site": monde.depot.pk,
        "lignes": [ligne(monde.riz, "10")],
    }
    assert poster(navigateur, f"/livraisons/{livree.pk}/remplacement", corps).status_code == 201
    rapport = lire(navigateur, f"/rapports/commandes?site={monde.magasin.pk}&etat=toutes")
    (element,) = rapport.json()["elements"]
    assert element["sites_livraison"] == monde.depot.code
    assert element["livre"] == "10.000"


# Annulation du non-livré


def test_une_annulation_remplacee_rouvre_le_reste_et_sort_des_ruptures(monde, navigateur):
    chemin, corps = scenario_annulation(monde)
    assert lire(navigateur, f"/rapports/ruptures?site={monde.magasin.pk}").json()["total"] == 1
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    assert sortie["corrige"]["cause"] == "client"
    assert sortie["corrige"]["remplace_numero"] == sortie["original"]["numero"]
    assert sortie["contre_passation"]["lignes"] == []
    cmd = Commande.objects.get(pk=sortie["corrige"]["commande_id"])
    (ligne_lue,) = lire(navigateur, f"/commandes/{cmd.pk}").json()["lignes"]
    assert (ligne_lue["annule"], ligne_lue["reste"]) == ("3.000", "1.000")
    assert lire(navigateur, f"/rapports/ruptures?site={monde.magasin.pk}").json()["total"] == 0


def test_une_annulation_remplacee_dit_ses_lignes_refusees(monde, navigateur):
    chemin, base = scenario_annulation(monde)
    corps = {
        "motif": "Erreur",
        "date_reelle": base["date_reelle"],
        "lignes": [ligne(monde.riz, "3"), ligne(monde.mil, "abc")],
    }
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    lignes = reponse.json()["lignes"]
    assert [(x["rang"], x["article_id"], x["site_id"]) for x in lignes] == [
        (2, monde.mil.pk, None)  # saisie lue d'abord : aucun site demandé
    ]
    corps["lignes"] = [ligne(monde.riz, "5"), ligne(monde.mil, "1")]
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    lignes = reponse.json()["lignes"]
    assert [(x["rang"], x["article_id"], x["site_id"]) for x in lignes] == [
        (1, monde.riz.pk, monde.magasin.pk),  # 5 au-delà du reste de 4
        (2, monde.mil.pk, None),  # pas dans la commande : aucune ligne, aucun site
    ]


# Retour


def test_un_retour_remplace_dit_ses_liens_et_change_de_cause(monde, navigateur):
    chemin, corps = scenario_retour(monde)
    corps |= {"cause": "erreur_saisie"}
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    assert sortie["corrige"]["cause"] == "erreur_saisie"
    assert sortie["corrige"]["livraison_id"] == sortie["original"]["livraison_id"]
    assert sortie["original"]["remplacee_par_numero"] == sortie["corrige"]["numero"]
    assert solde(monde.magasin, monde.riz) == D("13")  # 20 − 10 + 3


def test_un_retour_remplace_dit_ses_lignes_refusees_avec_le_site(monde, navigateur):
    chemin, base = scenario_retour(monde)
    corps = {
        "motif": "Erreur",
        "date_reelle": base["date_reelle"],
        "lignes": [ligne(monde.riz, "11")],
    }
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 422, reponse.json()
    (refusee,) = reponse.json()["lignes"]
    assert (refusee["rang"], refusee["article_id"], refusee["site_id"]) == (
        1,
        monde.riz.pk,
        monde.magasin.pk,
    )
    assert "retour" not in refusee  # un retour remplacé seul n'est pas une liste imbriquée


# Journal des mouvements


def test_le_journal_dit_remplace_remplace_par_et_la_contre_passation(monde, navigateur):
    chemin, corps = scenario_entree(monde)
    sortie = poster(navigateur, chemin, corps).json()
    elements = lire(navigateur, f"/rapports/mouvements?site={monde.magasin.pk}").json()["elements"]
    par_operation = {e["operation_id"]: e for e in elements}
    original = par_operation[sortie["original"]["id"]]
    assert (original["document_etat"], original["remplacant_numero"]) == (
        "remplacé",
        sortie["corrige"]["numero"],
    )
    contre = par_operation[sortie["contre_passation"]["id"]]
    assert contre["annule_numero"] == sortie["original"]["numero"]
    corrige = par_operation[sortie["corrige"]["id"]]
    assert (corrige["remplace_operation_id"], corrige["remplace_numero"]) == (
        sortie["original"]["id"],
        sortie["original"]["numero"],
    )
    assert original["remplace_numero"] is None


# Le balayage voit une porte superutilisateur qui laisse passer un autre compte


class PorteTropOuverte(PorteSuperutilisateur):
    def authenticate(self, request, key):
        return super(PorteSuperutilisateur, self).authenticate(request, key)


def test_le_balayage_refuse_une_porte_superutilisateur_qui_laisse_passer_tous_les_droits():
    essai = api_factice("superutilisateur-ouverte")

    @essai.post("/geste", auth=PorteTropOuverte())
    def geste(request):
        return {}

    defauts = balayer(essai, {("POST", "/geste"): lambda m: Appel("/geste", {})})
    assert len(defauts) == 1
    assert defauts[0].startswith("POST /geste : compte à tous les droits : 200")


def test_le_balayage_accepte_une_porte_superutilisateur_juste():
    essai = api_factice("superutilisateur-juste")

    @essai.post("/geste", auth=porte_superutilisateur())
    def geste(request):
        return {}

    assert balayer(essai, {("POST", "/geste"): lambda m: Appel("/geste", {})}) == []
