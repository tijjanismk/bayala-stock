"""M-5 : stock initial d'un site, une fois, avant tout autre geste (H10, H34, H53, T90 à T93)."""

import io
import uuid
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import transaction
from django.utils import timezone
from fils import Fil
from unites import unite

from commandes.models import Annulation, Commande, Livraison
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.services import CleDejaUtilisee, enregistrer_operation
from stock.stock_initial import importer_stock_initial, reference_du_fichier
from stock.transferts import envoyer_transfert

pytestmark = pytest.mark.django_db

EMPREINTE = "ab" * 32
AUTRE_EMPREINTE = "cd" * 32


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


def relu(utilisateur):
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin : saisit les entrées, n'importe pas le stock initial."""
    utilisateur = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    utilisateur.user_permissions.add(
        Permission.objects.get(content_type__app_label="stock", codename="saisir_entree")
    )
    return relu(utilisateur)


@pytest.fixture
def moussa(django_user_model):
    """Compte qui a le droit d'importer le stock initial, sans site ni « tous les sites ».

    Avant S-7, membre du groupe Administrateur, retiré (ADR 0010).
    """
    utilisateur = django_user_model.objects.create_user("moussa", password="essai-local")
    utilisateur.user_permissions.add(
        Permission.objects.get(content_type__app_label="stock", codename="importer_stock_initial")
    )
    return relu(utilisateur)


def initial(utilisateur, site, *lignes, cle=None, date=None, nom="inventaire.xlsx", empreinte=None):
    return importer_stock_initial(
        utilisateur,
        site=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[(getattr(article, "pk", article), quantite) for article, quantite in lignes],
        nom_fichier=nom,
        empreinte=empreinte or EMPREINTE,
    )


def solde(site, article):
    return (
        Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True).first()
    )


