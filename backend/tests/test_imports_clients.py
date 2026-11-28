"""I-2 : import Excel des clients, sur le mécanisme d'I-1.

Critères de la tâche : les colonnes en trop sont signalées et jamais stockées ; un doublon
nom + téléphone est signalé, pas créé (T27, T370). Le reste vérifie que le mécanisme commun
(erreurs, aperçu sans écriture, empreinte, droit, gabarit) vaut aussi pour les clients.
"""

import hashlib
import uuid
from io import BytesIO

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client as Navigateur
from openpyxl import Workbook, load_workbook

from audit.models import JournalAudit
from comptes.models import Utilisateur
from imports import clients
from referentiels.models import Client

pytestmark = pytest.mark.django_db

DROIT = "referentiels.importer_referentiels"
APERCU = "/api/imports/clients/apercu"
IMPORT = "/api/imports/clients"


@pytest.fixture(autouse=True)
def dossier(settings, tmp_path):
    settings.DOSSIER_IMPORTS = tmp_path
    return tmp_path


def classeur(*lignes, en_tete=("nom", "téléphone", "quartier")) -> bytes:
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


def envoyer(navigateur, chemin, contenu, nom="clients.xlsx"):
    return navigateur.post(chemin, {"fichier": SimpleUploadedFile(nom, contenu)})


def clients_en_base():
    return list(
        Client.objects.order_by("nom", "telephone").values_list("nom", "telephone", "quartier")
    )


# Critère 1 : colonnes en trop


def test_les_colonnes_en_trop_sont_signalees_et_jamais_stockees(dossier):
    navigateur, _ = chef()
    contenu = classeur(
        ("Awa Traoré", "76123456", "Hamdallaye", "awa@exemple.ml", "Rue 12 porte 4", "SECRET-1"),
        en_tete=("nom", "téléphone", "quartier", "courriel", "Adresse", "Pièce d'identité"),
    )

    apercu = envoyer(navigateur, APERCU, contenu).json()
    reponse = envoyer(navigateur, IMPORT, contenu)

    assert apercu["colonnes_ignorees"] == ["courriel", "Adresse", "Pièce d'identité"]
    assert apercu["a_creer"] == [
        {"ligne": 2, "nom": "Awa Traoré", "telephone": "76123456", "quartier": "Hamdallaye"}
    ]
    assert "awa@exemple.ml" not in str(apercu) and "SECRET-1" not in str(apercu)
    assert reponse.status_code == 201
    assert clients_en_base() == [("Awa Traoré", "76123456", "Hamdallaye")]
    journal = JournalAudit.objects.get(table_suivie="referentiels_client")
    assert set(journal.apres) <= {"id", "code", "nom", "telephone", "quartier", "archive"}
    for valeur in ("awa@exemple.ml", "Rue 12 porte 4", "SECRET-1"):
        assert valeur not in str(journal.apres)
    # le fichier gardé est refait : les trois colonnes attendues, rien d'autre (T370)
    (garde,) = dossier.rglob("*.xlsx")
    assert garde.name == f"{hashlib.sha256(contenu).hexdigest()}.xlsx"
    lu = [list(r) for r in load_workbook(garde).worksheets[0].iter_rows(values_only=True)]
    assert lu == [["nom", "téléphone", "quartier"], ["Awa Traoré", "76123456", "Hamdallaye"]]


def test_une_colonne_en_trop_ne_cache_pas_une_colonne_attendue():
    navigateur, _ = chef()
    contenu = classeur(("Note", "Moussa"), en_tete=("Remarque", "NOM"))

    apercu = envoyer(navigateur, APERCU, contenu).json()

    assert apercu["colonnes_ignorees"] == ["Remarque"]
    assert apercu["a_creer"] == [{"ligne": 2, "nom": "Moussa", "telephone": "", "quartier": ""}]


# Critère 2 : doublon nom + téléphone


def test_un_doublon_deja_connu_est_signale_et_pas_cree():
    Client.objects.create(nom="Awa Traoré", telephone="76 12 34 56", quartier="Badalabougou")
    Client.objects.create(nom="Moussa Keïta", telephone="", archive=True)
    navigateur, _ = chef()
    contenu = classeur(
        ("awa  TRAORÉ", "76-12-34-56", "Hamdallaye"),  # même nom, même téléphone : doublon
        ("Moussa Keïta", None, None),  # même nom, sans téléphone, archivé : doublon
        ("Awa Traoré", "66123456", None),  # autre téléphone : un autre client
    )

    apercu = envoyer(navigateur, APERCU, contenu).json()
    reponse = envoyer(navigateur, IMPORT, contenu)

    assert apercu["doublons"] == [
        {"ligne": 2, "nom": "awa  TRAORÉ", "telephone": "76-12-34-56", "deja_ligne": None},
        {"ligne": 3, "nom": "Moussa Keïta", "telephone": "", "deja_ligne": None},
    ]
    assert [c["ligne"] for c in apercu["a_creer"]] == [4]
    assert reponse.json() == {"crees": 1, "doublons": 2, "fichier_conserve": True}
    assert clients_en_base() == [
        ("Awa Traoré", "66123456", ""),
        ("Awa Traoré", "76 12 34 56", "Badalabougou"),  # inchangé
        ("Moussa Keïta", "", ""),
    ]


