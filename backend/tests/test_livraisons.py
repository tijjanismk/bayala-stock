"""M-7 : livrer une commande (H2, H5, H55, T28 ; ADR 0003, 0004, 0007, 0008 ; B3, B7, B10).

Les tests de concurrence tiennent une transaction dans le fil principal et
vérifient que la seconde, dans un autre fil, attend le verrou de la commande.
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from fils import Fil
from restes import restes_par_article
from unites import unite

from audit.models import JournalAudit
from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.models import Commande, LigneCommande, LigneLivraison, Livraison
from commandes.retours import recevoir_retour
from commandes.services import (
    CleDejaUtilisee,
    LigneDemandee,
    changer_quantite,
    creer_commande,
    sommes_annulees,
    sommes_livrees,
    sommes_reprises,
)
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.commandes import reste_a_livrer
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde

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
    """Gestionnaire des deux magasins : saisir une commande et livrer."""
    utilisateur = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    SiteAutorise.objects.create(utilisateur=utilisateur, site=autre_magasin)
    return avec_droits(utilisateur, "saisir_commande", "livrer")


def entree(chef, site, *lignes, date=None):
    """Met du stock sur le site : (article, quantité)."""
    saisir_entree(
        chef,
        site=site,
        date_reelle=date or timezone.now() - timedelta(seconds=30),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    )


def commander(utilisateur, client, site, *lignes):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=site,
        date_reelle=timezone.now() - timedelta(seconds=10),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q)) for a, q in lignes],
    ).commande


def livraison(utilisateur, commande, *lignes, site=None, cle=None, date=None, motif=None):
    """`lignes` en (article, quantité) ; le site est le magasin de la commande par défaut."""
    return livrer(
        utilisateur,
        commande.pk,
        site=site if site is not None else commande.magasin_id,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
        motif=motif,
    )


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


def refuse_en_sql(requete, *parametres, motif):
    with pytest.raises(IntegrityError, match=motif), transaction.atomic():
        sql(requete, *parametres)


def solde(site, article):
    return Solde.objects.get(site=site, article=article).quantite


def comptes():
    return (
        Operation.objects.filter(nature=Nature.LIVRAISON).count(),
        Livraison.objects.count(),
        LigneLivraison.objects.count(),
    )


@pytest.fixture
def commande(gestionnaire, chef, client_awa, magasin, riz, mil):
    """Commande de 10 riz et 4 mil ; 20 riz et 20 mil en stock au magasin."""
    entree(chef, magasin, (riz, "20"), (mil, "20"))
    return commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "4"))


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` sans écart après chaque scénario (ADR 0004)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


def verifier_invariants_des_livraisons():
    """Invariants de l'ADR 0003 et de T28, sur toutes les livraisons et commandes."""
    assert not Operation.objects.filter(nature=Nature.LIVRAISON, livraison__isnull=True).exists()
    for faite in Livraison.objects.select_related("operation", "commande"):
        assert faite.operation.nature == Nature.LIVRAISON
        site = faite.operation.site  # le magasin de la commande ou un de ses dépôts (ADR 0015)
        assert faite.commande.magasin_id in (site.pk, site.magasin_id)
        detail = {}
        for ligne in faite.lignes.select_related("ligne_commande"):
            assert ligne.ligne_commande.commande_id == faite.commande_id
            detail[ligne.ligne_commande.article_id] = -ligne.quantite
        mouvements = Mouvement.objects.filter(operation_id=faite.pk)
        assert {m.article_id: m.quantite for m in mouvements} == detail
        assert len(mouvements) == len(detail)
        assert all(m.site_id == faite.operation.site_id and not m.en_transit for m in mouvements)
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


@pytest.fixture(autouse=True)
def livraisons_verifiees_apres_chaque_test(db):
    """Invariants des livraisons après chaque scénario (ADR 0003, T28)."""
    yield
    verifier_invariants_des_livraisons()


def relue(commande):
    return Commande.objects.get(pk=commande.pk)


