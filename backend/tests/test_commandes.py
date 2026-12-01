"""M-6 : règles des commandes tenues par la base, même en SQL (ADR 0005, 0008 ; B3, B9, T80).

Le service est dans `test_commandes_service.py`. Ici, on écrit en SQL brut ou
par l'ORM, sans le service, pour montrer que la base refuse d'elle-même.
"""

import io
import uuid
from decimal import Decimal as D

import pytest
from django.core.management import call_command
from django.db import DataError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone
from unites import unite

from audit.models import JournalAudit
from commandes.models import Commande, LigneCommande
from comptes.models import Utilisateur
from referentiels.models import Article, Client, Site

pytestmark = pytest.mark.django_db


@pytest.fixture
def magasin():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)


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
        LigneCommande.objects.create(
            commande=commande, article=article, site=magasin, quantite=quantite
        )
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


# Référence (M-17, ADR 0019)


def test_seules_soldee_le_et_reference_changent_sur_une_commande_figee(figee):
    sql("UPDATE commandes_commande SET reference = 'FAC-42' WHERE id = %s", figee.pk)
    sql("UPDATE commandes_commande SET reference = 'FAC-43' WHERE id = %s", figee.pk)
    sql("UPDATE commandes_commande SET reference = NULL WHERE id = %s", figee.pk)

    assert Commande.objects.get(pk=figee.pk).reference is None


def test_toute_autre_colonne_d_une_commande_figee_reste_refusee_meme_avec_la_reference(
    figee, auteur
):
    autre = Site.objects.create(code="M2", nom="Autre magasin", nature=Site.Nature.MAGASIN)
    for colonne, valeur in [
        ("magasin_id", autre.pk),
        ("auteur_id", auteur.pk + 1000),
        ("date_reelle", "'2026-01-01 00:00:00+00'"),
        ("figee_le", "NULL"),
        ("cle", "gen_random_uuid()"),
    ]:
        refuse(f"UPDATE commandes_commande SET {colonne} = {valeur} WHERE id = %s", figee.pk)
    # une colonne permise et une refusée dans le même UPDATE : refusé en entier
    refuse(
        "UPDATE commandes_commande SET reference = 'FAC-1', magasin_id = %s WHERE id = %s",
        autre.pk,
        figee.pk,
    )

    assert Commande.objects.get(pk=figee.pk).reference is None


@pytest.mark.parametrize("figer", [False, True])
def test_la_base_refuse_une_reference_vide(client_awa, magasin, auteur, riz, figer):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    if figer:
        sql("UPDATE commandes_commande SET figee_le = now() WHERE id = %s", commande.pk)

    refuse(
        "UPDATE commandes_commande SET reference = '' WHERE id = %s",
        commande.pk,
        motif="commandes_commande_reference_non_vide",
    )
    refuse(
        """INSERT INTO commandes_commande (client_id, magasin_id, auteur_id, date_reelle,
                                          reference, cle)
           VALUES (%s, %s, %s, now(), '', gen_random_uuid())""",
        client_awa.pk,
        magasin.pk,
        auteur.pk,
        motif="commandes_commande_reference_non_vide",
    )


def test_la_base_refuse_une_reference_de_plus_de_cinquante_caracteres(
    client_awa, magasin, auteur, riz
):
    commande = creer(client_awa, magasin, auteur, (riz, 10))

    with pytest.raises(DataError), transaction.atomic():
        sql("UPDATE commandes_commande SET reference = %s WHERE id = %s", "A" * 51, commande.pk)
    sql("UPDATE commandes_commande SET reference = %s WHERE id = %s", "A" * 50, commande.pk)


def test_la_reference_n_est_pas_unique(client_awa, magasin, auteur, riz):
    une = creer(client_awa, magasin, auteur, (riz, 10))
    deux = creer(client_awa, magasin, auteur, (riz, 5))

    sql("UPDATE commandes_commande SET reference = 'FAC-7' WHERE id IN (%s, %s)", une.pk, deux.pk)

    assert Commande.objects.filter(reference="FAC-7").count() == 2


