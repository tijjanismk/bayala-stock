"""Disponibilité : jamais sous zéro, à aucun point de la série (ADR 0004, T43)."""

from decimal import Decimal as D

import pytest

from metier.disponibilite import controler_retrait
from metier.erreurs import RefusMetier


def test_retrait_du_jour_qui_tient_dans_le_stock():
    controler_retrait(D("10"), [], D("10"))
    controler_retrait(D("10"), [], D("0.001"))


def test_retrait_du_jour_qui_depasse_le_stock_dit_le_manque():
    with pytest.raises(RefusMetier, match="disponible 4, manque 1,5") as refus:
        controler_retrait(D("4"), [], D("5.5"))
    assert refus.value.details == {
        "disponible": D("4"),
        "manque": D("1.5"),
        "present_suffit": False,
    }


def test_serie_qui_passe_sous_zero_au_milieu_alors_que_la_fin_est_positive():
    """Stock 5 le jour visé ; ensuite −4 puis +10 : fin à 11, creux à 1.

    Retirer 3 ce jour-là ferait passer le creux à −2, même si 11 − 3 = 8 resterait positif.
    """
    with pytest.raises(RefusMetier, match="manque 2") as refus:
        controler_retrait(D("5"), [D("-4"), D("10")], D("3"))
    assert refus.value.details["disponible"] == D("1")
    assert refus.value.details["present_suffit"] is True
    assert "pas à la date choisie" in refus.value.message


def test_serie_qui_touche_zero_sans_le_franchir_passe():
    controler_retrait(D("5"), [D("-4"), D("10")], D("1"))


def test_les_entrees_posterieures_ne_couvrent_pas_un_retrait_anterieur():
    """Rien le jour visé, une entrée le lendemain : le jour visé reste sans stock."""
    with pytest.raises(RefusMetier, match="disponible 0, manque 2") as refus:
        controler_retrait(D("0"), [D("50")], D("2"))
    assert refus.value.details["present_suffit"] is True


def test_une_entree_plus_tard_le_meme_jour_ne_couvre_pas_un_retrait_du_matin():
    """Stock 0 à 10 h, entrée de 10 à 15 h, retrait de 5 daté de 10 h : refusé.

    Le stock donné est celui de l'instant du retrait, pas celui de la fin de journée.
    """
    with pytest.raises(RefusMetier, match="disponible 0, manque 5") as refus:
        controler_retrait(D("0"), [D("10")], D("5"))
    assert refus.value.details["present_suffit"] is True


def test_quantites_a_trois_decimales_sans_erreur_d_arrondi():
    controler_retrait(D("0.3"), [D("-0.1"), D("-0.1")], D("0.1"))
    with pytest.raises(RefusMetier, match="manque 0,001"):
        controler_retrait(D("0.3"), [D("-0.1"), D("-0.1")], D("0.101"))


def test_la_serie_peut_etre_un_generateur():
    controler_retrait(D("3"), (q for q in [D("1"), D("-1")]), D("3"))


@pytest.mark.parametrize("retrait", [D("0"), D("-5"), D("-0.001")])
def test_retrait_nul_ou_negatif_refuse(retrait):
    with pytest.raises(RefusMetier, match="strictement positive"):
        controler_retrait(D("0"), [], retrait)


@pytest.mark.parametrize(
    ("stock", "mouvements", "retrait"),
    [
        (D("0.3"), [D("-0.1")], 0.1),
        (0.3, [D("-0.1")], D("0.1")),
        (D("0.3"), [-0.1, D("-0.1")], D("0.1")),
        (D("0.3"), [D("-0.1")], 1),
        (D("0.3"), [D("NaN")], D("0.1")),
    ],
)
def test_flottants_et_non_decimaux_refuses(stock, mouvements, retrait):
    with pytest.raises(RefusMetier, match="décimal exact"):
        controler_retrait(stock, mouvements, retrait)
