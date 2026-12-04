"""M-8 : annuler le non-livré (H5, H43, H45, H56, T28 ; ADR 0003, 0007, 0008 ; B7, B10, B11).

Les tests de concurrence tiennent une transaction dans le fil principal et
vérifient que la seconde, dans un autre fil, attend le verrou de la commande.
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from fils import Fil
from restes import restes_par_article
from unites import unite

from audit.models import JournalAudit
from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.models import Annulation, Commande, LigneAnnulation, LigneCommande, Livraison
from commandes.services import (
    CleDejaUtilisee,
    LigneDemandee,
    changer_quantite,
    creer_commande,
    restes_a_livrer,
    sommes_annulees,
    sommes_livrees,
    sommes_reprises,
)
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.commandes import CAUSES_ANNULATION
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.services import enregistrer_operation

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
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac"))


@pytest.fixture
def sucre():
    return Article.objects.create(code="SUC", nom="Sucre 50 kg", unite_id=unite("sac"))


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
def gestionnaire(django_user_model, magasin):
    """Gestionnaire du magasin : saisir une commande, livrer, annuler le non-livré."""
    utilisateur = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    return avec_droits(utilisateur, "saisir_commande", "livrer", "annuler_non_livre")


def entree(chef, site, *lignes, date=None):
    saisir_entree(
        chef,
        site=site,
        date_reelle=date or timezone.now() - timedelta(seconds=30),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    )


def commander(utilisateur, client, site, *lignes, date=None):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=site,
        date_reelle=date or timezone.now() - timedelta(seconds=10),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q)) for a, q in lignes],
    ).commande


def annulation(
    utilisateur,
    commande,
    *lignes,
    toute=False,
    cause="rupture",
    motif="plus de stock au dépôt",
    cle=None,
    date=None,
):
    """`lignes` en (article, quantité) ; `toute=True` annule toute la commande."""
    return annuler_non_livre(
        utilisateur,
        commande.pk,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        cause=cause,
        motif=motif,
        lignes=None if toute else [(a.pk, q) for a, q in lignes],
        toute_la_commande=toute,
    )


def livraison(utilisateur, commande, *lignes, date=None):
    return livrer(
        utilisateur,
        commande.pk,
        site=commande.magasin_id,
        date_reelle=date or timezone.now(),
        cle=uuid.uuid4(),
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
        Operation.objects.filter(nature=Nature.ANNULATION).count(),
        Annulation.objects.count(),
        LigneAnnulation.objects.count(),
    )


def relue(commande):
    return Commande.objects.get(pk=commande.pk)


def il_y_a(jours):
    return timezone.now() - timedelta(days=jours)


@pytest.fixture
def commande(gestionnaire, client_awa, magasin, riz, mil):
    """Commande de 10 riz et 4 mil, sans stock (l'annulation n'en demande pas)."""
    return commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "4"))


# Invariants après chaque scénario (ADR 0003, 0004, T28)


@pytest.fixture
def ecart_provoque():
    """Marque un test qui écrit un écart exprès : pas d'invariants à la fin."""


@pytest.fixture(autouse=True)
def invariants_apres_chaque_test(request, db):
    yield
    if "ecart_provoque" in request.fixturenames:
        return
    call_command("verifier_soldes", stdout=io.StringIO())
    assert not Operation.objects.filter(nature=Nature.ANNULATION, annulation__isnull=True).exists()
    assert not Mouvement.objects.filter(operation__nature=Nature.ANNULATION).exists()
    for faite in Annulation.objects.select_related("operation", "commande"):
        assert faite.operation.nature == Nature.ANNULATION
        assert faite.operation.site_id == faite.commande.magasin_id
        assert faite.operation.motif.strip()
        assert faite.lignes.exists()
        assert all(
            ligne.ligne_commande.commande_id == faite.commande_id
            for ligne in faite.lignes.select_related("ligne_commande")
        )
    for commande in Commande.objects.all():
        livre, annule = sommes_livrees(commande), sommes_annulees(commande)
        repris = sommes_reprises(commande)  # M-9 : le repris pour erreur redevient dû
        lignes = list(commande.lignes.all())
        servi = {
            ligne.pk: livre[ligne.pk] - repris[ligne.pk] + annule[ligne.pk] for ligne in lignes
        }
        assert all(servi[ligne.pk] <= ligne.quantite for ligne in lignes)
        un_reste = any(servi[ligne.pk] < ligne.quantite for ligne in lignes)
        assert (commande.soldee_le is None) == un_reste  # T28
        if Annulation.objects.filter(commande=commande).exists():
            assert commande.figee_le is not None  # ADR 0008


