"""M-16 : codes générés, unités en table, deux décimales (ADR 0017, 0018).

Un critère de la ligne M-16 de `taches.md` = un test ou un groupe de tests ici ; les
quantités à deux décimales sont aussi dans `test_metier_quantites.py` et
`test_metier_imports.py`.
"""

import json
import uuid
from io import BytesIO

import pytest
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import Client as Navigateur
from django.utils import timezone
from fils import Fil
from openpyxl import Workbook

from audit.models import JournalAudit
from comptes.models import Utilisateur
from referentiels.models import Article, Client, Site, Unite
from stock.entrees import saisir_entree

pytestmark = pytest.mark.django_db


def connecte(*droits, superutilisateur=False):
    nom = f"u{uuid.uuid4().hex[:8]}"
    if superutilisateur:
        u = Utilisateur.objects.create_superuser(nom)
    else:
        u = Utilisateur.objects.create_user(nom)
    for droit in droits:
        app_label, _, codename = droit.partition(".")
        u.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    navigateur = Navigateur()
    navigateur.force_login(u)
    return navigateur


def envoyer(navigateur, methode, chemin, donnees):
    return getattr(navigateur, methode)(
        f"/api{chemin}", json.dumps(donnees), content_type="application/json"
    )


def creer_article(navigateur, **corps):
    return envoyer(navigateur, "post", "/articles", {"nom": "Riz"} | corps)


def recommencer(sequence):
    with connection.cursor() as curseur:
        curseur.execute(f"ALTER SEQUENCE {sequence} RESTART WITH 1")


# Codes générés


def test_un_article_cree_sans_code_recoit_art_00001_puis_art_00002():
    recommencer("referentiels_article_code_seq")
    navigateur = connecte("referentiels.gerer_articles")

    premier = creer_article(navigateur, nom="Riz")
    second = creer_article(navigateur, nom="Mil")

    assert premier.status_code == second.status_code == 201
    assert [premier.json()["code"], second.json()["code"]] == ["ART-00001", "ART-00002"]
    assert Article.objects.get(pk=premier.json()["id"]).code == "ART-00001"


def test_le_numero_n_est_jamais_tronque_au_dela_de_cinq_chiffres():
    with connection.cursor() as curseur:
        curseur.execute("SELECT setval('referentiels_article_code_seq', 99999)")

    article = Article(nom="Riz")
    article.full_clean()
    article.save()

    assert article.code == "ART-100000"


@pytest.mark.django_db(transaction=True)
def test_deux_creations_simultanees_ne_prennent_jamais_le_meme_code():
    """La première création n'est pas validée quand la seconde, sur une autre connexion,
    tire son code : une séquence ne l'attend pas et ne donne jamais deux fois le même."""
    with transaction.atomic():
        premier = Article(nom="Riz")
        premier.save()
        autre = Fil(lambda: Article.objects.create(nom="Mil"))
        autre.start()
        autre.fin()
        assert autre.erreur is None

    second = autre.resultat
    assert premier.code != second.code
    assert set(Article.objects.values_list("code", flat=True)) == {premier.code, second.code}


def test_un_magasin_recoit_mag_et_un_depot_dep():
    recommencer("referentiels_site_magasin_code_seq")
    recommencer("referentiels_site_depot_code_seq")
    navigateur = connecte("referentiels.gerer_sites", superutilisateur=True)

    magasin = {"nature": "magasin", "vend_son_stock": True}
    m = envoyer(navigateur, "post", "/sites", {"nom": "Grand Marché"} | magasin)
    d = envoyer(
        navigateur,
        "post",
        "/sites",
        {"nom": "Sogoniko", "nature": "depot", "magasin": m.json()["id"]},
    )
    m2 = envoyer(navigateur, "post", "/sites", {"nom": "Kalaban"} | magasin)

    # un magasin naît avec son premier entrepôt (ADR 0023) : DEP-001 est le sien
    assert [m.json()["code"], m.json()["depot"]["code"], d.json()["code"], m2.json()["code"]] == [
        "MAG-001",
        "DEP-001",
        "DEP-002",
        "MAG-002",
    ]


