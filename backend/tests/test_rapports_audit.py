"""A-7 : rapport du journal d'audit, en JSON et en Excel (ADR 0005, T221, T222).

Le journal reçoit aussi les droits écrits par `migrate` à chaque vidage des tests (S-8,
T138) : les lignes se comptent par filtre sur les objets créés ici, jamais en absolu.
"""

import json
import uuid
from datetime import datetime
from io import BytesIO

import pytest
from django.contrib.auth.models import Group, Permission
from django.db import connection
from django.test import Client as Navigateur
from lire_pdf import pages, plat
from openpyxl import load_workbook

from audit.middleware import poser_auteur
from audit.models import JournalAudit
from comptes.models import SiteAutorise, Utilisateur
from rapports import export
from rapports.audit import COLONNES_AUDIT, SANS_AUTEUR, TABLES
from referentiels.models import Client, Site

pytestmark = pytest.mark.django_db

TOUT = "depuis=2000-01-01"


def compte(droits=()):
    u = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    for droit in droits:
        app_label, _, codename = droit.partition(".")
        u.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return Utilisateur.objects.get(pk=u.pk)


def lire(utilisateur, chemin):
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur.get(f"/api{chemin}")


def json_de(utilisateur, chemin):
    reponse = lire(utilisateur, chemin)
    assert reponse.status_code == 200, reponse.content
    return reponse.json()


def cellules_de(utilisateur, chemin):
    reponse = lire(utilisateur, chemin)
    assert reponse.status_code == 200, reponse.content
    assert reponse["Content-Type"] == export.TYPE_XLSX
    return list(load_workbook(BytesIO(reponse.content)).active.iter_rows(values_only=True))


@pytest.fixture
def lecteur():
    return compte(droits=["audit.voir_journal_audit"])


@pytest.fixture
def client_modifie():
    """Un client créé puis renommé, hors requête : deux lignes, auteur vide."""
    client = Client.objects.create(nom="Awa Traoré", telephone="76 00 00 01", quartier="Badala")
    client.nom = "Awa Traoré et fils"
    client.save()
    return client


# Le droit


@pytest.mark.parametrize(
    "chemin", ["/rapports/audit", "/rapports/audit.xlsx", "/rapports/audit.pdf"]
)
def test_le_journal_est_refuse_sans_le_droit(chemin):
    sans_droit = compte()
    reponse = lire(sans_droit, chemin)
    assert reponse.status_code == 403
    assert reponse.json()["droit"] == "audit.voir_journal_audit"
    assert Navigateur().get(f"/api{chemin}").status_code == 401


def test_le_droit_ouvre_le_journal(lecteur):
    assert lire(lecteur, "/rapports/audit").status_code == 200


# Un instantané lisible : avant et après


def test_un_instantane_montre_l_avant_et_l_apres_lisibles(lecteur, client_modifie):
    corps = json_de(
        lecteur, f"/rapports/audit?{TOUT}&table=referentiels_client&objet={client_modifie.pk}"
    )
    assert corps["total"] == 2
    modification, creation = corps["elements"]  # les plus récentes d'abord
    assert (creation["action"], creation["avant_lisible"]) == ("creation", None)
    assert creation["apres_lisible"]["nom"] == "Awa Traoré"
    assert modification["action_libelle"] == "modification"
    assert modification["table_libelle"] == "clients"
    assert modification["avant_lisible"]["nom"] == "Awa Traoré"
    assert modification["apres_lisible"]["nom"] == "Awa Traoré et fils"
    assert modification["apres_lisible"]["telephone"] == "76 00 00 01"
    assert (modification["auteur_id"], modification["auteur_nom"]) == (None, SANS_AUTEUR)
    assert modification["compte_nom"] is None
    datetime.fromisoformat(modification["quand"])


def test_le_journal_nomme_le_compte_concerne_par_une_attribution_et_un_retrait(lecteur):
    awa = Utilisateur.objects.create_user(username="awa", first_name="Awa", last_name="Traoré")
    groupe = Group.objects.create(name="Gestionnaire de magasin")
    poser_auteur(lecteur.pk)
    try:
        awa.groups.add(groupe)
        lien = Utilisateur.groups.through.objects.get(utilisateur=awa, group=groupe)
        awa.groups.remove(groupe)
    finally:
        poser_auteur(None)

    filtre = f"table=comptes_utilisateur_groups&objet={lien.pk}"
    retrait, attribution = json_de(lecteur, f"/rapports/audit?{filtre}")["elements"]
    assert (attribution["action"], retrait["action"]) == ("creation", "suppression")
    for ligne in (attribution, retrait):
        assert ligne["compte_nom"] == "Awa Traoré"
        assert ligne["auteur_nom"] == lecteur.username
    assert attribution["apres_lisible"] == retrait["avant_lisible"]
    assert attribution["apres_lisible"]["utilisateur_id"] == awa.pk


