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
)


def test_une_ligne_complete_est_a_creer_et_l_unite_vide_vaut_piece():
    examen = examiner_articles([(2, "RIZ50", "Riz 50 kg", None), (3, "SEL", "Sel", "sac")], set())

    assert examen.a_creer == [
        ArticleLu(2, "RIZ50", "Riz 50 kg", "pièce"),
        ArticleLu(3, "SEL", "Sel", "sac"),
    ]
    assert examen.erreurs == [] and examen.deja_connus == []


def test_code_et_nom_vides_sont_deux_erreurs_de_la_meme_ligne():
    examen = examiner_articles([(4, None, None, None)], set())

    assert examen.erreurs == [
        ErreurDeLigne(4, "code", "Cette case ne peut pas être vide."),
        ErreurDeLigne(4, "nom", "Cette case ne peut pas être vide."),
    ]
    assert examen.a_creer == []


def test_les_longueurs_sont_celles_des_colonnes_de_l_article():
    examen = examiner_articles([(2, "C" * 31, "N" * 201, "U" * 21), (3, "C" * 30, "N", "U")], set())

    assert [(e.ligne, e.champ) for e in examen.erreurs] == [(2, "code"), (2, "nom"), (2, "unite")]
    assert [a.ligne for a in examen.a_creer] == [3]


def test_un_code_deux_fois_dans_le_fichier_est_une_erreur_qui_cite_la_premiere_ligne():
    examen = examiner_articles([(2, "RIZ", "Riz", None), (7, "RIZ", "Riz bis", None)], set())

    assert examen.erreurs == [ErreurDeLigne(7, "code", "Le code « RIZ » figure déjà ligne 2.")]


def test_un_code_connu_est_signale_et_ignore():
    examen = examiner_articles([(2, "RIZ", "Riz", None), (3, "SEL", "Sel", None)], {"RIZ"})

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