def test_un_client_recoit_cli_00001_et_le_rend_dans_les_reponses():
    recommencer("referentiels_client_code_seq")
    navigateur = connecte("referentiels.gerer_clients")

    reponse = envoyer(navigateur, "post", "/clients", {"nom": "Awa Traoré"})
    lu = navigateur.get(f"/api/clients/{reponse.json()['id']}")

    assert reponse.status_code == 201
    assert reponse.json()["code"] == lu.json()["code"] == "CLI-00001"


def test_un_code_envoye_a_la_creation_d_un_client_est_refuse():
    navigateur = connecte("referentiels.gerer_clients")

    reponse = envoyer(navigateur, "post", "/clients", {"code": "CLI-9", "nom": "Awa"})

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"code": "Ce champ n'est pas permis."}
    assert not Client.objects.exists()


@pytest.mark.parametrize("modele", [Article, Client, Site])
def test_le_code_genere_ne_se_modifie_pas(modele):
    objet = modele(nom="Essai", **({"nature": "magasin"} if modele is Site else {}))
    objet.save()

    with pytest.raises(IntegrityError, match="ne se modifie pas"), transaction.atomic():
        modele.objects.filter(pk=objet.pk).update(code="AUTRE")


@pytest.mark.parametrize("chemin", ["/articles", "/clients"])
def test_le_code_ne_se_modifie_pas_par_l_api(chemin):
    objet = (Article if chemin == "/articles" else Client).objects.create(nom="Essai")
    droit = "referentiels.gerer_articles" if chemin == "/articles" else "referentiels.gerer_clients"

    reponse = envoyer(connecte(droit), "patch", f"{chemin}/{objet.pk}", {"code": "AUTRE"})

    assert reponse.status_code == 422
    assert reponse.json()["champs"] == {"code": "Ce champ n'est pas permis."}


# Unités


def test_la_liste_des_unites_donne_les_unites_non_archivees_par_nom():
    Unite.objects.create(nom="sac")
    Unite.objects.create(nom="fût", archive=True)
    navigateur = connecte()

    actives = navigateur.get("/api/unites").json()
    toutes = navigateur.get("/api/unites?archives=inclus").json()

    assert [u["nom"] for u in actives] == ["carton", "pièce", "sac"]
    assert [u["nom"] for u in toutes] == ["carton", "fût", "pièce", "sac"]
    assert set(actives[0]) == {"id", "nom", "archive"}


def test_l_unite_se_choisit_dans_la_table():
    navigateur = connecte("referentiels.gerer_articles")

    carton = creer_article(navigateur, unite="carton")
    inconnue = creer_article(navigateur, unite="rouleau")

    assert carton.status_code == 201
    assert carton.json()["unite"] == "carton"
    assert inconnue.status_code == 422
    assert inconnue.json()["champs"] == {"unite": "Unité inconnue : « rouleau »."}


def test_une_unite_archivee_est_refusee_a_la_creation_et_au_changement():
    Unite.objects.create(nom="fût", archive=True)
    riz = Article.objects.create(nom="Riz")
    navigateur = connecte("referentiels.gerer_articles")

    creation = creer_article(navigateur, unite="fût")
    changement = envoyer(navigateur, "patch", f"/articles/{riz.pk}", {"unite": "fût"})

    message = "L'unité « fût » est archivée : elle ne se choisit plus."
    assert creation.status_code == changement.status_code == 422
    assert creation.json()["champs"] == changement.json()["champs"] == {"unite": message}
    assert Article.objects.get(pk=riz.pk).unite_id == "pièce"


def test_un_article_dont_l_unite_est_archivee_reste_modifiable():
    sac = Unite.objects.create(nom="sac")
    riz = Article.objects.create(nom="Riz", unite=sac)
    Unite.objects.filter(pk=sac.pk).update(archive=True)

    reponse = envoyer(
        connecte("referentiels.gerer_articles"), "patch", f"/articles/{riz.pk}", {"nom": "Riz 50"}
    )

    assert reponse.status_code == 200
    assert reponse.json()["unite"] == "sac"