def test_le_nom_du_compte_vient_de_l_instantane_ou_de_l_identifiant(lecteur):
    awa = Utilisateur.objects.create_user(username="awa", first_name="Awa")
    awa.first_name = ""
    awa.save(update_fields=["first_name"])
    compte = f"table=comptes_utilisateur&objet={awa.pk}"
    modification, creation = json_de(lecteur, f"/rapports/audit?{compte}")["elements"]
    assert (modification["compte_nom"], creation["compte_nom"]) == ("awa", "Awa")

    site = Site.objects.create(code="MAG", nom="Magasin", nature=Site.Nature.MAGASIN)
    lien = SiteAutorise.objects.create(utilisateur=awa, site=site)
    site_autorise = f"table=comptes_siteautorise&objet={lien.pk}"
    [attribution] = json_de(lecteur, f"/rapports/audit?{site_autorise}")["elements"]
    assert attribution["compte_nom"] == "awa"


def test_le_fichier_montre_l_avant_et_l_apres_en_texte_json(lecteur, client_modifie):
    lignes = cellules_de(
        lecteur,
        f"/rapports/audit.xlsx?{TOUT}&table=referentiels_client&objet={client_modifie.pk}",
    )
    assert lignes[0] == tuple(c.titre for c in COLONNES_AUDIT)
    assert len(lignes) == 3
    valeurs = dict(zip([c.cle for c in COLONNES_AUDIT], lignes[1], strict=True))
    assert valeurs["table_libelle"] == "clients"
    assert valeurs["action_libelle"] == "modification"
    assert valeurs["auteur_nom"] == SANS_AUTEUR
    assert json.loads(valeurs["avant_texte"])["nom"] == "Awa Traoré"
    assert json.loads(valeurs["apres_texte"])["nom"] == "Awa Traoré et fils"


def test_le_pdf_audit_continue_un_instantane_sur_la_page_suivante(lecteur):
    entree = JournalAudit.objects.create(
        table_suivie="referentiels_article",
        objet_id=35,
        action=JournalAudit.Action.MODIFICATION,
        avant={"nom": "Article avant correction"},
        apres={"nom": "Nouvel article", "description": "Détail " * 500 + "Fin de l'instantané"},
    )
    reponse = lire(lecteur, f"/rapports/audit.pdf?format=a5&table={entree.table_suivie}&objet=35")
    assert reponse.status_code == 200
    feuilles = pages(reponse.content)
    assert len(feuilles) > 1
    assert "Article avant correction" in plat(feuilles[0].texte)
    assert "Fin de l'instantané" in plat(feuilles[-1].texte)


def test_le_pdf_audit_masque_l_instantane_avant(lecteur):
    entree = JournalAudit.objects.create(
        table_suivie="referentiels_article",
        objet_id=35,
        action=JournalAudit.Action.MODIFICATION,
        avant={"nom": "Ancien libellé"},
        apres={"nom": "Nouveau libellé"},
    )
    reponse = lire(
        lecteur,
        f"/rapports/audit.pdf?format=a5&table={entree.table_suivie}&objet=35&colonnes_masquees=avant",
    )
    assert reponse.status_code == 200
    texte = plat(" ".join(p.texte for p in pages(reponse.content)))
    assert "Avant" not in texte and "Ancien libellé" not in texte
    assert "Après" in texte and "Nouveau libellé" in texte


# Jamais de mot de passe


def test_un_changement_de_mot_de_passe_ne_montre_jamais_le_hachage(lecteur):
    awa = Utilisateur.objects.create_user(username=f"awa{uuid.uuid4().hex[:6]}", password="x" * 12)
    empreinte_initiale = awa.password
    poser_auteur(lecteur.pk)  # sans auteur, un changement du seul hachage n'écrit rien (T136)
    try:
        awa.set_password("autre mot de passe solide")
        awa.save()
    finally:
        poser_auteur(None)
    filtre = f"{TOUT}&table=comptes_utilisateur&objet={awa.pk}"

    corps = json_de(lecteur, f"/rapports/audit?{filtre}")
    modification = corps["elements"][0]
    assert modification["apres_lisible"]["mot_de_passe_modifie"] is True
    assert modification["auteur_nom"] == lecteur.username
    texte = json.dumps(corps)
    cellules = json.dumps(cellules_de(lecteur, f"/rapports/audit.xlsx?{filtre}"), default=str)
    assert "mot_de_passe_modifie" in cellules
    for sortie in (texte, cellules):
        assert "password" not in sortie
        assert empreinte_initiale not in sortie
        assert awa.password not in sortie


def test_une_cle_password_presente_au_journal_est_retiree_par_le_rapport(lecteur):
    """Défense en profondeur (T222) : même une ligne écrite à la main ne la montre pas."""
    ligne = JournalAudit.objects.create(
        table_suivie="comptes_utilisateur",
        objet_id=987654321,
        action="modification",
        avant={"username": "x", "password": "pbkdf2_sha256$secret"},
        apres={"username": "y", "password": "pbkdf2_sha256$secret"},
    )
    filtre = f"{TOUT}&objet={ligne.objet_id}"
    element = json_de(lecteur, f"/rapports/audit?{filtre}")["elements"][0]
    assert element["avant_lisible"] == {"username": "x"}
    assert element["apres_lisible"] == {"username": "y"}
    assert "secret" not in json.dumps(
        cellules_de(lecteur, f"/rapports/audit.xlsx?{filtre}"), default=str
    )


