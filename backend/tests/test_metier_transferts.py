"""M-10 : règles pures de la réception d'un envoi (H33, H37, B8, T95), sans base."""

from decimal import Decimal as D

import pytest

from metier.erreurs import RefusMetier
from metier.referentiels import controler_archivable
from metier.transferts import controler_reception, lire_quantite_recue

ENVOYE = {1: D("10"), 2: D("4")}


@pytest.mark.parametrize("valeur", ["0", "0.0", "0.000", "000", 0, D("0"), D("0.000")])
def test_une_quantite_recue_peut_etre_nulle(valeur):
    assert lire_quantite_recue(valeur) == D("0")


@pytest.mark.parametrize("valeur", ["-1", -1, D("-0"), D("-2"), 0.0, False, "0,5", "1.0001"])
def test_une_quantite_recue_negative_flottante_ou_mal_ecrite_est_refusee(valeur):
    with pytest.raises(RefusMetier):
        lire_quantite_recue(valeur)


def test_une_quantite_recue_positive_est_lue_comme_les_autres():
    assert lire_quantite_recue("2.5") == D("2.500")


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