def test_l_unite_d_un_article_qui_a_un_mouvement_ne_change_pas():
    riz = Article.objects.create(nom="Riz")
    m = Site.objects.create(nom="Magasin", nature="magasin")
    chef = Utilisateur.objects.create_superuser("chef")
    saisir_entree(
        chef, site=m, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "5")]
    )

    api = envoyer(
        connecte("referentiels.gerer_articles"), "patch", f"/articles/{riz.pk}", {"unite": "carton"}
    )
    with pytest.raises(IntegrityError, match="figée"), transaction.atomic():
        Article.objects.filter(pk=riz.pk).update(unite_id="carton")

    assert api.status_code == 422
    assert "figée" in api.json()["detail"]
    assert Article.objects.get(pk=riz.pk).unite_id == "pièce"


def test_le_nom_d_une_unite_ne_se_modifie_pas_et_ne_s_efface_pas():
    sac = Unite.objects.create(nom="sac")

    with pytest.raises(IntegrityError, match="ne se modifie pas"), transaction.atomic():
        Unite.objects.filter(pk=sac.pk).update(nom="sacs")
    with pytest.raises(IntegrityError, match="On ne supprime pas"), transaction.atomic():
        Unite.objects.filter(pk=sac.pk).delete()


def test_une_unite_ajoutee_dans_l_admin_est_proposee_et_journalisee():
    admin = Navigateur()
    chef = Utilisateur.objects.create_superuser("chef")
    admin.force_login(chef)

    ajout = admin.post("/admin/referentiels/unite/add/", {"nom": "rouleau"})
    proposees = connecte().get("/api/unites").json()

    assert ajout.status_code == 302
    assert "rouleau" in [u["nom"] for u in proposees]
    rouleau = Unite.objects.get(nom="rouleau")
    trace = JournalAudit.objects.get(table_suivie="referentiels_unite", objet_id=rouleau.pk)
    assert trace.auteur_id == chef.pk


def test_l_admin_des_unites_est_aux_seuls_superutilisateurs():
    gestionnaire = Utilisateur.objects.create_user("gestionnaire", is_staff=True)
    navigateur = Navigateur()
    navigateur.force_login(gestionnaire)

    assert navigateur.get("/admin/referentiels/unite/").status_code == 403


# Migration : les articles existants gardent leur unité


@pytest.mark.django_db(transaction=True)
def test_la_migration_garde_l_unite_des_articles_et_donne_un_code_aux_clients():
    avant = [("referentiels", "0001_initial")]
    apres = MigrationExecutor(connection).loader.graph.leaf_nodes()
    executor = MigrationExecutor(connection)
    try:
        executor.migrate(avant)
        with connection.cursor() as curseur:
            curseur.execute(
                "INSERT INTO referentiels_article (code, nom, unite, archive) VALUES "
                "('RIZ50', 'Riz', 'sac', false), ('HUI', 'Huile', 'bidon', false), "
                "('SEL', 'Sel', 'pièce', false)"
            )
            curseur.execute(
                "INSERT INTO referentiels_client (nom, telephone, quartier, archive) VALUES "
                "('Awa', '', '', false), ('Bakary', '', '', false)"
            )
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(apres)

        unites = dict(Article.objects.values_list("code", "unite_id"))
        codes = list(Client.objects.order_by("pk").values_list("code", flat=True))
        assert unites == {"RIZ50": "sac", "HUI": "bidon", "SEL": "pièce"}
        assert set(Unite.objects.values_list("nom", flat=True)) == {
            "pièce",
            "carton",
            "sac",
            "bidon",
        }
        assert all(c.startswith("CLI-") for c in codes) and len(set(codes)) == 2
        assert codes == sorted(codes)  # dans l'ordre des clés
    finally:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(apres)


# Import des articles : avec et sans code, ART-12 refusé


def classeur(*lignes, en_tete=("code", "nom", "unité")) -> bytes:
    livre = Workbook()
    feuille = livre.active
    feuille.append(list(en_tete))
    for ligne in lignes:
        feuille.append(list(ligne))
    tampon = BytesIO()
    livre.save(tampon)
    return tampon.getvalue()


@pytest.fixture
def importeur(settings, tmp_path):
    settings.DOSSIER_IMPORTS = tmp_path
    return connecte("referentiels.importer_referentiels")


def importer(navigateur, contenu, chemin="/api/imports/articles"):
    return navigateur.post(chemin, {"fichier": SimpleUploadedFile("a.xlsx", contenu)})