# Le droit


def test_les_causes_du_modele_sont_celles_de_la_regle_et_du_check():
    assert Annulation.Cause.values == list(CAUSES_ANNULATION)


def test_le_droit_annuler_non_livre_est_declare_avec_son_libelle():
    droit = Permission.objects.get(
        content_type__app_label="commandes", codename="annuler_non_livre"
    )
    assert droit.name == "Annuler le non-livré"


# Annuler une partie, puis toute la commande


def test_annulation_d_une_partie_d_une_ligne_puis_de_toute_la_commande(
    gestionnaire, commande, magasin, riz, mil
):
    faite = annulation(gestionnaire, commande, (riz, "3"), cause="client", motif="il renonce")

    assert not faite.deja_enregistree
    assert faite.annulation.cause == "client"
    assert faite.annulation.commande == commande
    operation = faite.annulation.operation
    assert operation.nature == Nature.ANNULATION
    assert operation.site_id == magasin.pk
    assert operation.motif == "il renonce"
    assert operation.auteur == gestionnaire
    assert [(x.ligne_commande.article, x.quantite) for x in faite.annulation.lignes.all()] == [
        (riz, D("3"))
    ]
    assert restes_par_article(commande) == {riz.pk: D("7"), mil.pk: D("4")}
    commande = relue(commande)
    assert commande.figee_le is not None and commande.soldee_le is None

    toute = annulation(gestionnaire, commande, toute=True, date=timezone.now())

    assert sorted(
        (x.ligne_commande.article.code, x.quantite) for x in toute.annulation.lignes.all()
    ) == [("MIL", D("4")), ("RIZ50", D("7"))]
    assert restes_par_article(commande) == {riz.pk: D("0"), mil.pk: D("0")}
    assert relue(commande).soldee_le == toute.annulation.operation.date_reelle
    assert comptes() == (2, 2, 3)


def test_toute_la_commande_n_annule_que_les_restes_positifs(
    gestionnaire, chef, commande, magasin, riz, mil
):
    entree(chef, magasin, (riz, "10"))
    livraison(gestionnaire, commande, (riz, "10"))

    faite = annulation(gestionnaire, commande, toute=True)

    assert [(x.ligne_commande.article, x.quantite) for x in faite.annulation.lignes.all()] == [
        (mil, D("4"))
    ]
    assert relue(commande).soldee_le is not None


def test_une_commande_soldee_n_a_rien_a_annuler(gestionnaire, commande, riz, mil):
    annulation(gestionnaire, commande, toute=True)

    with pytest.raises(RefusMetier, match="Rien à annuler"):
        annulation(gestionnaire, commande, toute=True)
    with pytest.raises(RefusMetier) as refus:
        annulation(gestionnaire, commande, (riz, "1"))
    assert "dépasse le reste à livrer (0)" in refus.value.details["lignes"][0]["message"]
    assert comptes() == (1, 1, 2)


def test_annuler_toute_une_commande_sans_livraison_la_solde_a_la_date_de_l_annulation(
    chef, client_awa, magasin, riz
):
    commande = commander(chef, client_awa, magasin, (riz, "5"), date=il_y_a(3))

    faite = annulation(chef, commande, toute=True, date=il_y_a(2))

    assert relue(commande).soldee_le == faite.annulation.operation.date_reelle


