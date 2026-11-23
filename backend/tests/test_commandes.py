"""M-6 : règles des commandes tenues par la base, même en SQL (ADR 0005, 0008 ; B3, B9, T80).

Le service est dans `test_commandes_service.py`. Ici, on écrit en SQL brut ou
par l'ORM, sans le service, pour montrer que la base refuse d'elle-même.
"""

import uuid

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from audit.models import JournalAudit
from commandes.models import Commande, LigneCommande
from referentiels.models import Article, Client, Site

pytestmark = pytest.mark.django_db


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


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
def auteur(django_user_model):
    return django_user_model.objects.create_user("moussa", password="essai-local")


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


def creer(client, magasin, auteur, *lignes):
    """Commande et lignes par l'ORM, sans le service : (article, quantité)."""
    commande = Commande.objects.create(
        client=client, magasin=magasin, auteur=auteur, date_reelle=timezone.now(), cle=uuid.uuid4()
    )
    for article, quantite in lignes:
        LigneCommande.objects.create(commande=commande, article=article, quantite=quantite)
    return commande


def refuse(requete, *parametres, motif="figée"):
    with pytest.raises(IntegrityError, match=motif), transaction.atomic():
        sql(requete, *parametres)


def journal():
    return list(JournalAudit.objects.filter(table_suivie__startswith="commandes_").order_by("id"))


# Commande figée (B9, ADR 0008)


@pytest.fixture
def figee(client_awa, magasin, auteur, riz):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    sql("UPDATE commandes_commande SET figee_le = now() WHERE id = %s", commande.pk)
    return commande


def test_une_commande_figee_ne_se_modifie_plus_en_sql(figee, auteur):
    refuse(
        "UPDATE commandes_commande SET date_reelle = now() - interval '1 hour' WHERE id = %s",
        figee.pk,
    )
    refuse("UPDATE commandes_commande SET figee_le = NULL WHERE id = %s", figee.pk)
    refuse("UPDATE commandes_commande SET cle = gen_random_uuid() WHERE id = %s", figee.pk)
    refuse("DELETE FROM commandes_commande WHERE id = %s", figee.pk)


def test_les_lignes_d_une_commande_figee_ne_changent_plus_en_sql(figee, mil):
    ligne = figee.lignes.get()
    refuse("UPDATE commandes_lignecommande SET quantite = 3 WHERE id = %s", ligne.pk)
    refuse("DELETE FROM commandes_lignecommande WHERE id = %s", ligne.pk)
    refuse(
        "INSERT INTO commandes_lignecommande (commande_id, article_id, quantite)"
        " VALUES (%s, %s, 1)",
        figee.pk,
        mil.pk,
    )


def test_une_ligne_ne_se_deplace_ni_vers_ni_depuis_une_commande_figee(
    figee, client_awa, magasin, auteur, mil
):
    ouverte = creer(client_awa, magasin, auteur, (mil, 2))
    refuse(
        "UPDATE commandes_lignecommande SET commande_id = %s WHERE id = %s",
        figee.pk,
        ouverte.lignes.get().pk,
    )
    refuse(
        "UPDATE commandes_lignecommande SET commande_id = %s WHERE id = %s",
        ouverte.pk,
        figee.lignes.get().pk,
    )


def test_seule_soldee_le_change_sur_une_commande_figee(figee):
    sql("UPDATE commandes_commande SET soldee_le = now() WHERE id = %s", figee.pk)
    sql("UPDATE commandes_commande SET soldee_le = NULL WHERE id = %s", figee.pk)  # reprise (B12)

    assert Commande.objects.get(pk=figee.pk).soldee_le is None


def test_une_commande_non_figee_se_modifie(client_awa, magasin, auteur, riz):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    sql("UPDATE commandes_lignecommande SET quantite = 4 WHERE commande_id = %s", commande.pk)

    assert commande.lignes.get().quantite == 4


# Contraintes (H15, H36, ADR 0007)


def test_la_base_refuse_un_article_en_double_une_quantite_nulle_et_une_cle_repetee(
    client_awa, magasin, auteur, riz
):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    insertion = (
        "INSERT INTO commandes_lignecommande (commande_id, article_id, quantite)"
        " VALUES (%s, %s, %s)"
    )
    refuse(insertion, commande.pk, riz.pk, 1, motif="article_une_fois")
    refuse(
        "UPDATE commandes_lignecommande SET quantite = 0 WHERE commande_id = %s",
        commande.pk,
        motif="quantite_positive",
    )
    with pytest.raises(IntegrityError, match="cle_unique"), transaction.atomic():
        Commande.objects.create(
            client=client_awa,
            magasin=magasin,
            auteur=auteur,
            date_reelle=timezone.now(),
            cle=commande.cle,
        )


