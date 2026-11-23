"""M-4 : entrées et corrections, par le service de M-3 (H8, H9, ADR 0003, T75 à T78)."""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.utils import timezone

from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.services import CleDejaUtilisee

pytestmark = pytest.mark.django_db


# Données


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


@pytest.fixture
def depot(magasin):
    return Site.objects.create(
        code="D1", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=magasin
    )


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite="sac")


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite="sac")


@pytest.fixture
def chef(django_user_model):
    """Superutilisateur : tous les sites et tous les droits."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


def donner_droits(utilisateur, *codenames):
    for codename in codenames:
        utilisateur.user_permissions.add(
            Permission.objects.get(content_type__app_label="stock", codename=codename)
        )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin : saisit les entrées, ne corrige pas."""
    utilisateur = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    return donner_droits(utilisateur, "saisir_entree")


def entree(utilisateur, site, *lignes, reference="", cle=None, date=None):
    return saisir_entree(
        utilisateur,
        site=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
        reference=reference,
    )


def correction(utilisateur, site, *lignes, motif="Comptage du soir", cle=None, date=None):
    return corriger_stock(
        utilisateur,
        site=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
        motif=motif,
    )


def solde(site, article):
    return (
        Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True).first()
    )


def comptes():
    return Operation.objects.count(), Mouvement.objects.count(), Solde.objects.count()


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` sans écart après chaque scénario (critère de M-4)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


# Droits


def test_les_droits_de_stock_0003_sont_declares_avec_leurs_libelles():
    """Entrée et correction (M-4), et ceux de M-5 et M-10 déclarés ici (T79)."""
    attendus = {
        "saisir_entree": "Enregistrer une entrée",
        "corriger_stock": "Corriger le stock",
        "importer_stock_initial": "Importer le stock initial",
        "envoyer_transfert": "Envoyer un transfert",
        "recevoir_transfert": "Recevoir un transfert",
    }
    libelles = dict(
        Permission.objects.filter(
            content_type__app_label="stock", codename__in=attendus
        ).values_list("codename", "name")
    )
    assert libelles == attendus


def test_une_entree_sans_le_droit_est_refusee_sans_rien_ecrire(django_user_model, magasin, riz):
    moussa = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=moussa, site=magasin)

    with pytest.raises(RefusMetier, match="pas le droit d'enregistrer une entrée"):
        entree(moussa, magasin, (riz, "10"))
    assert comptes() == (0, 0, 0)


def test_une_correction_sans_le_droit_est_refusee_sans_rien_ecrire(chef, awa, magasin, riz):
    entree(chef, magasin, (riz, "10"))
    avant = comptes()

    with pytest.raises(RefusMetier, match="pas le droit de corriger le stock"):
        correction(awa, magasin, (riz, "-2"))
    assert comptes() == avant
    assert solde(magasin, riz) == D("10")


def test_le_droit_ne_suffit_pas_hors_des_sites_autorises(awa, depot, riz):
    with pytest.raises(SiteNonAutorise):
        entree(awa, depot, (riz, "10"))
    assert comptes() == (0, 0, 0)


# Entrée


def test_une_entree_augmente_le_solde_et_garde_sa_reference(awa, magasin, riz, mil):
    resultat = entree(
        awa, magasin, (riz, "40"), (mil, "12.5"), reference="  Conteneur MSKU 123456  "
    )

    operation = resultat.operation
    assert not resultat.deja_enregistree
    assert operation.nature == Nature.ENTREE
    assert operation.reference == "Conteneur MSKU 123456"
    assert operation.auteur == awa
    assert sorted(operation.mouvements.values_list("quantite", flat=True)) == [D("12.5"), D("40")]
    assert solde(magasin, riz) == D("40")
    assert solde(magasin, mil) == D("12.5")


def test_une_entree_sans_reference_est_permise(awa, magasin, riz):
    assert entree(awa, magasin, (riz, "1")).operation.reference == ""


@pytest.mark.parametrize("quantite", ["-5", "0", 2.5, "1.0005", "dix", D("-1")])
def test_une_quantite_d_entree_non_positive_ou_illisible_est_refusee(awa, magasin, riz, quantite):
    with pytest.raises(RefusMetier, match="Ligne 1"):
        entree(awa, magasin, (riz, quantite))
    assert comptes() == (0, 0, 0)


def test_le_refus_d_une_quantite_nomme_sa_ligne(awa, magasin, riz, mil):
    with pytest.raises(RefusMetier, match="Ligne 2") as refus:
        entree(awa, magasin, (riz, "3"), (mil, "-3"))
    assert refus.value.details["rang"] == 2
    assert comptes() == (0, 0, 0)


def test_une_entree_sans_article_est_refusee(awa, magasin):
    with pytest.raises(RefusMetier, match="au moins un article"):
        entree(awa, magasin)
    assert comptes() == (0, 0, 0)


def test_une_reference_trop_longue_est_refusee(awa, magasin, riz):
    with pytest.raises(RefusMetier, match="200 caractères"):
        entree(awa, magasin, (riz, "1"), reference="x" * 201)
    assert comptes() == (0, 0, 0)


def test_un_article_qui_n_est_pas_un_identifiant_est_refuse(awa, magasin):
    with pytest.raises(RefusMetier, match="article inconnu"):
        saisir_entree(
            awa, site=magasin, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[("RIZ", "1")]
        )


def test_le_rejeu_d_une_entree_rend_la_meme_operation_sans_rien_ecrire(awa, magasin, riz):
    cle = uuid.uuid4()
    premier = entree(awa, magasin, (riz, "5"), cle=cle)
    second = entree(awa, magasin, (riz, "5"), cle=cle)

    assert second.deja_enregistree
    assert second.operation == premier.operation
    assert solde(magasin, riz) == D("5")
    assert Operation.objects.count() == 1


def test_le_rejeu_passe_avant_le_droit(awa, magasin, riz):
    """T72, T77 : l'auteur relit son geste même si son droit lui a été retiré depuis."""
    cle = uuid.uuid4()
    premier = entree(awa, magasin, (riz, "5"), cle=cle)
    awa.user_permissions.clear()
    awa = type(awa).objects.get(pk=awa.pk)

    assert entree(awa, magasin, (riz, "5"), cle=cle).operation == premier.operation


def test_la_cle_d_une_entree_reprise_pour_une_correction_est_refusee(chef, magasin, riz):
    cle = uuid.uuid4()
    entree(chef, magasin, (riz, "5"), cle=cle)

    with pytest.raises(CleDejaUtilisee):
        correction(chef, magasin, (riz, "-1"), cle=cle)


# Correction


def test_une_correction_ajoute_ou_retire_avec_son_motif(chef, magasin, riz, mil):
    entree(chef, magasin, (riz, "10"))

    resultat = correction(chef, magasin, (riz, "-3"), (mil, "2"), motif="  Inventaire  ")

    operation = resultat.operation
    assert operation.nature == Nature.CORRECTION
    assert operation.motif == "Inventaire"
    assert solde(magasin, riz) == D("7")
    assert solde(magasin, mil) == D("2")


@pytest.mark.parametrize("motif", ["", "   ", None])
def test_une_correction_sans_motif_est_refusee(chef, magasin, riz, motif):
    entree(chef, magasin, (riz, "10"))
    avant = comptes()

    with pytest.raises(RefusMetier, match="motif"):
        correction(chef, magasin, (riz, "-1"), motif=motif)
    assert comptes() == avant


def test_une_correction_qui_rendrait_le_stock_negatif_est_refusee(chef, magasin, riz):
    entree(chef, magasin, (riz, "4"))
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        correction(chef, magasin, (riz, "-5"))
    assert refus.value.details["lignes"][0]["manque"] is not None
    assert comptes() == avant
    assert solde(magasin, riz) == D("4")


def test_une_correction_antidatee_qui_rendrait_un_jour_passe_negatif_est_refusee(
    chef, magasin, riz
):
    maintenant = timezone.now()
    entree(chef, magasin, (riz, "4"), date=maintenant - timedelta(days=3))
    correction(chef, magasin, (riz, "-4"), date=maintenant - timedelta(days=2))
    entree(chef, magasin, (riz, "4"), date=maintenant - timedelta(hours=1))

    with pytest.raises(RefusMetier):
        correction(chef, magasin, (riz, "-1"), date=maintenant - timedelta(days=1))
    assert solde(magasin, riz) == D("4")


@pytest.mark.parametrize("quantite", ["0", "-0", 1.5, "--2"])
def test_une_quantite_de_correction_nulle_ou_illisible_est_refusee(chef, magasin, riz, quantite):
    with pytest.raises(RefusMetier, match="Ligne 1"):
        correction(chef, magasin, (riz, quantite))
    assert comptes() == (0, 0, 0)


def test_une_correction_sans_article_est_refusee(chef, magasin):
    with pytest.raises(RefusMetier, match="au moins un article"):
        correction(chef, magasin)


def test_une_entree_en_double_est_reparee_par_une_correction_qui_la_cite(chef, awa, magasin, riz):
    """ADR 0003 : « entrée en trop ou en double » → correction négative qui cite l'entrée."""
    premiere = entree(awa, magasin, (riz, "40"), reference="Conteneur 7").operation
    doublon = entree(awa, magasin, (riz, "40"), reference="Conteneur 7").operation
    assert solde(magasin, riz) == D("80")

    reparation = correction(
        chef, magasin, (riz, "-40"), motif=f"Entrée n° {doublon.pk} saisie deux fois"
    ).operation

    assert solde(magasin, riz) == D("40")
    assert f"n° {doublon.pk}" in reparation.motif
    assert Operation.objects.filter(pk__in=[premiere.pk, doublon.pk]).count() == 2  # rien d'effacé
    assert list(Mouvement.objects.filter(operation=doublon).values_list("quantite", flat=True)) == [
        D("40")
    ]
    sortie = io.StringIO()
    call_command("verifier_soldes", stdout=sortie)