def test_soldee_le_est_la_plus_tardive_des_livraisons_et_des_annulations(
    chef, client_awa, magasin, riz, mil
):
    """Avec l'antidatage, le geste saisi en dernier peut être daté plus tôt (T101, T107)."""
    entree(chef, magasin, (riz, "10"), date=il_y_a(4))
    commande = commander(chef, client_awa, magasin, (riz, "10"), (mil, "2"), date=il_y_a(3))
    livree = livraison(chef, commande, (riz, "10"), date=il_y_a(1))

    annulee = annulation(chef, commande, (mil, "2"), date=il_y_a(2))  # solde, datée plus tôt

    soldee_le = relue(commande).soldee_le
    assert soldee_le == livree.livraison.operation.date_reelle
    assert soldee_le > annulee.annulation.operation.date_reelle


# Refus, sans rien écrire


def test_une_quantite_au_dela_du_reste_est_refusee(gestionnaire, chef, commande, magasin, riz, mil):
    entree(chef, magasin, (riz, "4"))
    livraison(gestionnaire, commande, (riz, "4"))

    with pytest.raises(RefusMetier) as refus:
        annulation(gestionnaire, commande, (riz, "6.01"), (mil, "5"))

    lignes = refus.value.details["lignes"]
    assert [x["rang"] for x in lignes] == [1, 2]
    assert "dépasse le reste à livrer (6)" in lignes[0]["message"]
    assert "dépasse le reste à livrer (4)" in lignes[1]["message"]
    assert comptes() == (0, 0, 0)
    annulation(gestionnaire, commande, (riz, "6"))  # tout le reste, pas plus
    assert restes_par_article(commande)[riz.pk] == D("0")


@pytest.mark.parametrize("motif", ["", "   ", None, 3])
def test_un_motif_vide_est_refuse(gestionnaire, commande, riz, motif):
    with pytest.raises(RefusMetier, match="porte un motif"):
        annulation(gestionnaire, commande, (riz, "1"), motif=motif)
    assert comptes() == (0, 0, 0)
    assert relue(commande).figee_le is None


@pytest.mark.parametrize("cause", ["", None, "autre", "RUPTURE"])
def test_une_cause_absente_ou_inconnue_est_refusee_par_le_geste(gestionnaire, commande, riz, cause):
    with pytest.raises(RefusMetier, match="rupture, client ou erreur"):
        annulation(gestionnaire, commande, (riz, "1"), cause=cause)
    assert comptes() == (0, 0, 0)


def test_lignes_refusees_ensemble(gestionnaire, commande, riz, sucre):
    with pytest.raises(RefusMetier) as refus:
        annulation(gestionnaire, commande, (sucre, "1"), (riz, "0"))
    messages = [x["message"] for x in refus.value.details["lignes"]]
    assert len(messages) == 1 and "strictement positive" in messages[0]  # lecture d'abord

    with pytest.raises(RefusMetier) as refus:
        annulation(gestionnaire, commande, (sucre, "1"), (riz, "1"))
    assert "n'est pas dans la commande" in refus.value.details["lignes"][0]["message"]

    with pytest.raises(RefusMetier, match="au moins un article"):
        annuler_non_livre(
            gestionnaire,
            commande.pk,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            cause="rupture",
            motif="m",
            lignes=[],
        )
    assert comptes() == (0, 0, 0)


def test_une_annulation_datee_avant_sa_commande_est_refusee(chef, client_awa, magasin, riz):
    commande = commander(chef, client_awa, magasin, (riz, "5"), date=il_y_a(1))

    with pytest.raises(RefusMetier, match="précéder"):
        annulation(chef, commande, (riz, "1"), date=il_y_a(2))
    assert comptes() == (0, 0, 0)