# Le droit


def test_le_droit_livrer_est_declare_avec_son_libelle():
    droit = Permission.objects.get(content_type__app_label="commandes", codename="livrer")
    assert droit.name == "Livrer une commande"


# Livraison partielle, complément, commande soldée (T28)


def test_livraison_partielle_puis_complement_jusqu_a_un_reste_nul(
    gestionnaire, commande, magasin, riz, mil
):
    premiere = livraison(gestionnaire, commande, (riz, "6"), (mil, "4"))

    assert not premiere.deja_enregistree
    operation = premiere.livraison.operation
    assert (operation.nature, operation.site_id, operation.auteur) == (
        Nature.LIVRAISON,
        magasin.pk,
        gestionnaire,
    )
    assert premiere.livraison.commande == commande
    assert restes_par_article(commande) == {riz.pk: D("4"), mil.pk: D("0")}
    assert solde(magasin, riz) == D("14") and solde(magasin, mil) == D("16")
    apres_premiere = relue(commande)
    assert apres_premiere.figee_le is not None and apres_premiere.soldee_le is None

    seconde = livraison(gestionnaire, commande, (riz, "4"))

    assert restes_par_article(commande) == {riz.pk: D("0"), mil.pk: D("0")}
    soldee = relue(commande)
    assert soldee.soldee_le == seconde.livraison.operation.date_reelle  # T101
    assert soldee.figee_le == apres_premiere.figee_le  # posée une fois (ADR 0008)
    assert solde(magasin, riz) == D("10")


def test_une_livraison_complete_fige_et_solde_la_commande_d_un_coup(
    gestionnaire, commande, riz, mil
):
    faite = livraison(gestionnaire, commande, (riz, "10"), (mil, "4"))

    commande = relue(commande)
    assert commande.figee_le is not None
    assert commande.soldee_le == faite.livraison.operation.date_reelle


def test_sommes_livrees_par_ligne_de_commande(gestionnaire, commande, riz, mil):
    livraison(gestionnaire, commande, (riz, "2.5"))
    livraison(gestionnaire, commande, (riz, "1"))

    lignes = dict(commande.lignes.values_list("article_id", "pk"))
    assert sommes_livrees(commande) == {lignes[riz.pk]: D("3.5"), lignes[mil.pk]: D("0")}


# Refus


def test_une_quantite_au_dela_du_reste_est_refusee(gestionnaire, commande, riz, mil):
    livraison(gestionnaire, commande, (riz, "6"))

    with pytest.raises(RefusMetier) as refus:
        livraison(gestionnaire, commande, (riz, "4.01"), (mil, "5"))

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["article_id"]) for x in lignes] == [(1, riz.pk), (2, mil.pk)]
    assert "dépasse le reste à livrer (4)" in lignes[0]["message"]
    assert comptes() == (1, 1, 1)


def test_une_livraison_par_un_autre_site_est_refusee(
    gestionnaire, commande, autre_magasin, chef, riz
):
    entree(chef, autre_magasin, (riz, "20"))

    with pytest.raises(RefusMetier, match="Seuls le magasin de la commande"):
        livraison(gestionnaire, commande, (riz, "1"), site=autre_magasin.pk)
    with pytest.raises(RefusMetier, match="Seuls le magasin de la commande"):
        livraison(gestionnaire, commande, (riz, "1"), site=True)  # jamais un id

    assert comptes() == (0, 0, 0)
    assert relue(commande).figee_le is None


def test_une_livraison_hors_du_perimetre_est_refusee(
    django_user_model, commande, autre_magasin, riz
):
    ailleurs = django_user_model.objects.create_user("fanta", password="essai-local")
    SiteAutorise.objects.create(utilisateur=ailleurs, site=autre_magasin)
    ailleurs = avec_droits(ailleurs, "livrer")

    with pytest.raises(SiteNonAutorise):
        livraison(ailleurs, commande, (riz, "1"))
    assert comptes() == (0, 0, 0)


