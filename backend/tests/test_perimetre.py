"""S-3 : sites autorisés et filtre central (ADR 0002, 0009, B4, T48 à T52)."""

import json

import pytest
from django.contrib import admin
from django.contrib.auth.models import AnonymousUser, Permission
from django.db import IntegrityError, transaction
from django.test import RequestFactory

from comptes.admin import SiteAutoriseEnLigne
from comptes.models import SiteAutorise, Utilisateur
from comptes.perimetre import (
    SiteNonAutorise,
    exiger_site,
    sites_en_ecriture,
    sites_en_lecture,
)
from config.api import api
from referentiels.models import Site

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
    with pytest.raises(SiteNonAutorise):
        exiger_site(u, m1)


def test_pour_le_chef_un_site_archive_reste_lisible_et_est_refuse_en_ecriture():
    archive = magasin("M1", archive=True)
    chef = donner(utilisateur("chef"), "acces_tous_sites")

    assert list(sites_en_lecture(chef)) == [archive]
    with pytest.raises(SiteNonAutorise):
        exiger_site(chef, archive)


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


def test_site_non_autorise_est_rendu_en_403_avec_le_message_en_francais():
    m2 = magasin("M2")
    u = utilisateur("awa", magasin("M1"))
    requete = RequestFactory().get("/api/")

    with pytest.raises(SiteNonAutorise) as erreur:
        exiger_site(u, m2)
    reponse = api.on_exception(requete, erreur.value)

    assert reponse.status_code == 403
    assert json.loads(reponse.content) == {"detail": "Ce site ne vous est pas autorisé."}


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
    existants = list(u.sites_autorises.order_by("pk"))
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
