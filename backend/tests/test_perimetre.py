"""S-3 : sites autorisés et filtre central (ADR 0002, 0009, B4, T48 à T52)."""

import json
import uuid

import pytest
from django.contrib import admin
from django.contrib.auth.models import AnonymousUser, Group, Permission
from django.db import IntegrityError, transaction
from django.forms import CheckboxInput, MultiWidget
from django.test import RequestFactory
from django.utils import timezone
from unites import unite

from comptes.admin import SiteAutoriseEnLigne
from comptes.models import SiteAutorise, Utilisateur
from comptes.perimetre import (
    SiteArchive,
    SiteNonAutorise,
    exiger_site,
    sites_en_ecriture,
    sites_en_lecture,
)
from config.api import api
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.models import Operation

pytestmark = pytest.mark.django_db


def magasin(code, archive=False):
    return Site.objects.create(
        code=code, nom=f"Magasin {code}", nature=Site.Nature.MAGASIN, archive=archive
    )


def utilisateur(nom="awa", *sites, **champs):
    u = Utilisateur.objects.create_user(username=nom, password="essai-s3", **champs)
    for site in sites:
        SiteAutorise.objects.create(utilisateur=u, site=site)
    return u


def donner(u, *codenames):
    u.user_permissions.add(
        *Permission.objects.filter(content_type__app_label="comptes", codename__in=codenames)
    )
    return Utilisateur.objects.get(pk=u.pk)  # le cache des droits repart à vide


# Utilisateur rattaché


def test_un_utilisateur_rattache_a_un_site_ne_voit_que_lui():
    m1, _m2 = magasin("M1"), magasin("M2")
    u = utilisateur("awa", m1)

    assert list(sites_en_ecriture(u)) == [m1]
    assert list(sites_en_lecture(u)) == [m1]


def test_un_utilisateur_sans_rattachement_ne_voit_rien():
    magasin("M1")
    u = utilisateur("awa")

    assert not sites_en_ecriture(u).exists()
    assert not sites_en_lecture(u).exists()


def test_un_compte_inactif_ou_anonyme_ne_voit_rien():
    m1 = magasin("M1")
    inactif = utilisateur("awa", m1, is_active=False)
    chef_inactif = donner(utilisateur("chef", is_active=False), "acces_tous_sites")

    for u in (inactif, chef_inactif, AnonymousUser()):
        assert not sites_en_lecture(u).exists()
        assert not sites_en_ecriture(u).exists()


# Tous les sites


def test_acces_tous_sites_voit_tous_les_sites_non_archives_meme_crees_apres_le_droit():
    m1 = magasin("M1")
    chef = donner(utilisateur("chef"), "acces_tous_sites")
    m2 = magasin("M2")  # créé après l'attribution du droit
    magasin("M3", archive=True)

    assert set(sites_en_ecriture(chef)) == {m1, m2}


def test_un_superutilisateur_voit_tous_les_sites_non_archives():
    m1 = magasin("M1")
    admin_ = Utilisateur.objects.create_superuser(username="admin", password="essai-s3")
    m2 = magasin("M2")
    archive = magasin("M3", archive=True)

    assert set(sites_en_ecriture(admin_)) == {m1, m2}
    assert set(sites_en_lecture(admin_)) == {m1, m2, archive}


def test_voir_stock_tous_sites_n_elargit_ni_la_lecture_ni_l_ecriture():
    m1, _m2 = magasin("M1"), magasin("M2")
    u = donner(utilisateur("awa", m1), "voir_stock_tous_sites")

    assert list(sites_en_lecture(u)) == [m1]
    assert list(sites_en_ecriture(u)) == [m1]


# Site archivé (B4)


def test_un_site_archive_reste_lisible_et_est_refuse_en_ecriture():
    m1 = magasin("M1")
    u = utilisateur("awa", m1)
    m1.archive = True
    m1.save()

    assert list(sites_en_lecture(u)) == [m1]
    assert not sites_en_ecriture(u).exists()
    with pytest.raises(SiteArchive, match="Ce site est archivé : il ne reçoit plus d'écriture."):
        exiger_site(u, m1)


