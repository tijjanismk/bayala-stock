"""A-33 : plafond de lignes d'un bon PDF (porteur, 2026-12-05 : 5 000), sans base."""

import pytest

from metier.documents import MAX_LIGNES_PDF, MESSAGE_BON_TROP_LONG, controler_lignes_du_bon
from metier.erreurs import RefusMetier


def test_un_bon_de_5000_lignes_passe():
    assert MAX_LIGNES_PDF == 5_000
    controler_lignes_du_bon(5_000)


def test_un_bon_de_5001_lignes_est_refuse_avec_ce_qu_il_faut_faire():
    with pytest.raises(RefusMetier) as refus:
        controler_lignes_du_bon(5_001)

    assert refus.value.message == MESSAGE_BON_TROP_LONG
    assert "à l'écran" in MESSAGE_BON_TROP_LONG and "Excel" in MESSAGE_BON_TROP_LONG
