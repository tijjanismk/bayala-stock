"""A-15 : numéro affiché des documents, règle pure (ADR 0018, T24), sans base."""

import pytest

from metier.erreurs import RefusMetier
from metier.numeros import (
    MESSAGE_NUMERO_INVALIDE,
    PREFIXES,
    cle_de_commande,
    numero_commande,
    numero_operation,
)
from stock.models import Nature

# La table de l'ADR 0018, point 3, recopiée ici exprès : le code doit la suivre.
TABLE_ADR = {
    Nature.LIVRAISON: "LIV",
    Nature.ANNULATION: "ANN",
    Nature.RETOUR: "RET",
    Nature.ENTREE: "ENT",
    Nature.CORRECTION: "COR",
    Nature.STOCK_INITIAL: "SIN",
    Nature.ENVOI: "ENV",
    Nature.RECEPTION: "REC",
    Nature.CONTRE_PASSATION: "CTR",  # ajouté par M-18 (ADR 0020, T471), absent de l'ADR 0018
    Nature.INVENTAIRE: "INV",  # ajouté par M-24 (ADR 0025, T871), absent de l'ADR 0018
}


def test_chaque_nature_d_operation_a_son_prefixe_et_rien_d_autre():
    assert set(PREFIXES) == set(Nature.values)


@pytest.mark.parametrize("nature", Nature.values)
def test_chaque_nature_rend_le_prefixe_de_l_adr(nature):
    assert numero_operation(nature, 1234) == f"{TABLE_ADR[nature]}-1234"


def test_les_prefixes_sont_trois_majuscules_distinctes_de_cmd():
    prefixes = list(PREFIXES.values()) + ["CMD"]
    assert len(set(prefixes)) == len(prefixes)
    assert all(len(p) == 3 and p.isascii() and p.isupper() for p in prefixes)


def test_la_commande_n_est_pas_une_operation():
    assert numero_commande(42) == "CMD-42"


def test_une_nature_inconnue_ne_s_invente_pas_de_prefixe():
    with pytest.raises(KeyError):
        numero_operation("inconnue", 1)


@pytest.mark.parametrize("texte", ["CMD-42", "42", "cmd-42", " CMD-42 ", "042"])
def test_le_numero_d_une_commande_se_lit_avec_ou_sans_prefixe(texte):
    assert cle_de_commande(texte) == 42


@pytest.mark.parametrize(
    "texte",
    ["LIV-42", "abc", "", "  ", "CMD-", "CMD--42", "-42", "CMD 42", "42.0", "٤٢", "1" * 19],
)
def test_un_autre_texte_est_refuse(texte):
    with pytest.raises(RefusMetier) as refus:
        cle_de_commande(texte)
    assert refus.value.message == MESSAGE_NUMERO_INVALIDE
