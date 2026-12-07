"""M-6 : créer et modifier une commande (H2, H6, H36, H51 ; ADR 0005, 0007, 0008 ; B6, B10).

Les règles tenues par la base (commande figée, archivage du client, journal)
sont dans `test_commandes.py`. Les tests de concurrence tiennent une transaction
dans le fil principal et vérifient que la seconde, dans un autre fil, attend.
"""

import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from fils import Fil
from restes import restes_par_article
from unites import unite

from audit.middleware import poser_auteur
from audit.models import JournalAudit
from commandes.models import Commande, LigneCommande
from commandes.services import (
    CleDejaUtilisee,
    LigneDemandee,
    ajouter_ligne,
    changer_quantite,
    changer_reference,
    changer_site,
    creer_commande,
    refuser_si_figee,
    restes_a_livrer,
    retirer_ligne,
    verrouiller_commande,
)
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site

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
def client_awa():
    return Client.objects.create(nom="Awa Traoré", telephone="76 00 00 00", quartier="Lafiabougou")


@pytest.fixture
def chef(django_user_model):
    """Superutilisateur : tous les sites et tous les droits."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def gestionnaire(django_user_model, magasin):
    """Gestionnaire du magasin, avec le seul droit de saisir une commande."""
    utilisateur = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    utilisateur.user_permissions.add(
        Permission.objects.get(content_type__app_label="commandes", codename="saisir_commande")
    )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


def commander(utilisateur, client, site, *lignes, cle=None, date=None):
    """`lignes` en (article, quantité)."""
    return creer_commande(
        utilisateur,
        client=client,
        magasin=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q)) for a, q in lignes],
    )


def journal_des_commandes():
    return list(JournalAudit.objects.filter(table_suivie__startswith="commandes_").order_by("id"))


def reglage(nom):
    with connection.cursor() as curseur:
        curseur.execute("SELECT current_setting(%s, true)", [nom])
        return curseur.fetchone()[0]


# Création


def test_une_commande_et_ses_lignes_sont_creees(gestionnaire, client_awa, magasin, riz, mil):
    creation = commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "2.5"))

    commande = creation.commande
    assert not creation.deja_enregistree
    assert (commande.client, commande.magasin, commande.auteur) == (
        client_awa,
        magasin,
        gestionnaire,
    )
    assert commande.date_saisie is not None
    assert commande.figee_le is None and commande.soldee_le is None
    assert {(x.article_id, x.quantite) for x in commande.lignes.all()} == {
        (riz.pk, D("10")),
        (mil.pk, D("2.5")),
    }


def test_sans_livraison_le_reste_a_livrer_vaut_la_quantite_commandee(
    gestionnaire, client_awa, magasin, riz, mil
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "2.5")).commande

    assert restes_par_article(commande) == {riz.pk: D("10"), mil.pk: D("2.5")}


def test_la_creation_et_ses_premieres_lignes_ne_vont_pas_au_journal(
    gestionnaire, client_awa, magasin, riz, mil
):
    commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "2"))

    assert journal_des_commandes() == []
    assert reglage("bayala.commande_naissante") == ""  # vidé par le service


def test_une_commande_sur_un_depot_est_refusee(chef, client_awa, depot, riz):
    with pytest.raises(RefusMetier, match="est un entrepôt"):
        commander(chef, client_awa, depot, (riz, "1"))
    assert Commande.objects.count() == 0


def test_une_commande_pour_un_client_archive_est_refusee(gestionnaire, client_awa, magasin, riz):
    Client.objects.filter(pk=client_awa.pk).update(archive=True)

    with pytest.raises(RefusMetier, match="archivé"):
        commander(gestionnaire, client_awa, magasin, (riz, "1"))
    assert Commande.objects.count() == 0


def test_une_commande_avec_un_article_en_double_est_refusee(gestionnaire, client_awa, magasin, riz):
    with pytest.raises(RefusMetier, match="une fois"):
        commander(gestionnaire, client_awa, magasin, (riz, "1"), (riz, "2"))
    assert Commande.objects.count() == 0


def test_une_commande_sans_ligne_est_refusee(gestionnaire, client_awa, magasin):
    with pytest.raises(RefusMetier, match="au moins une ligne"):
        commander(gestionnaire, client_awa, magasin)


def test_les_articles_archives_sont_refuses_ligne_par_ligne(
    gestionnaire, client_awa, magasin, riz, mil
):
    Article.objects.filter(pk__in=[riz.pk, mil.pk]).update(archive=True)

    with pytest.raises(RefusMetier) as refus:
        commander(gestionnaire, client_awa, magasin, (riz, "1"), (mil, "1"))

    assert refus.value.message == "2 lignes refusées."
    assert [(x["rang"], x["code"]) for x in refus.value.details["lignes"]] == [
        (1, "RIZ50"),
        (2, "MIL"),
    ]
    assert Commande.objects.count() == 0


@pytest.mark.parametrize("quantite", ["0", "-3", "1.0005"])
def test_une_quantite_nulle_negative_ou_trop_fine_est_refusee(
    gestionnaire, client_awa, magasin, riz, quantite
):
    with pytest.raises(RefusMetier):
        commander(gestionnaire, client_awa, magasin, (riz, quantite))


def test_un_client_inconnu_est_refuse(gestionnaire, magasin, riz):
    with pytest.raises(RefusMetier, match="Client inconnu"):
        commander(gestionnaire, 999999, magasin, (riz, "1"))


def demande(utilisateur, client, magasin, *lignes, cle=None):
    """Création avec des lignes brutes : `lignes` en (article, quantité) telles quelles."""
    return creer_commande(
        utilisateur,
        client=client,
        magasin=magasin,
        date_reelle=timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[LigneDemandee(article=a, quantite=q) for a, q in lignes],
    )


def test_les_ids_sont_des_entiers_et_les_lignes_fautives_sont_reunies(
    gestionnaire, client_awa, magasin, riz, mil
):
    with pytest.raises(RefusMetier) as refus:
        demande(
            gestionnaire,
            client_awa.pk,
            magasin,
            (riz.pk, "2"),
            (str(mil.pk), "1"),
            (True, "1"),
            (riz.pk, "3"),
            (mil.pk, 2.5),
            (999999, "1"),
        )

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["article_id"]) for x in lignes] == [
        (2, None),
        (3, None),
        (4, riz.pk),
        (5, mil.pk),
        (6, None),
    ]
    assert set(lignes[0]) == {
        "rang",
        "article_id",
        "code",
        "nom",
        "site_id",
        "en_transit",
        "message",
        "disponible",
        "manque",
        "present_suffit",
    }
    assert lignes[2]["message"].startswith("Un article ne figure qu'une fois")
    assert "flottant" in lignes[3]["message"]
    assert lignes[4]["message"] == "Article inconnu." and lignes[4]["site_id"] == magasin.pk
    with pytest.raises(RefusMetier, match="Client inconnu"):
        demande(gestionnaire, str(client_awa.pk), magasin, (riz.pk, "1"))
    with pytest.raises(RefusMetier, match="Client inconnu"):
        demande(gestionnaire, True, magasin, (riz.pk, "1"))


def test_les_quantites_sont_lues_par_lire_quantite(gestionnaire, client_awa, magasin, riz, mil):
    creation = demande(gestionnaire, client_awa.pk, magasin, (riz.pk, "2.5"), (mil.pk, 3))

    assert restes_par_article(creation.commande) == {riz.pk: D("2.5"), mil.pk: D("3")}


def test_sans_le_droit_la_saisie_est_refusee(django_user_model, client_awa, magasin, riz):
    sans_droit = django_user_model.objects.create_user("issa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=sans_droit, site=magasin)

    with pytest.raises(RefusMetier, match="pas le droit") as refus:
        commander(sans_droit, client_awa, magasin, (riz, "1"))
    assert refus.value.details["droit"] == "commandes.saisir_commande"
    assert Commande.objects.count() == 0


def test_un_utilisateur_inactif_recoit_le_refus_de_droit(gestionnaire, client_awa, magasin, riz):
    cle = uuid.uuid4()
    commander(gestionnaire, client_awa, magasin, (riz, "1"), cle=cle)
    gestionnaire.is_active = False
    gestionnaire.save()

    for essai in (cle, uuid.uuid4()):  # même son rejeu n'est pas relu
        with pytest.raises(RefusMetier, match="pas le droit"):
            commander(gestionnaire, client_awa, magasin, (riz, "1"), cle=essai)


def test_le_rejeu_de_la_cle_passe_avant_le_controle_du_droit(
    gestionnaire, client_awa, magasin, riz
):
    cle = uuid.uuid4()
    premier = commander(gestionnaire, client_awa, magasin, (riz, "1"), cle=cle)
    gestionnaire.user_permissions.clear()
    retire = type(gestionnaire).objects.get(pk=gestionnaire.pk)

    second = commander(retire, client_awa, magasin, (riz, "1"), cle=cle)

    assert second.deja_enregistree and second.commande.pk == premier.commande.pk


def test_hors_de_ses_sites_la_saisie_est_refusee(gestionnaire, client_awa, riz):
    autre = Site.objects.create(code="M2", nom="Magasin de Kati", nature=Site.Nature.MAGASIN)

    with pytest.raises(SiteNonAutorise):
        commander(gestionnaire, client_awa, autre, (riz, "1"))


def test_la_date_suit_h35_futur_et_antidatage_sans_droit_refuses(
    gestionnaire, client_awa, magasin, riz
):
    with pytest.raises(RefusMetier, match="futur"):
        commander(
            gestionnaire, client_awa, magasin, (riz, "1"), date=timezone.now() + timedelta(hours=1)
        )
    with pytest.raises(RefusMetier, match="superutilisateur"):
        commander(
            gestionnaire, client_awa, magasin, (riz, "1"), date=timezone.now() - timedelta(days=1)
        )


# Date de saisie donnée au service (M-13 ; H58, T172, T173)


def commander_date_saisie(utilisateur, client, site, date_saisie, riz, date_reelle=None):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=site,
        date_reelle=date_reelle or timezone.now(),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=riz.pk, quantite=D("1"))],
        date_saisie=date_saisie,
    )


def test_un_superutilisateur_donne_la_date_de_saisie(chef, client_awa, magasin, riz):
    hier = timezone.now() - timedelta(days=1)

    # Une reprise : le geste a eu lieu hier et a été saisi hier (T164).
    commande = commander_date_saisie(
        chef, client_awa, magasin, hier, riz, date_reelle=hier
    ).commande

    assert commande.date_saisie == hier


def test_une_date_de_saisie_avant_la_date_reelle_est_refusee(chef, client_awa, magasin, riz):
    with pytest.raises(RefusMetier, match="ne peut pas précéder la date réelle"):
        commander_date_saisie(chef, client_awa, magasin, timezone.now() - timedelta(days=1), riz)
    assert not Commande.objects.exists()


def test_le_service_refuse_une_date_de_saisie_venue_d_un_autre_compte(
    gestionnaire, client_awa, magasin, riz
):
    with pytest.raises(RefusMetier, match="Seul un superutilisateur"):
        commander_date_saisie(
            gestionnaire, client_awa, magasin, timezone.now() - timedelta(days=1), riz
        )
    assert not Commande.objects.exists()


@pytest.mark.parametrize(
    ("date_saisie", "motif"),
    [
        ("2026-01-15T08:00:00+00:00", "date et une heure"),
        (timezone.now().replace(tzinfo=None), "fuseau"),
        (timezone.now() + timedelta(hours=1), "futur"),
    ],
)
def test_une_date_de_saisie_mal_formee_est_refusee_meme_au_chef(
    chef, client_awa, magasin, riz, date_saisie, motif
):
    with pytest.raises(RefusMetier, match=motif):
        commander_date_saisie(chef, client_awa, magasin, date_saisie, riz)
    assert not Commande.objects.exists()


def test_sans_date_de_saisie_la_base_pose_l_heure_meme_pour_le_chef(chef, client_awa, magasin, riz):
    avant = timezone.now()

    commande = commander(chef, client_awa, magasin, (riz, "1")).commande

    assert commande.date_saisie >= avant - timedelta(seconds=5)


# Clé d'idempotence (ADR 0007, B6)


def test_la_meme_cle_envoyee_deux_fois_cree_une_seule_commande(
    gestionnaire, client_awa, magasin, riz
):
    cle = uuid.uuid4()
    premier = commander(gestionnaire, client_awa, magasin, (riz, "10"), cle=cle)
    second = commander(gestionnaire, client_awa, magasin, (riz, "99"), cle=cle)

    assert second.deja_enregistree
    assert second.commande.pk == premier.commande.pk
    assert Commande.objects.count() == 1
    assert LigneCommande.objects.get().quantite == D("10")


def test_la_cle_d_un_autre_auteur_est_refusee(gestionnaire, chef, client_awa, magasin, riz):
    cle = uuid.uuid4()
    commander(gestionnaire, client_awa, magasin, (riz, "10"), cle=cle)

    with pytest.raises(CleDejaUtilisee):
        commander(chef, client_awa, magasin, (riz, "10"), cle=cle)
    assert Commande.objects.count() == 1


def test_une_cle_qui_n_est_pas_un_uuid_est_refusee(gestionnaire, client_awa, magasin, riz):
    with pytest.raises(RefusMetier, match="UUID"):
        commander(gestionnaire, client_awa, magasin, (riz, "1"), cle="abc")


# Modifications avant livraison (H6), journalisées avec avant et après (ADR 0005)


@pytest.fixture
def commande(gestionnaire, client_awa, magasin, riz):
    return commander(gestionnaire, client_awa, magasin, (riz, "10")).commande


def test_changer_une_quantite_est_journalise_avec_avant_et_apres(gestionnaire, commande, riz):
    changer_quantite(gestionnaire, commande, article=riz.pk, quantite=D("12"))

    (ligne,) = journal_des_commandes()
    assert (ligne.table_suivie, ligne.action, ligne.auteur) == (
        "commandes_lignecommande",
        "modification",
        gestionnaire,
    )
    assert ligne.avant["quantite"] == D("10") and ligne.apres["quantite"] == D("12")
    assert LigneCommande.objects.get().quantite == D("12")


def test_la_meme_quantite_n_ecrit_rien(gestionnaire, commande, riz):
    changer_quantite(gestionnaire, commande, article=riz.pk, quantite=D("10"))

    assert journal_des_commandes() == []


def test_ajouter_une_ligne_est_journalise(gestionnaire, commande, mil):
    ligne = ajouter_ligne(gestionnaire, commande, article=mil.pk, quantite=D("3"))

    (entree,) = journal_des_commandes()
    assert (entree.table_suivie, entree.action, entree.objet_id) == (
        "commandes_lignecommande",
        "creation",
        ligne.pk,
    )
    assert entree.avant is None and entree.apres["quantite"] == D("3")


def test_retirer_une_ligne_est_journalise(gestionnaire, commande, mil, riz):
    ajouter_ligne(gestionnaire, commande, article=mil.pk, quantite=D("3"))
    retirer_ligne(gestionnaire, commande, article=riz.pk)

    derniere = journal_des_commandes()[-1]
    assert (derniere.action, derniere.apres) == ("suppression", None)
    assert derniere.avant["article_id"] == riz.pk
    assert list(commande.lignes.values_list("article_id", flat=True)) == [mil.pk]


def test_ajouter_un_article_deja_present_est_refuse(gestionnaire, commande, riz):
    with pytest.raises(RefusMetier, match="déjà dans la commande"):
        ajouter_ligne(gestionnaire, commande, article=riz.pk, quantite=D("1"))


def test_ajouter_un_article_archive_est_refuse(gestionnaire, commande, mil):
    Article.objects.filter(pk=mil.pk).update(archive=True)

    with pytest.raises(RefusMetier, match="archivé"):
        ajouter_ligne(gestionnaire, commande, article=mil.pk, quantite=D("1"))


def test_la_derniere_ligne_ne_se_retire_pas(gestionnaire, commande, riz):
    with pytest.raises(RefusMetier, match="dernière ligne"):
        retirer_ligne(gestionnaire, commande, article=riz.pk)
    assert commande.lignes.count() == 1


def test_changer_un_article_absent_est_refuse(gestionnaire, commande, mil):
    with pytest.raises(RefusMetier, match="pas dans la commande"):
        changer_quantite(gestionnaire, commande, article=mil.pk, quantite=D("1"))


def test_une_modification_sans_droit_ou_hors_site_est_refusee(django_user_model, commande, riz):
    sans_droit = django_user_model.objects.create_user("issa", password="essai-local")
    with pytest.raises(RefusMetier, match="pas le droit") as refus:
        changer_quantite(sans_droit, commande, article=riz.pk, quantite=D("2"))
    assert refus.value.details["droit"] == "commandes.saisir_commande"

    ailleurs = django_user_model.objects.create_user("fanta", password="essai-local")
    ailleurs.user_permissions.add(
        Permission.objects.get(content_type__app_label="commandes", codename="saisir_commande")
    )
    ailleurs = django_user_model.objects.get(pk=ailleurs.pk)
    with pytest.raises(SiteNonAutorise):
        changer_quantite(ailleurs, commande, article=riz.pk, quantite=D("2"))


@pytest.mark.parametrize("valeur", [True, "abc", None, 1.0])
def test_un_id_d_article_ou_de_commande_mal_forme_est_refuse(gestionnaire, commande, riz, valeur):
    """`True` vaut 1 en Python : sans contrôle, il désignerait l'article ou la commande n° 1."""
    gestes = [
        (lambda: changer_quantite(gestionnaire, commande, article=valeur, quantite="2"), "Article"),
        (lambda: retirer_ligne(gestionnaire, commande, article=valeur), "Article"),
        (lambda: ajouter_ligne(gestionnaire, commande, article=valeur, quantite="2"), "Article"),
        (
            lambda: changer_quantite(gestionnaire, valeur, article=riz.pk, quantite="2"),
            "Commande",
        ),
        (lambda: retirer_ligne(gestionnaire, valeur, article=riz.pk), "Commande"),
    ]
    for geste, nom in gestes:
        with pytest.raises(RefusMetier, match=f"{nom} inconnue?\\."):
            geste()
    assert LigneCommande.objects.get().quantite == D("10")
    assert journal_des_commandes() == []