def comptes():
    return Operation.objects.count(), Mouvement.objects.count(), Solde.objects.count()


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` après chaque scénario (ADR 0004, T55)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


# Critères d'acceptation


def test_un_mouvement_par_article_et_solde_egal_a_la_quantite(chef, magasin, riz, mil):
    resultat = initial(chef, magasin, (riz, "120"), (mil, D("7.5")))

    operation = resultat.operation
    assert not resultat.deja_enregistree
    assert operation.mouvements.count() == 2
    assert operation.nature == Nature.STOCK_INITIAL and operation.site == magasin
    assert operation.reference == f"inventaire.xlsx (SHA-256 {EMPREINTE})"
    mouvements = {m.article_id: m for m in operation.mouvements.all()}
    assert set(mouvements) == {riz.pk, mil.pk}
    assert all(m.site_id == magasin.pk and not m.en_transit for m in mouvements.values())
    assert mouvements[riz.pk].quantite == D("120")
    assert solde(magasin, riz) == D("120") and solde(magasin, mil) == D("7.500")


def test_une_ligne_a_zero_n_ecrit_pas_de_mouvement(chef, magasin, riz, mil):
    operation = initial(chef, magasin, (riz, "0"), (mil, "3")).operation

    assert list(operation.mouvements.values_list("article_id", flat=True)) == [mil.pk]
    assert solde(magasin, riz) is None and solde(magasin, mil) == D("3")


def test_refuse_si_le_site_a_deja_une_operation(chef, magasin, riz):
    saisir_entree(chef, site=magasin, date_reelle=timezone.now(), cle=uuid.uuid4(),
                  lignes=[(riz.pk, "5")])  # fmt: skip

    with pytest.raises(RefusMetier, match="déjà des opérations"):
        initial(chef, magasin, (riz, "10"))
    assert comptes() == (1, 1, 1)


def test_un_second_stock_initial_est_refuse(chef, magasin, riz):
    initial(chef, magasin, (riz, "10"))

    with pytest.raises(RefusMetier, match="déjà son stock initial"):
        initial(chef, magasin, (riz, "20"))
    assert comptes() == (1, 1, 1) and solde(magasin, riz) == D("10")


# Site vierge


def test_un_transit_entrant_ne_bloque_pas_le_stock_initial(chef, magasin, depot, riz):
    """T92, décision de l'orchestrateur : seules comptent les opérations du site (H34)."""
    initial(chef, depot, (riz, "10"))
    envoyer_transfert(  # l'envoi de M-10, par son geste
        chef,
        site=depot,
        site_destination=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "4")],
    )
    assert not Operation.objects.filter(site=magasin).exists()

    initial(chef, magasin, (riz, "1"), empreinte=AUTRE_EMPREINTE)

    assert Operation.objects.count() == 3 and solde(magasin, riz) == D("1")
    transit = Mouvement.objects.filter(site=magasin, article=riz, en_transit=True)
    assert [m.quantite for m in transit] == [D("4")]  # reste à recevoir


def detail_de_commande(operation):
    """Le détail que `verifier_soldes` attend d'une livraison ou d'une annulation écrite
    par le service seul (M-8) : une commande soldée du magasin, sans ligne."""
    client, _ = Client.objects.get_or_create(nom="Client des essais")
    commande = Commande.objects.create(
        client=client,
        magasin_id=operation.site_id,
        auteur_id=operation.auteur_id,
        date_reelle=operation.date_reelle,
        cle=uuid.uuid4(),
        soldee_le=operation.date_reelle,
    )
    if operation.nature == Nature.LIVRAISON:
        Livraison.objects.create(operation=operation, commande=commande)
    else:
        Annulation.objects.create(operation=operation, commande=commande, cause="client")
    return operation


def test_refuse_si_le_site_a_une_operation_sans_mouvement(chef, magasin, riz):
    sans_mouvement = enregistrer_operation(chef, nature=Nature.ANNULATION, site=magasin,
                                           date_reelle=timezone.now(), cle=uuid.uuid4(),
                                           motif="essai")  # fmt: skip
    detail_de_commande(sans_mouvement.operation)

    with pytest.raises(RefusMetier, match="déjà des opérations"):
        initial(chef, magasin, (riz, "1"))


def test_un_autre_site_n_est_pas_gene(chef, magasin, depot, riz):
    initial(chef, magasin, (riz, "10"))

    initial(chef, depot, (riz, "3"), empreinte=AUTRE_EMPREINTE)
    assert solde(depot, riz) == D("3")


# Un fichier pour un seul site (H61, T165)


def test_le_meme_fichier_sur_un_second_site_est_refuse_avec_le_site_deja_fait(
    chef, magasin, depot, riz
):
    initial(chef, magasin, (riz, "10"))
    avant = comptes()

    # Même empreinte, autre nom et casse : c'est le même fichier.
    with pytest.raises(RefusMetier, match="stock initial du site « M1 — ") as refus:
        initial(chef, depot, (riz, "3"), nom="copie.xlsx", empreinte=EMPREINTE.upper())

    assert refus.value.details["site_id"] == magasin.pk
    assert comptes() == avant


def test_le_meme_nom_avec_une_autre_empreinte_passe(chef, magasin, depot, riz):
    initial(chef, magasin, (riz, "10"))

    initial(chef, depot, (riz, "3"), empreinte=AUTRE_EMPREINTE)

    assert solde(depot, riz) == D("3")


def test_la_base_refuse_la_meme_empreinte_sur_deux_stocks_initiaux(chef, magasin, depot, riz):
    """Deux imports simultanés passent chacun le contrôle du geste (verrou par site) :
    l'index unique de `stock/0005` refuse le second, traduit par le service."""
    initial(chef, magasin, (riz, "10"))
    avant = comptes()

    with pytest.raises(RefusMetier, match=r"autre site \(H61\)"):
        enregistrer_operation(
            chef,
            nature=Nature.STOCK_INITIAL,
            site=depot,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[],
            reference=reference_du_fichier("autre.xlsx", EMPREINTE),
        )

    assert comptes() == avant


# Lignes (H53, T93)


@pytest.mark.parametrize("zero", ["0", "000", "0.0", "0.000", 0, D("0"), D("0.00"), D("0E+2")])
def test_zero_strict_ignore(chef, magasin, riz, mil, zero):
    initial(chef, magasin, (riz, zero), (mil, "1"))

    assert Mouvement.objects.filter(article=riz).count() == 0


@pytest.mark.parametrize("valeur", [False, 0.0, "0.0000", "-0", D("-0"), D("0E-5"), "", " 0"])
def test_faux_zeros_refuses_avec_leur_rang(chef, magasin, riz, mil, valeur):
    with pytest.raises(RefusMetier) as refus:
        initial(chef, magasin, (mil, "1"), (riz, valeur))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 2 and ligne["code"] == "RIZ50"
    assert comptes() == (0, 0, 0)


def test_tout_a_zero_ou_vide_est_refuse(chef, magasin, riz, mil):
    with pytest.raises(RefusMetier, match="au moins un article"):
        initial(chef, magasin, (riz, "0"), (mil, 0))
    with pytest.raises(RefusMetier, match="au moins un article"):
        initial(chef, magasin)
    assert comptes() == (0, 0, 0)


def test_refus_du_service_garde_le_rang_du_fichier(chef, magasin, riz, mil):
    """Un zéro avant un article archivé : le refus du service cite le rang 2, pas 1."""
    Article.objects.filter(pk=mil.pk).update(archive=True)

    with pytest.raises(RefusMetier, match="archivé") as refus:
        initial(chef, magasin, (riz, "0"), (mil, "1"))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 2 and ligne["article_id"] == mil.pk
    assert comptes() == (0, 0, 0)


def test_refus_de_plusieurs_lignes_apres_des_zeros(chef, magasin, riz, mil):
    sucre = Article.objects.create(code="SUC", nom="Sucre", unite_id=unite("sac"))
    Article.objects.filter(pk__in=[mil.pk, sucre.pk]).update(archive=True)

    with pytest.raises(RefusMetier, match="2 lignes refusées") as refus:
        initial(chef, magasin, (mil, "1"), (riz, "0"), (sucre, "2"))

    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [1, 3]


def test_lignes_fautives_reunies_rangs_du_fichier(chef, magasin, riz, mil):
    """Une ligne à zéro garde son rang ; inconnue ou en double, elle reste signalée."""
    with pytest.raises(RefusMetier, match="3 lignes refusées") as refus:
        initial(chef, magasin, (riz, "0"), (999_999, "0"), (mil, "-2"), (riz, "4"))

    rangs = [(ligne["rang"], ligne["article_id"]) for ligne in refus.value.details["lignes"]]
    assert rangs == [(2, None), (3, mil.pk), (4, riz.pk)]
    assert comptes() == (0, 0, 0)


def test_article_archive_refuse_par_le_service(chef, magasin, riz):
    Article.objects.filter(pk=riz.pk).update(archive=True)

    with pytest.raises(RefusMetier, match="archivé"):
        initial(chef, magasin, (riz, "1"))
    assert comptes() == (0, 0, 0)


# Référence (T91)


def test_empreinte_en_minuscules(chef, magasin, riz):
    operation = initial(chef, magasin, (riz, "1"), empreinte="AB" * 32).operation

    assert operation.reference.endswith(f"(SHA-256 {EMPREINTE})")


@pytest.mark.parametrize("empreinte", ["ab" * 31, "ab" * 33, "zz" * 32, " " + "ab" * 32, None, 42])
def test_empreinte_mal_formee_refusee(chef, magasin, riz, empreinte):
    with pytest.raises(RefusMetier, match="SHA-256"):
        reference_du_fichier("inventaire.xlsx", empreinte)


@pytest.mark.parametrize("nom", ["", "   ", None, "inv\x00.xlsx"])
def test_nom_de_fichier_refuse(nom):
    with pytest.raises(RefusMetier):
        reference_du_fichier(nom, EMPREINTE)


def test_nom_non_encodable_refuse_par_le_service_sans_erreur_500(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="caractères valides"):
        initial(chef, magasin, (riz, "1"), nom="inv\ud800.xlsx")
    assert comptes() == (0, 0, 0)


def test_motif_non_encodable_refuse_par_le_service(chef, magasin):
    with pytest.raises(RefusMetier, match="caractères valides"):
        enregistrer_operation(chef, nature=Nature.ANNULATION, site=magasin,
                              date_reelle=timezone.now(), cle=uuid.uuid4(),
                              motif="erreur \udfff")  # fmt: skip
    assert comptes() == (0, 0, 0)


def test_nom_trop_long_tronque_avec_points_de_suspension(chef, magasin, riz):
    nom = "inventaire-" + "x" * 240 + ".xlsx"

    operation = initial(chef, magasin, (riz, "1"), nom=nom).operation

    reference = operation.reference
    assert len(reference) == 200
    assert reference.startswith("inventaire-xxx")
    assert reference.endswith(f"… (SHA-256 {EMPREINTE})")
    assert reference_du_fichier("  court.xlsx ", EMPREINTE) == f"court.xlsx (SHA-256 {EMPREINTE})"
    assert len(reference_du_fichier("n" * 125, EMPREINTE)) == 200  # tient juste, sans coupe


# Droit, périmètre, rejeu


def test_sans_le_droit_refuse_sans_rien_ecrire(awa, magasin, riz):
    with pytest.raises(RefusMetier, match="pas le droit d'importer le stock initial") as refus:
        initial(awa, magasin, (riz, "1"))

    assert refus.value.details["droit"] == "stock.importer_stock_initial"
    assert comptes() == (0, 0, 0)


def test_administrateur_sans_rattachement_au_site_refuse(moussa, magasin, riz):
    assert moussa.has_perm("stock.importer_stock_initial")

    with pytest.raises(SiteNonAutorise):
        initial(moussa, magasin, (riz, "1"))
    assert comptes() == (0, 0, 0)


def test_administrateur_rattache_au_site_importe(moussa, magasin, riz):
    SiteAutorise.objects.create(utilisateur=moussa, site=magasin)

    initial(relu(moussa), magasin, (riz, "8"))
    assert solde(magasin, riz) == D("8")


def test_site_hors_perimetre_refuse_avant_de_dire_s_il_a_des_operations(
    moussa, magasin, depot, riz, chef
):
    SiteAutorise.objects.create(utilisateur=moussa, site=depot)
    initial(chef, magasin, (riz, "1"))

    with pytest.raises(SiteNonAutorise):
        initial(relu(moussa), magasin, (riz, "1"))


def test_rejeu_meme_cle_rend_l_operation_sans_rien_ecrire(chef, magasin, riz):
    cle = uuid.uuid4()
    premier = initial(chef, magasin, (riz, "10"), cle=cle)

    second = initial(chef, magasin, (riz, "99"), cle=cle)
    assert second.deja_enregistree and second.operation == premier.operation
    assert comptes() == (1, 1, 1) and solde(magasin, riz) == D("10")


def test_cle_d_un_autre_geste_refusee(chef, magasin, depot, riz):
    cle = uuid.uuid4()
    saisir_entree(chef, site=depot, date_reelle=timezone.now(), cle=cle, lignes=[(riz.pk, "5")])

    with pytest.raises(CleDejaUtilisee):
        initial(chef, magasin, (riz, "1"), cle=cle)


# Concurrence (deux connexions)


concurrence = pytest.mark.django_db(transaction=True)


@concurrence
def test_deux_stocks_initiaux_simultanes_l_un_passe_l_autre_est_refuse(chef, magasin, riz):
    date = timezone.now()
    autre = Fil(lambda: initial(chef, magasin, (riz, "20"), date=date))

    with transaction.atomic():
        initial(chef, magasin, (riz, "10"), date=date)
        assert autre.bloque(ligne="referentiels_site")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier) and "déjà son stock initial" in erreur.message
    assert comptes() == (1, 1, 1) and solde(magasin, riz) == D("10")


@concurrence
def test_meme_cle_envoyee_deux_fois_en_meme_temps_rend_la_meme_operation(chef, magasin, riz):
    cle, date = uuid.uuid4(), timezone.now()
    autre = Fil(lambda: initial(chef, magasin, (riz, "10"), cle=cle, date=date))

    with transaction.atomic():
        premier = initial(chef, magasin, (riz, "10"), cle=cle, date=date)
        assert autre.bloque(ligne="referentiels_site")

    fil = autre.fin()
    assert fil.erreur is None and fil.resultat.deja_enregistree
    assert fil.resultat.operation.pk == premier.operation.pk
    assert comptes() == (1, 1, 1)


@concurrence
def test_entree_simultanee_attend_l_import_puis_passe_apres_lui(chef, magasin, riz, mil):
    date = timezone.now()
    entree = Fil(
        lambda: saisir_entree(
            chef, site=magasin, date_reelle=date, cle=uuid.uuid4(), lignes=[(mil.pk, "2")]
        )
    )

    with transaction.atomic():
        initial(chef, magasin, (riz, "10"), date=date)
        # le verrou exclusif du site la fait attendre
        assert entree.bloque(ligne="referentiels_site")

    fil = entree.fin()
    assert fil.erreur is None  # même date que le stock initial : permise (B7)
    assert solde(magasin, riz) == D("10") and solde(magasin, mil) == D("2")


@concurrence
def test_import_simultane_attend_l_entree_puis_est_refuse(chef, magasin, riz, mil):
    date = timezone.now()
    autre = Fil(lambda: initial(chef, magasin, (riz, "10"), date=date))

    with transaction.atomic():
        saisir_entree(
            chef, site=magasin, date_reelle=date, cle=uuid.uuid4(), lignes=[(mil.pk, "2")]
        )
        # le partage pris par l'entrée bloque le verrou exclusif
        assert autre.bloque(ligne="referentiels_site")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier) and "déjà des opérations" in erreur.message
    assert comptes() == (1, 1, 1)
