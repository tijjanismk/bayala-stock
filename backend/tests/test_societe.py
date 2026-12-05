"""M-26 (ADR 0029) : fiche de la société, une seule ligne, logo dans la base, droit hors groupes.

Critères : une seconde ligne est refusée par la base ; un logo trop lourd, un SVG ou un faux
PNG est refusé avec son message ; sans le droit, rien ne s'écrit ; `initialiser_groupes` ne
donne le droit à aucun groupe. En plus : suppression refusée, journal d'audit sans l'image.
"""

import hashlib
from io import BytesIO, StringIO

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import Client as Navigateur
from openpyxl import load_workbook

from audit.models import JournalAudit
from comptes.management.commands import initialiser_groupes as commande
from metier.erreurs import RefusMetier
from metier.societe import DROIT_SOCIETE, MESSAGE_ABIME, MESSAGE_SVG, TAILLE_MAX_LOGO
from referentiels.models import Societe
from referentiels.services import (
    MESSAGE_FICHE_D_ABORD,
    enregistrer_societe,
    lire_societe,
    poser_logo,
    retirer_logo,
)
from tests.images import SVG, jpeg, png

pytestmark = pytest.mark.django_db

MESSAGE_SANS_DROIT = "Vous n'avez pas le droit de modifier la fiche de la société."


@pytest.fixture
def patron(django_user_model):
    return django_user_model.objects.create_superuser("patron", password="essai-local")


@pytest.fixture
def chef(django_user_model):
    """Un compte qui a tous les droits des groupes proposés, mais pas celui de la société."""
    call_command("initialiser_groupes", stdout=StringIO())
    utilisateur = django_user_model.objects.create_user("chef", password="essai-local")
    utilisateur.groups.add(Group.objects.get(name="Chef"))
    return django_user_model.objects.get(pk=utilisateur.pk)  # droits relus


def droit_societe() -> Permission:
    return Permission.objects.get(content_type__app_label="referentiels", codename="gerer_societe")


def fiche(utilisateur, **champs):
    return enregistrer_societe(utilisateur, **{"nom": "Bayala Commerce", **champs})


# Une seule ligne (critère 1).


def test_une_seconde_ligne_est_refusee_par_la_base(patron):
    fiche(patron)
    with pytest.raises(IntegrityError), transaction.atomic():
        Societe.objects.create(nom="Autre société")  # identifiant 1 : déjà pris
    with pytest.raises(IntegrityError, match="une_seule_ligne"), transaction.atomic():
        Societe.objects.create(pk=2, nom="Autre société")
    with (
        pytest.raises(IntegrityError, match="une_seule_ligne"),
        transaction.atomic(),
        connection.cursor() as curseur,
    ):
        curseur.execute("INSERT INTO referentiels_societe (id, nom) VALUES (2, 'Autre')")
    assert Societe.objects.count() == 1


def test_la_fiche_ne_se_supprime_pas(patron):
    fiche(patron)
    with pytest.raises(IntegrityError, match="ne se supprime pas"), transaction.atomic():
        Societe.objects.all().delete()
    with pytest.raises(IntegrityError), transaction.atomic():
        Societe.objects.filter(pk=1).update(id=2)
    assert Societe.objects.get().pk == 1


def test_la_base_refuse_un_nom_vide_et_un_logo_sans_type(patron):
    with pytest.raises(IntegrityError, match="nom_non_vide"), transaction.atomic():
        Societe.objects.create(nom="   ")
    with pytest.raises(IntegrityError, match="logo_et_type"), transaction.atomic():
        Societe.objects.create(nom="Bayala", logo=png())
    with pytest.raises(IntegrityError, match="logo_et_type"), transaction.atomic():
        Societe.objects.create(nom="Bayala", logo_type="image/png")
    with pytest.raises(IntegrityError, match="logo_et_type"), transaction.atomic():
        Societe.objects.create(nom="Bayala", logo=SVG, logo_type="image/svg+xml")


# Lire et enregistrer.


def test_sans_fiche_la_lecture_rend_rien():
    assert lire_societe() is None


