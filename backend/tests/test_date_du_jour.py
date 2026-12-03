"""Date du jour obligatoire (H35 révisée le 2026-12-03) : aucun groupe proposé n'antidate ;
plus tôt le même jour reste libre ; le droit donné à la main dans l'admin vaut encore."""

import io
import uuid
from datetime import timedelta

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.utils import timezone
from unites import unite

from comptes.models import SiteAutorise
from metier.dates import debut_du_jour_a_bamako, jour_a_bamako
from metier.erreurs import RefusMetier
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.models import Operation

pytestmark = pytest.mark.django_db

GROUPES = ["Gestionnaire de magasin", "Gestionnaire d'entrepôt", "Chef"]


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))


def membre(django_user_model, groupe, site):
    """Compte ordinaire d'un groupe proposé par `initialiser_groupes`, sans droit à la main."""
    call_command("initialiser_groupes", stdout=io.StringIO())
    utilisateur = django_user_model.objects.create_user("awa", password="essai-local")
    utilisateur.groups.add(Group.objects.get(name=groupe))
    SiteAutorise.objects.create(utilisateur=utilisateur, site=site)
    return type(utilisateur).objects.get(pk=utilisateur.pk)


def avec_droit(utilisateur, codename):
    utilisateur.user_permissions.add(
        Permission.objects.get(content_type__app_label="stock", codename=codename)
    )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


def entree(utilisateur, site, article, date):
    return saisir_entree(
        utilisateur,
        site=site,
        date_reelle=date,
        cle=uuid.uuid4(),
        lignes=[(article.pk, "1")],
        reference="",
    )


def il_y_a(jours):
    return timezone.now() - timedelta(days=jours)


@pytest.mark.parametrize("groupe", GROUPES)
def test_un_membre_d_un_groupe_propose_ne_date_ni_de_la_veille_ni_d_avant(
    django_user_model, magasin, riz, groupe
):
    awa = membre(django_user_model, groupe, magasin)
    assert awa.has_perm("stock.saisir_entree")

    with pytest.raises(RefusMetier, match="droit « antidater »"):
        entree(awa, magasin, riz, il_y_a(1))
    with pytest.raises(RefusMetier, match="droit « antidater long »"):
        entree(awa, magasin, riz, il_y_a(3))
    assert not Operation.objects.exists()


@pytest.mark.parametrize("groupe", GROUPES)
def test_plus_tot_le_meme_jour_reste_libre_pour_un_membre_d_un_groupe_propose(
    django_user_model, magasin, riz, groupe
):
    awa = membre(django_user_model, groupe, magasin)
    minuit = debut_du_jour_a_bamako(jour_a_bamako(timezone.now()))

    entree(awa, magasin, riz, minuit)

    assert Operation.objects.get().date_reelle == minuit


def test_le_droit_antidater_donne_a_la_main_permet_la_veille_et_l_avant_veille(
    django_user_model, magasin, riz
):
    awa = avec_droit(membre(django_user_model, "Gestionnaire de magasin", magasin), "antidater")

    entree(awa, magasin, riz, il_y_a(1))
    entree(awa, magasin, riz, il_y_a(2))
    with pytest.raises(RefusMetier, match="droit « antidater long »"):
        entree(awa, magasin, riz, il_y_a(3))
    assert Operation.objects.count() == 2


def test_le_droit_antidater_long_donne_a_la_main_permet_sept_jours(django_user_model, magasin, riz):
    chef = avec_droit(membre(django_user_model, "Chef", magasin), "antidater_long")

    entree(chef, magasin, riz, il_y_a(7))
    with pytest.raises(RefusMetier, match="plus de 7 jours"):
        entree(chef, magasin, riz, il_y_a(8))
    assert Operation.objects.count() == 1