# Filtres


def test_le_filtre_auteur(lecteur, client_modifie):
    poser_auteur(lecteur.pk)
    try:
        client_modifie.quartier = "Hippodrome"
        client_modifie.save()
    finally:
        poser_auteur(None)
    corps = json_de(lecteur, f"/rapports/audit?{TOUT}&auteur={lecteur.pk}")
    assert [(e["objet_id"], e["apres_lisible"]["quartier"]) for e in corps["elements"]] == [
        (client_modifie.pk, "Hippodrome")
    ]


def test_le_filtre_objet_sans_table(lecteur, client_modifie):
    corps = json_de(lecteur, f"/rapports/audit?{TOUT}&objet={client_modifie.pk}")
    assert {e["table_suivie"] for e in corps["elements"]} >= {"referentiels_client"}
    assert all(e["objet_id"] == client_modifie.pk for e in corps["elements"])


def test_la_periode_porte_sur_quand(lecteur, client_modifie):
    filtre = f"table=referentiels_client&objet={client_modifie.pk}"
    assert json_de(lecteur, f"/rapports/audit?{filtre}")["total"] == 2  # 90 derniers jours
    assert json_de(lecteur, f"/rapports/audit?{filtre}&jusqua=2000-01-01")["total"] == 0


@pytest.mark.parametrize(
    "filtre",
    [
        "table=stock_mouvement",
        "table=audit_journalaudit",
        "depuis=2026-09-05&jusqua=2026-09-01",
        "objet=99999999999999999999",
        "auteur=abc",
    ],
)
@pytest.mark.parametrize("chemin", ["/rapports/audit", "/rapports/audit.xlsx"])
def test_un_filtre_invalide_est_refuse(lecteur, chemin, filtre):
    assert lire(lecteur, f"{chemin}?{filtre}").status_code == 422


def test_une_quantite_d_un_instantane_reste_decimale(lecteur):
    """Les instantanés des lignes de commande portent des nombres : jamais de flottant (H15)."""
    with connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO audit_journalaudit (table_suivie, objet_id, action, avant, apres)"
            " VALUES ('commandes_lignecommande', 987654322, 'modification',"
            " '{\"quantite\": 2.500}', '{\"quantite\": 0.100}')"
        )
    filtre = f"{TOUT}&objet=987654322"
    element = json_de(lecteur, f"/rapports/audit?{filtre}")["elements"][0]
    assert element["avant_lisible"] == {"quantite": "2.500"}
    assert element["apres_lisible"] == {"quantite": "0.100"}
    cellules = cellules_de(lecteur, f"/rapports/audit.xlsx?{filtre}")
    assert '{"quantite": 0.100}' in cellules[1]


def test_les_tables_du_rapport_sont_les_tables_suivies():
    """Une table suivie nouvelle (A-8) doit entrer dans `TABLES`, sinon le filtre la refuse."""
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT c.relname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid"
            " WHERE NOT t.tgisinternal AND t.tgfoid = 'audit_journaliser'::regproc"
        )
        assert {nom for (nom,) in curseur.fetchall()} == set(TABLES)


# A-20 : tri du journal d'audit (déjà du plus récent au plus ancien)


def test_le_journal_d_audit_se_trie_et_le_fichier_suit(lecteur, client_modifie):
    filtre = f"{TOUT}&table=referentiels_client&objet={client_modifie.pk}"
    par_defaut = json_de(lecteur, f"/rapports/audit?{filtre}")
    assert (par_defaut["tri"], par_defaut["sens"]) == ("quand", "desc")
    assert [e["action"] for e in par_defaut["elements"]] == ["modification", "creation"]
    croissant = json_de(lecteur, f"/rapports/audit?{filtre}&sens=asc")
    assert [e["action"] for e in croissant["elements"]] == ["creation", "modification"]
    par_action = json_de(lecteur, f"/rapports/audit?{filtre}&tri=action_libelle")
    assert (par_action["tri"], par_action["sens"]) == ("action_libelle", "asc")
    assert [e["action"] for e in par_action["elements"]] == ["creation", "modification"]
    lignes = cellules_de(lecteur, f"/rapports/audit.xlsx?{filtre}&tri=action_libelle&sens=desc")
    assert [ligne[3] for ligne in lignes[1:]] == ["modification", "création"]


@pytest.mark.parametrize(
    "chemin",
    [
        "/rapports/audit?tri=avant_texte",  # un instantané ne se trie pas
        "/rapports/audit.xlsx?tri=apres_texte",
        "/rapports/audit?tri=inconnue",
        "/rapports/audit?sens=haut",
    ],
)
def test_tri_inconnu_du_journal_d_audit_est_refuse_en_422(lecteur, chemin):
    assert lire(lecteur, chemin).status_code == 422