def test_un_import_garde_le_code_du_fichier_et_genere_les_cases_vides(importeur):
    recommencer("referentiels_article_code_seq")

    Unite.objects.create(nom="barre")
    reponse = importer(
        importeur, classeur(("12FER", "Fer de 12", "Barre "), (None, "Riz", None), ("", "Mil", ""))
    )

    assert reponse.status_code == 201, reponse.json()
    articles = dict(Article.objects.values_list("nom", "code"))
    assert articles == {"Fer de 12": "12FER", "Riz": "ART-00001", "Mil": "ART-00002"}
    assert Article.objects.get(code="12FER").unite_id == "barre"
    assert Article.objects.get(code="ART-00001").unite_id == "pièce"


def test_un_import_sans_colonne_code_genere_tous_les_codes(importeur):
    reponse = importer(importeur, classeur(("Riz",), ("Mil",), en_tete=("nom",)))

    assert reponse.status_code == 201, reponse.json()
    assert all(c.startswith("ART-") for c in Article.objects.values_list("code", flat=True))
    assert Article.objects.count() == 2


@pytest.mark.parametrize("code", ["ART-12", "art-00042"])
def test_un_code_de_la_forme_art_chiffres_est_refuse_avec_sa_ligne(importeur, code):
    reponse = importer(importeur, classeur(("RIZ", "Riz", None), (code, "Mil", None)))

    assert reponse.status_code == 422
    erreurs = reponse.json()["lignes"]
    assert [(e["ligne"], e["colonne"], e["champ"]) for e in erreurs] == [(3, "A", "code")]
    assert not Article.objects.exists()


def test_une_unite_inconnue_ou_archivee_refuse_la_ligne_avec_sa_colonne(importeur):
    Unite.objects.create(nom="fût", archive=True)

    reponse = importer(importeur, classeur(("A1", "Riz", "rouleau"), ("A2", "Huile", "fût")))

    assert reponse.status_code == 422
    erreurs = reponse.json()["lignes"]
    assert [(e["ligne"], e["colonne"], e["champ"]) for e in erreurs] == [
        (2, "C", "unite"),
        (3, "C", "unite"),
    ]
    assert "rouleau" in erreurs[0]["message"]
    assert not Article.objects.exists()


def test_un_import_de_clients_donne_un_code_a_chaque_client(importeur):
    navigateur = connecte("referentiels.importer_referentiels")

    reponse = importer(
        navigateur,
        classeur(("Awa", "70000000"), ("Bakary", ""), en_tete=("nom", "téléphone")),
        chemin="/api/imports/clients",
    )

    assert reponse.status_code == 201, reponse.json()
    codes = list(Client.objects.order_by("pk").values_list("code", flat=True))
    assert len(set(codes)) == 2 and all(c.startswith("CLI-") for c in codes)


# Deux décimales, partout


@pytest.mark.parametrize(("quantite", "statut"), [("2.25", 201), ("2.250", 201), ("2.255", 422)])
def test_trois_decimales_sont_refusees_a_l_api_deux_acceptees(quantite, statut):
    riz = Article.objects.create(nom="Riz")
    m = Site.objects.create(nom="Magasin", nature="magasin")
    navigateur = connecte(superutilisateur=True)

    reponse = navigateur.post(
        "/api/stock/entrees",
        json.dumps({"site": m.pk, "lignes": [{"article": riz.pk, "quantite": quantite}]}),
        content_type="application/json",
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )

    assert reponse.status_code == statut, reponse.json()
    if statut == 422:
        assert "deux décimales au plus" in json.dumps(reponse.json(), ensure_ascii=False)


@pytest.mark.parametrize("quantite", ["2.255", "-2.255"])
def test_trois_decimales_sont_refusees_a_la_correction(quantite):
    riz = Article.objects.create(nom="Riz")
    m = Site.objects.create(nom="Magasin", nature="magasin")

    reponse = connecte(superutilisateur=True).post(
        "/api/stock/corrections",
        json.dumps(
            {"site": m.pk, "lignes": [{"article": riz.pk, "quantite": quantite}], "motif": "x"}
        ),
        content_type="application/json",
        headers={"Idempotency-Key": str(uuid.uuid4())},
    )

    assert reponse.status_code == 422
    assert reponse.json()["lignes"][0]["message"].endswith("Une quantité a deux décimales au plus.")
