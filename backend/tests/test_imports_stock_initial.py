"""I-3 : import du stock initial d'un site (H10, H34, H53, H61, T92, T375, T376).

Critères de la tâche : article inconnu listé, rien n'est écrit ; quantité invalide refusée
avec sa ligne ; site qui a déjà une opération refusé ; aperçu et rapport de contrôle
(nombre d'articles, total des quantités, comparés au fichier) ; case de quantité vide =
zéro, comptée à part ; fichier déjà importé pour un autre site refusé.
"""

import uuid
from decimal import Decimal as D
from io import BytesIO

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client as Navigateur
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from unites import unite

from comptes.models import SiteAutorise, Utilisateur
from imports import stock_initial
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation

pytestmark = pytest.mark.django_db

ERREURS = "Le fichier contient des erreurs : rien n'est importé."


@pytest.fixture(autouse=True)
def dossier(settings, tmp_path):
    settings.DOSSIER_IMPORTS = tmp_path
    return tmp_path


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


@pytest.fixture
def depot(magasin):
    return Site.objects.create(
        code="D1", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=magasin
    )


@pytest.fixture(autouse=True)
def articles():
    return [
        Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac")),
        Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac")),
        Article.objects.create(code="007", nom="Huile 20 l", unite_id=unite("bidon")),
    ]


def classeur(*lignes, en_tete=("code", "quantité")) -> bytes:
    livre = Workbook()
    feuille = livre.active
    feuille.append(list(en_tete))
    for ligne in lignes:
        feuille.append(list(ligne))
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()


def compte(site=None, *, droit=True):
    """Utilisateur qui a le droit d'importer, rattaché à `site` (s'il est donné)."""
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    if droit:
        u.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="stock", codename="importer_stock_initial"
            )
        )
    if site is not None:
        SiteAutorise.objects.create(utilisateur=u, site=site)
    navigateur = Navigateur()
    navigateur.force_login(u)
    return navigateur


def apercu(navigateur, site, contenu, nom="stock.xlsx"):
    return navigateur.post(
        f"/api/imports/stock-initial/{site.pk}/apercu",
        {"fichier": SimpleUploadedFile(nom, contenu)},
    )


def importer(navigateur, site, contenu, nom="stock.xlsx", cle=None):
    return navigateur.post(
        f"/api/imports/stock-initial/{site.pk}",
        {"fichier": SimpleUploadedFile(nom, contenu)},
        headers={"Idempotency-Key": str(cle or uuid.uuid4())},
    )


def fichiers_gardes(dossier):
    return sorted(p.relative_to(dossier).as_posix() for p in dossier.rglob("*") if p.is_file())


# Critère 1 : article inconnu


def test_un_article_inconnu_est_liste_et_rien_n_est_ecrit(magasin, dossier):
    navigateur = compte(magasin)
    contenu = classeur(("RIZ50", 10), ("INCONNU", 5), ("MIL", 3), ("AUTRE", 1))

    vu = apercu(navigateur, magasin, contenu).json()
    reponse = importer(navigateur, magasin, contenu)

    attendu = [
        {
            "ligne": 3,
            "colonne": "A",
            "champ": "code",
            "message": "Article inconnu : aucun article n'a le code « INCONNU ».",
        },
        {
            "ligne": 5,
            "colonne": "A",
            "champ": "code",
            "message": "Article inconnu : aucun article n'a le code « AUTRE ».",
        },
    ]
    assert vu["erreurs"] == attendu
    assert reponse.status_code == 422
    assert reponse.json()["detail"] == ERREURS
    assert reponse.json()["lignes"] == attendu
    assert not Operation.objects.exists() and not Mouvement.objects.exists()
    assert fichiers_gardes(dossier) == []


def test_un_code_vide_ou_en_double_est_une_erreur_de_sa_ligne(magasin):
    navigateur = compte(magasin)
    contenu = classeur(("RIZ50", 10), (None, 4), ("RIZ50", 2))

    erreurs = apercu(navigateur, magasin, contenu).json()["erreurs"]

    assert [(e["ligne"], e["message"]) for e in erreurs] == [
        (3, "Cette case ne peut pas être vide."),
        (4, "Le code « RIZ50 » figure déjà ligne 2."),
    ]