def test_la_reference_est_indexee():
    with connection.cursor() as curseur:
        curseur.execute(
            "SELECT indexdef FROM pg_indexes "
            "WHERE tablename = 'commandes_commande' AND indexname = 'cmd_reference'"
        )
        (definition,) = curseur.fetchone()
    assert "(reference)" in definition


# Date de saisie tenue par la base (M-13 ; H58, ADR 0010, T170)

AUTREFOIS = "2026-01-15 08:00:00+00"


def inserer(client, magasin, auteur_id, *, date_saisie=AUTREFOIS):
    """Commande en SQL brut, avec une date de saisie explicite ; rend sa date relue."""
    with connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO commandes_commande"
            " (client_id, magasin_id, auteur_id, date_reelle, date_saisie, cle)"
            " VALUES (%s, %s, %s, now(), %s, gen_random_uuid()) RETURNING date_saisie",
            (client.pk, magasin.pk, auteur_id, date_saisie),
        )
        return curseur.fetchone()[0]


def test_la_date_de_saisie_d_un_auteur_ordinaire_est_remplacee_par_la_base(
    client_awa, magasin, auteur
):
    avant = timezone.now()

    assert inserer(client_awa, magasin, auteur.pk) >= avant - timezone.timedelta(seconds=5)


def test_la_date_de_saisie_d_un_superutilisateur_est_gardee(django_user_model, client_awa, magasin):
    chef = django_user_model.objects.create_superuser("chef", password="essai-local")

    assert inserer(client_awa, magasin, chef.pk).isoformat() == "2026-01-15T08:00:00+00:00"


def test_un_auteur_redevenu_ordinaire_n_impose_plus_sa_date(client_awa, magasin, auteur):
    auteur.is_superuser = True
    auteur.save()
    assert inserer(client_awa, magasin, auteur.pk).year == 2026
    auteur.is_superuser = False
    auteur.save()

    assert inserer(client_awa, magasin, auteur.pk) > timezone.now() - timezone.timedelta(minutes=1)


def test_un_auteur_introuvable_n_impose_pas_sa_date(client_awa, magasin):
    with transaction.atomic():
        sql("SET CONSTRAINTS ALL DEFERRED")  # la clé étrangère de l'auteur se juge au COMMIT
        recue = inserer(client_awa, magasin, 999999)
        transaction.set_rollback(True)

    assert recue > timezone.now() - timezone.timedelta(minutes=1)


# Aucune commande ne s'efface, figée ou non (M-13)


def test_une_commande_non_figee_ne_s_efface_pas(client_awa, magasin, auteur, riz, mil):
    commande = creer(client_awa, magasin, auteur, (riz, 10), (mil, 2))
    sql(
        "DELETE FROM commandes_lignecommande WHERE commande_id = %s AND article_id = %s",
        commande.pk,
        mil.pk,
    )  # retirer une ligne avant livraison reste permis

    refuse("DELETE FROM commandes_commande WHERE id = %s", commande.pk, motif="ne s'efface pas")
    with pytest.raises(IntegrityError, match="ne s'efface pas"), transaction.atomic():
        commande.lignes.all().delete()
        Commande.objects.filter(pk=commande.pk).delete()
    assert Commande.objects.filter(pk=commande.pk).exists()
    assert list(commande.lignes.values_list("article", flat=True)) == [riz.pk]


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
        "INSERT INTO commandes_lignecommande (commande_id, article_id, site_id, quantite)"
        " VALUES (%s, %s, %s, %s)"
    )
    refuse(insertion, commande.pk, riz.pk, magasin.pk, 1, motif="article_site_une_fois")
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


# Site de chaque ligne (M-21, ADR 0022)


@pytest.fixture
def depot(magasin):
    return Site.objects.create(
        code="D1", nom="Dépôt du port", nature=Site.Nature.DEPOT, magasin=magasin
    )


@pytest.fixture
def autre_magasin():
    return Site.objects.create(code="M2", nom="Magasin du port", nature=Site.Nature.MAGASIN)


