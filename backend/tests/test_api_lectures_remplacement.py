"""A-28 : lectures pour modifier un retour, une annulation, une livraison avec retours (ADR 0020).

Critères de la ligne A-28 : portes au balayage (`GET /commandes/{id}/annulations` y a son
exemple ; ici, 401, 404 hors du périmètre, et la lecture sans droit) ; les retours d'une
livraison et les annulations d'une commande lus avec leurs ids ; le détail d'une opération dit
l'id de son document ; un retour corrigé sans date : 422 sous le champ, rien d'écrit. Un
scénario de bout en bout remplace une livraison et ses retours avec ce que les lectures rendent.
"""

# ruff: noqa: F811 (fixtures de test_api_remplacement.py, reçues en arguments)

from datetime import datetime
from decimal import Decimal as D

import pytest
from django.test import Client as Navigateur

from comptes.models import SiteAutorise, Utilisateur
from referentiels.models import Site
from tests.test_api_remplacement import (  # noqa: F401 (fixtures)
    annulation,
    commande,
    corps_livraison,
    corrige_de,
    date_de,
    entree,
    ligne,
    livraison,
    livree_avec_retour,
    monde,
    navigateur,
    operations,
    retour,
    scenario_annulation,
    solde,
)
from tests.test_api_transferts import connecte, lire, poster

pytestmark = pytest.mark.django_db


def lu(navigateur, chemin) -> dict:
    reponse = lire(navigateur, chemin)
    assert reponse.status_code == 200, reponse.json()
    return reponse.json()


def livraisons_de(navigateur, commande_id) -> dict:
    return {e["id"]: e for e in lu(navigateur, f"/commandes/{commande_id}/livraisons")["elements"]}


def instant(texte: str) -> datetime:
    return datetime.fromisoformat(texte)


# Retours d'une livraison