def test_une_ligne_repetee_dans_le_fichier_est_signalee_et_creee_une_fois():
    navigateur, _ = chef()
    contenu = classeur(("Awa", "76123456", "A"), ("Awa", "76 12 34 56", "B"))

    apercu = envoyer(navigateur, APERCU, contenu).json()
    reponse = envoyer(navigateur, IMPORT, contenu)

    assert apercu["doublons"] == [
        {"ligne": 3, "nom": "Awa", "telephone": "76 12 34 56", "deja_ligne": 2}
    ]
    assert apercu["erreurs"] == []
    assert reponse.json() == {"crees": 1, "doublons": 1, "fichier_conserve": True}
    assert clients_en_base() == [("Awa", "76123456", "A")]


def test_un_fichier_de_doublons_seulement_est_refuse():
    Client.objects.create(nom="Awa", telephone="76123456")
    navigateur, _ = chef()

    reponse = envoyer(navigateur, IMPORT, classeur(("Awa", "76123456", None)))

    assert reponse.status_code == 422
    assert reponse.json()["detail"] == clients.MESSAGE_RIEN_A_CREER
    assert Client.objects.count() == 1


# Mécanisme commun


def test_un_fichier_avec_erreurs_n_ecrit_rien_et_donne_ligne_et_colonne(dossier):
    navigateur, _ = chef()
    contenu = classeur(("Awa", None, None), (None, "76", "Hamdallaye"), ("Bah", "7" * 31, None))

    apercu = envoyer(navigateur, APERCU, contenu).json()
    reponse = envoyer(navigateur, IMPORT, contenu)

    attendu = [
        {
            "ligne": 3,
            "colonne": "A",
            "champ": "nom",
            "message": "Cette case ne peut pas être vide.",
        },
        {
            "ligne": 4,
            "colonne": "B",
            "champ": "telephone",
            "message": "Cette case a 30 caractères au plus.",
        },
    ]
    assert apercu["erreurs"] == attendu
    assert reponse.status_code == 422
    assert reponse.json()["lignes"] == attendu
    assert not Client.objects.exists()
    assert not list(dossier.rglob("*.xlsx"))


def test_l_apercu_n_ecrit_rien_puis_la_validation_cree_les_clients_journalises(dossier):
    navigateur, auteur = chef()
    contenu = classeur(("Awa", 76123456, "Hamdallaye"), ("Bah", "00223 66 12 34 56", None))

    apercu = envoyer(navigateur, APERCU, contenu)

    assert apercu.status_code == 200
    assert apercu.json()["empreinte"] == hashlib.sha256(contenu).hexdigest()
    assert not Client.objects.exists() and not list(dossier.rglob("*.xlsx"))

    reponse = envoyer(navigateur, IMPORT, contenu)

    assert reponse.status_code == 201
    assert clients_en_base() == [
        ("Awa", "76123456", "Hamdallaye"),  # tapé en nombre : relu en texte
        ("Bah", "00223 66 12 34 56", ""),
    ]
    journal = JournalAudit.objects.filter(table_suivie="referentiels_client")
    assert {(j.action, j.auteur_id) for j in journal} == {("creation", auteur.pk)}
    assert journal.count() == 2
    assert list(dossier.rglob("*.xlsx"))[0].parent.name == "clients"


def test_le_meme_fichier_relance_n_importe_rien():
    navigateur, _ = chef()
    contenu = classeur(("Awa", "76123456", None))
    assert envoyer(navigateur, IMPORT, contenu).status_code == 201

    apercu = envoyer(navigateur, APERCU, contenu).json()
    reponse = envoyer(navigateur, IMPORT, contenu)

    assert apercu["deja_importe_le"] is not None
    assert reponse.status_code == 422
    assert reponse.json()["detail"].startswith("Ce fichier a déjà été importé le ")
    assert Client.objects.count() == 1


def test_un_fichier_qui_n_est_pas_un_xlsx_est_refuse():
    navigateur, _ = chef()

    reponse = envoyer(navigateur, IMPORT, b"nom;telephone\nAwa;76\n", nom="clients.csv")

    assert reponse.status_code == 422
    assert reponse.json()["detail"].startswith("Ce fichier n'est pas un classeur Excel (.xlsx)")


def test_la_colonne_nom_est_obligatoire():
    navigateur, _ = chef()

    reponse = envoyer(navigateur, APERCU, classeur(("76",), en_tete=("téléphone",)))

    assert reponse.status_code == 422
    assert reponse.json()["lignes"] == [
        {"ligne": 1, "colonne": "", "champ": "nom", "message": "La colonne « nom » manque."}
    ]


def test_le_gabarit_rempli_s_importe_et_garde_le_telephone_en_texte():
    navigateur, _ = chef()
    reponse = navigateur.get("/api/imports/clients/gabarit.xlsx")
    assert reponse.status_code == 200
    assert reponse["Content-Disposition"] == 'attachment; filename="gabarit_clients.xlsx"'

    livre = load_workbook(BytesIO(reponse.content))
    feuille = livre["Clients"]
    assert [c.value for c in feuille[1]] == ["nom", "téléphone", "quartier"]
    assert feuille.column_dimensions["B"].number_format == "@"
    feuille.append(["Awa", "0022376123456", "Hamdallaye"])
    tampon = BytesIO()
    livre.save(tampon)

    assert envoyer(navigateur, IMPORT, tampon.getvalue()).status_code == 201
    assert clients_en_base() == [("Awa", "0022376123456", "Hamdallaye")]


def test_le_gabarit_et_l_import_exigent_le_droit():
    navigateur = Navigateur()
    navigateur.force_login(Utilisateur.objects.create_user(username="sans_droit"))

    assert navigateur.get("/api/imports/clients/gabarit.xlsx").status_code == 403
    assert envoyer(navigateur, APERCU, classeur(("Awa", None, None))).status_code == 403
    assert envoyer(navigateur, IMPORT, classeur(("Awa", None, None))).status_code == 403
    assert not Client.objects.exists()