def membre(django_user_model, identifiant, groupe, *sites):
    """Compte ordinaire (pas superutilisateur) d'un groupe proposé par
    `initialiser_groupes`, sans droit ajouté à la main."""
    call_command("initialiser_groupes", stdout=io.StringIO())
    utilisateur = django_user_model.objects.create_user(identifiant, password="essai-local")
    utilisateur.groups.add(Group.objects.get(name=groupe))
    for site in sites:
        SiteAutorise.objects.create(utilisateur=utilisateur, site=site)
    return type(utilisateur).objects.get(pk=utilisateur.pk)


@pytest.mark.parametrize(
    ("groupe", "proposee"), [("Chef", True), ("Gestionnaire de magasin", False)]
)
def test_stock_insuffisant_donne_le_manque_et_propose_l_annulation_au_chef_seul(
    django_user_model, chef, client_awa, magasin, riz, mil, groupe, proposee
):
    livreur = membre(django_user_model, "livreur", groupe, magasin)
    assert not livreur.is_superuser
    entree(chef, magasin, (riz, "3"), (mil, "10"))
    commande = commander(livreur, client_awa, magasin, (riz, "10"), (mil, "4"))

    with pytest.raises(RefusMetier) as refus:
        livraison(livreur, commande, (mil, "4"), (riz, "5"))

    erreur = refus.value
    assert "Stock insuffisant : disponible 3, manque 2." in erreur.message
    # Proposée à qui a le droit d'annuler (H59, T104) ; aux autres, le refus tel quel (T171).
    assert ("l'annulation du non-livré de ces lignes est possible" in erreur.message) is proposee
    assert erreur.details.get("annulation_possible") is (True if proposee else None)
    (ligne,) = erreur.details["lignes"]
    assert (ligne["rang"], ligne["article_id"], ligne["disponible"], ligne["manque"]) == (
        2,
        riz.pk,
        D("3"),
        D("2"),
    )
    assert ligne["present_suffit"] is False
    assert comptes() == (0, 0, 0)
    commande = relue(commande)
    assert commande.figee_le is None and commande.soldee_le is None
    assert restes_par_article(commande) == {riz.pk: D("10"), mil.pk: D("4")}


def test_une_livraison_datee_avant_sa_commande_est_refusee(gestionnaire, commande, riz):
    with pytest.raises(RefusMetier, match="précéder"):
        avant = commande.date_reelle - timedelta(milliseconds=1)
        livraison(gestionnaire, commande, (riz, "1"), date=avant)
    livraison(gestionnaire, commande, (riz, "1"), date=commande.date_reelle)  # égalité permise
    assert comptes() == (1, 1, 1)


def test_lignes_mal_formees_refusees_ensemble(gestionnaire, commande, chef, riz, magasin):
    sorgho = Article.objects.create(code="SORGHO", nom="Sorgho", unite_id=unite("sac"))
    entree(chef, magasin, (sorgho, "5"))

    with pytest.raises(RefusMetier, match="au moins un article"):
        livraison(gestionnaire, commande)
    with pytest.raises(RefusMetier) as refus:
        livraison(gestionnaire, commande, (riz, "0"), (riz, "1"))
    assert [x["rang"] for x in refus.value.details["lignes"]] == [1, 2]
    with pytest.raises(RefusMetier, match="n'est pas dans la commande") as refus:
        livraison(gestionnaire, commande, (sorgho, "1"))
    assert refus.value.details["lignes"][0]["code"] == "SORGHO"
    assert comptes() == (0, 0, 0)