def test_sans_le_droit_ou_inactif_le_refus_dit_pas_le_droit(
    django_user_model, commande, magasin, riz
):
    sans_droit = django_user_model.objects.create_user("issa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=sans_droit, site=magasin)
    sans_droit = avec_droits(sans_droit, "livrer")
    inactif = django_user_model.objects.create_user("ali", password="essai-local")
    SiteAutorise.objects.create(utilisateur=inactif, site=magasin)
    inactif = avec_droits(inactif, "annuler_non_livre")
    inactif.is_active = False
    inactif.save()

    for utilisateur in (sans_droit, inactif):
        with pytest.raises(RefusMetier, match="pas le droit d'annuler le non-livré") as refus:
            annulation(utilisateur, commande, (riz, "1"))
        assert refus.value.details["droit"] == "commandes.annuler_non_livre"
    assert comptes() == (0, 0, 0)


def test_une_annulation_hors_du_perimetre_est_refusee(
    django_user_model, commande, autre_magasin, riz
):
    ailleurs = django_user_model.objects.create_user("fanta", password="essai-local")
    SiteAutorise.objects.create(utilisateur=ailleurs, site=autre_magasin)
    ailleurs = avec_droits(ailleurs, "annuler_non_livre")

    with pytest.raises(SiteNonAutorise):
        annulation(ailleurs, commande, (riz, "1"))
    assert comptes() == (0, 0, 0)


# Aucun mouvement, stock inchangé (H5)


def test_aucun_mouvement_ecrit_et_solde_inchange(gestionnaire, chef, commande, magasin, riz):
    entree(chef, magasin, (riz, "8"))
    mouvements = Mouvement.objects.count()

    annulation(gestionnaire, commande, (riz, "5"))
    annulation(gestionnaire, commande, toute=True)

    assert Mouvement.objects.count() == mouvements
    assert Solde.objects.get(site=magasin, article=riz).quantite == D("8")


# Commande figée par la première annulation (ADR 0008, H6)


def test_la_premiere_annulation_fige_la_commande(gestionnaire, commande, riz):
    avant = timezone.now()
    annulation(gestionnaire, commande, (riz, "1"))

    figee_le = relue(commande).figee_le
    assert figee_le is not None and figee_le >= avant
    with pytest.raises(RefusMetier, match="figée"):
        changer_quantite(gestionnaire, commande, article=riz.pk, quantite="20")

    annulation(gestionnaire, commande, (riz, "1"))
    assert relue(commande).figee_le == figee_le  # ne change plus


# Aucun chemin de livraison n'annule (H5, T104)


def test_aucun_chemin_de_livraison_ne_cree_d_annulation(gestionnaire, chef, commande, magasin, riz):
    """Avant M-25, le second chemin était un refus de stock qui proposait l'annulation sans
    la faire ; la livraison au-delà du stock passe (ADR 0027), et n'annule toujours rien."""
    entree(chef, magasin, (riz, "3"))
    livraison(gestionnaire, commande, (riz, "3"))  # livraison partielle réussie

    livraison(gestionnaire, commande, (riz, "5"))  # au-delà du stock : passe, sans annuler

    with pytest.raises(RefusMetier) as refus:  # au-delà du reste : refusée, rien de proposé
        livraison(gestionnaire, commande, (riz, "3"))
    assert "annulation_possible" not in refus.value.details

    assert comptes() == (0, 0, 0)
    assert restes_par_article(commande)[riz.pk] == D("2")


# La base tient la cause et l'insertion seule (B11, ADR 0003)


def operation_d_annulation(chef, commande):
    """Une opération `annulation` sans détail, pour essayer des INSERT bruts."""
    return enregistrer_operation(
        chef,
        nature=Nature.ANNULATION,
        site=commande.magasin_id,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        motif="essai en SQL",
    ).operation


@pytest.mark.parametrize(
    ("cause", "motif"),
    [
        (None, "cause"),  # NOT NULL (message selon la langue du serveur)
        ("", "commandes_annulation_cause_connue"),
        ("perte", "commandes_annulation_cause_connue"),
    ],
)
def test_une_annulation_sans_cause_ou_d_une_cause_inconnue_est_refusee_par_la_base(
    chef, commande, cause, motif
):
    operation = operation_d_annulation(chef, commande)
    refuse_en_sql(
        "INSERT INTO commandes_annulation (operation_id, commande_id, cause) VALUES (%s, %s, %s)",
        operation.pk,
        commande.pk,
        cause,
        motif=motif,
    )
    sql(
        "INSERT INTO commandes_annulation (operation_id, commande_id, cause) VALUES (%s, %s, %s)",
        operation.pk,
        commande.pk,
        "rupture",
    )
    sql(
        "INSERT INTO commandes_ligneannulation (annulation_id, ligne_commande_id, quantite) "
        "VALUES (%s, %s, 1)",
        operation.pk,
        commande.lignes.first().pk,
    )
    figer_pour_les_invariants(commande)


def figer_pour_les_invariants(commande):
    """L'INSERT brut ne fige pas la commande ; les invariants de fin le demandent."""
    Commande.objects.filter(pk=commande.pk).update(figee_le=timezone.now())


def test_annulation_et_lignes_ne_se_modifient_ni_ne_s_effacent_en_sql(gestionnaire, commande, riz):
    faite = annulation(gestionnaire, commande, (riz, "2"))
    ligne = LigneAnnulation.objects.get()

    motif = "ne se modifie ni ne s'efface"
    refuse_en_sql(
        "UPDATE commandes_ligneannulation SET quantite = 1 WHERE id = %s", ligne.pk, motif=motif
    )
    refuse_en_sql("DELETE FROM commandes_ligneannulation WHERE id = %s", ligne.pk, motif=motif)
    refuse_en_sql(
        "UPDATE commandes_annulation SET cause = 'client' WHERE operation_id = %s",
        faite.annulation.pk,
        motif=motif,
    )
    refuse_en_sql(
        "DELETE FROM commandes_annulation WHERE operation_id = %s", faite.annulation.pk, motif=motif
    )
    assert comptes() == (1, 1, 1)


# Clé d'idempotence (ADR 0007)


def test_la_meme_cle_rend_l_annulation_sans_rien_ecrire(gestionnaire, commande, riz):
    cle = uuid.uuid4()
    premiere = annulation(gestionnaire, commande, (riz, "2"), cle=cle)

    seconde = annulation(gestionnaire, commande, (riz, "5"), cle=cle, cause="client")

    assert seconde.deja_enregistree
    assert seconde.annulation == premiere.annulation
    assert seconde.annulation.cause == "rupture"
    assert comptes() == (1, 1, 1)


def test_la_cle_d_un_autre_auteur_ou_d_une_autre_nature_est_refusee(
    gestionnaire, chef, commande, magasin, riz
):
    cle = uuid.uuid4()
    annulation(chef, commande, (riz, "2"), cle=cle)
    with pytest.raises(CleDejaUtilisee):
        annulation(gestionnaire, commande, (riz, "2"), cle=cle)

    cle_entree = uuid.uuid4()
    saisir_entree(
        chef, site=magasin, date_reelle=timezone.now(), cle=cle_entree, lignes=[(riz.pk, "1")]
    )
    with pytest.raises(CleDejaUtilisee):
        annulation(chef, commande, (riz, "1"), cle=cle_entree)
    assert comptes() == (1, 1, 1)


def test_un_auteur_retire_du_site_relit_encore_son_annulation(gestionnaire, commande, riz):
    """Le rejeu passe avant le verrou et le périmètre (T72, T105)."""
    cle = uuid.uuid4()
    premiere = annulation(gestionnaire, commande, (riz, "2"), cle=cle)
    SiteAutorise.objects.filter(utilisateur=gestionnaire).delete()

    seconde = annulation(gestionnaire, commande, (riz, "2"), cle=cle)

    assert seconde.deja_enregistree and seconde.annulation == premiere.annulation
    with pytest.raises(SiteNonAutorise):
        annulation(gestionnaire, commande, (riz, "2"))
    assert comptes() == (1, 1, 1)


# Concurrence (ADR 0008, B10)


concurrence = pytest.mark.django_db(transaction=True)


def annule_sur(commande, article):
    return sommes_annulees(commande)[commande.lignes.get(article=article).pk]


@concurrence
def test_deux_annulations_simultanees_de_la_meme_ligne_ne_depassent_pas_le_reste(
    gestionnaire, commande, riz
):
    autre = Fil(lambda: annulation(gestionnaire, commande, (riz, "6")))

    with transaction.atomic():
        annulation(gestionnaire, commande, (riz, "6"))
        # le verrou de la commande fait attendre la seconde
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier)
    assert "dépasse le reste à livrer (4)" in erreur.details["lignes"][0]["message"]
    assert annule_sur(commande, riz) == D("6")


