"""Stock écrit après un mouvement : un constat, négatif ou non (ADR 0027, M-25).

Avant M-25, ce fichier éprouvait `controler_retrait`, qui refusait tout retrait faisant
passer le stock sous zéro à un moment de la série (ADR 0004, T43) : ces tests sont retirés
avec le refus.
"""

from decimal import Decimal as D

import pytest

from metier.disponibilite import stock_apres_mouvement
from metier.erreurs import RefusMetier
from metier.quantites import PLAFOND


def test_un_retrait_qui_tient_dans_le_stock_laisse_le_reste():
    assert stock_apres_mouvement(D("10"), D("-4")) == D("6")
    assert stock_apres_mouvement(D("10"), D("-10")) == D("0")


def test_un_retrait_au_dela_du_stock_passe_et_laisse_un_stock_negatif():
    assert stock_apres_mouvement(D("4"), D("-5.5")) == D("-1.5")
    assert stock_apres_mouvement(D("0"), D("-2")) == D("-2")


def test_un_retrait_sur_un_stock_deja_negatif_le_creuse():
    assert stock_apres_mouvement(D("-3"), D("-2")) == D("-5")


def test_une_entree_remonte_un_stock_negatif():
    assert stock_apres_mouvement(D("-3"), D("10")) == D("7")
    assert stock_apres_mouvement(D("-3"), D("1")) == D("-2")


def test_quantites_a_trois_decimales_sans_erreur_d_arrondi():
    assert stock_apres_mouvement(D("0.3"), D("-0.1")) == D("0.2")
    assert stock_apres_mouvement(D("0.1"), D("-0.101")) == D("-0.001")


def test_le_stock_atteint_les_bornes_de_la_colonne_sans_les_franchir():
    assert stock_apres_mouvement(PLAFOND - 1, D("1")) == PLAFOND
    assert stock_apres_mouvement(-PLAFOND + 1, D("-1")) == -PLAFOND


def test_une_entree_au_dela_du_plafond_est_refusee():
    with pytest.raises(RefusMetier, match="ne dépasse pas 999999999,999 : il est de 999999999"):
        stock_apres_mouvement(D("999999999"), D("1"))


def test_un_retrait_au_dela_du_plancher_est_refuse():
    with pytest.raises(
        RefusMetier, match="ne descend pas sous -999999999,999 : il est de -999999999"
    ):
        stock_apres_mouvement(D("-999999999"), D("-1"))


@pytest.mark.parametrize(
    ("solde", "quantite"),
    [
        (D("0.3"), -0.1),
        (0.3, D("-0.1")),
        (D("0.3"), -1),
        (3, D("-1")),
        (D("0.3"), D("NaN")),
        (D("Infinity"), D("-1")),
        (D("0.3"), True),
    ],
)
def test_flottants_et_non_decimaux_refuses(solde, quantite):
    with pytest.raises(RefusMetier, match="décimal exact"):
        stock_apres_mouvement(solde, quantite)