def test_un_code_tape_en_nombre_retrouve_son_article(magasin):
    """« 007 » tapé 7 dans Excel deviendrait « 7 » : le code se lit en texte (`en_texte`)."""
    navigateur = compte(magasin)
    Article.objects.create(code="12", nom="Sucre", unite_id=unite("sac"))

    vu = apercu(navigateur, magasin, classeur((12, 4), ("007", 1))).json()

    assert vu["erreurs"] == []
    assert [x["code"] for x in vu["lignes"]] == ["12", "007"]


# Critère 2 : quantité invalide, refusée avec sa ligne (T375, T376)


def test_une_quantite_invalide_est_refusee_avec_sa_ligne(magasin):
    navigateur = compte(magasin)
    contenu = classeur(
        ("RIZ50", "abc"),
        ("MIL", -3),
        ("007", "12,5"),
    )

    reponse = importer(navigateur, magasin, contenu)

    assert reponse.status_code == 422
    erreurs = reponse.json()["lignes"]
    assert [(e["ligne"], e["colonne"], e["champ"]) for e in erreurs] == [
        (2, "B", "quantite"),
        (3, "B", "quantite"),
        (4, "B", "quantite"),
    ]
    assert erreurs[2]["message"] == (
        "Une quantité s'écrit avec un point (12.5), ou la case se met au format nombre."
    )
    assert not Operation.objects.exists()


def test_le_bruit_d_un_flottant_est_arrondi_et_quatre_decimales_sont_refusees(magasin):
    """Excel range 0,1 + 0,2 en 0.30000000000000004 : lu 0.300 ; 1.2345 est refusé (T376)."""
    navigateur = compte(magasin)

    bon = apercu(navigateur, magasin, classeur(("RIZ50", 0.1 + 0.2), ("MIL", 12.5))).json()
    mauvais = apercu(navigateur, magasin, classeur(("RIZ50", 1.2345))).json()

    assert bon["erreurs"] == []
    assert [x["quantite"] for x in bon["lignes"]] == ["0.300", "12.500"]
    assert bon["controle"]["total"] == "12.800"
    assert mauvais["erreurs"] == [
        {
            "ligne": 2,
            "colonne": "B",
            "champ": "quantite",
            "message": "Une quantité a deux décimales au plus.",
        }
    ]


def test_une_formule_sans_valeur_calculee_se_lit_comme_une_case_vide(magasin):
    """openpyxl lit la valeur calculée (`data_only`) ; un classeur jamais ouvert dans Excel
    n'en a pas : la case vaut zéro et se compte vide (à surveiller à I-4)."""
    navigateur = compte(magasin)

    vu = apercu(navigateur, magasin, classeur(("RIZ50", 10), ("MIL", "=2+3"))).json()

    assert vu["erreurs"] == []
    assert vu["controle"]["cases_vides"] == 1


# Critère 3 : site qui a déjà une opération


def test_un_site_qui_a_deja_une_operation_est_refuse(magasin, articles):
    saisir_entree(
        Utilisateur.objects.create_superuser("chef", password="essai-local"),
        site=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(articles[0].pk, "1")],
    )
    navigateur = compte(magasin)

    reponse = importer(navigateur, magasin, classeur(("RIZ50", 10)))

    assert reponse.status_code == 422
    assert reponse.json()["detail"] == (
        "Ce site a déjà des opérations : le stock initial vient avant tout autre geste (H34)."
    )
    assert not Operation.objects.filter(nature=Nature.STOCK_INITIAL).exists()


def test_un_site_qui_a_deja_son_stock_initial_est_refuse(magasin):
    navigateur = compte(magasin)
    assert importer(navigateur, magasin, classeur(("RIZ50", 10))).status_code == 201

    reponse = importer(navigateur, magasin, classeur(("MIL", 4)))

    assert reponse.status_code == 422
    assert reponse.json()["detail"] == "Ce site a déjà son stock initial (H34)."
    assert Operation.objects.filter(nature=Nature.STOCK_INITIAL).count() == 1