@concurrence
def test_une_livraison_et_une_annulation_simultanees_ne_depassent_pas_le_reste(
    gestionnaire, chef, commande, magasin, riz
):
    entree(chef, magasin, (riz, "10"))
    autre = Fil(lambda: annulation(gestionnaire, commande, (riz, "4")))

    with transaction.atomic():
        livraison(gestionnaire, commande, (riz, "7"))
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier)
    assert "dépasse le reste à livrer (3)" in erreur.details["lignes"][0]["message"]
    assert annule_sur(commande, riz) == D("0")
    assert restes_par_article(commande)[riz.pk] == D("3")


@concurrence
def test_deux_envois_simultanes_de_la_meme_cle_annulent_une_seule_fois(gestionnaire, commande, riz):
    cle = uuid.uuid4()
    autre = Fil(lambda: annulation(gestionnaire, commande, (riz, "3"), cle=cle))

    with transaction.atomic():
        annulation(gestionnaire, commande, (riz, "3"), cle=cle)
        assert autre.bloque(ligne="commandes_commande")

    assert autre.fin().resultat.deja_enregistree
    assert annule_sur(commande, riz) == D("3")
    assert comptes() == (1, 1, 1)


# Choix explicite : des lignes ou toute la commande (T106)


@pytest.mark.parametrize(
    ("lignes", "toute"),
    [(False, False), (True, True), (False, "oui"), (False, 1)],
)
def test_ni_lignes_ni_toute_la_commande_ou_les_deux_sont_refuses(
    gestionnaire, commande, riz, lignes, toute
):
    with pytest.raises(RefusMetier, match="soit des lignes, soit toute la commande"):
        annuler_non_livre(
            gestionnaire,
            commande.pk,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            cause="client",
            motif="il renonce",
            lignes=[(riz.pk, "1")] if lignes else None,
            toute_la_commande=toute,
        )
    assert comptes() == (0, 0, 0)


