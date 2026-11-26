"""M-10 : règles pures de la réception d'un envoi (H33, H37, B8, T95), sans base.

La lecture du zéro reçu est celle de M-5 (`lire_quantite_ou_zero`), testée avec elle.
"""

from decimal import Decimal as D

import pytest

from metier.erreurs import RefusMetier
from metier.referentiels import controler_archivable
from metier.transferts import controler_reception, controler_site_de_reception

ENVOYE = {1: D("10"), 2: D("4")}


def test_une_reception_complete_n_a_pas_d_ecart():
    assert controler_reception(ENVOYE, [(1, D("10")), (2, D("4"))], "") == {}


def test_l_ecart_de_chaque_article_est_rendu_quand_il_y_a_un_motif():
    ecarts = controler_reception(ENVOYE, [(1, D("7.5")), (2, D("0"))], "sacs déchirés")
    assert ecarts == {1: D("2.5"), 2: D("4")}


@pytest.mark.parametrize("motif", ["", "   "])
def test_un_ecart_sans_motif_est_refuse(motif):
    with pytest.raises(RefusMetier, match="porte un motif"):
        controler_reception(ENVOYE, [(1, D("9")), (2, D("4"))], motif)


def test_un_recu_superieur_a_l_envoye_est_refuse_avec_son_rang():
    with pytest.raises(RefusMetier) as refus:
        controler_reception(ENVOYE, [(1, D("10")), (2, D("5"))], "motif")
    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 2 and ligne["article_id"] == 2
    assert "dépasse l'envoyé" in ligne["message"]


def test_un_article_absent_de_l_envoi_est_refuse():
    with pytest.raises(RefusMetier) as refus:
        controler_reception(ENVOYE, [(1, D("10")), (2, D("4")), (3, D("1"))], "")
    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 3 and "pas dans l'envoi" in ligne["message"]


def test_un_article_de_l_envoi_omis_est_refuse():
    with pytest.raises(RefusMetier, match="chaque article de l'envoi") as refus:
        controler_reception(ENVOYE, [(1, D("10"))], "perdu")
    assert refus.value.details["omis"] == [2]


def test_un_site_qui_a_un_envoi_non_recu_ne_s_archive_pas():
    controler_archivable("M1", solde_non_nul=False, en_transit=False, transit_sortant=False)
    with pytest.raises(RefusMetier, match="pas encore reçue"):
        controler_archivable("M1", solde_non_nul=False, en_transit=False, transit_sortant=True)


# Retour à l'expéditeur (H60)


@pytest.mark.parametrize("motif", ["", "   "])
def test_un_retour_sans_motif_est_refuse_meme_sans_ecart(motif):
    with pytest.raises(RefusMetier, match="retour à l'expéditeur porte un motif"):
        controler_reception(ENVOYE, [(1, D("10")), (2, D("4"))], motif, retour=True)


def test_un_retour_sans_ecart_avec_motif_passe_sans_le_droit_de_corriger():
    recu = [(1, D("10")), (2, D("4"))]
    assert controler_reception(ENVOYE, recu, "refusé", retour=True) == {}


def test_un_retour_avec_ecart_exige_le_droit_de_corriger():
    recu = [(1, D("9")), (2, D("4"))]
    with pytest.raises(RefusMetier, match="corriger le stock") as refus:
        controler_reception(ENVOYE, recu, "un sac volé", retour=True)
    assert refus.value.details["ecarts"] == {1: "1"}

    ecarts = controler_reception(ENVOYE, recu, "un sac volé", retour=True, peut_corriger=True)
    assert ecarts == {1: D("1")}


def test_la_destination_n_a_pas_besoin_du_droit_de_corriger_pour_un_ecart():
    recu = [(1, D("9")), (2, D("4"))]
    assert controler_reception(ENVOYE, recu, "un sac volé") == {1: D("1")}


# A-4 : drapeau « retour à l'expéditeur » contrôlé contre le site (T198)


@pytest.mark.parametrize(("site", "retour"), [(2, False), (1, True)])
def test_le_drapeau_et_le_site_disent_le_meme_geste(site, retour):
    controler_site_de_reception(site, 1, 2, retour_expediteur=retour)


@pytest.mark.parametrize(
    ("site", "retour", "message"),
    [
        (1, False, "retour à l'expéditeur"),
        (2, True, "site d'origine"),
        (3, False, "ni l'origine ni la destination"),
        (3, True, "ni l'origine ni la destination"),
    ],
)
def test_un_drapeau_contraire_au_site_est_refuse(site, retour, message):
    with pytest.raises(RefusMetier, match=message):
        controler_site_de_reception(site, 1, 2, retour_expediteur=retour)