@pytest.mark.django_db(transaction=True)  # hors de la transaction du test
def test_le_verrou_de_la_commande_se_prend_dans_une_transaction(gestionnaire, commande):
    with pytest.raises(RuntimeError):
        verrouiller_commande(gestionnaire, commande)
    with transaction.atomic():
        assert verrouiller_commande(gestionnaire, commande.pk) == commande
    Commande.objects.filter(pk=commande.pk).update(figee_le=timezone.now())
    with transaction.atomic():
        verrouillee = verrouiller_commande(gestionnaire, commande)  # le verrou ne juge pas
        with pytest.raises(RefusMetier, match="figée"):
            refuser_si_figee(verrouillee)


def test_une_modification_d_une_commande_nee_dans_la_meme_transaction_est_journalisee(
    gestionnaire, client_awa, magasin, riz, mil
):
    """Commande et ligne créées par l'ORM (réglage de naissance posé), puis le service :
    le verrou vide le réglage, l'ajout est journalisé."""
    with transaction.atomic():
        commande = Commande.objects.create(
            client=client_awa,
            magasin=magasin,
            auteur=gestionnaire,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
        )
        LigneCommande.objects.create(
            commande=commande, article=riz, site=commande.magasin, quantite=D("1")
        )
        assert reglage("bayala.commande_naissante") == str(commande.pk)
        ajouter_ligne(gestionnaire, commande, article=mil.pk, quantite="2")

    assert [(e.table_suivie, e.action, e.apres["article_id"]) for e in journal_des_commandes()] == [
        ("commandes_lignecommande", "creation", mil.pk)
    ]