def test_sans_le_droit_ou_inactif_le_refus_dit_pas_le_droit(
    django_user_model, commande, magasin, riz
):
    sans_droit = django_user_model.objects.create_user("issa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=sans_droit, site=magasin)
    inactif = django_user_model.objects.create_user("ali", password="essai-local")
    SiteAutorise.objects.create(utilisateur=inactif, site=magasin)
    inactif = avec_droits(inactif, "livrer")
    inactif.is_active = False
    inactif.save()

    for utilisateur in (sans_droit, inactif):
        with pytest.raises(RefusMetier, match="pas le droit de livrer") as refus:
            livraison(utilisateur, commande, (riz, "1"))
        assert refus.value.details["droit"] == "commandes.livrer"
    assert comptes() == (0, 0, 0)


def il_y_a(jours):
    return timezone.now() - timedelta(days=jours)


def commande_datee(chef, client, site, date, *lignes):
    return creer_commande(
        chef,
        client=client,
        magasin=site,
        date_reelle=date,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q)) for a, q in lignes],
    ).commande


def test_soldee_le_est_la_date_reelle_la_plus_tardive_des_livraisons(
    chef, client_awa, magasin, riz
):
    """Avec l'antidatage, la livraison saisie en dernier peut être datée plus tôt (T101)."""
    entree(chef, magasin, (riz, "10"), date=il_y_a(3))
    commande = commande_datee(chef, client_awa, magasin, il_y_a(3), (riz, "10"))
    premiere = livraison(chef, commande, (riz, "6"), date=il_y_a(1))

    seconde = livraison(chef, commande, (riz, "4"), date=il_y_a(2))  # solde, datée plus tôt

    soldee_le = relue(commande).soldee_le
    assert soldee_le == premiere.livraison.operation.date_reelle
    assert soldee_le > seconde.livraison.operation.date_reelle


def test_livrer_une_commande_soldee_est_refuse(gestionnaire, commande, riz, mil):
    livraison(gestionnaire, commande, (riz, "10"), (mil, "4"))

    with pytest.raises(RefusMetier) as refus:
        livraison(gestionnaire, commande, (riz, "1"))

    assert "dépasse le reste à livrer (0)" in refus.value.details["lignes"][0]["message"]
    assert comptes() == (1, 1, 2)


def test_stock_insuffisant_a_la_date_mais_suffisant_aujourd_hui_ne_propose_pas_l_annulation(
    chef, client_awa, magasin, riz
):
    """Une date mal choisie n'est pas une rupture (H43, T104)."""
    entree(chef, magasin, (riz, "5"), date=il_y_a(3))
    entree(chef, magasin, (riz, "10"))
    commande = commande_datee(chef, client_awa, magasin, il_y_a(3), (riz, "10"))

    with pytest.raises(RefusMetier) as refus:
        livraison(chef, commande, (riz, "8"), date=il_y_a(2))

    erreur = refus.value
    (ligne,) = erreur.details["lignes"]
    assert (ligne["manque"], ligne["present_suffit"]) == (D("3"), True)
    assert "annulation_possible" not in erreur.details
    assert "annulation du non-livré" not in erreur.message
    assert comptes() == (0, 0, 0)
    livraison(chef, commande, (riz, "8"))  # aujourd'hui, le stock suffit


# Clé d'idempotence (ADR 0007)


def test_la_meme_cle_rend_la_livraison_sans_rien_ecrire(gestionnaire, commande, riz):
    cle = uuid.uuid4()
    premiere = livraison(gestionnaire, commande, (riz, "2"), cle=cle)

    seconde = livraison(gestionnaire, commande, (riz, "5"), cle=cle)

    assert seconde.deja_enregistree
    assert seconde.livraison == premiere.livraison
    assert seconde.livraison.operation == premiere.livraison.operation
    assert comptes() == (1, 1, 1)


def test_la_cle_d_un_autre_auteur_ou_d_une_autre_nature_est_refusee(
    gestionnaire, chef, commande, magasin, riz
):
    cle = uuid.uuid4()
    livraison(chef, commande, (riz, "2"), cle=cle)
    with pytest.raises(CleDejaUtilisee):
        livraison(gestionnaire, commande, (riz, "2"), cle=cle)

    cle_entree = uuid.uuid4()
    saisir_entree(
        chef,
        site=magasin,
        date_reelle=timezone.now(),
        cle=cle_entree,
        lignes=[(riz.pk, "1")],
    )
    with pytest.raises(CleDejaUtilisee):
        livraison(chef, commande, (riz, "1"), cle=cle_entree)
    assert comptes() == (1, 1, 1)


