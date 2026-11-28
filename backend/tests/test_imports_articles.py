"""I-1 : import Excel des articles, lecture commune et conservation des fichiers.

Critères de la tâche : fichier avec erreurs (rien n'est écrit, ligne et colonne de chaque
erreur) ; aperçu puis validation (articles créés, journalisés) ; code connu signalé et
ignoré ; même fichier relancé (empreinte) ; fichier qui n'est pas un `.xlsx`.
"""

import hashlib
import uuid
from io import BytesIO

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client as Navigateur
from openpyxl import Workbook, load_workbook
from unites import unite

from audit.models import JournalAudit
from comptes.models import Utilisateur
from imports import articles, conservation
from imports.lecture import ColonneAttendue, en_texte, lire_feuille, lire_lignes, recevoir
from metier.erreurs import RefusMetier
from referentiels.models import Article

pytestmark = pytest.mark.django_db

DROIT = "referentiels.importer_referentiels"
APERCU = "/api/imports/articles/apercu"
IMPORT = "/api/imports/articles"


@pytest.fixture(autouse=True)
def dossier(settings, tmp_path):
    settings.DOSSIER_IMPORTS = tmp_path
    return tmp_path


def classeur(*lignes, en_tete=("code", "nom", "unité")) -> bytes:
    livre = Workbook()
    feuille = livre.active
    feuille.append(list(en_tete))
    for ligne in lignes:
        feuille.append(list(ligne))
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()


def chef():
    u = Utilisateur.objects.create_user(username=f"chef{uuid.uuid4().hex[:6]}")
    u.user_permissions.add(
        Permission.objects.get(content_type__app_label="referentiels", codename=DROIT.split(".")[1])
    )
    navigateur = Navigateur()
    navigateur.force_login(u)
    return navigateur, u


def envoyer(navigateur, chemin, contenu, nom="articles.xlsx"):
    return navigateur.post(chemin, {"fichier": SimpleUploadedFile(nom, contenu)})


def fichiers_gardes(dossier):
    return sorted(p.name for p in dossier.rglob("*") if p.is_file())


# Critère 1 : fichier avec erreurs


def test_un_fichier_avec_erreurs_n_ecrit_rien_et_donne_ligne_et_colonne(dossier):
    navigateur, _ = chef()
    contenu = classeur(
        ("RIZ", "Riz 50 kg", None),
        (None, None, None),  # ligne vide : ignorée, la numérotation suit Excel
        ("SEL", None, None),
        ("C" * 31, "Trop long", None),
        ("RIZ", "Riz encore", None),
    )

    apercu = envoyer(navigateur, APERCU, contenu).json()
    reponse = envoyer(navigateur, IMPORT, contenu)

    attendu = [
        {
            "ligne": 4,
            "colonne": "B",
            "champ": "nom",
            "message": "Cette case ne peut pas être vide.",
        },
        {
            "ligne": 5,
            "colonne": "A",
            "champ": "code",
            "message": "Cette case a 30 caractères au plus.",
        },
        {
            "ligne": 6,
            "colonne": "A",
            "champ": "code",
            "message": "Le code « RIZ » figure déjà ligne 2.",
        },
    ]
    assert apercu["erreurs"] == attendu
    assert reponse.status_code == 422
    assert reponse.json()["detail"] == "Le fichier contient des erreurs : rien n'est importé."
    assert reponse.json()["lignes"] == attendu
    assert not Article.objects.exists()
    assert fichiers_gardes(dossier) == []


def test_la_colonne_suit_la_place_de_l_en_tete_dans_le_fichier():
    navigateur, _ = chef()
    contenu = classeur(("Riz", "ART-12", "x"), en_tete=("nom", "Code", "Remarque"))

    apercu = envoyer(navigateur, APERCU, contenu).json()

    assert apercu["erreurs"] == [
        {
            "ligne": 2,
            "colonne": "B",
            "champ": "code",
            "message": "Un code de la forme ART-… est donné par le serveur : laissez la case vide.",
        }
    ]
    assert apercu["colonnes_ignorees"] == ["Remarque"]


def test_une_colonne_obligatoire_absente_est_refusee_avant_les_lignes():
    navigateur, _ = chef()

    reponse = envoyer(navigateur, APERCU, classeur(("RIZ",), en_tete=("code",)))

    assert reponse.status_code == 422
    assert reponse.json()["lignes"] == [
        {"ligne": 1, "colonne": "", "champ": "nom", "message": "La colonne « nom » manque."}
    ]


# Critère 2 : aperçu puis validation