def test_une_commande_figee_ne_se_modifie_plus_par_le_service(gestionnaire, commande, riz, mil):
    Commande.objects.filter(pk=commande.pk).update(figee_le=timezone.now())

    with pytest.raises(RefusMetier, match="figée"):
        changer_quantite(gestionnaire, commande, article=riz.pk, quantite=D("2"))
    with pytest.raises(RefusMetier, match="figée"):
        ajouter_ligne(gestionnaire, commande, article=mil.pk, quantite=D("2"))
    with pytest.raises(RefusMetier, match="figée"):
        retirer_ligne(gestionnaire, commande, article=riz.pk)


def test_une_ligne_ajoutee_dans_la_transaction_de_la_creation_est_journalisee(
    gestionnaire, client_awa, magasin, riz, mil
):
    """Le réglage de la création est vidé avant de sortir : la suite est une modification."""
    with transaction.atomic():
        commande = commander(gestionnaire, client_awa, magasin, (riz, "10")).commande
        ajouter_ligne(gestionnaire, commande, article=mil.pk, quantite=D("1"))

    assert [(e.table_suivie, e.action) for e in journal_des_commandes()] == [
        ("commandes_lignecommande", "creation")
    ]


def test_une_erreur_au_milieu_de_la_creation_ne_laisse_pas_le_reglage_pose(
    gestionnaire, client_awa, magasin, riz, monkeypatch
):
    pose_pendant = []

    def panne(*args, **kwargs):
        pose_pendant.append(reglage("bayala.commande_naissante"))
        raise RuntimeError("panne des lignes")

    monkeypatch.setattr(LigneCommande.objects, "bulk_create", panne)
    with transaction.atomic():  # comme ATOMIC_REQUESTS : la création y est un point de sauvegarde
        with pytest.raises(RuntimeError):
            commander(gestionnaire, client_awa, magasin, (riz, "10"))
        (pose,) = pose_pendant
        assert pose not in ("", None)  # posé par l'INSERT de la commande
        assert reglage("bayala.commande_naissante") in ("", None)
        assert Commande.objects.count() == 0


