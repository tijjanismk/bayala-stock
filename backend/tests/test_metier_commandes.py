"""Reste à livrer, reprise pour erreur et bornes des gestes (ADR 0008, H42, B12, T44)."""

from decimal import Decimal as D

import pytest

from metier.commandes import (
    controler_annulation,
    controler_livraison,
    controler_retour,
    reste_a_livrer,
)
from metier.erreurs import RefusMetier
from metier.referentiels import controler_utilisable


def test_reste_d_une_ligne_sans_geste():
    assert reste_a_livrer(D("10"), D("0"), D("0"), D("0")) == D("10")


def test_reste_apres_livraison_partielle_et_annulation():
    assert reste_a_livrer(D("10"), D("6"), D("0"), D("4")) == D("0")
    assert reste_a_livrer(D("10"), D("6"), D("0"), D("1.5")) == D("2.5")


def test_une_reprise_pour_erreur_rouvre_le_reste():
    """B12 : 10 saisis pour 8 remis ; la reprise de 2 corrige le stock et rouvre les 2 dus."""
    assert reste_a_livrer(D("10"), D("10"), D("0"), D("0")) == D("0")
    reste = reste_a_livrer(D("10"), D("10"), D("2"), D("0"))
    assert reste == D("2")
    controler_livraison(reste, D("2"))
    with pytest.raises(RefusMetier, match="reste à livrer"):
        controler_livraison(reste, D("2.001"))


def test_cumuls_incoherents_refuses():
    with pytest.raises(RefusMetier, match="dépassent le commandé"):
        reste_a_livrer(D("10"), D("8"), D("0"), D("3"))
    with pytest.raises(RefusMetier, match="repris pour erreur ne dépasse pas"):
        reste_a_livrer(D("10"), D("2"), D("3"), D("0"))
    with pytest.raises(RefusMetier, match="négatifs"):
        reste_a_livrer(D("10"), D("-1"), D("0"), D("0"))


def test_livraison_au_dela_du_reste_refusee():
    controler_livraison(D("3"), D("3"))
    with pytest.raises(RefusMetier, match=r"reste à livrer \(3\)") as refus:
        controler_livraison(D("3"), D("4"))
    assert refus.value.details == {"reste": D("3")}


def test_annulation_au_dela_du_reste_refusee():
    controler_annulation(D("3"), D("3"))
    with pytest.raises(RefusMetier, match="annulation dépasse"):
        controler_annulation(D("3"), D("3.5"))


def test_retours_des_deux_causes_ne_depassent_pas_le_livre():
    controler_retour(D("10"), D("7"), D("3"))
    with pytest.raises(RefusMetier, match=r"reste à rendre \(3\)"):
        controler_retour(D("10"), D("7"), D("3.001"))


def test_referentiel_archive_inutilisable():
    controler_utilisable(False, "Riz brisé 50 kg")
    with pytest.raises(RefusMetier, match="« Riz brisé 50 kg » est archivé"):
        controler_utilisable(True, "Riz brisé 50 kg")