# Critère 4 : aperçu et rapport de contrôle, comparés au fichier


def test_l_apercu_donne_les_lignes_et_le_rapport_sans_rien_ecrire(magasin, dossier):
    navigateur = compte(magasin)
    contenu = classeur(
        ("RIZ50", 10), ("MIL", "2.5"), ("007", 0), en_tete=("Code", "Quantité", "nom")
    )

    vu = apercu(navigateur, magasin, contenu, nom="inventaire marché.xlsx").json()

    assert vu["nom_fichier"] == "inventaire marché.xlsx"
    assert vu["site"] == {"id": magasin.pk, "nom": "Magasin du marché"}
    assert vu["colonnes_ignorees"] == ["nom"]
    assert vu["lignes"][0] == {
        "ligne": 2,
        "code": "RIZ50",
        "nom": "Riz brisé 50 kg",
        "unite": "sac",
        "quantite": "10.000",
        "vide": False,
    }
    assert vu["controle"] == {
        "lignes": 3,
        "articles": 2,
        "zeros": 1,
        "cases_vides": 0,
        "total": "12.500",
    }
    assert not Operation.objects.exists()
    assert fichiers_gardes(dossier) == []


def test_l_import_ecrit_le_stock_initial_et_le_rapport_compare_au_fichier(magasin, dossier):
    navigateur = compte(magasin)
    contenu = classeur(("RIZ50", 10), ("MIL", "2.5"), ("007", 0))

    reponse = importer(navigateur, magasin, contenu, nom="inventaire.xlsx")

    assert reponse.status_code == 201
    corps = reponse.json()
    operation = Operation.objects.get(pk=corps["operation_id"])
    assert operation.nature == Nature.STOCK_INITIAL and operation.site == magasin
    assert corps["numero"] == f"SIN-{operation.pk}"
    assert operation.reference.startswith("inventaire.xlsx (SHA-256 ")
    assert sorted(
        (m.article.code, m.quantite) for m in Mouvement.objects.filter(operation=operation)
    ) == [("MIL", D("2.500")), ("RIZ50", D("10.000"))]
    assert corps["fichier"]["articles"] == corps["enregistre"]["articles"] == 2
    assert corps["fichier"]["total"] == corps["enregistre"]["total"] == "12.500"
    assert corps["deja_enregistree"] is False and corps["fichier_conserve"] is True
    empreinte = operation.reference[-65:-1]
    assert fichiers_gardes(dossier) == [f"stock_initial/{empreinte}.xlsx"]


def test_la_meme_cle_rend_l_operation_deja_enregistree(magasin):
    navigateur = compte(magasin)
    cle = uuid.uuid4()
    contenu = classeur(("RIZ50", 10))

    premier = importer(navigateur, magasin, contenu, cle=cle).json()
    second = importer(navigateur, magasin, contenu, cle=cle)

    assert second.status_code == 201
    assert second.json()["operation_id"] == premier["operation_id"]
    assert second.json()["deja_enregistree"] is True
    assert Operation.objects.count() == 1


def test_un_refus_de_ligne_du_service_garde_la_ligne_du_fichier(magasin, articles):
    """Un article archivé est refusé par le service (M-3) ; le rang devient la ligne Excel."""
    Article.objects.filter(pk=articles[1].pk).update(archive=True)
    navigateur = compte(magasin)

    reponse = importer(navigateur, magasin, classeur(("RIZ50", 10), (("007"), None), ("MIL", 3)))

    assert reponse.status_code == 422
    lignes = reponse.json()["lignes"]
    assert [(e["ligne"], e["colonne"]) for e in lignes] == [(4, "A")]
    assert "MIL" in lignes[0]["message"]
    assert not Operation.objects.exists()


# Critère 5 : case de quantité vide = zéro, comptée à part (H61)