# Client archivé (B3) : le modèle refuse, comme la base (T83)


def test_clean_refuse_d_archiver_un_client_qui_a_une_commande_non_soldee(commande, client_awa):
    client_awa.archive = True

    with pytest.raises(ValidationError, match="commande ouverte"):
        client_awa.full_clean()


def test_clean_laisse_archiver_un_client_dont_les_commandes_sont_soldees(commande, client_awa):
    Commande.objects.filter(pk=commande.pk).update(soldee_le=timezone.now())
    client_awa.archive = True

    client_awa.full_clean()
    client_awa.save()


# Concurrence (ADR 0008, B6, B10, B3)


concurrence = pytest.mark.django_db(transaction=True)


GESTES_DE_MODIFICATION = {
    "changer": lambda u, c, riz, mil: changer_quantite(u, c, article=riz, quantite="7"),
    "ajouter": lambda u, c, riz, mil: ajouter_ligne(u, c, article=mil, quantite="7"),
    "retirer": lambda u, c, riz, mil: retirer_ligne(u, c, article=riz),
}


def lignes_de(commande):
    return dict(commande.lignes.values_list("article_id", "quantite"))


@concurrence
@pytest.mark.parametrize("nom", list(GESTES_DE_MODIFICATION))
def test_une_modification_attend_la_transaction_qui_tient_le_verrou_de_la_commande(
    gestionnaire, client_awa, magasin, riz, mil, nom
):
    if nom == "retirer":  # la dernière ligne ne se retire pas (H51)
        commande = commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "1")).commande
    else:
        commande = commander(gestionnaire, client_awa, magasin, (riz, "10")).commande
    avant = lignes_de(commande)
    geste = GESTES_DE_MODIFICATION[nom]
    autre = Fil(lambda: geste(gestionnaire, commande.pk, riz.pk, mil.pk))

    with transaction.atomic():
        Commande.objects.select_for_update().get(pk=commande.pk)  # comme une livraison (ADR 0008)
        assert autre.bloque(ligne="commandes_commande")
        assert lignes_de(commande) == avant

    assert autre.fin().erreur is None
    assert lignes_de(commande) != avant


