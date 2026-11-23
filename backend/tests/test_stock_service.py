"""M-3 : le service unique qui enregistre une opération (ADR 0004, 0007, 0002 ; B6, B7).

Aucun geste métier encore : les tests passent par un geste d'essai, une entrée
pour les quantités positives et une correction motivée pour les retraits.
Les tests de concurrence tiennent une transaction dans le fil principal et
vérifient que la seconde, dans un autre fil, attend un verrou (T70).
"""

import io
import threading
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Site
from stock.models import Mouvement, Nature, Operation, Solde
from stock.services import CleDejaUtilisee, Ligne, enregistrer_operation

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
    """Superutilisateur : tous les sites et tous les droits, antidater compris."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin, sans droit d'antidater."""
    utilisateur = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    return utilisateur


def donner_droit(utilisateur, codename):
    utilisateur.user_permissions.add(
        Permission.objects.get(content_type__app_label="stock", codename=codename)
    )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


def geste(utilisateur, site, *lignes, date=None, cle=None, nature=None, maintenant=None):
    """Geste d'essai : `lignes` en (article, quantité) ou en `Ligne`."""
    lignes = [
        ligne if isinstance(ligne, Ligne) else Ligne(article=ligne[0].pk, quantite=D(ligne[1]))
        for ligne in lignes
    ]
    if nature is None:
        nature = Nature.ENTREE if all(ligne.quantite > 0 for ligne in lignes) else Nature.CORRECTION
    return enregistrer_operation(
        utilisateur,
        nature=nature,
        site=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=lignes,
        motif="" if nature == Nature.ENTREE else "essai",
        maintenant=maintenant,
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


# Enregistrement


def test_une_entree_ecrit_l_operation_ses_mouvements_et_tient_le_solde(chef, magasin, riz, mil):
    resultat = geste(chef, magasin, (riz, "10"), (mil, "2.5"))

    assert not resultat.deja_enregistree
    operation = Operation.objects.get()
    assert resultat.operation == operation
    assert operation.auteur == chef and operation.site == magasin
    assert operation.date_saisie is not None  # posée par la base, jamais par le service
    assert solde(magasin, riz) == D("10") and solde(magasin, mil) == D("2.5")


def test_la_date_reelle_est_recopiee_sur_chaque_mouvement(chef, magasin, depot, riz, mil):
    date = timezone.now() - timedelta(minutes=5)
    geste(chef, magasin, (riz, "10"), date=date)
    resultat = geste(
        chef,
        magasin,
        Ligne(article=riz.pk, quantite=D("-4")),
        Ligne(article=riz.pk, quantite=D("4"), site=depot.pk, en_transit=True),
        Ligne(article=mil.pk, quantite=D("3"), site=depot.pk),
        nature=Nature.CORRECTION,
    )

    operation = Operation.objects.get(pk=resultat.operation.pk)
    dates = set(operation.mouvements.values_list("date_reelle", flat=True))
    assert dates == {operation.date_reelle}
    assert operation.mouvements.count() == 3
    assert solde(magasin, riz) == D("6") and solde(depot, mil) == D("3")


def test_une_operation_sans_ligne_est_permise(chef, magasin):
    # L'annulation du non-livré n'écrit aucun mouvement (M-8) ; chaque geste dira s'il en exige.
    resultat = geste(chef, magasin, nature=Nature.ANNULATION)

    assert resultat.operation.mouvements.count() == 0


# Refus


def test_un_retrait_au_dela_du_stock_est_refuse_avec_l_article_et_le_manque(chef, magasin, riz):
    geste(chef, magasin, (riz, "3"))

    with pytest.raises(RefusMetier) as refus:
        geste(chef, magasin, (riz, "-5"))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["code"] == "RIZ50"
    assert ligne["disponible"] == D("3") and ligne["manque"] == D("2")
    assert "RIZ50" in refus.value.message and "manque 2" in refus.value.message


def test_les_refus_sont_donnes_ligne_par_ligne(chef, magasin, riz, mil):
    geste(chef, magasin, (riz, "1"))
    mil_archive = Article.objects.create(code="SEL", nom="Sel", unite="sac", archive=True)

    with pytest.raises(RefusMetier) as refus:
        geste(chef, magasin, (riz, "-2"), (mil, "-1"), (mil_archive, "-1"))

    lignes = refus.value.details["lignes"]
    assert [ligne["code"] for ligne in lignes] == ["SEL", "RIZ50", "MIL"]
    assert "archivé" in lignes[0]["message"]
    assert lignes[1]["manque"] == D("1") and lignes[2]["manque"] == D("1")
    assert refus.value.message == "3 lignes refusées."


def test_une_operation_refusee_n_ecrit_rien(chef, magasin, depot, riz, mil):
    geste(chef, magasin, (riz, "1"))
    avant = comptes()

    with pytest.raises(RefusMetier):
        # mil n'a encore aucun solde : le service l'aurait créé à zéro avant de refuser.
        geste(
            chef,
            magasin,
            (riz, "-1"),
            (mil, "-1"),
            Ligne(article=mil.pk, quantite=D("5"), site=depot.pk),
        )

    assert comptes() == avant
    assert solde(magasin, riz) == D("1")


def test_un_site_non_autorise_est_refuse(awa, depot, riz):
    with pytest.raises(SiteNonAutorise):
        geste(awa, depot, (riz, "1"))
    assert comptes() == (0, 0, 0)


def test_un_site_archive_est_refuse(chef, riz):
    ferme = Site.objects.create(code="M9", nom="Magasin fermé", nature="magasin", archive=True)

    with pytest.raises(SiteNonAutorise):
        geste(chef, ferme, (riz, "1"))


def test_une_ligne_sur_un_site_hors_perimetre_n_est_pas_refusee_par_le_service(
    awa, magasin, depot, riz
):
    # Le transit chez le destinataire découle de l'opération (ADR 0002) : c'est au geste de juger.
    geste(awa, magasin, (riz, "5"))

    geste(
        awa,
        magasin,
        Ligne(article=riz.pk, quantite=D("-2")),
        Ligne(article=riz.pk, quantite=D("2"), site=depot.pk, en_transit=True),
        nature=Nature.CORRECTION,
    )

    assert solde(magasin, riz) == D("3")


def test_un_article_archive_est_refuse(chef, magasin):
    sel = Article.objects.create(code="SEL", nom="Sel", unite="sac", archive=True)

    with pytest.raises(RefusMetier, match="archivé"):
        geste(chef, magasin, (sel, "1"))
    assert comptes() == (0, 0, 0)


def test_une_date_future_est_refusee(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="futur"):
        geste(chef, magasin, (riz, "1"), date=timezone.now() + timedelta(hours=1))


def test_la_veille_demande_le_droit_antidater(awa, magasin, riz):
    maintenant = timezone.now()
    veille = maintenant - timedelta(days=1)

    with pytest.raises(RefusMetier, match="antidater"):
        geste(awa, magasin, (riz, "1"), date=veille, maintenant=maintenant)

    awa = donner_droit(awa, "antidater")
    geste(awa, magasin, (riz, "1"), date=veille, maintenant=maintenant)
    with pytest.raises(RefusMetier, match="antidater long"):
        geste(awa, magasin, (riz, "1"), date=maintenant - timedelta(days=3), maintenant=maintenant)


def test_les_deux_droits_d_antidater_sont_declares():
    codes = set(
        Permission.objects.filter(content_type__app_label="stock").values_list(
            "codename", flat=True
        )
    )
    assert {"antidater", "antidater_long"} <= codes


def test_une_sortie_antidatee_qui_rendrait_un_jour_passe_negatif_est_refusee(chef, magasin, riz):
    maintenant = timezone.now()
    avant_hier = maintenant - timedelta(days=2)
    geste(chef, magasin, (riz, "5"), date=avant_hier, maintenant=maintenant)
    geste(chef, magasin, (riz, "10"), date=maintenant - timedelta(days=1), maintenant=maintenant)

    with pytest.raises(RefusMetier) as refus:
        geste(
            chef,
            magasin,
            (riz, "-8"),
            date=avant_hier + timedelta(minutes=1),
            maintenant=maintenant,
        )

    (ligne,) = refus.value.details["lignes"]
    assert solde(magasin, riz) == D("15")  # le stock présent suffisait
    assert ligne["disponible"] == D("5") and ligne["manque"] == D("3")
    assert "pas à la date choisie" in ligne["message"]


def test_un_mouvement_de_meme_date_compte_dans_le_stock_a_l_instant(chef, magasin, riz):
    date = timezone.now() - timedelta(minutes=10)
    geste(chef, magasin, (riz, "4"), date=date)

    geste(chef, magasin, (riz, "-4"), date=date)

    assert solde(magasin, riz) == D("0")


def test_un_geste_date_avant_le_stock_initial_de_son_site_est_refuse(chef, magasin, depot, riz):
    maintenant = timezone.now()
    ouverture = maintenant - timedelta(hours=2)
    geste(
        chef,
        magasin,
        (riz, "10"),
        date=ouverture,
        nature=Nature.STOCK_INITIAL,
        maintenant=maintenant,
    )

    with pytest.raises(RefusMetier, match="stock initial du site"):
        geste(
            chef, magasin, (riz, "1"), date=ouverture - timedelta(minutes=1), maintenant=maintenant
        )

    geste(chef, magasin, (riz, "1"), date=ouverture, maintenant=maintenant)  # égalité permise
    # Un site sans stock initial n'impose rien.
    geste(chef, depot, (riz, "1"), date=ouverture - timedelta(minutes=1), maintenant=maintenant)


def test_le_meme_article_deux_fois_dans_une_operation_est_refuse(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="qu'une fois"):
        geste(chef, magasin, (riz, "1"), (riz, "2"))


def test_une_quantite_nulle_ou_flottante_est_refusee(chef, magasin, riz):
    with pytest.raises(RefusMetier):
        geste(chef, magasin, Ligne(article=riz.pk, quantite=D("0")))
    with pytest.raises(RefusMetier):
        geste(chef, magasin, Ligne(article=riz.pk, quantite=1.5))


# Clé d'idempotence (ADR 0007, B6)


def test_une_autre_contrainte_unique_n_est_pas_prise_pour_un_doublon_de_cle(chef, magasin, riz):
    geste(chef, magasin, (riz, "1"), nature=Nature.STOCK_INITIAL)

    with pytest.raises(IntegrityError, match="stock_operation_un_stock_initial_par_site"):
        geste(chef, magasin, (riz, "1"), nature=Nature.STOCK_INITIAL)
    assert Operation.objects.count() == 1


def test_la_meme_cle_envoyee_deux_fois_rend_la_meme_operation(chef, magasin, riz):
    cle = uuid.uuid4()
    premier = geste(chef, magasin, (riz, "40"), cle=cle)

    second = geste(chef, magasin, (riz, "40"), cle=cle)

    assert second.deja_enregistree
    assert second.operation.pk == premier.operation.pk
    assert comptes() == (1, 1, 1)
    assert solde(magasin, riz) == D("40")


def test_la_meme_cle_par_un_autre_auteur_est_refusee(chef, awa, magasin, riz):
    cle = uuid.uuid4()
    geste(chef, magasin, (riz, "40"), cle=cle)

    with pytest.raises(CleDejaUtilisee):
        geste(awa, magasin, (riz, "40"), cle=cle)
    assert comptes() == (1, 1, 1)


# Concurrence (deux connexions)


class Fil(threading.Thread):
    """Appelle le service dans une seconde connexion Django ; garde le résultat ou l'erreur."""

    def __init__(self, fonction):
        super().__init__(daemon=True)
        self.fonction = fonction
        self.resultat = None
        self.erreur = None

    def run(self):
        try:
            with connection.cursor() as curseur:
                curseur.execute("SET lock_timeout = '10s'")  # bloqué : échoue au lieu de pendre
            self.resultat = self.fonction()
        except Exception as erreur:  # rendue au test principal
            self.erreur = erreur
        finally:
            connection.close()

    def bloque(self):
        """Démarre et vérifie que le fil attend un verrou."""
        self.start()
        self.join(timeout=0.5)
        return self.is_alive()

    def fin(self):
        self.join(timeout=15)
        assert not self.is_alive()
        return self


concurrence = pytest.mark.django_db(transaction=True)


@concurrence
def test_deux_retraits_simultanes_du_dernier_carton_l_un_passe_l_autre_est_refuse(
    chef, magasin, riz
):
    geste(chef, magasin, (riz, "1"))
    autre = Fil(lambda: geste(chef, magasin, (riz, "-1")))

    with transaction.atomic():
        geste(chef, magasin, (riz, "-1"))
        assert autre.bloque()

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier)
    (ligne,) = erreur.details["lignes"]
    assert ligne["code"] == "RIZ50" and ligne["manque"] == D("1")
    assert solde(magasin, riz) == D("0")
    assert Operation.objects.count() == 2


