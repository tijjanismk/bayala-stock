"""M-9 : retours et reprises pour erreur (H13, H32, H42, H45, H57, T33 ; ADR 0003, 0007,
0008 ; B7, B10, B12).

Les tests de concurrence tiennent une transaction dans le fil principal et
vérifient que la seconde, dans un autre fil, attend le verrou de la commande (ou du
client, pour l'archivage pendant une reprise).
"""

import io
import threading
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from audit.models import JournalAudit
from commandes.livraisons import livrer
from commandes.models import Commande, LigneRetour, Livraison, Retour
from commandes.retours import recevoir_retour
from commandes.services import (
    CleDejaUtilisee,
    LigneDemandee,
    creer_commande,
    restes_a_livrer,
    sommes_annulees,
    sommes_livrees,
    sommes_reprises,
    sommes_retournees,
)
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.commandes import CAUSES_RETOUR
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.services import Ligne, enregistrer_operation

pytestmark = pytest.mark.django_db


# Données


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


@pytest.fixture
def autre_magasin():
    return Site.objects.create(code="M2", nom="Magasin de Kalaban", nature=Site.Nature.MAGASIN)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite="sac")


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite="sac")


@pytest.fixture
def client_awa():
    return Client.objects.create(nom="Awa Traoré")


@pytest.fixture
def chef(django_user_model):
    """Superutilisateur : tous les sites et tous les droits."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


def avec_droits(utilisateur, *codenames):
    for codename in codenames:
        utilisateur.user_permissions.add(Permission.objects.get(codename=codename))
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


@pytest.fixture
def gestionnaire(django_user_model, magasin, autre_magasin):
    """Gestionnaire des deux magasins : commande, livraison, annulation, retour."""
    utilisateur = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    SiteAutorise.objects.create(utilisateur=utilisateur, site=autre_magasin)
    return avec_droits(
        utilisateur, "saisir_commande", "livrer", "annuler_non_livre", "recevoir_retour"
    )


def entree(chef, site, *lignes):
    saisir_entree(
        chef,
        site=site,
        date_reelle=timezone.now() - timedelta(seconds=30),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    )


def commander(utilisateur, client, site, *lignes):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=site,
        date_reelle=timezone.now() - timedelta(seconds=20),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q)) for a, q in lignes],
    ).commande


def livraison(utilisateur, commande, *lignes, date=None):
    return livrer(
        utilisateur,
        commande.pk,
        site=commande.magasin_id,
        date_reelle=date or timezone.now() - timedelta(seconds=10),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    ).livraison


def retour(
    utilisateur,
    livree,
    *lignes,
    cause="client",
    motif="sacs abîmés",
    site=None,
    cle=None,
    date=None,
):
    """`lignes` en (article, quantité) ; le site est celui de la livraison par défaut."""
    return recevoir_retour(
        utilisateur,
        livree.pk,
        site=site if site is not None else livree.operation.site_id,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        cause=cause,
        motif=motif,
        lignes=[(a.pk, q) for a, q in lignes],
    )


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


def refuse_en_sql(requete, *parametres, motif):
    with pytest.raises(IntegrityError, match=motif), transaction.atomic():
        sql(requete, *parametres)


def comptes():
    return (
        Operation.objects.filter(nature=Nature.RETOUR).count(),
        Retour.objects.count(),
        LigneRetour.objects.count(),
    )


def relue(commande):
    return Commande.objects.get(pk=commande.pk)


def solde(site, article):
    trouve = Solde.objects.filter(site=site, article=article).first()
    return trouve.quantite if trouve else D("0")


def retourne_sur(livree, article):
    ligne = livree.lignes.get(ligne_commande__article=article)
    return sommes_retournees(livree)[ligne.pk]


@pytest.fixture
def livree(gestionnaire, chef, client_awa, magasin, riz, mil):
    """Commande de 10 riz et 4 mil, livrée en entier (soldée) ; le stock du magasin est
    alors nul."""
    entree(chef, magasin, (riz, "10"), (mil, "4"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "4"))
    return livraison(gestionnaire, commande, (riz, "10"), (mil, "4"))


# Invariants après chaque scénario (ADR 0003, 0004, B12, T28)


@pytest.fixture
def ecart_provoque():
    """Marque un test qui écrit un écart exprès : pas d'invariants à la fin."""