# Livrer après une annulation, journal d'audit


def test_annuler_6_puis_livrer_5_refuse_puis_livrer_4_solde(
    gestionnaire, chef, client_awa, magasin, riz
):
    entree(chef, magasin, (riz, "10"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    annulation(gestionnaire, commande, (riz, "6"))

    with pytest.raises(RefusMetier) as refus:
        livraison(gestionnaire, commande, (riz, "5"))
    assert "dépasse le reste à livrer (4)" in refus.value.details["lignes"][0]["message"]

    livraison(gestionnaire, commande, (riz, "4"))
    assert relue(commande).soldee_le is not None
    assert Livraison.objects.count() == 1


def test_le_journal_n_a_qu_une_ligne_figee_le_pour_l_annulation(gestionnaire, commande, riz, mil):
    annulation(gestionnaire, commande, (riz, "3"))
    annulation(gestionnaire, commande, toute=True)  # solde : `soldee_le` hors du journal

    entrees = list(JournalAudit.objects.filter(table_suivie__startswith="commandes_"))
    assert len(entrees) == 1
    (entree,) = entrees
    assert (entree.table_suivie, entree.action, entree.auteur) == (
        "commandes_commande",
        "modification",
        gestionnaire,
    )
    assert entree.avant["figee_le"] is None and entree.apres["figee_le"] is not None


# Concurrence avec une modification, et deux « toute la commande » (ADR 0008, B10)


@concurrence
def test_une_modification_de_10_a_4_puis_une_annulation_de_10_simultanee(
    gestionnaire, commande, riz
):
    autre = Fil(lambda: annulation(gestionnaire, commande, (riz, "10")))

    with transaction.atomic():
        changer_quantite(gestionnaire, commande, article=riz.pk, quantite="4")
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur  # le reste relu sous le verrou vaut 4
    assert isinstance(erreur, RefusMetier)
    assert "dépasse le reste à livrer (4)" in erreur.details["lignes"][0]["message"]
    assert annule_sur(commande, riz) == D("0")
    assert LigneCommande.objects.get(commande=commande, article=riz).quantite == D("4")


@concurrence
def test_deux_annulations_de_toute_la_commande_simultanees_une_seule_passe(
    gestionnaire, commande, riz, mil
):
    autre = Fil(lambda: annulation(gestionnaire, commande, toute=True))

    with transaction.atomic():
        annulation(gestionnaire, commande, toute=True)
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier)
    assert erreur.message.startswith("Rien à annuler")
    assert comptes() == (1, 1, 2)


# `verifier_soldes` contrôle livraisons et annulations (M-8, comme T96)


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


def test_verifier_soldes_ne_trouve_rien_apres_livraison_et_annulation(
    gestionnaire, chef, commande, magasin, riz, capsys
):
    entree(chef, magasin, (riz, "3"))
    livraison(gestionnaire, commande, (riz, "3"))
    annulation(gestionnaire, commande, toute=True)

    call_command("verifier_soldes")

    assert "Aucun écart" in capsys.readouterr().out


def test_verifier_soldes_signale_un_detail_d_une_autre_nature_ou_d_un_autre_site(
    ecart_provoque, chef, commande, autre_magasin, magasin, capsys
):
    entree_brute = operation_brute(magasin, chef, Nature.ENTREE)
    Livraison.objects.create(operation=entree_brute, commande=commande)
    ailleurs = operation_brute(autre_magasin, chef, Nature.ANNULATION)
    Annulation.objects.create(operation=ailleurs, commande=commande, cause="client")

    sortie = ecarts_signales(capsys)

    nature = "Livraison ou Annulation liée à une opération d'une autre nature"
    assert f"{nature} (opération n° {entree_brute.pk}) : site M1" in sortie
    hors = "Livraison ou Annulation hors des sites de sa commande"
    assert f"{hors} (opération n° {ailleurs.pk}) : site M2" in sortie


def test_verifier_soldes_signale_un_mouvement_d_annulation_et_un_detail_manquant(
    ecart_provoque, gestionnaire, chef, commande, magasin, riz, capsys
):
    faite = annulation(gestionnaire, commande, (riz, "1"))
    operation = faite.annulation.operation
    Mouvement.objects.create(
        operation=operation,
        site=magasin,
        article=riz,
        quantite=D("1"),
        date_reelle=operation.date_reelle,
    )
    livraison_seule = operation_brute(magasin, chef, Nature.LIVRAISON)
    annulation_seule = operation_brute(magasin, chef, Nature.ANNULATION)

    sortie = ecarts_signales(capsys)

    assert f"mouvement d'une annulation (opération n° {operation.pk}) : site M1" in sortie
    manque = "opération livraison ou annulation sans son détail"
    assert f"{manque} (opération n° {livraison_seule.pk}) : site M1" in sortie
    assert f"{manque} (opération n° {annulation_seule.pk}) : site M1" in sortie


# M-21 : l'annulation désigne la ligne par (article, site) (ADR 0022)


@pytest.fixture
def commande_sur_deux_sites(gestionnaire, client_awa, magasin, riz, mil):
    """6 riz au dépôt, 4 riz et 2 mil au magasin : trois lignes."""
    depot = Site.objects.create(
        code="D1", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=magasin
    )
    commande = creer_commande(
        gestionnaire,
        client=client_awa,
        magasin=magasin,
        date_reelle=timezone.now() - timedelta(seconds=10),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(article=riz.pk, quantite=D("6"), site=depot.pk),
            LigneDemandee(article=riz.pk, quantite=D("4"), site=magasin.pk),
            LigneDemandee(article=mil.pk, quantite=D("2"), site=magasin.pk),
        ],
    ).commande
    return commande, depot