def test_une_case_vide_vaut_zero_et_se_compte_a_part(magasin):
    navigateur = compte(magasin)
    contenu = classeur(("RIZ50", 10), ("MIL", None), (None, None), ("007", 0))

    vu = apercu(navigateur, magasin, contenu).json()
    corps = importer(navigateur, magasin, contenu).json()

    assert [(x["ligne"], x["quantite"], x["vide"]) for x in vu["lignes"]] == [
        (2, "10.000", False),
        (3, "0.000", True),
        (5, "0.000", False),  # la ligne 4, vide, est passée ; la numérotation suit Excel
    ]
    assert vu["controle"] == {
        "lignes": 3,
        "articles": 1,
        "zeros": 1,
        "cases_vides": 1,
        "total": "10.000",
    }
    assert corps["fichier"]["cases_vides"] == 1
    assert corps["enregistre"] == {"articles": 1, "total": "10.000"}


def test_un_fichier_tout_vide_ou_a_zero_est_refuse(magasin):
    navigateur = compte(magasin)

    reponse = importer(navigateur, magasin, classeur(("RIZ50", None), ("MIL", 0)))

    assert reponse.status_code == 422
    assert reponse.json()["detail"] == (
        "Un stock initial porte au moins un article de quantité non nulle (H53)."
    )


# Critère 6 : fichier déjà importé pour un autre site (H61)


def test_un_fichier_deja_importe_pour_un_autre_site_est_refuse(magasin, depot):
    navigateur = compte(magasin)
    SiteAutorise.objects.create(utilisateur=Utilisateur.objects.latest("pk"), site=depot)
    contenu = classeur(("RIZ50", 10))
    assert importer(navigateur, magasin, contenu).status_code == 201

    vu = apercu(navigateur, depot, contenu)
    reponse = importer(navigateur, depot, contenu, nom="copie.xlsx")

    assert vu.status_code == 200  # l'aperçu n'écrit rien et ne juge pas le site
    assert reponse.status_code == 422
    assert reponse.json()["detail"] == (
        "Ce fichier a déjà servi au stock initial du site « M1 — Magasin du marché » (H61)."
    )
    assert not Operation.objects.filter(site=depot).exists()


# Porte, site, clé, gabarit


def test_un_site_hors_perimetre_est_refuse_avant_la_lecture_du_fichier(magasin, depot):
    navigateur = compte(depot)

    vu = apercu(navigateur, magasin, b"pas un classeur")
    reponse = importer(navigateur, magasin, b"pas un classeur")

    assert vu.status_code == 403 and reponse.status_code == 403
    assert not Operation.objects.exists()


def test_sans_le_droit_l_import_est_refuse(magasin):
    navigateur = compte(magasin, droit=False)

    reponse = importer(navigateur, magasin, classeur(("RIZ50", 10)))

    assert reponse.status_code == 403
    assert reponse.json()["droit"] == "stock.importer_stock_initial"


def test_sans_cle_d_idempotence_l_import_est_refuse(magasin):
    navigateur = compte(magasin)

    reponse = navigateur.post(
        f"/api/imports/stock-initial/{magasin.pk}",
        {"fichier": SimpleUploadedFile("stock.xlsx", classeur(("RIZ50", 10)))},
    )

    assert reponse.status_code == 400
    assert not Operation.objects.exists()


def test_un_fichier_qui_n_est_pas_un_classeur_est_refuse(magasin):
    reponse = apercu(compte(magasin), magasin, b"code;quantite\nRIZ50;10\n", nom="stock.csv")

    assert reponse.status_code == 422
    assert "classeur Excel (.xlsx)" in reponse.json()["detail"]


def test_le_gabarit_porte_les_colonnes_attendues(magasin):
    reponse = compte(magasin).get("/api/imports/stock-initial/gabarit.xlsx")

    assert reponse.status_code == 200
    livre = load_workbook(BytesIO(reponse.content))
    assert [c.value for c in livre.worksheets[0][1]] == ["code", "quantité"]
    assert livre.sheetnames == ["Stock initial", "Aide"]
    assert stock_initial.COLONNES[1].titre == "quantité"