def test_le_superutilisateur_cree_puis_modifie_la_fiche(patron):
    creee = fiche(
        patron,
        adresse="  Marché de Médina-Coura, Bamako ",
        telephone="+223 20 22 00 00",
        nif="084112233M",
        rccm="MA.BKO.2020.B.1234",
    )
    assert (creee.pk, creee.nom, creee.adresse) == (
        1,
        "Bayala Commerce",
        "Marché de Médina-Coura, Bamako",
    )
    assert (creee.telephone, creee.nif, creee.rccm) == (
        "+223 20 22 00 00",
        "084112233M",
        "MA.BKO.2020.B.1234",
    )
    assert (creee.logo, creee.logo_type) == (None, "")

    modifiee = fiche(patron, nom="Bayala SARL", telephone="")
    assert (modifiee.nom, modifiee.telephone, modifiee.adresse) == ("Bayala SARL", "", "")
    assert Societe.objects.count() == 1


def test_un_nom_vide_ou_un_texte_trop_long_est_refuse_champ_par_champ(patron):
    with pytest.raises(ValidationError) as erreur:
        fiche(patron, nom="   ", rccm="R" * 51)
    assert set(erreur.value.error_dict) == {"nom", "rccm"}
    assert lire_societe() is None


def test_le_logo_est_garde_avec_le_type_lu_dans_ses_octets(patron):
    fiche(patron)
    contenu = jpeg(400, 120)
    societe = poser_logo(patron, contenu)
    assert (societe.logo, societe.logo_type) == (contenu, "image/jpeg")
    assert isinstance(lire_societe().logo, bytes)

    societe = poser_logo(patron, png())
    assert (societe.logo, societe.logo_type) == (png(), "image/png")

    # Modifier la fiche ne touche pas au logo.
    assert fiche(patron, nom="Bayala SARL").logo == png()


def test_retirer_le_logo_vide_le_logo_et_son_type(patron):
    fiche(patron)
    poser_logo(patron, png())
    societe = retirer_logo(patron)
    assert (societe.logo, societe.logo_type) == (None, "")
    assert retirer_logo(patron).logo is None  # sans logo, rien à faire


def test_un_logo_avant_la_fiche_est_refuse(patron):
    with pytest.raises(ValidationError) as erreur:
        poser_logo(patron, png())
    assert erreur.value.message_dict == {"logo": [MESSAGE_FICHE_D_ABORD]}
    assert lire_societe() is None


# Logo refusé (critère 2).


@pytest.mark.parametrize(
    ("contenu", "message"),
    [
        (png(remplissage=TAILLE_MAX_LOGO), "Le logo pèse 201 Ko : 200 Ko au plus."),
        (SVG, MESSAGE_SVG),
        (b"\x89PNG\r\n\x1a\n" + b"<svg>pas une image</svg>", MESSAGE_ABIME),  # faux PNG
    ],
    ids=["trop-lourd", "svg", "faux-png"],
)
def test_un_logo_refuse_l_est_avec_son_message_et_rien_ne_change(patron, contenu, message):
    fiche(patron)
    poser_logo(patron, jpeg())
    with pytest.raises(ValidationError) as erreur:
        poser_logo(patron, contenu)
    assert erreur.value.message_dict == {"logo": [message]}
    assert (lire_societe().logo, lire_societe().logo_type) == (jpeg(), "image/jpeg")


# Sans le droit, rien ne s'écrit (critère 3).


def geste_sans_droit(geste, utilisateur):
    with pytest.raises(RefusMetier) as refus:
        geste(utilisateur)
    assert refus.value.message == MESSAGE_SANS_DROIT
    assert refus.value.details == {"droit": DROIT_SOCIETE}


GESTES = {
    "enregistrer": lambda u: fiche(u, nom="Prise de contrôle"),
    "poser-logo": lambda u: poser_logo(u, png()),
    "retirer-logo": retirer_logo,
}


@pytest.mark.parametrize("geste", GESTES.values(), ids=GESTES.keys())
def test_sans_le_droit_rien_ne_s_ecrit(patron, chef, geste):
    fiche(patron)
    poser_logo(patron, jpeg())
    journal = JournalAudit.objects.count()

    geste_sans_droit(geste, chef)
    geste_sans_droit(geste, None)

    societe = lire_societe()
    assert (societe.nom, societe.logo) == ("Bayala Commerce", jpeg())
    assert JournalAudit.objects.count() == journal