def annuler_lignes(utilisateur, commande, lignes):
    """`lignes` : (id de l'article, quantité) ou (id de l'article, quantité, id du site)."""
    return annuler_non_livre(
        utilisateur,
        commande.pk,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        cause="rupture",
        motif="plus de stock",
        lignes=lignes,
    )


def test_annuler_le_non_livre_d_une_ligne_d_un_site_laisse_l_autre_ligne_du_meme_article(
    gestionnaire, commande_sur_deux_sites, magasin, riz
):
    commande, depot = commande_sur_deux_sites

    faite = annuler_lignes(gestionnaire, commande, [(riz.pk, "2", depot.pk)])

    detail = [(x.ligne_commande.site_id, x.quantite) for x in faite.annulation.lignes.all()]
    assert detail == [(depot.pk, D("2"))]
    restes = {
        x.site_id: restes_a_livrer(commande)[x.pk] for x in commande.lignes.filter(article=riz)
    }
    assert restes == {depot.pk: D("4"), magasin.pk: D("4")}


def test_deux_lignes_d_un_meme_article_s_annulent_en_un_geste_chacune_a_son_site(
    gestionnaire, commande_sur_deux_sites, magasin, riz
):
    commande, depot = commande_sur_deux_sites

    faite = annuler_lignes(
        gestionnaire, commande, [(riz.pk, "6", depot.pk), (riz.pk, "1", magasin.pk)]
    )

    detail = sorted((x.ligne_commande.site_id, x.quantite) for x in faite.annulation.lignes.all())
    assert detail == sorted([(depot.pk, D("6")), (magasin.pk, D("1"))])
    assert restes_par_article(commande)[riz.pk] == D("3")


