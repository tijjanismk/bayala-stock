"""M-22 (ADR 0023) : règles pures du magasin, de ses entrepôts et de son stock propre, sans
base."""

import pytest

from metier.erreurs import RefusMetier
from metier.referentiels import (
    controler_dernier_depot,
    controler_droit_de_reglage,
    controler_passage_a_non,
    controler_site_de_vente,
    controler_stock_propre,
    site_par_defaut,
)


def test_un_magasin_a_non_ne_recoit_ni_ne_sort_de_stock():
    with pytest.raises(RefusMetier, match="ne vend pas son propre stock") as refus:
        controler_stock_propre("MAG-001 — Marché", "magasin", False)
    assert "entrepôt" in refus.value.message
    assert "dépôt" not in refus.value.message  # le mot affiché est « entrepôt » (ADR 0023, D2)


@pytest.mark.parametrize(("nature", "reglage"), [("magasin", True), ("depot", None)])
def test_un_magasin_a_oui_et_un_entrepot_recoivent_du_stock(nature, reglage):
    controler_stock_propre("site", nature, reglage)
    controler_site_de_vente("site", nature, reglage)


def test_une_ligne_ne_porte_pas_un_magasin_a_non():
    with pytest.raises(RefusMetier, match="une ligne se prend dans l'un de ses entrepôts"):
        controler_site_de_vente("MAG-001 — Marché", "magasin", False)


def test_site_par_defaut_le_magasin_s_il_vend_son_stock():
    assert site_par_defaut(1, True, [2, 3]) == 1
    assert site_par_defaut(1, True, []) == 1


def test_site_par_defaut_le_seul_entrepot_d_un_magasin_a_non():
    assert site_par_defaut(1, False, [7]) == 7


@pytest.mark.parametrize("depots", [[], [2, 3]])
def test_site_par_defaut_refuse_sinon(depots):
    with pytest.raises(RefusMetier, match="Indiquez l'entrepôt"):
        site_par_defaut(1, False, depots)


def test_le_dernier_entrepot_reste():
    controler_dernier_depot("Marché", 1)
    with pytest.raises(RefusMetier, match="garde toujours un entrepôt"):
        controler_dernier_depot("Marché", 0)


def test_le_reglage_est_au_superutilisateur():
    controler_droit_de_reglage(True)
    with pytest.raises(RefusMetier) as refus:
        controler_droit_de_reglage(False)
    assert refus.value.details["droit"] == "superutilisateur"


@pytest.mark.parametrize(
    ("stock", "ligne", "depots", "motif"),
    [
        (True, False, 1, "a encore du stock"),
        (False, True, 1, "lignes de commande encore ouvertes"),
        (False, False, 0, "n'a aucun entrepôt"),
    ],
)
def test_passer_a_non_exige_un_magasin_vide_et_un_entrepot(stock, ligne, depots, motif):
    with pytest.raises(RefusMetier, match=motif):
        controler_passage_a_non(
            "Marché", stock_non_nul=stock, ligne_ouverte=ligne, depots_non_archives=depots
        )
    controler_passage_a_non(
        "Marché", stock_non_nul=False, ligne_ouverte=False, depots_non_archives=1
    )