def test_l_apercu_n_ecrit_rien_puis_la_validation_cree_les_articles_journalises(dossier):
    navigateur, auteur = chef()
    unite("bidon")
    contenu = classeur(("RIZ50", "Riz 50 kg", None), ("HUI5", "Huile 5 litres", "bidon"))

    apercu = envoyer(navigateur, APERCU, contenu)

    assert apercu.status_code == 200
    corps = apercu.json()
    assert corps["a_creer"] == [
        {"ligne": 2, "code": "RIZ50", "nom": "Riz 50 kg", "unite": "pièce"},
        {"ligne": 3, "code": "HUI5", "nom": "Huile 5 litres", "unite": "bidon"},
    ]
    assert corps["empreinte"] == hashlib.sha256(contenu).hexdigest()
    assert corps["deja_importe_le"] is None
    assert not Article.objects.exists() and fichiers_gardes(dossier) == []

    reponse = envoyer(navigateur, IMPORT, contenu)

    assert reponse.status_code == 201
    assert reponse.json() == {"crees": 2, "deja_connus": 0, "fichier_conserve": True}
    assert list(Article.objects.order_by("code").values_list("code", "nom", "unite")) == [
        ("HUI5", "Huile 5 litres", "bidon"),
        ("RIZ50", "Riz 50 kg", "pièce"),
    ]
    journal = JournalAudit.objects.filter(table_suivie="referentiels_article")
    assert sorted(j.apres["code"] for j in journal) == ["HUI5", "RIZ50"]
    assert {(j.action, j.auteur_id) for j in journal} == {("creation", auteur.pk)}


def test_un_code_tape_en_nombre_reste_le_code_ecrit():
    navigateur, _ = chef()

    envoyer(
        navigateur,
        IMPORT,
        classeur((1234, "Savon", None), (56.0, "Sucre", None), ("007", "Thé", None)),
    )

    assert sorted(Article.objects.values_list("code", flat=True)) == ["007", "1234", "56"]


# Critère 3 : code déjà connu


def test_un_code_deja_connu_est_signale_et_ignore_sans_toucher_l_article():
    Article.objects.create(code="RIZ50", nom="Riz d'origine", archive=True)
    navigateur, _ = chef()
    contenu = classeur(("RIZ50", "Riz renommé", None), ("SEL", "Sel", None))

    apercu = envoyer(navigateur, APERCU, contenu).json()
    reponse = envoyer(navigateur, IMPORT, contenu)

    assert apercu["deja_connus"] == [{"ligne": 2, "code": "RIZ50"}]
    assert [a["code"] for a in apercu["a_creer"]] == ["SEL"]
    assert reponse.json() == {"crees": 1, "deja_connus": 1, "fichier_conserve": True}
    riz = Article.objects.get(code="RIZ50")
    assert (riz.nom, riz.archive) == ("Riz d'origine", True)


def test_un_fichier_dont_tous_les_codes_sont_connus_est_refuse():
    Article.objects.create(code="RIZ50", nom="Riz")
    navigateur, _ = chef()

    reponse = envoyer(navigateur, IMPORT, classeur(("RIZ50", "Riz", None)))

    assert reponse.status_code == 422
    assert reponse.json()["detail"] == articles.MESSAGE_RIEN_A_CREER


# Critère 4 : le même fichier relancé


def test_le_meme_fichier_relance_n_importe_rien_et_dit_quand_il_l_a_ete(dossier):
    navigateur, _ = chef()
    contenu = classeur(("RIZ50", "Riz 50 kg", None))
    assert envoyer(navigateur, IMPORT, contenu).status_code == 201

    apercu = envoyer(navigateur, APERCU, contenu, nom="autre nom.xlsx").json()
    reponse = envoyer(navigateur, IMPORT, contenu, nom="autre nom.xlsx")

    empreinte = hashlib.sha256(contenu).hexdigest()
    assert fichiers_gardes(dossier) == [f"{empreinte}.xlsx"]
    assert (dossier / "articles" / f"{empreinte}.xlsx").read_bytes() == contenu
    assert apercu["deja_importe_le"] is not None
    assert reponse.status_code == 422
    # l'empreinte est jugée avant les codes : le message n'est pas « aucun article à créer »
    assert reponse.json()["detail"].startswith("Ce fichier a déjà été importé le ")
    assert Article.objects.count() == 1


def test_le_nom_envoye_n_est_jamais_un_chemin(dossier):
    navigateur, _ = chef()

    envoyer(navigateur, IMPORT, classeur(("SEL", "Sel", None)), nom="../../evil.xlsx")

    assert all(p.is_relative_to(dossier) for p in dossier.rglob("*"))
    assert [p.parent.name for p in dossier.rglob("*.xlsx")] == ["articles"]


def test_un_echec_d_ecriture_du_fichier_laisse_les_articles_crees(monkeypatch):
    def refuse(*_):
        raise OSError("disque plein")

    monkeypatch.setattr(conservation, "conserver", refuse)
    navigateur, _ = chef()

    reponse = envoyer(navigateur, IMPORT, classeur(("SEL", "Sel", None)))

    assert reponse.json() == {"crees": 1, "deja_connus": 0, "fichier_conserve": False}
    assert Article.objects.filter(code="SEL").exists()