def test_un_auteur_retire_du_site_relit_encore_sa_livraison(gestionnaire, commande, riz):
    """Le rejeu passe avant le verrou et le périmètre (T72, T100)."""
    cle = uuid.uuid4()
    premiere = livraison(gestionnaire, commande, (riz, "2"), cle=cle)
    SiteAutorise.objects.filter(utilisateur=gestionnaire).delete()

    seconde = livraison(gestionnaire, commande, (riz, "2"), cle=cle)

    assert seconde.deja_enregistree and seconde.livraison == premiere.livraison
    with pytest.raises(SiteNonAutorise):
        livraison(gestionnaire, commande, (riz, "2"))
    assert comptes() == (1, 1, 1)


# Insertion seule et commande figée, même en SQL (ADR 0003, 0008)


def test_livraison_et_lignes_ne_se_modifient_ni_ne_s_effacent_en_sql(gestionnaire, commande, riz):
    faite = livraison(gestionnaire, commande, (riz, "2"))
    ligne = LigneLivraison.objects.get()

    motif = "ne se modifie ni ne s'efface"
    refuse_en_sql(
        "UPDATE commandes_lignelivraison SET quantite = 1 WHERE id = %s", ligne.pk, motif=motif
    )
    refuse_en_sql("DELETE FROM commandes_lignelivraison WHERE id = %s", ligne.pk, motif=motif)
    refuse_en_sql(
        "UPDATE commandes_livraison SET commande_id = commande_id WHERE operation_id = %s",
        faite.livraison.pk,
        motif=motif,
    )
    refuse_en_sql(
        "DELETE FROM commandes_livraison WHERE operation_id = %s", faite.livraison.pk, motif=motif
    )
    assert comptes() == (1, 1, 1)


def test_commande_et_lignes_ne_se_modifient_plus_apres_une_livraison(
    gestionnaire, commande, riz, mil
):
    livraison(gestionnaire, commande, (riz, "1"))

    with pytest.raises(RefusMetier, match="figée"):
        changer_quantite(gestionnaire, commande, article=riz.pk, quantite="20")
    refuse_en_sql(
        "UPDATE commandes_lignecommande SET quantite = 20 WHERE commande_id = %s",
        commande.pk,
        motif="figée",
    )
    refuse_en_sql(
        "UPDATE commandes_commande SET date_reelle = now() WHERE id = %s",
        commande.pk,
        motif="figée",
    )
    assert LigneCommande.objects.get(commande=commande, article=riz).quantite == D("10")


# Invariant : lignes de livraison et mouvements (ADR 0003)


def test_quantites_des_lignes_de_livraison_et_des_mouvements_egales(
    gestionnaire, commande, riz, mil
):
    livraison(gestionnaire, commande, (riz, "6"), (mil, "1.25"))
    livraison(gestionnaire, commande, (riz, "4"), (mil, "2.75"))

    verifier_invariants_des_livraisons()  # aussi après chaque test (fixture)


# Journal (ADR 0005, T80) : `figee_le` y va, `soldee_le` non


def test_figee_le_va_au_journal_soldee_le_non(gestionnaire, commande, riz, mil):
    livraison(gestionnaire, commande, (riz, "6"), (mil, "4"))
    livraison(gestionnaire, commande, (riz, "4"))

    entrees = list(JournalAudit.objects.filter(table_suivie="commandes_commande"))
    assert len(entrees) == 1
    (entree,) = entrees
    assert (entree.action, entree.auteur) == ("modification", gestionnaire)
    assert entree.avant["figee_le"] is None and entree.apres["figee_le"] is not None


# Archivage (B3, H44, H55) : article avec un reste, magasin avec une commande non soldée