@concurrence
def test_deux_operations_croisees_sur_les_deux_memes_articles_ne_s_interbloquent_pas(
    chef, magasin, depot, riz, mil
):
    geste(chef, magasin, (riz, "5"), (mil, "5"))
    geste(chef, depot, (riz, "5"), (mil, "5"))

    def croisee(site, autre_site, premier, second):
        return geste(
            chef,
            site,
            Ligne(article=premier.pk, quantite=D("-1")),
            Ligne(article=second.pk, quantite=D("-1")),
            Ligne(article=second.pk, quantite=D("1"), site=autre_site.pk),
            nature=Nature.CORRECTION,
        )

    # Mêmes articles, ordre inverse, et chacune touche aussi le site de l'autre.
    autre = Fil(lambda: croisee(depot, magasin, mil, riz))
    with transaction.atomic():
        croisee(magasin, depot, riz, mil)
        assert autre.bloque()

    assert autre.fin().erreur is None
    assert solde(magasin, riz) == D("5") and solde(magasin, mil) == D("4")
    assert solde(depot, mil) == D("5") and solde(depot, riz) == D("4")


@concurrence
def test_la_meme_cle_envoyee_deux_fois_en_meme_temps_donne_une_seule_operation(chef, magasin, riz):
    cle = uuid.uuid4()
    autre = Fil(lambda: geste(chef, magasin, (riz, "40"), cle=cle))

    with transaction.atomic():
        premier = geste(chef, magasin, (riz, "40"), cle=cle)
        assert autre.bloque()

    second = autre.fin().resultat
    assert second.deja_enregistree and second.operation.pk == premier.operation.pk
    assert Operation.objects.count() == 1 and solde(magasin, riz) == D("40")


