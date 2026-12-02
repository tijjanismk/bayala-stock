"""M-23 : règles pures d'un déplacement (ADR 0024), sans base."""

import pytest

from metier.deplacements import (
    BROUILLON,
    MOTIF_MAX,
    REJETE,
    VALIDE,
    controler_brouillon,
    controler_sites,
    lire_motif_de_rejet,
)
from metier.erreurs import RefusMetier
from metier.numeros import numero_deplacement


def test_un_brouillon_se_change():
    controler_brouillon(BROUILLON, "DPL-1")


@pytest.mark.parametrize(("etat", "mot"), [(VALIDE, "validé"), (REJETE, "rejeté")])
def test_un_deplacement_valide_ou_rejete_ne_change_plus(etat, mot):
    with pytest.raises(RefusMetier) as refus:
        controler_brouillon(etat, "DPL-4")
    assert refus.value.message == f"Le déplacement DPL-4 est {mot} : il ne change plus."


def test_un_etat_inconnu_est_refuse():
    with pytest.raises(RefusMetier, match="inconnu"):
        controler_brouillon("en_transit", "DPL-4")


def test_origine_et_destination_sont_deux_sites():
    controler_sites(1, 2)
    with pytest.raises(RefusMetier) as refus:
        controler_sites(3, 3)
    assert list(refus.value.details["champs"]) == ["destination"]


def test_le_motif_d_un_rejet_est_lu_sans_espaces():
    assert lire_motif_de_rejet("  doublon du DPL-3  ") == "doublon du DPL-3"


@pytest.mark.parametrize("motif", ["", "   ", None, 12, "a" * (MOTIF_MAX + 1), "nul\x00", "\ud800"])
def test_un_rejet_sans_motif_valide_est_refuse(motif):
    with pytest.raises(RefusMetier) as refus:
        lire_motif_de_rejet(motif)
    assert list(refus.value.details["champs"]) == ["motif"]


def test_le_numero_d_un_deplacement():
    assert numero_deplacement(7) == "DPL-7"