@pytest.fixture(autouse=True)
def invariants_apres_chaque_test(request, db):
    yield
    if "ecart_provoque" in request.fixturenames:
        return
    call_command("verifier_soldes", stdout=io.StringIO())
    assert not Operation.objects.filter(nature=Nature.RETOUR, retour__isnull=True).exists()
    for fait in Retour.objects.select_related("operation", "livraison__operation"):
        assert fait.operation.nature == Nature.RETOUR
        assert fait.operation.site_id == fait.livraison.operation.site_id  # H32
        assert fait.operation.date_reelle >= fait.livraison.operation.date_reelle  # B7
        assert fait.operation.motif.strip()
        detail = {}
        for ligne in fait.lignes.select_related("ligne_livraison__ligne_commande"):
            assert ligne.ligne_livraison.livraison_id == fait.livraison_id
            detail[ligne.ligne_livraison.ligne_commande.article_id] = ligne.quantite
        assert detail
        mouvements = Mouvement.objects.filter(operation_id=fait.pk)
        assert {m.article_id: m.quantite for m in mouvements} == detail
        assert all(m.site_id == fait.operation.site_id and not m.en_transit for m in mouvements)
    for livree in Livraison.objects.all():
        retournes = sommes_retournees(livree)
        assert all(retournes[ligne.pk] <= ligne.quantite for ligne in livree.lignes.all())  # H13
    for commande in Commande.objects.all():
        livre, annule = sommes_livrees(commande), sommes_annulees(commande)
        repris = sommes_reprises(commande)
        lignes = list(commande.lignes.all())
        servi = {
            ligne.pk: livre[ligne.pk] - repris[ligne.pk] + annule[ligne.pk] for ligne in lignes
        }
        assert all(servi[ligne.pk] <= ligne.quantite for ligne in lignes)
        un_reste = any(servi[ligne.pk] < ligne.quantite for ligne in lignes)
        assert (commande.soldee_le is None) == un_reste  # T28, T33


# Le droit, la cause, le motif


def test_les_causes_du_modele_sont_celles_de_la_regle_et_du_check():
    assert Retour.Cause.values == list(CAUSES_RETOUR) == ["client", "erreur_saisie"]


def test_le_droit_recevoir_retour_est_declare_avec_son_libelle():
    droit = Permission.objects.get(codename="recevoir_retour")
    assert droit.content_type.app_label == "commandes"
    assert droit.name == "Recevoir un retour"


def test_sans_le_droit_le_retour_est_refuse_sans_rien_ecrire(
    django_user_model, livree, magasin, riz
):
    sans = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=sans, site=magasin)

    with pytest.raises(RefusMetier, match="pas le droit d'enregistrer un retour") as refus:
        retour(sans, livree, (riz, "1"))
    assert refus.value.details["droit"] == "commandes.recevoir_retour"
    assert comptes() == (0, 0, 0)


@pytest.mark.parametrize("cause", ["", "CLIENT", "erreur", "rupture", None, 1])
def test_une_cause_inconnue_est_refusee(gestionnaire, livree, riz, cause):
    with pytest.raises(RefusMetier, match="client ou erreur_saisie"):
        retour(gestionnaire, livree, (riz, "1"), cause=cause)
    assert comptes() == (0, 0, 0)


@pytest.mark.parametrize("motif", ["", "   ", None])
def test_un_retour_sans_motif_est_refuse(gestionnaire, livree, riz, motif):
    with pytest.raises(RefusMetier, match="porte un motif"):
        retour(gestionnaire, livree, (riz, "1"), motif=motif)
    assert comptes() == (0, 0, 0)