def test_les_retours_vivants_d_une_livraison_se_lisent_avec_leurs_ids(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    lue = livraisons_de(navigateur, livree.commande_id)[livree.pk]
    (retour_lu,) = lue["retours"]
    assert (retour_lu["id"], retour_lu["numero"], retour_lu["operation_id"]) == (
        rendu.pk,
        f"RET-{rendu.pk}",
        rendu.operation_id,
    )
    assert (retour_lu["cause"], retour_lu["motif"]) == ("client", "Sacs mouillés")
    assert instant(retour_lu["date_reelle"]) == rendu.operation.date_reelle
    assert (retour_lu["livraison_id"], retour_lu["site_id"]) == (livree.pk, monde.magasin.pk)
    assert retour_lu["lignes"] == [
        {
            "article_id": monde.riz.pk,
            "site_id": monde.magasin.pk,
            "site_code": "M1",
            "quantite": "2.000",
        }
    ]
    assert (retour_lu["remplace_id"], retour_lu["remplacee_par_id"]) == (None, None)
    # Le « retourné » de chaque ligne est la somme des retours rendus.
    assert {x["article_id"]: D(x["retourne"]) for x in lue["lignes"]} == {
        monde.riz.pk: D("2"),
        monde.mil.pk: D("0"),
    }


def test_une_livraison_sans_retour_rend_une_liste_vide(monde, navigateur):
    entree(monde, (monde.riz, "10"))
    livree = livraison(monde, commande(monde, (monde.riz, "10")), (monde.riz, "10"))
    assert livraisons_de(navigateur, livree.commande_id)[livree.pk]["retours"] == []


def test_deux_retours_se_lisent_par_date_reelle(monde, navigateur, livree_avec_retour):
    livree, premier = livree_avec_retour  # rendu il y a 80 minutes
    second = retour(monde, livree, (monde.mil, "1"), minutes=70)
    lue = livraisons_de(navigateur, livree.commande_id)[livree.pk]
    assert [r["id"] for r in lue["retours"]] == [premier.pk, second.pk]


def test_un_retour_remplace_n_est_plus_rendu_et_son_corrige_l_est(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    corps = {"motif": "Erreur", "date_reelle": date_de(rendu), "lignes": [ligne(monde.riz, "3")]}
    reponse = poster(navigateur, f"/retours/{rendu.pk}/remplacement", corps)
    assert reponse.status_code == 201, reponse.json()
    corrige = reponse.json()["corrige"]
    (retour_lu,) = livraisons_de(navigateur, livree.commande_id)[livree.pk]["retours"]
    assert (retour_lu["id"], retour_lu["remplace_id"], retour_lu["remplace_numero"]) == (
        corrige["id"],
        rendu.operation_id,
        f"RET-{rendu.pk}",
    )
    assert retour_lu["lignes"][0]["quantite"] == "3.000"


def test_une_livraison_remplacee_n_a_plus_de_retour_et_sa_corrigee_les_porte(
    monde, navigateur, livree_avec_retour
):
    livree, rendu = livree_avec_retour
    corps = corps_livraison(monde, livree, corrige_de(rendu, ligne(monde.riz, "1")))
    reponse = poster(navigateur, f"/livraisons/{livree.pk}/remplacement", corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    par_id = livraisons_de(navigateur, livree.commande_id)
    assert par_id[livree.pk]["retours"] == []
    (retour_lu,) = par_id[sortie["corrige"]["id"]]["retours"]
    (remplacement,) = sortie["retours"]
    assert (retour_lu["id"], retour_lu["remplace_numero"], retour_lu["livraison_id"]) == (
        remplacement["corrige"]["id"],
        f"RET-{rendu.pk}",
        sortie["corrige"]["id"],
    )


# Annulations d'une commande


def test_les_annulations_d_une_commande_se_lisent_avec_leurs_ids_et_leurs_lignes(monde, navigateur):
    entree(monde, (monde.riz, "20"))
    cmd = commande(monde, (monde.riz, "10"), (monde.mil, "4"))
    livraison(monde, cmd, (monde.riz, "6"))
    annulee = annulation(monde, cmd, (monde.riz, "4"), (monde.mil, "4"))
    page = lu(navigateur, f"/commandes/{cmd.pk}/annulations")
    assert page["total"] == 1
    (annulation_lue,) = page["elements"]
    assert (annulation_lue["id"], annulation_lue["numero"], annulation_lue["operation_id"]) == (
        annulee.pk,
        f"ANN-{annulee.pk}",
        annulee.operation_id,
    )
    assert (annulation_lue["commande_id"], annulation_lue["commande_numero"]) == (
        cmd.pk,
        f"CMD-{cmd.pk}",
    )
    assert (annulation_lue["cause"], annulation_lue["motif"]) == ("rupture", "Plus de riz")
    assert instant(annulation_lue["date_reelle"]) == annulee.operation.date_reelle
    assert annulation_lue["lignes"] == [
        {
            "article_id": monde.riz.pk,
            "site_id": monde.magasin.pk,
            "site_code": "M1",
            "quantite": "4.000",
        },
        {
            "article_id": monde.mil.pk,
            "site_id": monde.magasin.pk,
            "site_code": "M1",
            "quantite": "4.000",
        },
    ]
    assert (annulation_lue["remplace_id"], annulation_lue["remplacee_par_id"]) == (None, None)


def test_une_commande_sans_annulation_rend_une_page_vide(monde, navigateur):
    cmd = commande(monde, (monde.riz, "10"))
    assert lu(navigateur, f"/commandes/{cmd.pk}/annulations") == {"elements": [], "total": 0}


def test_une_annulation_remplacee_reste_lue_avec_son_remplacant(monde, navigateur):
    chemin, corps = scenario_annulation(monde)
    reponse = poster(navigateur, chemin, corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    commande_id = sortie["corrige"]["commande_id"]
    elements = lu(navigateur, f"/commandes/{commande_id}/annulations")["elements"]
    par_id = {e["id"]: e for e in elements}
    assert set(par_id) == {sortie["original"]["id"], sortie["corrige"]["id"]}
    original = par_id[sortie["original"]["id"]]
    corrigee = par_id[sortie["corrige"]["id"]]
    assert (original["remplacee_par_id"], original["remplacee_par_numero"]) == (
        sortie["corrige"]["operation_id"],
        sortie["corrige"]["numero"],
    )
    assert (corrigee["remplace_id"], corrigee["cause"]) == (
        sortie["original"]["operation_id"],
        "client",
    )
    assert [x["quantite"] for x in corrigee["lignes"]] == ["3.000"]


# Portes de la lecture des annulations (le balayage les éprouve aussi)


def test_la_lecture_des_annulations_demande_la_session(monde):
    cmd = commande(monde, (monde.riz, "10"))
    reponse = Navigateur().get(f"/api/commandes/{cmd.pk}/annulations")
    assert reponse.status_code == 401, reponse.content


def test_la_lecture_des_annulations_hors_du_perimetre_repond_comme_une_inconnue(monde):
    cmd = commande(monde, (monde.riz, "10"))
    autre = Site.objects.create(code="M2", nom="Magasin 2", nature="magasin")
    ailleurs = Utilisateur.objects.create_user("vendeur_m2")
    SiteAutorise.objects.create(utilisateur=ailleurs, site=autre)
    reponse = lire(connecte(ailleurs), f"/commandes/{cmd.pk}/annulations")
    assert reponse.status_code == 404, reponse.json()
    assert reponse.json()["detail"] == "Commande inconnue."
    inconnue = lire(connecte(ailleurs), f"/commandes/{cmd.pk + 1000}/annulations")
    assert (inconnue.status_code, inconnue.json()) == (404, reponse.json())


def test_la_lecture_des_annulations_se_fait_sans_droit_sur_le_site_lu(monde):
    """Comme la lecture des livraisons : la session et le périmètre, sans droit (T196)."""
    entree(monde, (monde.riz, "10"))
    cmd = commande(monde, (monde.riz, "10"))
    annulee = annulation(monde, cmd, (monde.riz, "10"))
    vendeur = Utilisateur.objects.create_user("vendeur_m1")
    SiteAutorise.objects.create(utilisateur=vendeur, site=monde.magasin)
    page = lu(connecte(vendeur), f"/commandes/{cmd.pk}/annulations")
    assert [e["id"] for e in page["elements"]] == [annulee.pk]


# Détail d'une opération : l'id de son document


def test_le_detail_d_un_retour_dit_l_id_du_retour(monde, navigateur, livree_avec_retour):
    livree, rendu = livree_avec_retour
    fiche = lu(navigateur, f"/operations/{rendu.operation_id}")
    assert (fiche["nature"], fiche["document_id"], fiche["commande_id"]) == (
        "retour",
        rendu.pk,
        livree.commande_id,
    )


def test_le_detail_d_une_annulation_dit_son_id_sa_commande_et_son_client(monde, navigateur):
    entree(monde, (monde.riz, "10"))
    cmd = commande(monde, (monde.riz, "10"))
    annulee = annulation(monde, cmd, (monde.riz, "10"))
    fiche = lu(navigateur, f"/operations/{annulee.operation_id}")
    assert (fiche["nature"], fiche["document_id"]) == ("annulation", annulee.pk)
    assert (fiche["commande_id"], fiche["commande_numero"], fiche["client_nom"]) == (
        cmd.pk,
        f"CMD-{cmd.pk}",
        "Awa Traoré",
    )
    assert fiche["lignes"] == []  # une annulation n'écrit aucun mouvement


def test_le_detail_d_une_livraison_dit_l_id_de_la_livraison(monde, navigateur):
    entree(monde, (monde.riz, "10"))
    livree = livraison(monde, commande(monde, (monde.riz, "10")), (monde.riz, "10"))
    fiche = lu(navigateur, f"/operations/{livree.operation_id}")
    assert (fiche["nature"], fiche["document_id"]) == ("livraison", livree.pk)


def test_le_detail_d_une_entree_n_a_pas_de_document(monde, navigateur):
    operation = entree(monde, (monde.riz, "10"))
    fiche = lu(navigateur, f"/operations/{operation.pk}")
    assert (fiche["nature"], fiche["document_id"], fiche["commande_id"]) == ("entree", None, None)


# De bout en bout : lire, puis remplacer avec ce que les lectures ont rendu


def test_une_livraison_et_ses_retours_se_remplacent_avec_ce_que_les_lectures_rendent(
    monde, navigateur, livree_avec_retour
):
    """L'écran part de l'opération ouverte (son id) ; tout le reste vient des lectures."""
    livree, _ = livree_avec_retour
    fiche = lu(navigateur, f"/operations/{livree.operation_id}")
    lue = livraisons_de(navigateur, fiche["commande_id"])[fiche["document_id"]]
    lignes = [
        {"article": x["article_id"], "quantite": x["livre"], "site": x["site_id"]}
        for x in lue["lignes"]
    ]
    for ligne_corrigee in lignes:
        if ligne_corrigee["article"] == monde.riz.pk:
            ligne_corrigee["quantite"] = "9"  # un sac de riz compté deux fois
    corps = {
        "motif": "Un sac compté deux fois",
        "date_reelle": lue["date_reelle"],
        "lignes": lignes,
        "retours": [
            {
                "retour": r["id"],
                "date_reelle": r["date_reelle"],
                "cause": r["cause"],
                "motif": r["motif"],
                "lignes": [
                    {"article": x["article_id"], "quantite": x["quantite"]} for x in r["lignes"]
                ],
            }
            for r in lue["retours"]
        ],
    }
    reponse = poster(navigateur, f"/livraisons/{fiche['document_id']}/remplacement", corps)
    assert reponse.status_code == 201, reponse.json()
    sortie = reponse.json()
    assert solde(monde.magasin, monde.riz) == D("13")  # 20 − 9 + 2 rendus
    relue = livraisons_de(navigateur, fiche["commande_id"])
    assert relue[lue["id"]]["remplacee_par_numero"] == sortie["corrige"]["numero"]
    (retour_corrige,) = relue[sortie["corrige"]["id"]]["retours"]
    assert (retour_corrige["remplace_id"], retour_corrige["cause"]) == (
        lue["retours"][0]["operation_id"],
        "client",
    )
    assert instant(retour_corrige["date_reelle"]) == instant(lue["retours"][0]["date_reelle"])
    assert [x["quantite"] for x in retour_corrige["lignes"]] == ["2.000"]


def test_une_annulation_se_remplace_avec_ce_que_les_lectures_rendent(monde, navigateur):
    entree(monde, (monde.riz, "20"))
    cmd = commande(monde, (monde.riz, "10"))
    livraison(monde, cmd, (monde.riz, "6"))
    annulee = annulation(monde, cmd, (monde.riz, "4"))
    fiche = lu(navigateur, f"/operations/{annulee.operation_id}")
    elements = lu(navigateur, f"/commandes/{fiche['commande_id']}/annulations")["elements"]
    (lue,) = [e for e in elements if e["id"] == fiche["document_id"]]
    corps = {
        "motif": "Le client a renoncé",
        "date_reelle": lue["date_reelle"],
        "cause": "client",
        "lignes": [
            {"article": x["article_id"], "quantite": "3", "site": x["site_id"]}
            for x in lue["lignes"]
        ],
    }
    reponse = poster(navigateur, f"/annulations/{fiche['document_id']}/remplacement", corps)
    assert reponse.status_code == 201, reponse.json()
    (ligne_lue,) = lu(navigateur, f"/commandes/{cmd.pk}")["lignes"]
    assert (ligne_lue["annule"], ligne_lue["reste"]) == ("3.000", "1.000")


# La date d'un retour corrigé est obligatoire (T923, décision par délégation du 2026-12-03)


@pytest.mark.parametrize("absente", ["sans le champ", "null"])
def test_un_retour_corrige_sans_date_est_refuse_sous_le_champ_et_rien_n_est_ecrit(
    monde, navigateur, livree_avec_retour, absente
):
    livree, rendu = livree_avec_retour
    corrige = corrige_de(rendu, ligne(monde.riz, "1"))
    if absente == "null":
        corrige["date_reelle"] = None
    else:
        del corrige["date_reelle"]
    avant = operations()
    reponse = poster(
        navigateur, f"/livraisons/{livree.pk}/remplacement", corps_livraison(monde, livree, corrige)
    )
    assert reponse.status_code == 422, reponse.json()
    assert reponse.json()["champs"] == {"date_reelle": "Ce champ est obligatoire."}
    assert operations() == avant


# Une quantité vide sur une ligne de la livraison corrigée se refuse sous sa ligne


@pytest.mark.parametrize("vide", ["", "   "])
def test_une_quantite_vide_d_une_livraison_corrigee_est_refusee_sous_sa_ligne(
    monde, navigateur, livree_avec_retour, vide
):
    livree, rendu = livree_avec_retour
    corps = corps_livraison(
        monde,
        livree,
        corrige_de(rendu, ligne(monde.riz, "1")),
        lignes=[ligne(monde.riz, "9"), ligne(monde.mil, vide)],
    )
    avant = operations()
    reponse = poster(navigateur, f"/livraisons/{livree.pk}/remplacement", corps)
    assert reponse.status_code == 422, reponse.json()
    assert "champs" not in reponse.json()
    (refusee,) = reponse.json()["lignes"]
    assert (refusee["rang"], refusee["article_id"]) == (2, monde.mil.pk)
    assert "retour" not in refusee
    assert operations() == avant