def test_un_article_qui_a_un_reste_a_livrer_ne_s_archive_pas(
    gestionnaire, chef, client_awa, magasin, riz
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))

    refuse_en_sql(
        "UPDATE referentiels_article SET archive = true WHERE id = %s",
        riz.pk,
        motif="reste à livrer",
    )
    riz.archive = True
    with pytest.raises(ValidationError, match="reste à livrer"):
        riz.full_clean()

    entree(chef, magasin, (riz, "10"))
    livraison(gestionnaire, commande, (riz, "10"))  # reste nul, stock nul
    riz.full_clean()
    riz.save()
    assert Article.objects.get(pk=riz.pk).archive


def test_un_article_entierement_livre_s_archive_meme_si_la_commande_reste_ouverte(
    gestionnaire, chef, client_awa, magasin, riz, mil
):
    """Le reste est exact par ligne (commandé − livré), pas « dans une commande non soldée »."""
    entree(chef, magasin, (riz, "5"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "5"), (mil, "5"))
    livraison(gestionnaire, commande, (riz, "5"))
    assert relue(commande).soldee_le is None

    riz.archive = True
    riz.full_clean()
    sql("UPDATE referentiels_article SET archive = true WHERE id = %s", riz.pk)
    mil.archive = True
    with pytest.raises(ValidationError, match="reste à livrer"):
        mil.full_clean()


def test_un_magasin_qui_a_une_commande_non_soldee_ne_s_archive_pas(
    gestionnaire, chef, client_awa, magasin, riz
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))

    refuse_en_sql(
        "UPDATE referentiels_site SET archive = true WHERE id = %s",
        magasin.pk,
        motif="commande non soldée",
    )
    magasin.archive = True
    with pytest.raises(ValidationError, match="commande non soldée"):
        magasin.full_clean()

    entree(chef, magasin, (riz, "10"))
    livraison(gestionnaire, commande, (riz, "10"))  # soldée, stock nul
    magasin.full_clean()
    magasin.save()
    assert Site.objects.get(pk=magasin.pk).archive


# Les trois formules du reste à livrer d'un article (M-8 y a ajouté l'annulé ; M-9 le repris)
# Reste = commandé − livré − annulé + repris pour erreur (B12, H42, ADR 0008).


class _Defait(Exception):
    """Défait l'archivage essayé en SQL quand la base l'a laissé passer."""


def reste_selon_les_trois_formules(article, ligne):
    """(règle pure de `metier/`, déclencheur SQL, ORM de `clean()`) : un reste positif ?

    Le stock de l'article doit être nul : sinon la règle « encore du stock » refuse avant."""
    livre = sommes_livrees(ligne.commande_id)[ligne.pk]
    annule = sommes_annulees(ligne.commande_id)[ligne.pk]
    repris = sommes_reprises(ligne.commande_id)[ligne.pk]
    pure = (
        reste_a_livrer(
            commande=ligne.quantite, livre=livre, repris_pour_erreur=repris, annule=annule
        )
        > 0
    )
    try:
        with transaction.atomic():
            sql("UPDATE referentiels_article SET archive = true WHERE id = %s", article.pk)
            raise _Defait
    except IntegrityError as erreur:
        assert "reste à livrer" in str(erreur)
        base = True
    except _Defait:
        base = False
    article = Article.objects.get(pk=article.pk)
    article.archive = True
    try:
        article.full_clean()
        orm = False
    except ValidationError as erreur:
        assert "reste à livrer" in str(erreur)
        orm = True
    return pure, base, orm