def test_un_retour_sans_ligne_est_refuse(gestionnaire, livree):
    with pytest.raises(RefusMetier, match="au moins un article"):
        retour(gestionnaire, livree)
    assert comptes() == (0, 0, 0)


@pytest.mark.parametrize("inconnue", [10**9, "1", True, None])
def test_une_livraison_inconnue_est_refusee(gestionnaire, magasin, riz, inconnue):
    with pytest.raises(RefusMetier, match="Livraison inconnue"):
        recevoir_retour(
            gestionnaire,
            inconnue,
            site=magasin.pk,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            cause="client",
            motif="rendu",
            lignes=[(riz.pk, "1")],
        )


def test_hors_du_perimetre_du_magasin_le_retour_est_refuse(
    django_user_model, livree, autre_magasin, riz
):
    ailleurs = django_user_model.objects.create_user("fanta", password="essai-local")
    SiteAutorise.objects.create(utilisateur=ailleurs, site=autre_magasin)
    ailleurs = avec_droits(ailleurs, "recevoir_retour")

    with pytest.raises(SiteNonAutorise):
        retour(ailleurs, livree, (riz, "1"))
    assert comptes() == (0, 0, 0)


# Critères d'acceptation


def test_retour_partiel_puis_complement_jusqu_au_livre(gestionnaire, livree, magasin, riz):
    retour(gestionnaire, livree, (riz, "3"))
    assert retourne_sur(livree, riz) == D("3")
    assert solde(magasin, riz) == D("3")

    retour(gestionnaire, livree, (riz, "7"), motif="le reste des sacs")

    assert retourne_sur(livree, riz) == D("10")
    assert solde(magasin, riz) == D("10")
    assert comptes() == (2, 2, 2)


def test_au_dela_du_livre_moins_deja_retourne_est_refuse_toutes_causes_confondues(
    gestionnaire, livree, magasin, riz
):
    retour(gestionnaire, livree, (riz, "6"))
    retour(gestionnaire, livree, (riz, "2"), cause="erreur_saisie")

    for cause in CAUSES_RETOUR:
        with pytest.raises(RefusMetier, match=r"dépasse ce qui reste à rendre \(2\)") as refus:
            retour(gestionnaire, livree, (riz, "2.001"), cause=cause)
        ligne = refus.value.details["lignes"][0]
        assert (ligne["rang"], ligne["article_id"], ligne["site_id"]) == (1, riz.pk, magasin.pk)
    assert comptes() == (2, 2, 2)
    assert solde(magasin, riz) == D("8")


def test_un_retour_par_un_autre_magasin_est_refuse(gestionnaire, livree, autre_magasin, riz):
    with pytest.raises(RefusMetier, match="Seul le magasin qui a fait la livraison"):
        retour(gestionnaire, livree, (riz, "1"), site=autre_magasin.pk)
    with pytest.raises(RefusMetier, match="Seul le magasin qui a fait la livraison"):
        retour(gestionnaire, livree, (riz, "1"), site=str(livree.operation.site_id))
    assert comptes() == (0, 0, 0)
    assert solde(autre_magasin, riz) == D("0")


def test_retour_du_client_le_solde_augmente_et_le_reste_ne_change_pas(
    gestionnaire, livree, magasin, riz
):
    commande = livree.commande
    soldee_le = relue(commande).soldee_le
    assert soldee_le is not None

    fait = retour(gestionnaire, livree, (riz, "4"), cause="client")

    assert solde(magasin, riz) == D("4")
    assert restes_a_livrer(commande)[riz.pk] == D("0")
    assert relue(commande).soldee_le == soldee_le
    assert fait.retour.cause == "client" and not fait.deja_enregistree
    operation = fait.retour.operation
    assert (operation.nature, operation.site_id, operation.motif) == (
        Nature.RETOUR,
        magasin.pk,
        "sacs abîmés",
    )


