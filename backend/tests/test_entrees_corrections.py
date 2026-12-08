"""M-4 : entrées et corrections, par le service de M-3 (H8, H9, ADR 0003, T75 à T78)."""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.utils import timezone
from unites import unite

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
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac"))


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
        lignes=[(getattr(article, "pk", article), quantite) for article, quantite in lignes],
        reference=reference,
    )


def correction(utilisateur, site, *lignes, motif="Comptage du soir", cle=None, date=None):
    return corriger_stock(
        utilisateur,
        site=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[(getattr(article, "pk", article), quantite) for article, quantite in lignes],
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


def test_chaque_droit_du_stock_est_declare_une_seule_fois():
    """M-10 ne redéclare pas `envoyer_transfert` ni `recevoir_transfert` sur `Transfert` (T79)."""
    codenames = list(
        Permission.objects.filter(content_type__app_label="stock").values_list(
            "codename", flat=True
        )
    )
    assert sorted(codenames) == sorted(set(codenames))


def test_une_entree_sans_le_droit_est_refusee_sans_rien_ecrire(django_user_model, magasin, riz):
    moussa = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=moussa, site=magasin)

    with pytest.raises(RefusMetier, match="pas le droit d'enregistrer une entrée"):
        entree(moussa, magasin, (riz, "10"))
    assert comptes() == (0, 0, 0)


def test_une_correction_est_refusee_meme_avec_l_ancien_droit(chef, awa, magasin, riz):
    entree(chef, magasin, (riz, "10"))
    awa = donner_droits(awa, "corriger_stock")
    avant = comptes()

    with pytest.raises(RefusMetier, match="superutilisateur"):
        correction(awa, magasin, (riz, "-2"))
    assert comptes() == avant
    assert solde(magasin, riz) == D("10")


def test_le_droit_ne_suffit_pas_hors_des_sites_autorises(awa, riz):
    autre = Site.objects.create(code="M2", nom="Autre magasin", nature="magasin")
    with pytest.raises(SiteNonAutorise):
        entree(awa, autre, (riz, "10"))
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


@pytest.mark.parametrize(
    ("quantite", "motif"),
    [
        ("-5", "chiffres et un point"),
        ("0", "strictement positive"),
        (2.5, "flottant"),
        ("1.0005", "deux décimales"),
        ("1.005", "deux décimales"),
        ("dix", "chiffres et un point"),
        (D("-1"), "strictement positive"),
    ],
)
def test_une_quantite_d_entree_non_positive_ou_illisible_est_refusee(
    awa, magasin, riz, quantite, motif
):
    with pytest.raises(RefusMetier, match=motif) as refus:
        entree(awa, magasin, (riz, quantite))
    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [1]
    assert comptes() == (0, 0, 0)


def test_le_refus_d_une_quantite_a_la_forme_des_refus_du_service(awa, magasin, riz, mil):
    with pytest.raises(RefusMetier) as refus:
        entree(awa, magasin, (riz, "3"), (mil, "-3"))
    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 2
    assert (ligne["article_id"], ligne["code"], ligne["site_id"]) == (mil.pk, "MIL", magasin.pk)
    assert refus.value.message == ligne["message"]
    assert comptes() == (0, 0, 0)


def test_toutes_les_lignes_fautives_sont_reunies(awa, magasin, riz, mil):
    with pytest.raises(RefusMetier, match="4 lignes refusées") as refus:
        entree(awa, magasin, (riz, "0"), (mil, "2"), (riz, "1"), ("x", "1"), (mil, "dix"))
    lignes = refus.value.details["lignes"]
    assert [ligne["rang"] for ligne in lignes] == [1, 3, 4, 5]
    assert "une fois par opération" in lignes[1]["message"]
    assert lignes[2]["message"] == "Article inconnu."
    assert comptes() == (0, 0, 0)


def test_un_article_en_double_est_refuse_avec_son_rang(awa, magasin, riz, mil):
    with pytest.raises(RefusMetier, match="une fois par opération") as refus:
        entree(awa, magasin, (riz, "1"), (mil, "1"), (riz, "2"))
    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [3]
    assert comptes() == (0, 0, 0)