def test_les_trois_formules_du_reste_a_livrer_disent_la_meme_chose(
    gestionnaire, chef, client_awa, magasin, riz, mil
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "5"))
    ligne_riz = commande.lignes.get(article=riz)
    ligne_mil = commande.lignes.get(article=mil)
    annuleur = avec_droits(gestionnaire, "annuler_non_livre")

    def annuler(article, q):
        annuler_non_livre(
            annuleur,
            commande.pk,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            cause="client",
            motif="le client renonce",
            lignes=[(article.pk, q)],
        )

    assert reste_selon_les_trois_formules(riz, ligne_riz) == (True, True, True)  # rien livré
    entree(chef, magasin, (riz, "4"))
    livraison(gestionnaire, commande, (riz, "4"))
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (True, True, True)  # 6 restent
    # Annulé (M-8) : 3 mil sur 5, il en reste 2 ; puis les 2, la commande reste ouverte.
    annuler(mil, "3")
    assert reste_selon_les_trois_formules(mil, ligne_mil) == (True, True, True)
    annuler(mil, "2")
    assert relue(commande).soldee_le is None  # le riz reste dû
    assert reste_selon_les_trois_formules(mil, ligne_mil) == (False, False, False)
    # Livré et annulé sur la même ligne : 6 riz restent, 2 annulés, 4 livrés.
    annuler(riz, "2")
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (True, True, True)
    entree(chef, magasin, (riz, "4"))
    seconde = livraison(gestionnaire, commande, (riz, "4")).livraison
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (False, False, False)
    assert relue(commande).soldee_le is not None

    # Repris (M-9) : un retour du client ne change pas le reste ; une reprise pour erreur
    # le rouvre (signe +). Le stock remis est corrigé à zéro, sinon la règle « encore du
    # stock » refuserait l'archivage avant celle du reste.
    def retour(cause, q):
        recevoir_retour(
            chef,
            seconde.pk,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            cause=cause,
            motif="rendu",
            lignes=[(riz.pk, q)],
        )
        corriger_stock(
            chef,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[(riz.pk, "-" + q)],
            motif="remis au fournisseur",
        )

    retour("client", "1")
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (False, False, False)
    assert relue(commande).soldee_le is not None
    retour("erreur_saisie", "2")
    assert relue(commande).soldee_le is None
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (True, True, True)  # 2 rouverts
    entree(chef, magasin, (riz, "2"))
    livraison(gestionnaire, commande, (riz, "2"))
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (False, False, False)
    assert relue(commande).soldee_le is not None


def test_le_repris_est_filtre_par_la_cause_aux_trois_endroits(
    gestionnaire, chef, client_awa, magasin, riz, mil
):
    """Commande ouverte (le mil reste dû) : un retour du client ne rouvre rien, une reprise
    rouvre ; sur une commande soldée, déclencheur et `clean()` ne lisent rien (M-9, T117)."""
    commande = commander(gestionnaire, client_awa, magasin, (riz, "3"), (mil, "1"))
    ligne_riz = commande.lignes.get(article=riz)
    entree(chef, magasin, (riz, "3"))
    livree = livraison(gestionnaire, commande, (riz, "3")).livraison
    assert relue(commande).soldee_le is None

    def retour(cause):
        recevoir_retour(
            chef,
            livree.pk,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            cause=cause,
            motif="rendu",
            lignes=[(riz.pk, "1")],
        )
        corriger_stock(
            chef,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[(riz.pk, "-1")],
            motif="remis au fournisseur",
        )

    assert reste_selon_les_trois_formules(riz, ligne_riz) == (False, False, False)
    retour("client")
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (False, False, False)
    retour("erreur_saisie")
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (True, True, True)


def test_reprises_sur_deux_livraisons_d_une_meme_ligne_rouvrent_leur_somme(
    gestionnaire, chef, client_awa, magasin, riz
):
    """Reprises de 1 et 2 sur deux livraisons de la même ligne, retour du client de 1 : le
    reste vaut 3 et l'article ne s'archive pas, aux trois endroits (T117)."""
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    ligne_riz = commande.lignes.get(article=riz)
    entree(chef, magasin, (riz, "10"))
    premiere = livraison(gestionnaire, commande, (riz, "6")).livraison
    seconde = livraison(gestionnaire, commande, (riz, "4")).livraison
    assert relue(commande).soldee_le is not None

    for livree, cause, q in (
        (premiere, "erreur_saisie", "1"),
        (seconde, "erreur_saisie", "2"),
        (premiere, "client", "1"),
    ):
        recevoir_retour(
            chef,
            livree.pk,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            cause=cause,
            motif="rendu",
            lignes=[(riz.pk, q)],
        )

    assert restes_par_article(commande)[riz.pk] == D("3")
    assert sommes_reprises(commande)[ligne_riz.pk] == D("3")
    assert relue(commande).soldee_le is None
    corriger_stock(  # 4 remis en stock : la règle « encore du stock » refuserait avant
        chef,
        site=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "-4")],
        motif="remis au fournisseur",
    )
    assert reste_selon_les_trois_formules(riz, ligne_riz) == (True, True, True)