@concurrence
def test_la_meme_cle_en_meme_temps_sur_deux_sites_passe_par_l_index_unique(
    chef, magasin, depot, riz
):
    # Aucun verrou commun : c'est l'index unique qui fait attendre, puis échouer, le second.
    cle = uuid.uuid4()
    autre = Fil(lambda: geste(chef, depot, (riz, "7"), cle=cle))

    with transaction.atomic():
        premier = geste(chef, magasin, (riz, "40"), cle=cle)
        assert autre.bloque()

    second = autre.fin().resultat
    assert second.deja_enregistree and second.operation.pk == premier.operation.pk
    assert Operation.objects.count() == 1 and solde(depot, riz) is None


@concurrence
def test_deux_operations_croisees_lancees_ensemble_ne_s_interbloquent_jamais(
    chef, magasin, depot, riz, mil
):
    geste(chef, magasin, (riz, "20"), (mil, "20"))
    geste(chef, depot, (riz, "20"), (mil, "20"))

    def croisee(depart, site, autre_site, premier, second):
        def lancer():
            depart.wait(timeout=5)
            return geste(
                chef,
                site,
                Ligne(article=premier.pk, quantite=D("-1")),
                Ligne(article=second.pk, quantite=D("-1")),
                Ligne(article=premier.pk, quantite=D("1"), site=autre_site.pk),
                nature=Nature.CORRECTION,
            )

        return lancer

    for _ in range(10):
        depart = threading.Barrier(2)
        fils = [
            Fil(croisee(depart, magasin, depot, riz, mil)),
            Fil(croisee(depart, depot, magasin, mil, riz)),
        ]
        for fil in fils:
            fil.start()
        # Un interblocage remonterait en `OperationalError` dans l'un des fils.
        assert [fil.fin().erreur for fil in fils] == [None, None]

    assert solde(magasin, riz) == D("10") and solde(magasin, mil) == D("20")
    assert solde(depot, mil) == D("10") and solde(depot, riz) == D("20")


@concurrence
def test_un_archivage_du_site_attend_la_fin_de_l_operation_puis_est_refuse(chef, magasin, riz):
    geste(chef, magasin, (riz, "3"))

    def archiver():
        Site.objects.filter(pk=magasin.pk).update(archive=True)

    autre = Fil(archiver)
    with transaction.atomic():
        # Sans mouvement, seul le verrou du service (T70) tient le site, pas celui de T56.
        geste(chef, magasin, nature=Nature.ANNULATION)
        assert autre.bloque()

    erreur = autre.fin().erreur
    assert isinstance(erreur, IntegrityError) and "encore du stock" in str(erreur)
    assert not Site.objects.get(pk=magasin.pk).archive