def test_un_article_inconnu_est_refuse_avec_son_rang(awa, magasin, riz):
    with pytest.raises(RefusMetier, match="Article inconnu") as refus:
        saisir_entree(
            awa,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[(riz.pk, "1"), (riz.pk + 1000, "1")],
        )
    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [2]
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
    with pytest.raises(RefusMetier, match="Article inconnu") as refus:
        saisir_entree(
            awa, site=magasin, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[("RIZ", "1")]
        )
    assert refus.value.details["lignes"][0]["rang"] == 1


def test_une_paire_mal_formee_est_refusee_avec_son_rang(awa, magasin, riz):
    with pytest.raises(RefusMetier, match="un article et une quantité") as refus:
        saisir_entree(
            awa, site=magasin, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk,)]
        )
    assert refus.value.details["lignes"][0]["rang"] == 1


def test_une_reference_de_200_caracteres_est_acceptee(awa, magasin, riz):
    assert entree(awa, magasin, (riz, "1"), reference="x" * 200).operation.reference == "x" * 200


def test_une_reference_avec_un_caractere_nul_est_refusee_sans_rien_ecrire(awa, magasin, riz):
    with pytest.raises(RefusMetier, match="caractère nul"):
        entree(awa, magasin, (riz, "1"), reference="BL\x00 12")
    assert comptes() == (0, 0, 0)


def test_une_entree_datee_de_la_veille_sans_antidater_est_refusee(awa, magasin, riz):
    with pytest.raises(RefusMetier):
        entree(awa, magasin, (riz, "1"), date=timezone.now() - timedelta(days=1))
    assert comptes() == (0, 0, 0)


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


def test_une_correction_qui_rend_le_stock_negatif_passe(chef, magasin, riz):
    """Avant M-25 : refusée avec le manque. Le stock ne refuse plus (ADR 0027)."""
    entree(chef, magasin, (riz, "4"))

    faite = correction(chef, magasin, (riz, "-5"))

    assert solde(magasin, riz) == D("-1")
    assert [(s.rang, s.article, s.quantite) for s in faite.stocks] == [(1, riz.pk, D("-1"))]


def test_une_correction_antidatee_qui_rend_un_jour_passe_negatif_passe(chef, magasin, riz):
    """Avant M-25 : refusée, le stock étant nul ce jour-là. Une date passée ne refuse plus."""
    maintenant = timezone.now()
    entree(chef, magasin, (riz, "4"), date=maintenant - timedelta(days=3))
    correction(chef, magasin, (riz, "-4"), date=maintenant - timedelta(days=2))
    entree(chef, magasin, (riz, "4"), date=maintenant - timedelta(hours=1))

    correction(chef, magasin, (riz, "-1"), date=maintenant - timedelta(days=1))

    assert solde(magasin, riz) == D("3")


@pytest.mark.parametrize(
    ("quantite", "motif"),
    [
        ("0", "jamais nulle"),
        ("-0", "jamais nulle"),
        ("-0.000", "jamais nulle"),
        (D("-0"), "jamais nulle"),
        (1.5, "flottant"),
        ("--2", "chiffres et un point"),
    ],
)
def test_une_quantite_de_correction_nulle_ou_illisible_est_refusee(
    chef, magasin, riz, quantite, motif
):
    with pytest.raises(RefusMetier, match=motif) as refus:
        correction(chef, magasin, (riz, quantite))
    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [1]
    assert comptes() == (0, 0, 0)


def test_un_motif_avec_un_caractere_nul_est_refuse_sans_rien_ecrire(chef, magasin, riz):
    entree(chef, magasin, (riz, "5"))
    avant = comptes()

    with pytest.raises(RefusMetier, match="caractère nul"):
        correction(chef, magasin, (riz, "-1"), motif="Comptage\x00")
    assert comptes() == avant


def test_le_rejeu_d_une_correction_rend_la_meme_operation_sans_rien_ecrire(chef, magasin, riz):
    entree(chef, magasin, (riz, "5"))
    cle = uuid.uuid4()
    premier = correction(chef, magasin, (riz, "-2"), cle=cle)
    second = correction(chef, magasin, (riz, "-2"), cle=cle)

    assert second.deja_enregistree
    assert second.operation == premier.operation
    assert solde(magasin, riz) == D("3")


def test_une_correction_hors_des_sites_autorises_est_refusee(chef, awa, depot, riz):
    entree(chef, depot, (riz, "5"))
    awa = donner_droits(awa, "corriger_stock")
    avant = comptes()

    with pytest.raises(RefusMetier, match="superutilisateur"):
        correction(awa, depot, (riz, "-1"))
    assert comptes() == avant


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
