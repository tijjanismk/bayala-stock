"""I-1 : règles pures de l'import des articles (`metier/imports.py`), sans base."""

from metier.imports import (
    ArticleLu,
    ClientLu,
    CodeConnu,
    DoublonClient,
    ErreurDeLigne,
    cle_de_client,
    examiner_articles,
    examiner_clients,
    examiner_stock_initial,
)

UNITES = ("pièce", "carton", "sac", "U")  # noms des unités non archivées


def test_une_ligne_complete_est_a_creer_et_l_unite_vide_vaut_piece():
    examen = examiner_articles(
        [(2, "RIZ50", "Riz 50 kg", None), (3, "SEL", "Sel", "sac")], set(), UNITES
    )

    assert examen.a_creer == [
        ArticleLu(2, "RIZ50", "Riz 50 kg", "pièce"),
        ArticleLu(3, "SEL", "Sel", "sac"),
    ]
    assert examen.erreurs == [] and examen.deja_connus == []


def test_un_nom_vide_est_une_erreur_un_code_vide_est_permis():
    examen = examiner_articles([(4, None, None, None), (5, None, "Riz", None)], set(), UNITES)

    assert examen.erreurs == [ErreurDeLigne(4, "nom", "Cette case ne peut pas être vide.")]
    assert examen.a_creer == [ArticleLu(5, "", "Riz", "pièce")]  # code généré à l'enregistrement


def test_plusieurs_codes_vides_ne_sont_pas_des_doublons():
    examen = examiner_articles([(2, None, "Riz", None), (3, None, "Mil", None)], set(), UNITES)

    assert examen.erreurs == [] and len(examen.a_creer) == 2


def test_un_code_de_la_forme_art_chiffres_est_refuse_sans_egard_a_la_casse():
    examen = examiner_articles(
        [(2, "ART-12", "Riz", None), (3, "art-00042", "Mil", None), (4, "ART-X1", "Sel", None)],
        set(),
        UNITES,
    )

    assert [(e.ligne, e.champ) for e in examen.erreurs] == [(2, "code"), (3, "code")]
    assert "donné par le serveur" in examen.erreurs[0].message
    assert [a.code for a in examen.a_creer] == ["ART-X1"]


def test_l_unite_se_lit_sans_casse_ni_espaces_et_prend_le_nom_en_base():
    examen = examiner_articles([(2, "A", "Riz", " Carton "), (3, "B", "Mil", "SAC")], set(), UNITES)

    assert [a.unite for a in examen.a_creer] == ["carton", "sac"]


def test_une_unite_inconnue_ou_archivee_est_une_erreur_de_la_ligne():
    examen = examiner_articles(
        [(2, "A", "Riz", "rouleau"), (3, "B", "Mil", None)], set(), ("carton",)
    )

    assert [(e.ligne, e.champ) for e in examen.erreurs] == [(2, "unite"), (3, "unite")]
    assert "« rouleau »" in examen.erreurs[0].message
    assert "« pièce »" in examen.erreurs[1].message  # « pièce » archivée : la case vide aussi


def test_les_longueurs_sont_celles_des_colonnes_de_l_article():
    examen = examiner_articles(
        [(2, "C" * 31, "N" * 201, "U" * 21), (3, "C" * 30, "N", "U")], set(), UNITES
    )

    assert [(e.ligne, e.champ) for e in examen.erreurs] == [(2, "code"), (2, "nom"), (2, "unite")]
    assert [a.ligne for a in examen.a_creer] == [3]


def test_un_code_deux_fois_dans_le_fichier_est_une_erreur_qui_cite_la_premiere_ligne():
    examen = examiner_articles(
        [(2, "RIZ", "Riz", None), (7, "RIZ", "Riz bis", None)], set(), UNITES
    )

    assert examen.erreurs == [ErreurDeLigne(7, "code", "Le code « RIZ » figure déjà ligne 2.")]


def test_un_code_connu_est_signale_et_ignore():
    examen = examiner_articles([(2, "RIZ", "Riz", None), (3, "SEL", "Sel", None)], {"RIZ"}, UNITES)

    assert examen.deja_connus == [CodeConnu(2, "RIZ")]
    assert [a.code for a in examen.a_creer] == ["SEL"]


# I-2 : clients


def test_un_client_sans_telephone_ni_quartier_est_a_creer():
    examen = examiner_clients([(2, "Awa Traoré", None, None)], set())

    assert examen.a_creer == [ClientLu(2, "Awa Traoré", "", "")]
    assert examen.doublons == [] and examen.erreurs == []


def test_le_nom_est_obligatoire_et_les_longueurs_sont_celles_du_client():
    examen = examiner_clients(
        [(2, None, "76", None), (3, "N" * 201, "7" * 31, "Q" * 101), (4, "N" * 200, "7" * 30, "Q")],
        set(),
    )

    assert [(e.ligne, e.champ) for e in examen.erreurs] == [
        (2, "nom"),
        (3, "nom"),
        (3, "telephone"),
        (3, "quartier"),
    ]
    assert [c.ligne for c in examen.a_creer] == [4]