def test_un_article_sur_deux_lignes_sans_site_n_est_jamais_devine_ni_au_dela_du_reste_de_la_ligne(
    gestionnaire, commande_sur_deux_sites, magasin, riz
):
    commande, depot = commande_sur_deux_sites

    with pytest.raises(RefusMetier, match="plusieurs lignes") as refus:
        annuler_lignes(gestionnaire, commande, [(riz.pk, "1")])
    assert refus.value.details["lignes"][0]["rang"] == 1

    # 5 riz au magasin dépasse sa ligne (4), même si le dépôt en a 6 : par ligne, pas par article.
    with pytest.raises(RefusMetier, match="dépasse le reste à livrer") as refus:
        annuler_lignes(gestionnaire, commande, [(riz.pk, "5", magasin.pk)])
    assert refus.value.details["lignes"][0]["site_id"] == magasin.pk

    with pytest.raises(RefusMetier, match="à ce site"):  # le mil n'est pas au dépôt
        annuler_lignes(
            gestionnaire, commande, [(Article.objects.get(code="MIL").pk, "1", depot.pk)]
        )
    assert comptes() == (0, 0, 0)


def test_la_meme_ligne_deux_fois_dans_un_geste_est_refusee(
    gestionnaire, commande_sur_deux_sites, mil, magasin
):
    commande, _ = commande_sur_deux_sites

    # (mil) et (mil, magasin) désignent la même ligne : l'une des deux est refusée.
    with pytest.raises(RefusMetier, match="figure déjà dans le geste"):
        annuler_lignes(gestionnaire, commande, [(mil.pk, "1"), (mil.pk, "1", magasin.pk)])
    with pytest.raises(RefusMetier, match="une fois par site"):
        annuler_lignes(
            gestionnaire, commande, [(mil.pk, "1", magasin.pk), (mil.pk, "1", magasin.pk)]
        )
    assert comptes() == (0, 0, 0)


def test_toute_la_commande_annule_le_reste_de_chaque_ligne_de_chaque_site(
    gestionnaire, commande_sur_deux_sites, magasin, riz, mil
):
    commande, depot = commande_sur_deux_sites

    faite = annuler_lignes(gestionnaire, commande, [(riz.pk, "1", depot.pk)])
    assert faite.annulation.lignes.count() == 1
    toute = annulation(gestionnaire, commande, toute=True)

    detail = sorted(
        (x.ligne_commande.article.code, x.ligne_commande.site.code, x.quantite)
        for x in toute.annulation.lignes.all()
    )
    assert detail == [("MIL", "M1", D("2")), ("RIZ50", "D1", D("5")), ("RIZ50", "M1", D("4"))]
    assert set(restes_a_livrer(commande).values()) == {D("0")}
    assert relue(commande).soldee_le is not None
