"""I-1 : règles pures de l'import des articles (`metier/imports.py`), sans base."""

from metier.imports import ArticleLu, CodeConnu, ErreurDeLigne, examiner_articles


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
