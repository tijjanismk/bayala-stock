"""Quantités : décimal exact, deux décimales au plus (ADR 0017), strictement positif, plafonné
(H15, T42) ; rendues à trois décimales, comme la colonne."""

from decimal import Decimal

import pytest

from metier.erreurs import RefusMetier
from metier.quantites import (
    afficher_quantite,
    exiger_signee,
    lire_quantite,
    lire_quantite_ou_zero,
    lire_quantite_signee,
)


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        ("1", Decimal("1.000")),
        ("0.5", Decimal("0.500")),
        ("12.12", Decimal("12.120")),
        ("12.500", Decimal("12.500")),  # trois chiffres écrits, deux décimales de valeur (T415)
        ("0.01", Decimal("0.010")),
        ("999999999.99", Decimal("999999999.990")),
        (Decimal("1.250"), Decimal("1.250")),
        (Decimal("2.5"), Decimal("2.500")),
        (7, Decimal("7.000")),
    ],
)
def test_quantites_acceptees(valeur, attendu):
    resultat = lire_quantite(valeur)
    assert resultat == attendu
    assert resultat.as_tuple().exponent == -3


@pytest.mark.parametrize(
    "valeur",
    [
        "0",
        "0.000",
        Decimal("-1"),
        Decimal("0"),
        0,
        -3,
    ],
)
def test_zero_et_negatif_refuses(valeur):
    with pytest.raises(RefusMetier, match="strictement positive"):
        lire_quantite(valeur)


@pytest.mark.parametrize(
    "valeur",
    [
        "12.125",
        "0.001",
        "999999999.999",
        Decimal("1.005"),
        "1.2345",
        "1.5000",
        Decimal("1.2345"),
        Decimal("1.5000"),
    ],
)
def test_trois_decimales_et_plus_refusees(valeur):
    with pytest.raises(RefusMetier, match="deux décimales au plus"):
        lire_quantite(valeur)


@pytest.mark.parametrize("valeur", [1.5, 2.0, True, False])
def test_flottant_et_booleen_refuses(valeur):
    with pytest.raises(RefusMetier, match="flottant"):
        lire_quantite(valeur)


@pytest.mark.parametrize(
    "valeur",
    ["-1", "1,5", "1e3", "NaN", "Infinity", "+1", " 1", "1 ", "", ".5", "5.", "1_000", "١"],
)
def test_ecritures_refusees(valeur):
    with pytest.raises(RefusMetier, match="chiffres et un point"):
        lire_quantite(valeur)


@pytest.mark.parametrize("valeur", [Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")])
def test_decimal_non_fini_refuse(valeur):
    with pytest.raises(RefusMetier, match="fini"):
        lire_quantite(valeur)


@pytest.mark.parametrize("valeur", ["1000000000", "1000000000.000", 10**9, Decimal("1e9")])
def test_plafond_de_numeric_12_3(valeur):
    with pytest.raises(RefusMetier, match="ne dépasse pas 999999999,999"):
        lire_quantite(valeur)


@pytest.mark.parametrize("valeur", [None, [1], {"q": 1}, b"1"])
def test_autres_types_refuses(valeur):
    with pytest.raises(RefusMetier):
        lire_quantite(valeur)


@pytest.mark.parametrize(
    ("quantite", "texte"),
    [(Decimal("12.500"), "12,5"), (Decimal("3.000"), "3"), (Decimal("0.125"), "0,125")],
)
def test_affichage_a_la_francaise(quantite, texte):
    assert afficher_quantite(quantite) == texte


@pytest.mark.parametrize("valeur", ["5", "-5", "0.01", "-999999999.99", "1.000", "-2.250"])
def test_quantite_signee_acceptee(valeur):
    assert exiger_signee(Decimal(valeur), "quantité") == Decimal(valeur)


@pytest.mark.parametrize(
    ("valeur", "motif"),
    [
        (Decimal("0"), "jamais nulle"),
        (Decimal("1.0005"), "deux décimales"),
        (Decimal("-0.0004"), "deux décimales"),
        (Decimal("0.001"), "deux décimales"),
        (Decimal("-10.125"), "deux décimales"),
        (Decimal("1." + "0" * 40 + "1"), "deux décimales"),  # au-delà de la précision
        (Decimal("1E+12"), "valeur absolue"),
        (Decimal("-1000000000"), "valeur absolue"),
        (1.5, "décimal exact"),
        (3, "décimal exact"),
    ],
)
def test_quantite_signee_refusee(valeur, motif):
    with pytest.raises(RefusMetier, match=motif):
        exiger_signee(valeur, "quantité")


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        ("-3", Decimal("-3.000")),
        ("2.5", Decimal("2.500")),
        ("-0.01", Decimal("-0.010")),
        (Decimal("-1.25"), Decimal("-1.250")),
        (-4, Decimal("-4.000")),
        (4, Decimal("4.000")),
    ],
)
def test_quantite_signee_lue(valeur, attendu):
    resultat = lire_quantite_signee(valeur)
    assert resultat == attendu
    assert resultat.as_tuple().exponent == -3


@pytest.mark.parametrize(
    ("valeur", "motif"),
    [
        ("-0", "jamais nulle"),
        ("0", "jamais nulle"),
        ("0.000", "jamais nulle"),
        (0, "jamais nulle"),
        (Decimal("-0"), "jamais nulle"),
        ("--1", "chiffres et un point"),
        ("-", "chiffres et un point"),
        ("- 1", "chiffres et un point"),
        ("-1.0005", "chiffres et un point"),
        ("-1e3", "chiffres et un point"),
        (Decimal("-1.0005"), "deux décimales"),
        (Decimal("-1.005"), "deux décimales"),
        ("-1.005", "deux décimales"),
        (-1.5, "flottant"),
        (True, "flottant"),
        (Decimal("-NaN"), "nombre fini"),
        (Decimal("-sNaN"), "nombre fini"),
        (Decimal("-Infinity"), "nombre fini"),
        ("-1000000000", "ne dépasse pas"),
    ],
)
def test_quantite_signee_illisible_refusee(valeur, motif):
    with pytest.raises(RefusMetier, match=motif):
        lire_quantite_signee(valeur)


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        ("0", Decimal("0.000")),
        ("000", Decimal("0.000")),
        ("0.000", Decimal("0.000")),
        (0, Decimal("0.000")),
        (Decimal("0.00"), Decimal("0.000")),
        (Decimal("0E+2"), Decimal("0.000")),
        ("2.5", Decimal("2.500")),
        (7, Decimal("7.000")),
    ],
)
def test_quantite_ou_zero_acceptee(valeur, attendu):
    resultat = lire_quantite_ou_zero(valeur)
    assert resultat == attendu and resultat.as_tuple().exponent == -3


@pytest.mark.parametrize(
    "valeur",
    [False, 0.0, "0.0000", "-0", Decimal("-0"), Decimal("0E-5"), "", " 0", "-1", -1,
     Decimal("NaN"), "1000000000", None],
)  # fmt: skip
def test_quantite_ou_zero_refusee(valeur):
    with pytest.raises(RefusMetier):
        lire_quantite_ou_zero(valeur)