def test_un_doublon_deja_connu_est_signale_et_pas_cree():
    connues = {cle_de_client("Awa Traoré", "76 12 34 56")}

    examen = examiner_clients(
        [(2, "  AWA   traoré ", "76-12-34-56", "Hamdallaye"), (3, "Awa Traoré", "66123456", None)],
        connues,
    )

    assert examen.doublons == [DoublonClient(2, "  AWA   traoré ", "76-12-34-56", None)]
    assert [c.ligne for c in examen.a_creer] == [3]


def test_une_ligne_repetee_dans_le_fichier_est_un_doublon_qui_ne_bloque_pas():
    examen = examiner_clients(
        [(2, "Awa", "76123456", "A"), (3, "awa", "76 12 34 56", "B"), (4, "Moussa", None, None)],
        set(),
    )

    assert examen.doublons == [DoublonClient(3, "awa", "76 12 34 56", 2)]
    assert [c.ligne for c in examen.a_creer] == [2, 4]
    assert examen.erreurs == []


def test_le_meme_nom_sans_telephone_est_un_doublon_mais_pas_avec_un_autre_telephone():
    connues = {cle_de_client("Awa", "")}

    examen = examiner_clients([(2, "Awa", None, None), (3, "Awa", "76", None)], connues)

    assert [d.ligne for d in examen.doublons] == [2]
    assert [c.ligne for c in examen.a_creer] == [3]


def test_cle_de_client_garde_l_indicatif():
    # limite connue (T370) : « 00223 76… » et « 76… » ne sont pas le même téléphone
    assert cle_de_client("Awa", "+223 76 12") == ("awa", "2237612")
    assert cle_de_client("Awa", "+223 76 12") != cle_de_client("Awa", "76 12")


# I-3 : quantités d'une case et examen du stock initial


def test_une_case_de_quantite_se_lit_sur_sa_valeur_brute():
    from decimal import Decimal as D

    from metier.imports import quantite_de_case

    assert quantite_de_case(None) is None
    assert quantite_de_case(12) == D("12.000")
    assert quantite_de_case("2.5") == D("2.500")
    assert quantite_de_case(0) == D("0.000")
    assert quantite_de_case(12.5) == D("12.500")
    assert quantite_de_case(0.1 + 0.2) == D("0.300")  # bruit de flottant (T376)
    assert quantite_de_case(12.299999999999999) == D("12.300")
    assert quantite_de_case(1.25) == D("1.250")
    assert quantite_de_case(0.1 * 3) == D("0.300")  # 0.30000000000000004 arrondi à deux décimales
    assert quantite_de_case(-0.0) == D("0.000")


def test_une_case_de_quantite_fautive_est_refusee():
    import pytest

    from metier.erreurs import RefusMetier
    from metier.imports import MESSAGE_DECIMALES, MESSAGE_VIRGULE, quantite_de_case

    for valeur, message in (
        (1.2345, MESSAGE_DECIMALES),
        (1.234, MESSAGE_DECIMALES),  # deux décimales au plus (ADR 0017)
        (1.005, MESSAGE_DECIMALES),
        ("12,5", MESSAGE_VIRGULE),
        (float("inf"), "Une quantité doit être un nombre fini."),
        (-3, "Une quantité doit être strictement positive."),
        (1e30, "Une quantité ne dépasse pas 999999999,999."),
    ):
        with pytest.raises(RefusMetier) as refus:
            quantite_de_case(valeur)
        assert refus.value.message == message
    for valeur in ("abc", True, "1.2345", "1.234"):
        with pytest.raises(RefusMetier):
            quantite_de_case(valeur)


def test_l_examen_du_stock_initial_compte_les_cases_vides_a_part():
    from decimal import Decimal as D

    from metier.imports import ControleStockInitial, QuantiteLue, examiner_stock_initial

    examen = examiner_stock_initial(
        [(2, "RIZ", 10), (3, "MIL", None), (4, "SEL", 0), (5, "HUILE", "1.5")],
        {"RIZ", "MIL", "SEL", "HUILE"},
    )

    assert examen.erreurs == []
    assert examen.lignes[1] == QuantiteLue(3, "MIL", D("0.000"), True)
    assert examen.controle == ControleStockInitial(4, 2, 1, 1, D("11.500"))


def test_l_examen_du_stock_initial_liste_toutes_les_erreurs_avec_leur_ligne():
    examen = examiner_stock_initial(
        [(2, "RIZ", 1), (3, "RIZ", 2), (4, None, 1), (5, "X", "a"), (6, "MIL", 1.0001)],
        {"RIZ", "MIL"},
    )

    assert [(e.ligne, e.champ) for e in examen.erreurs] == [
        (3, "code"),
        (4, "code"),
        (5, "code"),
        (5, "quantite"),
        (6, "quantite"),
    ]
    assert [q.ligne for q in examen.lignes] == [2]