def test_pour_le_chef_un_site_archive_reste_lisible_et_est_refuse_en_ecriture():
    archive = magasin("M1", archive=True)
    chef = donner(utilisateur("chef"), "acces_tous_sites")

    assert list(sites_en_lecture(chef)) == [archive]
    with pytest.raises(SiteArchive, match="Ce site est archivé : il ne reçoit plus d'écriture."):
        exiger_site(chef, archive.pk)


def test_un_site_archive_non_rattache_garde_le_message_commun():
    archive = magasin("M2", archive=True)
    u = utilisateur("awa", magasin("M1"))

    with pytest.raises(SiteNonAutorise) as erreur:
        exiger_site(u, archive)
    assert not isinstance(erreur.value, SiteArchive)
    assert str(erreur.value) == "Ce site ne vous est pas autorisé."


# exiger_site et le 403


def test_exiger_site_rend_le_site_autorise_par_objet_ou_par_id():
    m1 = magasin("M1")
    u = utilisateur("awa", m1)

    assert exiger_site(u, m1) == m1
    assert exiger_site(u, m1.pk) == m1


def test_exiger_site_refuse_un_site_non_rattache_ou_inconnu():
    m1, m2 = magasin("M1"), magasin("M2")
    u = utilisateur("awa", m1)

    for site in (m2, m2.pk, 999_999):
        with pytest.raises(SiteNonAutorise, match="Ce site ne vous est pas autorisé."):
            exiger_site(u, site)


def test_exiger_site_refuse_un_id_mal_forme_sans_autre_erreur():
    m1 = magasin("M1")
    u = utilisateur("awa", m1)

    for site in ("abc", "", None, "1.5", [m1.pk]):
        with pytest.raises(SiteNonAutorise, match="Ce site ne vous est pas autorisé."):
            exiger_site(u, site)


def test_acces_tous_sites_donne_par_un_groupe_voit_tous_les_sites_non_archives():
    m1, m2 = magasin("M1"), magasin("M2")
    magasin("M3", archive=True)
    chefs = Group.objects.create(name="Chefs")
    chefs.permissions.add(Permission.objects.get(codename="acces_tous_sites"))
    chef = utilisateur("chef")
    chef.groups.add(chefs)

    assert set(sites_en_ecriture(chef)) == {m1, m2}


def test_site_non_autorise_est_rendu_en_403_avec_le_message_en_francais():
    m2 = magasin("M2")
    u = utilisateur("awa", magasin("M1"))
    requete = RequestFactory().get("/api/")

    with pytest.raises(SiteNonAutorise) as erreur:
        exiger_site(u, m2)
    reponse = api.on_exception(requete, erreur.value)

    assert reponse.status_code == 403
    assert json.loads(reponse.content) == {"detail": "Ce site ne vous est pas autorisé."}


def test_un_geste_sur_un_site_archive_rattache_recoit_le_message_lisible_en_403():
    m1 = magasin("M1", archive=True)
    u = utilisateur("awa", m1)
    u.user_permissions.add(Permission.objects.get(codename="saisir_entree"))
    u = Utilisateur.objects.get(pk=u.pk)
    riz = Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))

    with pytest.raises(SiteArchive) as erreur:
        saisir_entree(
            u, site=m1.pk, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "1")]
        )
    reponse = api.on_exception(RequestFactory().post("/api/"), erreur.value)

    assert reponse.status_code == 403
    assert json.loads(reponse.content) == {
        "detail": "Ce site est archivé : il ne reçoit plus d'écriture."
    }
    assert not Operation.objects.exists()


# Rattachement en double


def test_un_rattachement_en_double_est_refuse_par_la_base():
    m1 = magasin("M1")
    u = utilisateur("awa", m1)

    with pytest.raises(IntegrityError), transaction.atomic():
        SiteAutorise.objects.create(utilisateur=u, site=m1)


def _formset_admin(u, lignes):
    """Formulaire en ligne de la fiche utilisateur, tel que l'admin le construit."""
    requete = RequestFactory().post("/admin/")
    requete.user = Utilisateur.objects.create_superuser(username="admin", password="essai-s3")
    en_ligne = SiteAutoriseEnLigne(Utilisateur, admin.site)
    Formset = en_ligne.get_formset(requete, u)
    existants = list(u.rattachements.order_by("pk"))
    prefixe = Formset.get_default_prefix()
    donnees = {
        f"{prefixe}-TOTAL_FORMS": str(len(existants) + len(lignes)),
        f"{prefixe}-INITIAL_FORMS": str(len(existants)),
    }
    for i, ligne in enumerate(existants):
        donnees[f"{prefixe}-{i}-id"] = str(ligne.pk)
        donnees[f"{prefixe}-{i}-utilisateur"] = str(u.pk)
        donnees[f"{prefixe}-{i}-site"] = str(ligne.site_id)
    for j, site in enumerate(lignes, start=len(existants)):
        donnees[f"{prefixe}-{j}-utilisateur"] = str(u.pk)
        donnees[f"{prefixe}-{j}-site"] = str(site.pk)
    return Formset(donnees, instance=u, prefix=prefixe)