@concurrence
def test_une_modification_attend_puis_voit_la_commande_figee(gestionnaire, commande, riz):
    autre = Fil(
        lambda: changer_quantite(gestionnaire, commande.pk, article=riz.pk, quantite=D("7"))
    )

    with transaction.atomic():
        verrouillee = Commande.objects.select_for_update().get(pk=commande.pk)
        assert autre.bloque(ligne="commandes_commande")
        verrouillee.figee_le = timezone.now()  # première livraison (M-7)
        verrouillee.save(update_fields=["figee_le"])

    assert isinstance(autre.fin().erreur, RefusMetier)
    assert LigneCommande.objects.get().quantite == D("10")


@concurrence
def test_deux_envois_simultanes_de_la_meme_cle_creent_une_seule_commande(
    gestionnaire, client_awa, magasin, riz
):
    cle = uuid.uuid4()
    autre = Fil(lambda: commander(gestionnaire, client_awa, magasin, (riz, "10"), cle=cle))

    with transaction.atomic():
        premier = commander(gestionnaire, client_awa, magasin, (riz, "10"), cle=cle)
        # l'index unique fait attendre le second envoi
        assert autre.bloque(insertion="commandes_commande")

    second = autre.fin()
    assert second.erreur is None
    assert second.resultat.deja_enregistree
    assert second.resultat.commande.pk == premier.commande.pk
    assert Commande.objects.count() == 1 and LigneCommande.objects.count() == 1


@concurrence
def test_la_meme_cle_envoyee_en_meme_temps_par_un_autre_auteur_est_refusee(
    gestionnaire, chef, client_awa, magasin, riz
):
    cle = uuid.uuid4()
    autre = Fil(lambda: commander(chef, client_awa, magasin, (riz, "5"), cle=cle))

    with transaction.atomic():
        commander(gestionnaire, client_awa, magasin, (riz, "10"), cle=cle)
        # l'index unique fait attendre le second envoi
        assert autre.bloque(insertion="commandes_commande")

    assert isinstance(autre.fin().erreur, CleDejaUtilisee)
    assert Commande.objects.get().auteur == gestionnaire
    assert LigneCommande.objects.get().quantite == D("10")


@concurrence
def test_un_archivage_du_client_attend_la_creation_puis_est_refuse(
    gestionnaire, client_awa, magasin, riz
):
    autre = Fil(lambda: Client.objects.filter(pk=client_awa.pk).update(archive=True))

    with transaction.atomic():
        commander(gestionnaire, client_awa, magasin, (riz, "10"))
        # le client est tenu FOR SHARE par la création
        assert autre.bloque(ligne="referentiels_client")

    assert isinstance(autre.fin().erreur, IntegrityError)
    assert not Client.objects.get(pk=client_awa.pk).archive