# Concurrence (ADR 0008, B10)


concurrence = pytest.mark.django_db(transaction=True)


def livre_sur(commande, article):
    return LigneLivraison.objects.filter(
        ligne_commande__commande=commande, ligne_commande__article=article
    ).aggregate(q=Sum("quantite", default=D("0")))["q"]


@concurrence
def test_deux_livraisons_simultanees_de_la_meme_ligne_ne_depassent_pas_le_reste(
    gestionnaire, commande, riz
):
    autre = Fil(lambda: livraison(gestionnaire, commande, (riz, "6")))

    with transaction.atomic():
        livraison(gestionnaire, commande, (riz, "6"))
        # le verrou de la commande fait attendre la seconde
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier)
    assert "dépasse le reste à livrer (4)" in erreur.details["lignes"][0]["message"]
    assert livre_sur(commande, riz) == D("6")


@concurrence
def test_une_modification_de_10_a_4_puis_une_livraison_de_10_simultanee(
    gestionnaire, commande, riz
):
    autre = Fil(lambda: livraison(gestionnaire, commande, (riz, "10")))

    with transaction.atomic():
        changer_quantite(gestionnaire, commande, article=riz.pk, quantite="4")
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur  # le reste relu sous le verrou vaut 4
    assert isinstance(erreur, RefusMetier)
    assert "dépasse le reste à livrer (4)" in erreur.details["lignes"][0]["message"]
    assert livre_sur(commande, riz) == D("0")
    assert LigneCommande.objects.get(commande=commande, article=riz).quantite == D("4")


@concurrence
def test_une_livraison_de_10_puis_une_modification_a_4_simultanee(gestionnaire, commande, riz):
    autre = Fil(lambda: changer_quantite(gestionnaire, commande.pk, article=riz.pk, quantite="4"))

    with transaction.atomic():
        livraison(gestionnaire, commande, (riz, "10"))
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier) and "figée" in erreur.message
    assert livre_sur(commande, riz) == D("10")
    assert LigneCommande.objects.get(commande=commande, article=riz).quantite == D("10")


@concurrence
def test_deux_envois_simultanes_de_la_meme_cle_livrent_une_seule_fois(gestionnaire, commande, riz):
    cle = uuid.uuid4()
    autre = Fil(lambda: livraison(gestionnaire, commande, (riz, "3"), cle=cle))

    with transaction.atomic():
        premiere = livraison(gestionnaire, commande, (riz, "3"), cle=cle)
        assert autre.bloque(ligne="commandes_commande")

    seconde = autre.fin()
    assert seconde.erreur is None and seconde.resultat.deja_enregistree
    assert seconde.resultat.livraison.pk == premiere.livraison.pk
    assert comptes() == (1, 1, 1)


@concurrence
def test_un_archivage_de_l_article_attend_la_livraison_qui_solde(
    gestionnaire, chef, client_awa, magasin, riz
):
    """L'article est tenu FOR SHARE par le service : l'archivage attend, puis relit."""
    entree(chef, magasin, (riz, "10"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    autre = Fil(lambda: Article.objects.filter(pk=riz.pk).update(archive=True))

    with transaction.atomic():
        livraison(gestionnaire, commande, (riz, "10"))
        assert autre.bloque(ligne="referentiels_article")

    assert autre.fin().erreur is None  # reste et stock nuls une fois la livraison validée
    assert Article.objects.get(pk=riz.pk).archive