def test_l_admin_refuse_un_rattachement_deja_present():
    m1 = magasin("M1")
    u = utilisateur("awa", m1)

    formset = _formset_admin(u, [m1])

    assert not formset.is_valid()
    assert "Ce site est déjà rattaché à cet utilisateur." in str(formset.errors)


def test_l_admin_refuse_deux_fois_le_meme_site_dans_une_saisie():
    m1 = magasin("M1")
    u = utilisateur("awa")

    formset = _formset_admin(u, [m1, m1])

    assert not formset.is_valid()


def test_l_admin_rattache_un_site_archive_ou_non():
    m1, archive = magasin("M1"), magasin("M2", archive=True)
    u = utilisateur("awa")

    formset = _formset_admin(u, [m1, archive])
    assert formset.is_valid(), formset.errors
    formset.save()

    assert set(sites_en_lecture(u)) == {m1, archive}


def test_la_fiche_utilisateur_de_l_admin_montre_les_sites_autorises(client):
    u = utilisateur("awa", magasin("M1"))
    client.force_login(Utilisateur.objects.create_superuser(username="admin", password="essai-s3"))

    reponse = client.get(f"/admin/comptes/utilisateur/{u.pk}/change/")

    assert reponse.status_code == 200
    assert "sites autorisés" in reponse.content.decode().lower()


def _donnees_du_formulaire(form):
    """Valeurs actuelles d'un formulaire de l'admin, telles qu'un navigateur les renverrait."""
    donnees = {}
    for champ in form:
        if champ.field.disabled:
            continue
        nom, valeur, widget = champ.html_name, champ.value(), champ.field.widget
        if isinstance(widget, MultiWidget):
            for suffixe, partie in zip(
                widget.widgets_names, widget.decompress(valeur), strict=True
            ):
                donnees[nom + suffixe] = "" if partie is None else str(partie)
        elif isinstance(widget, CheckboxInput):
            if valeur:
                donnees[nom] = "on"
        elif isinstance(valeur, (list, tuple)):
            donnees[nom] = [str(v.pk if hasattr(v, "pk") else v) for v in valeur]
        elif valeur is not None:
            donnees[nom] = str(valeur)
    return donnees


def test_un_superutilisateur_rattache_un_site_par_la_fiche_utilisateur_de_l_admin(client):
    # Un équipier qui n'est pas superutilisateur n'entre plus (ADR 0010) : test_comptes.py.
    m1 = magasin("M1")
    u = utilisateur("awa")
    client.force_login(Utilisateur.objects.create_superuser(username="moussa", password="essai-s3"))
    adresse = f"/admin/comptes/utilisateur/{u.pk}/change/"

    page = client.get(adresse)
    assert page.status_code == 200
    formulaire = page.context["adminform"].form
    [en_ligne] = page.context["inline_admin_formsets"]
    formset = en_ligne.formset
    # Les champs qu'on va remplir sont bien présents (le formulaire n'est pas en lecture seule).
    assert {"username", "is_active"} <= set(formulaire.fields)
    assert "site" in formset.empty_form.fields

    donnees = _donnees_du_formulaire(formulaire)
    donnees.update(_donnees_du_formulaire(formset.management_form))
    prefixe = formset.prefix
    donnees[f"{prefixe}-TOTAL_FORMS"] = "1"
    donnees[f"{prefixe}-0-site"] = str(m1.pk)
    donnees[f"{prefixe}-0-utilisateur"] = str(u.pk)
    reponse = client.post(adresse, donnees)

    assert reponse.status_code == 302, reponse.context and reponse.context["errors"]
    assert list(SiteAutorise.objects.filter(utilisateur=u).values_list("site", flat=True)) == [
        m1.pk
    ]