@concurrence
def test_une_ligne_ajoutee_dans_une_autre_transaction_est_journalisee(
    gestionnaire, client_awa, magasin, riz, mil
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10")).commande
    assert journal_des_commandes() == []

    ajouter_ligne(gestionnaire, commande, article=mil.pk, quantite=D("4"))

    (entree,) = journal_des_commandes()
    assert (entree.table_suivie, entree.action, entree.auteur) == (
        "commandes_lignecommande",
        "creation",
        gestionnaire,
    )


@concurrence
def test_l_auteur_pose_par_le_service_ne_change_pas_celui_du_middleware(
    gestionnaire, commande, riz
):
    poser_auteur(gestionnaire.pk)  # comme le middleware, pour la session
    try:
        changer_quantite(gestionnaire, commande, article=riz.pk, quantite=D("11"))
        assert reglage("bayala.auteur_id") == str(gestionnaire.pk)
    finally:
        poser_auteur(None)  # hors requête : le service signe quand même, pour sa transaction
    changer_quantite(gestionnaire, commande, article=riz.pk, quantite=D("12"))
    assert reglage("bayala.auteur_id") == ""
    assert [e.auteur for e in journal_des_commandes()] == [gestionnaire, gestionnaire]


# Référence (M-17, ADR 0019, 0020)


def avec_reference(utilisateur, client, site, article, reference):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=site,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite=D("1"))],
        reference=reference,
    )


def figer(commande):
    Commande.objects.filter(pk=commande.pk).update(figee_le=timezone.now())
    return Commande.objects.get(pk=commande.pk)


def test_la_reference_se_saisit_a_la_creation_sans_ses_bords_et_sans_journal(
    gestionnaire, client_awa, magasin, riz
):
    creation = avec_reference(gestionnaire, client_awa, magasin, riz, "  FAC-2026-42 ")

    assert Commande.objects.get(pk=creation.commande.pk).reference == "FAC-2026-42"
    assert journal_des_commandes() == []


@pytest.mark.parametrize("vide", [None, "", "   "])
def test_une_reference_vide_a_la_creation_est_nulle(gestionnaire, client_awa, magasin, riz, vide):
    creation = avec_reference(gestionnaire, client_awa, magasin, riz, vide)

    assert Commande.objects.get(pk=creation.commande.pk).reference is None


def test_une_reference_trop_longue_ou_pas_du_texte_refuse_la_creation(
    gestionnaire, client_awa, magasin, riz
):
    with pytest.raises(RefusMetier, match="50 caractères"):
        avec_reference(gestionnaire, client_awa, magasin, riz, "A" * 51)
    with pytest.raises(RefusMetier, match="texte"):
        avec_reference(gestionnaire, client_awa, magasin, riz, 42)

    assert Commande.objects.count() == 0


def test_la_reference_se_change_tant_que_la_commande_n_est_pas_figee(
    gestionnaire, client_awa, magasin, riz
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10")).commande

    changer_reference(gestionnaire, commande, " BC-7 ")
    changer_reference(gestionnaire, commande, "BC-8")
    changer_reference(gestionnaire, commande, "")

    assert Commande.objects.get(pk=commande.pk).reference is None
    assert [(e.avant["reference"], e.apres["reference"]) for e in journal_des_commandes()] == [
        (None, "BC-7"),
        ("BC-7", "BC-8"),
        ("BC-8", None),
    ]
    assert {e.auteur_id for e in journal_des_commandes()} == {gestionnaire.pk}


def test_la_meme_reference_n_ecrit_rien(gestionnaire, client_awa, magasin, riz):
    commande = avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande

    changer_reference(gestionnaire, commande, " FAC-1 ")
    changer_reference(gestionnaire, commande.pk, "FAC-1")

    assert journal_des_commandes() == []


def test_le_superutilisateur_change_une_reference_figee_et_l_audit_garde_avant_et_apres(
    chef, gestionnaire, client_awa, magasin, riz
):
    commande = avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande
    commande = figer(commande)
    deja = len(journal_des_commandes())  # figee_le posée en SQL hors geste : une entrée

    changer_reference(chef, commande, "FAC-2")

    assert Commande.objects.get(pk=commande.pk).reference == "FAC-2"
    (entree,) = journal_des_commandes()[deja:]
    assert entree.action == "modification"
    assert (entree.avant["reference"], entree.apres["reference"]) == ("FAC-1", "FAC-2")
    assert entree.auteur_id == chef.pk
    assert entree.objet_id == commande.pk


def test_le_superutilisateur_peut_effacer_la_reference_d_une_commande_figee(
    chef, gestionnaire, client_awa, magasin, riz
):
    commande = figer(avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande)

    changer_reference(chef, commande, None)

    assert Commande.objects.get(pk=commande.pk).reference is None


def test_un_utilisateur_ordinaire_ne_change_pas_la_reference_d_une_commande_figee(
    gestionnaire, client_awa, magasin, riz
):
    commande = figer(avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande)
    deja = len(journal_des_commandes())

    with pytest.raises(RefusMetier, match="superutilisateur") as refus:
        changer_reference(gestionnaire, commande, "FAC-2")

    assert refus.value.details["droit"]  # l'API le rend en 403
    assert Commande.objects.get(pk=commande.pk).reference == "FAC-1"
    assert len(journal_des_commandes()) == deja


def test_un_superutilisateur_inactif_ne_change_rien(
    django_user_model, gestionnaire, client_awa, magasin, riz
):
    commande = figer(avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande)
    ancien = django_user_model.objects.create_superuser("ancien", password="essai-local")
    django_user_model.objects.filter(pk=ancien.pk).update(is_active=False)
    ancien = django_user_model.objects.get(pk=ancien.pk)

    with pytest.raises(RefusMetier):
        changer_reference(ancien, commande, "FAC-2")

    assert Commande.objects.get(pk=commande.pk).reference == "FAC-1"


def test_sans_le_droit_de_saisir_ou_hors_du_magasin_la_reference_ne_change_pas(
    django_user_model, gestionnaire, client_awa, magasin, riz
):
    commande = avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande
    sans_droit = django_user_model.objects.create_user("lecteur", password="essai-local")
    SiteAutorise.objects.create(utilisateur=sans_droit, site=magasin)
    ailleurs = django_user_model.objects.create_user("autre", password="essai-local")
    ailleurs.user_permissions.add(
        Permission.objects.get(content_type__app_label="commandes", codename="saisir_commande")
    )

    with pytest.raises(RefusMetier, match="droit") as refus:
        changer_reference(django_user_model.objects.get(pk=sans_droit.pk), commande, "X")
    assert refus.value.details["droit"]
    with pytest.raises(SiteNonAutorise):
        changer_reference(django_user_model.objects.get(pk=ailleurs.pk), commande, "X")

    assert Commande.objects.get(pk=commande.pk).reference == "FAC-1"


def test_une_reference_refusee_ou_une_commande_inconnue_ne_changent_rien(
    gestionnaire, client_awa, magasin, riz
):
    commande = avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande

    with pytest.raises(RefusMetier, match="50 caractères"):
        changer_reference(gestionnaire, commande, "A" * 51)
    with pytest.raises(RefusMetier, match="inconnue"):
        changer_reference(gestionnaire, 999999, "FAC-2")

    assert Commande.objects.get(pk=commande.pk).reference == "FAC-1"


def test_apres_le_figeage_la_base_refuse_toute_autre_colonne_meme_au_chef(
    chef, gestionnaire, client_awa, magasin, riz
):
    commande = figer(avec_reference(gestionnaire, client_awa, magasin, riz, "FAC-1").commande)

    changer_reference(chef, commande, "FAC-2")
    with pytest.raises(IntegrityError, match="figée"), transaction.atomic():
        Commande.objects.filter(pk=commande.pk).update(date_reelle=timezone.now())


# M-21 : le site de chaque ligne (ADR 0022)


def commander_sites(utilisateur, client, magasin, *lignes):
    """`lignes` en (article, quantité, site) ; un site `None` laisse le défaut (le magasin)."""
    return creer_commande(
        utilisateur,
        client=client,
        magasin=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(article=a.pk, quantite=D(q), site=None if s is None else s.pk)
            for a, q, s in lignes
        ],
    )