@pytest.fixture
def depot_de_l_autre(autre_magasin):
    return Site.objects.create(
        code="D2", nom="Dépôt de l'autre", nature=Site.Nature.DEPOT, magasin=autre_magasin
    )


INSERTION = (
    "INSERT INTO commandes_lignecommande (commande_id, article_id, site_id, quantite)"
    " VALUES (%s, %s, %s, %s)"
)


def test_un_article_sur_deux_sites_fait_deux_lignes_mais_pas_deux_au_meme_site(
    client_awa, magasin, depot, auteur, riz
):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    sql(INSERTION, commande.pk, riz.pk, depot.pk, 4)  # un autre site : une seconde ligne
    assert commande.lignes.count() == 2
    refuse(INSERTION, commande.pk, riz.pk, depot.pk, 1, motif="article_site_une_fois")
    refuse(INSERTION, commande.pk, riz.pk, magasin.pk, 1, motif="article_site_une_fois")


def test_la_base_refuse_un_site_qui_n_est_ni_le_magasin_ni_l_un_de_ses_depots(
    client_awa, magasin, depot, autre_magasin, depot_de_l_autre, auteur, riz, mil
):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    for ligne_site in (autre_magasin, depot_de_l_autre):
        refuse(INSERTION, commande.pk, mil.pk, ligne_site.pk, 1, motif="se prend au magasin")
        refuse(
            "UPDATE commandes_lignecommande SET site_id = %s WHERE commande_id = %s",
            ligne_site.pk,
            commande.pk,
            motif="se prend au magasin",
        )
    sql(INSERTION, commande.pk, mil.pk, depot.pk, 1)  # un dépôt du magasin : permis
    sql("UPDATE commandes_lignecommande SET site_id = %s WHERE article_id = %s", depot.pk, riz.pk)
    assert set(commande.lignes.values_list("site_id", flat=True)) == {depot.pk}


def test_la_base_refuse_une_ligne_sans_site(client_awa, magasin, auteur, riz, mil):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    with pytest.raises(IntegrityError, match="ADR 0022"), transaction.atomic():
        sql(
            "INSERT INTO commandes_lignecommande (commande_id, article_id, quantite)"
            " VALUES (%s, %s, 1)",
            commande.pk,
            mil.pk,
        )


def test_le_site_d_une_ligne_d_une_commande_figee_ne_change_pas(figee, depot, magasin, riz):
    refuse(
        "UPDATE commandes_lignecommande SET site_id = %s WHERE commande_id = %s",
        depot.pk,
        figee.pk,
    )
    refuse(INSERTION, figee.pk, riz.pk, depot.pk, 1)  # ni une ligne de plus
    assert set(figee.lignes.values_list("site_id", flat=True)) == {magasin.pk}


def test_le_site_d_une_ligne_non_figee_change_et_passe_au_journal(
    client_awa, magasin, depot, auteur, riz
):
    commande = creer(client_awa, magasin, auteur, (riz, 10))
    sql(
        "UPDATE commandes_lignecommande SET site_id = %s WHERE commande_id = %s",
        depot.pk,
        commande.pk,
    )
    modification = [x for x in journal() if x.action == "modification"][-1]
    assert modification.table_suivie == "commandes_lignecommande"
    assert modification.avant["site_id"] == magasin.pk
    assert modification.apres["site_id"] == depot.pk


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
    "commandes_commande": {
        "t_commandes_commande_figee",
        "t_commandes_commande_audit",
        "t_commandes_commande_date_saisie",  # M-13 (H58)
        "t_commandes_commande_sans_suppression",  # M-13
    },
    "commandes_lignecommande": {
        "t_commandes_lignecommande_figee",
        "t_commandes_lignecommande_audit",
        "t_commandes_lignecommande_site",  # M-21 : le magasin ou ses dépôts (ADR 0022)
    },
    "commandes_livraison": {
        "t_commandes_livraison_insertion_seule",  # M-7 (ADR 0003)
        "t_commandes_livraison_site",  # M-15 : le magasin ou ses dépôts (ADR 0015)
    },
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