# Archivage d'un client (B3, T83)


def test_un_client_qui_a_une_commande_non_soldee_ne_s_archive_pas_en_sql(
    client_awa, magasin, auteur, riz
):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    refuse(
        "UPDATE referentiels_client SET archive = true WHERE id = %s",
        client_awa.pk,
        motif="non soldée",
    )

    sql("UPDATE commandes_commande SET soldee_le = now() WHERE id = %s", commande.pk)
    sql("UPDATE referentiels_client SET archive = true WHERE id = %s", client_awa.pk)
    assert Client.objects.get(pk=client_awa.pk).archive


def test_un_client_sans_commande_s_archive_et_ses_autres_champs_changent(
    client_awa, magasin, auteur, riz
):
    creer(client_awa, magasin, auteur, (riz, 10))
    sql("UPDATE referentiels_client SET quartier = 'Badalabougou' WHERE id = %s", client_awa.pk)

    autre = Client.objects.create(nom="Issa Coulibaly")
    sql("UPDATE referentiels_client SET archive = true WHERE id = %s", autre.pk)
    assert Client.objects.get(pk=autre.pk).archive


# Journal d'audit (ADR 0005, H6, T80)


def test_creation_et_premieres_lignes_en_sql_ne_vont_pas_au_journal_la_suite_si(
    client_awa, magasin, auteur, riz, mil
):
    with transaction.atomic():
        commande = creer(client_awa, magasin, auteur, (riz, 10), (mil, 2))
    assert journal() == []

    sql("UPDATE commandes_lignecommande SET quantite = 12 WHERE article_id = %s", riz.pk)
    sql("UPDATE commandes_commande SET date_reelle = now() WHERE id = %s", commande.pk)

    assert [(e.table_suivie, e.action) for e in journal()] == [
        ("commandes_lignecommande", "modification"),
        ("commandes_commande", "modification"),
    ]


def test_soldee_le_seule_n_ecrit_rien_mais_figee_le_va_au_journal(client_awa, magasin, auteur, riz):
    commande = creer(client_awa, magasin, auteur, (riz, 10))

    sql("UPDATE commandes_commande SET soldee_le = now() WHERE id = %s", commande.pk)
    assert journal() == []

    sql("UPDATE commandes_commande SET figee_le = now() WHERE id = %s", commande.pk)
    (entree,) = journal()
    assert entree.avant["figee_le"] is None and entree.apres["figee_le"] is not None


def test_les_masques_de_s4_sont_gardes(auteur):
    """`password` hors des instantanés, `last_login` seul n'écrit rien (T60, T64)."""
    sql("UPDATE comptes_utilisateur SET last_login = now() WHERE id = %s", auteur.pk)
    assert not JournalAudit.objects.filter(
        table_suivie="comptes_utilisateur", action="modification"
    ).exists()

    sql("UPDATE comptes_utilisateur SET first_name = 'Moussa' WHERE id = %s", auteur.pk)
    entree = JournalAudit.objects.get(table_suivie="comptes_utilisateur", action="modification")
    assert "password" not in entree.avant and "password" not in entree.apres


# Inventaire des déclencheurs (« un oubli ne se verrait pas »)

DECLENCHEURS_ATTENDUS = {
    "commandes_commande": {"t_commandes_commande_figee", "t_commandes_commande_audit"},
    "commandes_lignecommande": {
        "t_commandes_lignecommande_figee",
        "t_commandes_lignecommande_audit",
    },
    "commandes_livraison": {"t_commandes_livraison_insertion_seule"},  # M-7 (ADR 0003)
    "commandes_lignelivraison": {"t_commandes_lignelivraison_insertion_seule"},
    "commandes_annulation": {"t_commandes_annulation_insertion_seule"},  # M-8 (ADR 0003)
    "commandes_ligneannulation": {"t_commandes_ligneannulation_insertion_seule"},
    "commandes_retour": {"t_commandes_retour_insertion_seule"},  # M-9 (ADR 0003)
    "commandes_ligneretour": {"t_commandes_ligneretour_insertion_seule"},
}


def test_les_declencheurs_des_commandes_sont_ceux_attendus():
    with connection.cursor() as curseur:
        curseur.execute(
            """
            SELECT c.relname, t.tgname
            FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
            WHERE NOT t.tgisinternal AND c.relname LIKE 'commandes\\_%%'
            """
        )
        presents = {table: set() for table in DECLENCHEURS_ATTENDUS}
        for table, nom in curseur.fetchall():
            presents.setdefault(table, set()).add(nom)

    assert presents == DECLENCHEURS_ATTENDUS