def test_un_article_sorti_de_deux_sites_fait_deux_lignes_chacune_avec_son_reste(
    gestionnaire, client_awa, magasin, depot, riz
):
    commande = commander_sites(
        gestionnaire, client_awa, magasin, (riz, "6", depot), (riz, "4", magasin)
    ).commande

    lignes = {x.site_id: x for x in commande.lignes.all()}
    assert set(lignes) == {depot.pk, magasin.pk}
    assert restes_a_livrer(commande) == {lignes[depot.pk].pk: D("6"), lignes[magasin.pk].pk: D("4")}
    assert restes_par_article(commande) == {riz.pk: D("10")}


def test_un_site_omis_vaut_le_magasin_de_la_commande(gestionnaire, client_awa, magasin, riz, mil):
    commande = commander_sites(
        gestionnaire, client_awa, magasin, (riz, "1", None), (mil, "1", None)
    ).commande

    assert set(commande.lignes.values_list("site_id", flat=True)) == {magasin.pk}


def test_le_meme_article_au_meme_site_deux_fois_est_refuse_avec_son_rang(
    gestionnaire, client_awa, magasin, depot, riz
):
    with pytest.raises(RefusMetier, match="une fois par site") as refus:
        commander_sites(
            gestionnaire,
            client_awa,
            magasin,
            (riz, "1", depot),
            (riz, "1", magasin),
            (riz, "2", depot),
        )

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["site_id"], x["article_id"]) for x in lignes] == [(3, depot.pk, riz.pk)]
    assert Commande.objects.count() == 0


def test_un_site_qui_n_est_ni_le_magasin_ni_l_un_de_ses_depots_est_refuse_ligne_par_ligne(
    gestionnaire, client_awa, magasin, depot, riz, mil
):
    autre = Site.objects.create(code="M2", nom="Magasin du port", nature=Site.Nature.MAGASIN)
    depot_ailleurs = Site.objects.create(
        code="D2", nom="Dépôt du port", nature=Site.Nature.DEPOT, magasin=autre
    )

    with pytest.raises(RefusMetier, match="2 lignes refusées") as refus:
        commander_sites(
            gestionnaire,
            client_awa,
            magasin,
            (riz, "1", autre),
            (riz, "1", depot),
            (mil, "1", depot_ailleurs),
        )

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["site_id"]) for x in lignes] == [(1, autre.pk), (3, depot_ailleurs.pk)]
    assert "Une ligne se prend au magasin de la commande" in lignes[0]["message"]
    assert Commande.objects.count() == 0 and LigneCommande.objects.count() == 0


def test_un_site_inconnu_mal_forme_ou_archive_est_refuse(
    gestionnaire, client_awa, magasin, riz, mil
):
    archive = Site.objects.create(
        code="D9", nom="Dépôt fermé", nature=Site.Nature.DEPOT, magasin=magasin, archive=True
    )

    def tenter(*lignes):
        with pytest.raises(RefusMetier) as refus:
            creer_commande(
                gestionnaire,
                client=client_awa,
                magasin=magasin,
                date_reelle=timezone.now(),
                cle=uuid.uuid4(),
                lignes=[LigneDemandee(article=a.pk, quantite="1", site=s) for a, s in lignes],
            )
        assert Commande.objects.count() == 0
        return {x["rang"]: x["message"] for x in refus.value.details["lignes"]}

    assert tenter((riz, "1")) == {1: "Site inconnu."}  # un id mal formé, lu avant la base
    messages = tenter((riz, 999999), (mil, archive.pk))  # lus sous le verrou, ensemble
    assert messages[1] == "Site inconnu." and "archiv" in messages[2]