# Migration 0008 : les lignes d'avant prennent le magasin de leur commande (M-21)


@pytest.mark.django_db(transaction=True)
def test_la_migration_donne_aux_lignes_d_avant_le_magasin_de_leur_commande():
    """Une commande figée et une commande ouverte, avec leurs lignes, écrites à l'état de
    `0007` (sans site) : après `0008`, chaque ligne est au magasin de sa commande, les
    soldes n'ont pas d'écart, et la commande figée refuse encore le changement d'un site."""
    avant = [("commandes", "0007_reference")]
    apres = MigrationExecutor(connection).loader.graph.leaf_nodes()
    executor = MigrationExecutor(connection)
    try:
        executor.migrate(avant)  # `lignecommande.site_id` n'existe plus : retour à l'état d'avant
        with connection.cursor() as curseur:
            assert "site_id" not in {
                c.name
                for c in connection.introspection.get_table_description(
                    curseur, "commandes_lignecommande"
                )
            }
        # Les autres tables sont à leur état courant (seule `commandes` est revenue en
        # arrière) : leurs modèles servent, les commandes et leurs lignes s'écrivent en SQL.
        auteur = Utilisateur.objects.create(username="avant")
        m1 = Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)
        m2 = Site.objects.create(code="M2", nom="Magasin du port", nature=Site.Nature.MAGASIN)
        riz = Article.objects.create(code="RIZ50", nom="Riz", unite_id=unite("sac"))
        mil = Article.objects.create(code="MIL", nom="Mil", unite_id=unite("sac"))
        awa = Client.objects.create(nom="Awa Traoré")

        def commande_avant(magasin):
            with connection.cursor() as curseur:
                curseur.execute(
                    "INSERT INTO commandes_commande (client_id, magasin_id, auteur_id,"
                    " date_reelle, cle) VALUES (%s, %s, %s, now(), %s) RETURNING id",
                    [awa.pk, magasin.pk, auteur.pk, uuid.uuid4()],
                )
                return curseur.fetchone()[0]

        def ligne_avant(commande_id, article, quantite):
            sql(
                "INSERT INTO commandes_lignecommande (commande_id, article_id, quantite)"
                " VALUES (%s, %s, %s)",
                commande_id,
                article.pk,
                quantite,
            )

        figee_id = commande_avant(m1)
        ouverte_id = commande_avant(m2)
        ligne_avant(figee_id, riz, 10)
        ligne_avant(figee_id, mil, 4)
        ligne_avant(ouverte_id, riz, 2)
        sql("UPDATE commandes_commande SET figee_le = now() WHERE id = %s", figee_id)

        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(apres)

        sites = sorted(
            LigneCommande.objects.values_list("commande__magasin__code", "site__code", "quantite")
        )
        assert sites == [("M1", "M1", D("4")), ("M1", "M1", D("10")), ("M2", "M2", D("2"))]
        assert all(m == s for m, s, _ in sites)
        call_command("verifier_soldes", stdout=io.StringIO())  # sans écart
        # La fonction du déclencheur est revenue telle qu'en `0001` : la commande figée ne
        # laisse plus rien changer à ses lignes, ni le site, ni la quantité.
        depot = Site.objects.create(
            code="D1", nom="Dépôt de Kalaban", nature=Site.Nature.DEPOT, magasin=m1
        )
        with pytest.raises(IntegrityError, match="figée"), transaction.atomic():
            LigneCommande.objects.filter(commande_id=figee_id).update(site=depot)
        # La commande ouverte, elle, peut encore déplacer sa ligne vers un dépôt de son magasin.
        depot_du_port = Site.objects.create(
            code="D2", nom="Dépôt du port", nature=Site.Nature.DEPOT, magasin=m2
        )
        LigneCommande.objects.filter(commande_id=ouverte_id).update(site=depot_du_port)
        assert LigneCommande.objects.get(commande_id=ouverte_id).site_id == depot_du_port.pk
    finally:
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(apres)