def test_deux_validations_en_meme_temps_butent_sur_l_unicite_des_codes(monkeypatch):
    examiner = articles.examiner

    def examen_puis_concurrent(recu):
        examen = examiner(recu)
        Article.objects.create(code="SEL", nom="Créé par l'autre import")
        return examen

    monkeypatch.setattr(articles, "examiner", examen_puis_concurrent)
    navigateur, _ = chef()

    reponse = envoyer(navigateur, IMPORT, classeur(("RIZ", "Riz", None), ("SEL", "Sel", None)))

    assert reponse.status_code == 422
    assert reponse.json()["detail"] == articles.MESSAGE_CONCURRENCE
    assert list(Article.objects.values_list("code", flat=True)) == ["SEL"]


# Critère 5 : pas un .xlsx


@pytest.mark.parametrize(
    ("nom", "contenu"),
    [
        ("articles.csv", b"code;nom\nRIZ;Riz\n"),
        ("articles.xlsx", b"code;nom\nRIZ;Riz\n"),  # renommé : jugé sur le contenu
        ("articles.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 504),  # Excel 97
        ("vide.xlsx", b""),
    ],
)
def test_un_fichier_qui_n_est_pas_un_xlsx_est_refuse_avec_un_message(nom, contenu):
    navigateur, _ = chef()

    for chemin in (APERCU, IMPORT):
        reponse = envoyer(navigateur, chemin, contenu, nom=nom)
        assert reponse.status_code == 422
        assert reponse.json()["detail"].startswith("Ce fichier n'est pas un classeur Excel (.xlsx)")
    assert not Article.objects.exists()


def test_sans_fichier_la_route_repond_422():
    navigateur, _ = chef()

    assert navigateur.post(IMPORT, {}).status_code == 422


def test_un_fichier_trop_gros_est_refuse(monkeypatch):
    monkeypatch.setattr("imports.lecture.TAILLE_MAX", 100)
    navigateur, _ = chef()

    reponse = envoyer(navigateur, APERCU, classeur(("SEL", "Sel", None)))

    assert reponse.status_code == 422


def test_un_fichier_sans_ligne_sous_l_en_tete_est_refuse():
    navigateur, _ = chef()

    reponse = envoyer(navigateur, APERCU, classeur((None, None, None)))

    assert reponse.json()["detail"] == "Le fichier ne contient aucune ligne sous l'en-tête."


# Gabarit


def test_le_gabarit_rempli_s_importe_et_garde_le_code_en_texte():
    navigateur, _ = chef()
    reponse = navigateur.get("/api/imports/articles/gabarit.xlsx")
    assert reponse.status_code == 200
    assert reponse["Content-Disposition"] == 'attachment; filename="gabarit_articles.xlsx"'

    livre = load_workbook(BytesIO(reponse.content))
    feuille = livre["Articles"]
    assert [c.value for c in feuille[1]] == ["code", "nom", "unité"]
    assert feuille.column_dimensions["A"].number_format == "@"
    feuille.append(["007", "Thé vert", None])
    tampon = BytesIO()
    livre.save(tampon)

    assert envoyer(navigateur, IMPORT, tampon.getvalue()).status_code == 201
    assert Article.objects.get().code == "007"


def test_le_gabarit_et_l_import_exigent_le_droit():
    navigateur = Navigateur()
    navigateur.force_login(Utilisateur.objects.create_user(username="sans_droit"))

    assert navigateur.get("/api/imports/articles/gabarit.xlsx").status_code == 403
    assert envoyer(navigateur, IMPORT, classeur(("SEL", "Sel", None))).status_code == 403


# Lecture commune (réutilisée par I-2 et I-3)


class Envoi:
    def __init__(self, contenu, name="f.xlsx"):
        self.contenu, self.name = contenu, name

    def read(self, taille):
        return self.contenu[:taille]


def test_lire_lignes_rend_toutes_les_lignes_vides_comprises_avec_leur_numero_excel():
    contenu = classeur(
        ("A", " Riz ", None), (None, "  ", None), ("B", "Sel", 2.5), (None, None, None)
    )
    colonnes = (
        ColonneAttendue("code", "Code"),
        ColonneAttendue("nom", "NOM"),
        ColonneAttendue("unite", "unite", obligatoire=False),
    )

    lecture = lire_lignes(lire_feuille(recevoir(Envoi(contenu))), colonnes)

    assert [(ligne.numero, ligne.valeurs, ligne.vide) for ligne in lecture.lignes] == [
        (2, {"code": "A", "nom": "Riz", "unite": None}, False),
        (3, {"code": None, "nom": None, "unite": None}, True),
        (4, {"code": "B", "nom": "Sel", "unite": 2.5}, False),
    ]
    assert lecture.lettres == {"code": "A", "nom": "B", "unite": "C"}


def test_une_colonne_en_double_est_refusee():
    contenu = classeur(("A", "B"), en_tete=("code", "Code", "nom"))

    with pytest.raises(RefusMetier) as refus:
        lire_lignes(lire_feuille(recevoir(Envoi(contenu))), articles.COLONNES)

    assert refus.value.details["lignes"][0]["colonne"] == "B"


def test_en_texte():
    assert [en_texte(v) for v in (None, 12, 12.0, 12.5, " a ", True)] == [
        None,
        "12",
        "12",
        "12.5",
        "a",
        "VRAI",
    ]