def test_ajouter_une_ligne_a_un_depot_puis_au_meme_site_deux_fois(
    gestionnaire, client_awa, magasin, depot, riz
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10")).commande

    ligne = ajouter_ligne(gestionnaire, commande.pk, article=riz.pk, quantite="3", site=depot.pk)

    assert (ligne.site_id, ligne.quantite) == (depot.pk, D("3"))
    assert commande.lignes.count() == 2  # la ligne du magasin reste
    with pytest.raises(RefusMetier, match="déjà dans la commande à « D1"):
        ajouter_ligne(gestionnaire, commande.pk, article=riz.pk, quantite="1", site=depot.pk)
    with pytest.raises(RefusMetier, match="déjà dans la commande"):
        ajouter_ligne(gestionnaire, commande.pk, article=riz.pk, quantite="1")  # le magasin
    assert commande.lignes.count() == 2


def test_ajouter_une_ligne_a_un_site_d_un_autre_magasin_est_refuse(
    gestionnaire, client_awa, magasin, riz, mil
):
    autre = Site.objects.create(code="M2", nom="Magasin du port", nature=Site.Nature.MAGASIN)
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10")).commande

    with pytest.raises(RefusMetier, match="Une ligne se prend au magasin"):
        ajouter_ligne(gestionnaire, commande.pk, article=mil.pk, quantite="1", site=autre.pk)
    assert commande.lignes.count() == 1


def test_changer_la_quantite_ou_retirer_une_ligne_se_fait_par_article_et_site(
    gestionnaire, client_awa, magasin, depot, riz
):
    commande = commander_sites(
        gestionnaire, client_awa, magasin, (riz, "6", depot), (riz, "4", magasin)
    ).commande

    with pytest.raises(RefusMetier, match="plusieurs lignes"):  # jamais deviné
        changer_quantite(gestionnaire, commande.pk, article=riz.pk, quantite="9")
    with pytest.raises(RefusMetier, match="plusieurs lignes"):
        retirer_ligne(gestionnaire, commande.pk, article=riz.pk)

    changer_quantite(gestionnaire, commande.pk, article=riz.pk, quantite="9", site=depot.pk)
    assert commande.lignes.get(site=depot).quantite == D("9")
    assert commande.lignes.get(site=magasin).quantite == D("4")

    retirer_ligne(gestionnaire, commande.pk, article=riz.pk, site=magasin.pk)
    ligne = commande.lignes.get()  # seule reste celle du dépôt : l'article suffit
    assert ligne.site_id == depot.pk
    changer_quantite(gestionnaire, commande.pk, article=riz.pk, quantite="2")
    assert commande.lignes.get().quantite == D("2")
    with pytest.raises(RefusMetier, match="à ce site"):
        changer_quantite(gestionnaire, commande.pk, article=riz.pk, quantite="1", site=magasin.pk)


def test_changer_le_site_d_une_ligne_avant_la_premiere_livraison(
    gestionnaire, client_awa, magasin, depot, riz, mil
):
    commande = commander_sites(
        gestionnaire, client_awa, magasin, (riz, "6", magasin), (mil, "1", magasin)
    ).commande

    ligne = changer_site(gestionnaire, commande.pk, article=riz.pk, site=magasin.pk, vers=depot.pk)

    assert ligne.site_id == depot.pk and commande.lignes.get(article=riz).site_id == depot.pk
    assert commande.lignes.get(article=mil).site_id == magasin.pk
    avant = JournalAudit.objects.count()
    changer_site(gestionnaire, commande.pk, article=riz.pk, vers=depot.pk)  # même site
    assert JournalAudit.objects.count() == avant  # rien n'est écrit
    modification = [x for x in journal_des_commandes() if x.action == "modification"][-1]
    assert (modification.avant["site_id"], modification.apres["site_id"]) == (magasin.pk, depot.pk)

    ajouter_ligne(gestionnaire, commande.pk, article=riz.pk, quantite="1")  # le magasin
    with pytest.raises(RefusMetier, match="déjà dans la commande"):
        changer_site(gestionnaire, commande.pk, article=riz.pk, site=depot.pk, vers=magasin.pk)


def test_le_site_d_une_ligne_ne_change_plus_une_commande_figee(
    gestionnaire, client_awa, magasin, depot, riz
):
    commande = commander(gestionnaire, client_awa, magasin, (riz, "6")).commande
    with connection.cursor() as curseur:
        curseur.execute(
            "UPDATE commandes_commande SET figee_le = now() WHERE id = %s", [commande.pk]
        )

    with pytest.raises(RefusMetier, match="figée"):
        changer_site(gestionnaire, commande.pk, article=riz.pk, vers=depot.pk)
    assert commande.lignes.get().site_id == magasin.pk


def test_changer_le_site_sans_le_droit_est_refuse(
    gestionnaire, client_awa, magasin, depot, riz, django_user_model
):
    sans_droit = django_user_model.objects.create_user("sans", password="essai-local")
    SiteAutorise.objects.create(utilisateur=sans_droit, site=magasin)
    commande = commander(gestionnaire, client_awa, magasin, (riz, "6")).commande

    with pytest.raises(RefusMetier) as refus:
        changer_site(sans_droit, commande.pk, article=riz.pk, vers=depot.pk)
    assert refus.value.details["droit"] == "commandes.saisir_commande"
    assert commande.lignes.get().site_id == magasin.pk