def test_le_droit_se_juge_avant_la_saisie(chef):
    # Même avec une saisie fautive, le refus est celui du droit (le droit se juge d'abord).
    geste_sans_droit(lambda u: fiche(u, nom=""), chef)
    geste_sans_droit(lambda u: poser_logo(u, SVG), chef)
    assert lire_societe() is None


def test_un_compte_qui_a_recu_le_droit_modifie_la_fiche_un_compte_inactif_non(
    django_user_model, patron
):
    fiche(patron)
    comptable = django_user_model.objects.create_user("comptable", password="essai-local")
    comptable.user_permissions.add(droit_societe())
    comptable = django_user_model.objects.get(pk=comptable.pk)
    assert fiche(comptable, nif="NIF-2").nif == "NIF-2"

    comptable.is_active = False
    comptable.save()
    geste_sans_droit(lambda u: fiche(u, nif="NIF-3"), comptable)
    assert lire_societe().nif == "NIF-2"


# Droit hors des groupes proposés (critère 4).


def test_initialiser_groupes_ne_donne_le_droit_a_aucun_groupe():
    call_command("initialiser_groupes", stdout=StringIO())
    call_command("initialiser_groupes", stdout=StringIO())  # relancée : toujours rien
    assert DROIT_SOCIETE in commande.HORS_GROUPES
    assert all(DROIT_SOCIETE not in droits for droits in commande.PROPOSITION.values())
    assert not droit_societe().group_set.exists()


# Journal d'audit : chaque changement, le logo résumé (ADR 0005).


def test_le_journal_suit_la_fiche_avec_son_auteur_sans_recopier_le_logo(patron):
    fiche(patron)
    poser_logo(patron, png())
    fiche(patron, telephone="+223 20 22 00 00")
    fiche(patron, telephone="+223 20 22 00 00")  # rien ne change : rien d'écrit
    retirer_logo(patron)

    lignes = list(JournalAudit.objects.filter(table_suivie="referentiels_societe").order_by("id"))
    assert [ligne.action for ligne in lignes] == [
        "creation",
        "modification",
        "modification",
        "modification",
    ]
    assert {ligne.auteur_id for ligne in lignes} == {patron.pk}
    assert {ligne.objet_id for ligne in lignes} == {1}

    resume = {"octets": len(png()), "sha256": hashlib.sha256(png()).hexdigest()}
    creation, logo_pose, telephone, logo_retire = lignes
    assert creation.avant is None
    assert creation.apres["logo"] is None and creation.apres["nom"] == "Bayala Commerce"
    assert (logo_pose.avant["logo"], logo_pose.apres["logo"]) == (None, resume)
    assert logo_pose.apres["logo_type"] == "image/png"
    assert telephone.apres["logo"] == resume == telephone.avant["logo"]
    assert telephone.apres["telephone"] == "+223 20 22 00 00"
    assert (logo_retire.avant["logo"], logo_retire.apres["logo"]) == (resume, None)
    for ligne in lignes:
        assert len(str(ligne.avant)) + len(str(ligne.apres)) < 1000


def test_le_rapport_du_journal_lit_la_fiche_avec_son_logo_resume(patron):
    # Le premier instantané du journal qui porte un objet (le résumé du logo) : l'écran et
    # l'export Excel du journal le lisent sans erreur.
    fiche(patron)
    poser_logo(patron, png())
    navigateur = Navigateur()
    navigateur.force_login(patron)

    reponse = navigateur.get("/api/rapports/audit?depuis=2000-01-01")
    assert reponse.status_code == 200, reponse.content
    lignes = [e for e in reponse.json()["elements"] if e["table_suivie"] == "referentiels_societe"]
    assert [e["action"] for e in lignes] == ["modification", "creation"]
    assert lignes[0]["apres_lisible"]["logo"] == {
        "octets": len(png()),
        "sha256": hashlib.sha256(png()).hexdigest(),
    }

    reponse = navigateur.get("/api/rapports/audit.xlsx?depuis=2000-01-01")
    assert reponse.status_code == 200, reponse.content
    cellules = load_workbook(BytesIO(reponse.content)).active.iter_rows(values_only=True)
    assert any(hashlib.sha256(png()).hexdigest() in str(ligne) for ligne in cellules)