def test_reprise_pour_erreur_rouvre_le_reste_et_la_commande_puis_se_livre(
    gestionnaire, chef, client_awa, magasin, riz
):
    """Livraison saisie pour 10, 8 remis : la reprise de 2 remet 2 en stock, rouvre un reste
    de 2 et la commande n'est plus soldée ; les 2 se livrent ensuite (B12)."""
    entree(chef, magasin, (riz, "10"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    livree = livraison(gestionnaire, commande, (riz, "10"))
    assert relue(commande).soldee_le is not None
    figee_le = relue(commande).figee_le

    fait = retour(
        gestionnaire, livree, (riz, "2"), cause="erreur_saisie", motif="8 remis, 10 saisis"
    )

    assert fait.retour.cause == "erreur_saisie"
    assert solde(magasin, riz) == D("2")
    assert restes_a_livrer(commande)[riz.pk] == D("2")
    assert relue(commande).soldee_le is None
    assert relue(commande).figee_le == figee_le  # ne change plus (ADR 0008)

    livraison(gestionnaire, commande, (riz, "2"), date=timezone.now())

    assert solde(magasin, riz) == D("0")
    assert restes_a_livrer(commande)[riz.pk] == D("0")
    assert relue(commande).soldee_le is not None


def test_une_reprise_sur_une_commande_non_soldee_augmente_le_reste(
    gestionnaire, chef, client_awa, magasin, riz
):
    entree(chef, magasin, (riz, "6"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    livree = livraison(gestionnaire, commande, (riz, "6"))

    retour(gestionnaire, livree, (riz, "1"), cause="erreur_saisie")

    assert restes_a_livrer(commande)[riz.pk] == D("5")
    assert relue(commande).soldee_le is None


def test_un_retour_date_avant_sa_livraison_est_refuse(gestionnaire, livree, riz):
    avant = livree.operation.date_reelle - timedelta(seconds=1)
    with pytest.raises(RefusMetier, match="« retour » ne peut pas précéder celle de « livraison »"):
        retour(gestionnaire, livree, (riz, "1"), date=avant)
    assert comptes() == (0, 0, 0)

    retour(gestionnaire, livree, (riz, "1"), date=livree.operation.date_reelle)  # égalité permise
    assert comptes() == (1, 1, 1)


# Lignes refusées


def test_un_article_hors_de_la_livraison_est_refuse(
    gestionnaire, chef, client_awa, magasin, riz, mil
):
    """Le mil est dans la commande, pas dans cette livraison ; le sucre nulle part."""
    sucre = Article.objects.create(code="SUC", nom="Sucre 50 kg", unite="sac")
    entree(chef, magasin, (riz, "5"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "5"), (mil, "2"))
    livree = livraison(gestionnaire, commande, (riz, "5"))

    with pytest.raises(RefusMetier, match="2 lignes refusées") as refus:
        retour(gestionnaire, livree, (riz, "1"), (mil, "1"), (sucre, "1"))
    lignes = refus.value.details["lignes"]
    assert [ligne["rang"] for ligne in lignes] == [2, 3]
    assert all("n'est pas dans la livraison" in ligne["message"] for ligne in lignes)
    assert comptes() == (0, 0, 0)


@pytest.mark.parametrize("cause", CAUSES_RETOUR)
def test_un_article_archive_ne_recoit_pas_de_retour(gestionnaire, livree, riz, cause):
    """T56 : un article archivé ne reçoit plus de mouvement ; le geste le dit avant le
    service, ligne par ligne."""
    Article.objects.filter(pk=riz.pk).update(archive=True)  # stock nul, commande soldée

    with pytest.raises(RefusMetier, match="archivé") as refus:
        retour(gestionnaire, livree, (riz, "1"), cause=cause)
    assert refus.value.details["lignes"][0]["article_id"] == riz.pk
    assert comptes() == (0, 0, 0)


def test_une_reprise_pour_un_client_archive_est_refusee(gestionnaire, livree, client_awa, riz):
    """H57 : la reprise rouvrirait une commande d'un client archivé (B3) ; un retour du
    client, qui ne rouvre rien, reste permis."""
    Client.objects.filter(pk=client_awa.pk).update(archive=True)  # commande soldée

    with pytest.raises(RefusMetier, match=r"archivé.*\(H57\)"):
        retour(gestionnaire, livree, (riz, "1"), cause="erreur_saisie")
    assert comptes() == (0, 0, 0)
    assert relue(livree.commande).soldee_le is not None

    retour(gestionnaire, livree, (riz, "1"), cause="client")
    assert comptes() == (1, 1, 1)


def test_une_reprise_n_ecrit_rien_au_journal_d_audit(gestionnaire, livree, riz):
    """`soldee_le` est masquée dans le journal (ADR 0005, T80) ; `figee_le` ne change plus :
    rouvrir la commande, puis la resolder, n'y écrit rien."""
    avant = JournalAudit.objects.count()

    retour(gestionnaire, livree, (riz, "2"), cause="erreur_saisie")
    assert relue(livree.commande).soldee_le is None
    livraison(gestionnaire, livree.commande, (riz, "2"), date=timezone.now())
    assert relue(livree.commande).soldee_le is not None

    assert JournalAudit.objects.count() == avant


# Clé d'idempotence (ADR 0007)


def test_la_meme_cle_du_meme_auteur_rend_le_retour_sans_rien_ecrire(gestionnaire, livree, riz):
    cle = uuid.uuid4()
    premier = retour(gestionnaire, livree, (riz, "2"), cle=cle)

    second = retour(gestionnaire, livree, (riz, "5"), cle=cle, cause="erreur_saisie")

    assert second.deja_enregistree and second.retour.pk == premier.retour.pk
    assert comptes() == (1, 1, 1)
    assert retourne_sur(livree, riz) == D("2")


def test_la_meme_cle_d_un_autre_auteur_est_refusee(gestionnaire, chef, livree, riz):
    cle = uuid.uuid4()
    retour(gestionnaire, livree, (riz, "2"), cle=cle)

    with pytest.raises(CleDejaUtilisee):
        retour(chef, livree, (riz, "1"), cle=cle)
    assert comptes() == (1, 1, 1)


# La base


def test_la_base_refuse_une_cause_inconnue(ecart_provoque, chef, livree, magasin):
    """L'opération `retour` reste sans détail : un écart voulu."""
    operation = Operation.objects.create(
        nature=Nature.RETOUR,
        site=magasin,
        auteur=chef,
        date_reelle=timezone.now(),
        motif="essai",
        cle=uuid.uuid4(),
    )
    refuse_en_sql(
        "INSERT INTO commandes_retour (operation_id, livraison_id, cause) VALUES (%s, %s, %s)",
        operation.pk,
        livree.pk,
        "rupture",
        motif="commandes_retour_cause_connue",
    )


def test_retour_et_ligne_de_retour_sont_en_insertion_seule(gestionnaire, livree, riz):
    fait = retour(gestionnaire, livree, (riz, "1"))
    ligne = LigneRetour.objects.get()
    motif = "ne se modifie ni ne s.efface"

    refuse_en_sql(
        "UPDATE commandes_retour SET cause = 'erreur_saisie' WHERE operation_id = %s",
        fait.retour.pk,
        motif=motif,
    )
    refuse_en_sql(
        "DELETE FROM commandes_retour WHERE operation_id = %s", fait.retour.pk, motif=motif
    )
    refuse_en_sql(
        "UPDATE commandes_ligneretour SET quantite = 2 WHERE id = %s", ligne.pk, motif=motif
    )
    refuse_en_sql("DELETE FROM commandes_ligneretour WHERE id = %s", ligne.pk, motif=motif)
    refuse_en_sql(
        "INSERT INTO commandes_ligneretour (retour_id, ligne_livraison_id, quantite) "
        "VALUES (%s, %s, 0)",
        fait.retour.pk,
        livree.lignes.first().pk,
        motif="commandes_ligneretour_quantite_positive",
    )


# Concurrence (ADR 0008, B10)


class Fil(threading.Thread):
    """Appelle une fonction dans une seconde connexion Django ; garde le résultat ou l'erreur."""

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
def test_deux_retours_simultanes_de_la_meme_ligne_ne_depassent_pas_le_livre(
    gestionnaire, livree, magasin, riz
):
    autre = Fil(lambda: retour(gestionnaire, livree, (riz, "6"), cause="erreur_saisie"))

    with transaction.atomic():
        retour(gestionnaire, livree, (riz, "6"))
        assert autre.bloque()  # le verrou de la commande fait attendre le second

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier)
    assert "dépasse ce qui reste à rendre (4)" in erreur.details["lignes"][0]["message"]
    assert retourne_sur(livree, riz) == D("6")
    assert solde(magasin, riz) == D("6")


@concurrence
def test_un_archivage_du_client_pendant_une_reprise_attend_puis_est_refuse(
    gestionnaire, livree, client_awa, riz
):
    """Le client est verrouillé `FOR SHARE` par la reprise : l'archivage attend sa fin,
    puis voit la commande rouverte (B3, T83)."""
    autre = Fil(lambda: Client.objects.filter(pk=client_awa.pk).update(archive=True))

    with transaction.atomic():
        retour(gestionnaire, livree, (riz, "2"), cause="erreur_saisie")
        assert autre.bloque()

    erreur = autre.fin().erreur
    assert isinstance(erreur, IntegrityError) and "commande non soldée" in str(erreur)
    assert not Client.objects.get(pk=client_awa.pk).archive
    assert relue(livree.commande).soldee_le is None


@concurrence
def test_une_reprise_pendant_un_archivage_du_client_attend_puis_recoit_le_refus_h57(
    gestionnaire, livree, client_awa, riz
):
    """L'archivage (commande soldée : permis) tient la ligne du client ; la reprise attend
    son `FOR SHARE`, puis relit le client archivé et refuse (H57)."""
    autre = Fil(lambda: retour(gestionnaire, livree, (riz, "2"), cause="erreur_saisie"))

    with transaction.atomic():
        Client.objects.filter(pk=client_awa.pk).update(archive=True)
        assert autre.bloque()  # attend le verrou du client

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier) and "(H57)" in erreur.message
    assert comptes() == (0, 0, 0)
    assert relue(livree.commande).soldee_le is not None


@concurrence
def test_deux_envois_simultanes_de_la_meme_cle_retournent_une_seule_fois(gestionnaire, livree, riz):
    cle = uuid.uuid4()
    autre = Fil(lambda: retour(gestionnaire, livree, (riz, "3"), cle=cle))

    with transaction.atomic():
        retour(gestionnaire, livree, (riz, "3"), cle=cle)
        assert autre.bloque()

    fait = autre.fin().resultat
    assert fait is not None and fait.deja_enregistree
    assert comptes() == (1, 1, 1)
    assert retourne_sur(livree, riz) == D("3")


# `verifier_soldes` contrôle les retours (M-9, T118)


def operation_brute(site, auteur, nature):
    return Operation.objects.create(
        nature=nature,
        site=site,
        auteur=auteur,
        date_reelle=timezone.now(),
        motif="essai",
        cle=uuid.uuid4(),
    )


def ecarts_signales(capsys):
    capsys.readouterr()
    with pytest.raises(CommandError, match="écart"):
        call_command("verifier_soldes")
    return capsys.readouterr().out


def test_verifier_soldes_ne_trouve_rien_apres_retour_et_reprise(
    gestionnaire, livree, riz, mil, capsys
):
    retour(gestionnaire, livree, (riz, "2"), (mil, "1"))
    retour(gestionnaire, livree, (riz, "1"), cause="erreur_saisie")

    call_command("verifier_soldes")

    assert "Aucun écart" in capsys.readouterr().out


def test_verifier_soldes_signale_un_retour_d_une_autre_nature_ou_d_un_autre_site(
    ecart_provoque, chef, livree, magasin, autre_magasin, capsys
):
    entree_brute = operation_brute(magasin, chef, Nature.ENTREE)
    Retour.objects.create(operation=entree_brute, livraison=livree, cause="client")
    ailleurs = operation_brute(autre_magasin, chef, Nature.RETOUR)
    Retour.objects.create(operation=ailleurs, livraison=livree, cause="client")

    sortie = ecarts_signales(capsys)

    assert (
        f"Retour lié à une opération d'une autre nature (opération n° {entree_brute.pk})" in sortie
    )
    assert f"Retour hors du site de sa livraison (opération n° {ailleurs.pk}) : site M2" in sortie


def test_verifier_soldes_signale_un_retour_sans_detail_et_des_mouvements_sans_lignes(
    ecart_provoque, gestionnaire, chef, livree, magasin, riz, mil, capsys
):
    seul = enregistrer_operation(
        chef,
        nature=Nature.RETOUR,
        site=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[Ligne(article=riz.pk, quantite=D("1"))],
        motif="sans détail",
    ).operation
    fait = retour(gestionnaire, livree, (riz, "2"))
    operation = fait.retour.operation
    Mouvement.objects.create(  # un mouvement de plus, sans ligne de retour
        operation=operation,
        site=magasin,
        article=mil,
        quantite=D("1"),
        date_reelle=operation.date_reelle,
    )

    sortie = ecarts_signales(capsys)

    assert f"opération retour sans son détail (opération n° {seul.pk}) : site M1" in sortie
    differents = "mouvements d'un retour différents de ses lignes"
    assert f"{differents} (opération n° {operation.pk}) : site M1" in sortie
    assert f"{differents} (opération n° {seul.pk})" in sortie


def inserer_retour(operation, livree, cause="client"):
    sql(
        "INSERT INTO commandes_retour (operation_id, livraison_id, cause) VALUES (%s, %s, %s)",
        operation.pk,
        livree.pk,
        cause,
    )


def inserer_ligne_de_retour(operation, ligne_livraison, quantite):
    sql(
        "INSERT INTO commandes_ligneretour (retour_id, ligne_livraison_id, quantite) "
        "VALUES (%s, %s, %s)",
        operation.pk,
        ligne_livraison.pk,
        quantite,
    )


def test_verifier_soldes_signale_un_retour_au_dela_du_livre(
    ecart_provoque, chef, livree, magasin, riz, capsys
):
    ligne = livree.lignes.get(ligne_commande__article=riz)  # 10 livrés
    operation = operation_brute(magasin, chef, Nature.RETOUR)
    inserer_retour(operation, livree)
    inserer_ligne_de_retour(operation, ligne, "11")

    sortie = ecarts_signales(capsys)

    trop = "retourné au-delà du livré d'une ligne de livraison"
    assert f"{trop} (opération n° {livree.pk}) : site M1" in sortie


def test_verifier_soldes_signale_une_ligne_de_retour_d_une_autre_livraison(
    ecart_provoque, gestionnaire, chef, client_awa, magasin, riz, capsys
):
    entree(chef, magasin, (riz, "4"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "4"))
    premiere = livraison(gestionnaire, commande, (riz, "2"))
    seconde = livraison(gestionnaire, commande, (riz, "2"))
    operation = operation_brute(magasin, chef, Nature.RETOUR)
    inserer_retour(operation, premiere)
    inserer_ligne_de_retour(operation, seconde.lignes.get(), "1")

    sortie = ecarts_signales(capsys)

    ailleurs = "ligne de retour d'une autre livraison que celle de son retour"
    assert f"{ailleurs} (opération n° {operation.pk}) : site M1" in sortie


def test_verifier_soldes_signale_un_retour_date_avant_sa_livraison(
    ecart_provoque, chef, livree, magasin, capsys
):
    operation = Operation.objects.create(
        nature=Nature.RETOUR,
        site=magasin,
        auteur=chef,
        date_reelle=livree.operation.date_reelle - timedelta(hours=1),
        motif="essai",
        cle=uuid.uuid4(),
    )
    inserer_retour(operation, livree)

    sortie = ecarts_signales(capsys)

    assert f"retour daté avant sa livraison (opération n° {operation.pk}) : site M1" in sortie
