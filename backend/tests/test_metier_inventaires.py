"""M-24 : règles pures de l'inventaire d'un site (ADR 0025), sans base."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest

from metier.erreurs import RefusMetier
from metier.inventaires import (
    A_RECOMPTER,
    A_VALIDER,
    CLOS,
    OUVERT,
    VALIDEE,
    a_recompter,
    controler_non_validee,
    controler_ouvert,
    ecart,
    etat_de_ligne,
)
from metier.numeros import PREFIXES, numero_inventaire, numero_operation

COMPTE = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
SAISI = COMPTE + timedelta(minutes=5)


def juger(**changes):
    valeurs = {
        "compte_le": COMPTE,
        "saisi_le": SAISI,
        "stock_lu": D("10"),
        "solde": D("10"),
        "dernier_mouvement_date": COMPTE - timedelta(hours=1),
        "derniere_saisie": COMPTE - timedelta(hours=1),
    }
    return a_recompter(**{**valeurs, **changes})


def test_un_inventaire_ouvert_se_change():
    controler_ouvert(OUVERT, "CPT-1")


def test_un_inventaire_clos_ne_change_plus():
    with pytest.raises(RefusMetier) as refus:
        controler_ouvert(CLOS, "CPT-4")
    assert refus.value.message == "L'inventaire CPT-4 est clos : il ne change plus."


def test_un_etat_inconnu_est_refuse():
    with pytest.raises(RefusMetier, match="inconnu"):
        controler_ouvert("perdu", "CPT-1")


def test_une_ligne_validee_ne_se_recompte_plus():
    controler_non_validee(False, "Riz")
    with pytest.raises(RefusMetier, match="validée, elle ne change plus"):
        controler_non_validee(True, "Riz")


def test_l_ecart_est_compte_moins_lu():
    assert ecart(D("7"), D("10")) == D("-3")
    assert ecart(D("10"), D("10")) == 0
    assert ecart(D("12.5"), D("10")) == D("2.5")


def test_rien_n_a_bouge_depuis_le_comptage():
    assert not juger()
    assert not juger(dernier_mouvement_date=None, derniere_saisie=None)
    assert not juger(dernier_mouvement_date=COMPTE)  # au même instant : pas « après »


def test_un_mouvement_date_apres_le_comptage_fait_recompter():
    assert juger(dernier_mouvement_date=COMPTE + timedelta(seconds=1))


def test_un_mouvement_saisi_apres_le_releve_fait_recompter():
    assert juger(derniere_saisie=SAISI + timedelta(seconds=1))


def test_un_mouvement_antidate_saisi_avant_le_releve_ne_fait_pas_recompter():
    """Compté sur papier à 9 h, saisi à 9 h 05 : une vente datée de 8 h et saisie à 9 h 02
    est dans le comptage comme dans le stock lu (T870)."""
    assert not juger(derniere_saisie=SAISI - timedelta(minutes=3))


def test_un_solde_qui_n_est_plus_le_stock_lu_fait_recompter():
    assert juger(solde=D("9"))


@pytest.mark.parametrize(
    ("validee", "recompter", "attendu"),
    [
        (True, True, VALIDEE),
        (True, False, VALIDEE),
        (False, True, A_RECOMPTER),
        (False, False, A_VALIDER),
    ],
)
def test_l_etat_d_une_ligne(validee, recompter, attendu):
    assert etat_de_ligne(validee, recompter) == attendu


def test_numeros_de_l_inventaire_et_de_ses_ecarts():
    assert numero_inventaire(3) == "CPT-3"
    assert numero_operation("inventaire", 42) == "INV-42"
    assert "CPT" not in PREFIXES.values()
