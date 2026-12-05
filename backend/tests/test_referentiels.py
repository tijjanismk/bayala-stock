"""S-2 : sites, articles, clients ; les règles tenues par la base (B2, T36 à T39, T45 à T47)."""

import pytest
from django.db import IntegrityError, connection, transaction

from referentiels.models import Article, Client, Site, Unite

pytestmark = pytest.mark.django_db


def magasin(code="M1", nom="Magasin du marché"):
    return Site.objects.create(code=code, nom=nom, nature=Site.Nature.MAGASIN)


def depot(parent, code="D1", nom="Dépôt de Kalaban"):
    return Site.objects.create(code=code, nom=nom, nature=Site.Nature.DEPOT, magasin=parent)


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


# Rattachement d'un site (H1, B2)


def test_un_depot_rattache_a_un_magasin_est_accepte():
    m = magasin()
    d = depot(m)

    assert list(m.depots.all()) == [d]


def test_un_depot_sans_magasin_est_refuse_par_la_base():
    with pytest.raises(IntegrityError), transaction.atomic():
        Site.objects.create(code="D1", nom="Dépôt", nature=Site.Nature.DEPOT)


def test_un_magasin_avec_un_parent_est_refuse_par_la_base():
    m = magasin()
    with pytest.raises(IntegrityError), transaction.atomic():
        Site.objects.create(code="M2", nom="Autre", nature=Site.Nature.MAGASIN, magasin=m)


def test_un_depot_rattache_a_un_depot_est_refuse_par_la_base():
    d = depot(magasin())
    with pytest.raises(IntegrityError, match="pas à un entrepôt"), transaction.atomic():
        depot(d, code="D2", nom="Dépôt second")


def test_rattacher_un_depot_existant_a_un_depot_est_refuse_meme_en_sql_brut():
    m = magasin()
    d1 = depot(m)
    d2 = depot(m, code="D2", nom="Dépôt second")
    with pytest.raises(IntegrityError, match="pas à un entrepôt"), transaction.atomic():
        sql("UPDATE referentiels_site SET magasin_id = %s WHERE id = %s", d1.id, d2.id)


def test_un_parent_inexistant_a_son_propre_message():
    with pytest.raises(IntegrityError, match="n'existe pas"), transaction.atomic():
        sql(
            "INSERT INTO referentiels_site (code, nom, nature, magasin_id)"
            " VALUES ('D9', 'Dépôt perdu', 'depot', 999999)"
        )


def test_une_nature_inconnue_est_refusee_par_la_base():
    with pytest.raises(IntegrityError), transaction.atomic():
        Site.objects.create(code="X1", nom="Autre", nature="entrepot")


# Nature et code immuables (B2, T24)


def test_changer_la_nature_d_un_site_est_refuse_par_la_base():
    m = magasin()
    autre = magasin(code="M2", nom="Magasin du fleuve")
    d = depot(m)
    d.nature = Site.Nature.MAGASIN
    d.magasin = None
    with pytest.raises(IntegrityError, match="nature"), transaction.atomic():
        d.save()
    with pytest.raises(IntegrityError, match="nature"), transaction.atomic():
        sql(
            "UPDATE referentiels_site SET nature = 'depot', magasin_id = %s WHERE id = %s",
            m.id,
            autre.id,
        )


def test_modifier_le_code_d_un_site_est_refuse_meme_en_sql_brut():
    m = magasin()
    m.code = "M9"
    with pytest.raises(IntegrityError, match="code"), transaction.atomic():
        m.save()
    with pytest.raises(IntegrityError, match="code"), transaction.atomic():
        sql("UPDATE referentiels_site SET code = 'M9' WHERE id = %s", m.id)


def test_modifier_le_code_d_un_article_est_refuse_meme_en_sql_brut():
    a = Article.objects.create(code="RIZ25", nom="Riz 25 kg")
    a.code = "RIZ50"
    with pytest.raises(IntegrityError, match="code"), transaction.atomic():
        a.save()
    with pytest.raises(IntegrityError, match="code"), transaction.atomic():
        sql("UPDATE referentiels_article SET code = 'RIZ50' WHERE id = %s", a.id)


def test_renommer_archiver_et_rerattacher_restent_permis():
    m1 = magasin()
    m2 = magasin(code="M2", nom="Magasin du fleuve")
    d = depot(m1)
    # M1 garde un entrepôt : le dernier ne s'archive pas ni ne change de magasin (ADR 0023)
    Site.objects.create(code="D9", nom="Dépôt de réserve", nature="depot", magasin=m1)
    d.nom = "Dépôt de Sébénikoro"
    d.magasin = m2
    d.archive = True
    d.save()
    a = Article.objects.create(code="RIZ25", nom="Riz 25 kg")
    a.nom = "Riz parfumé 25 kg"
    a.save()

    d.refresh_from_db()
    a.refresh_from_db()
    assert (d.nom, d.magasin, d.archive) == ("Dépôt de Sébénikoro", m2, True)
    assert a.nom == "Riz parfumé 25 kg"


# Ni suppression ni changement d'identifiant (T46, décision du porteur)


@pytest.mark.parametrize(
    "table", ["referentiels_site", "referentiels_article", "referentiels_client"]
)
def test_supprimer_un_referentiel_est_refuse_meme_en_sql_brut(table):
    m = magasin()
    a = Article.objects.create(code="RIZ25", nom="Riz 25 kg")
    c = Client.objects.create(nom="Awa Traoré")
    ident = {"referentiels_site": m.id, "referentiels_article": a.id, "referentiels_client": c.id}

    with pytest.raises(IntegrityError, match="on l'archive"), transaction.atomic():
        sql(f"DELETE FROM {table} WHERE id = %s", ident[table])


@pytest.mark.parametrize(
    "creer",
    [
        magasin,
        lambda: Article.objects.create(code="RIZ25", nom="Riz 25 kg"),
        lambda: Client.objects.create(nom="Awa Traoré"),
    ],
    ids=["site", "article", "client"],
)
def test_supprimer_un_referentiel_par_l_orm_est_refuse(creer):
    objet = creer()

    with pytest.raises(IntegrityError, match="on l'archive"), transaction.atomic():
        objet.delete()
    assert type(objet).objects.filter(id=objet.id).exists()


@pytest.mark.parametrize(
    "table", ["referentiels_site", "referentiels_article", "referentiels_client"]
)
def test_changer_l_identifiant_d_un_referentiel_est_refuse(table):
    m = magasin()
    a = Article.objects.create(code="RIZ25", nom="Riz 25 kg")
    c = Client.objects.create(nom="Awa Traoré")
    ident = {"referentiels_site": m.id, "referentiels_article": a.id, "referentiels_client": c.id}

    with pytest.raises(IntegrityError, match="identifiant"), transaction.atomic():
        sql("SET CONSTRAINTS ALL IMMEDIATE")
        sql(f"UPDATE {table} SET id = id + 1000 WHERE id = %s", ident[table])


def test_un_depot_ne_passe_pas_sous_un_depot_par_echange_d_identifiants():
    # Le trou relevé à la relecture : le dépôt D1 garde magasin_id = m.id,
    # puis le magasin m est remplacé, sous le même id, par un dépôt.
    m = magasin()
    d = depot(m)
    with pytest.raises(IntegrityError), transaction.atomic():
        sql("SET CONSTRAINTS ALL DEFERRED")
        sql("DELETE FROM referentiels_site WHERE id = %s", m.id)
        sql(
            "INSERT INTO referentiels_site (id, code, nom, nature, magasin_id)"
            " VALUES (%s, 'X1', 'Faux magasin', 'depot', %s)",
            m.id,
            d.id,
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        sql("UPDATE referentiels_site SET id = id + 1000 WHERE id = %s", m.id)
        sql(
            "INSERT INTO referentiels_site (id, code, nom, nature, magasin_id)"
            " VALUES (%s, 'X1', 'Faux magasin', 'depot', %s)",
            m.id,
            d.id,
        )
    d.refresh_from_db()
    assert d.magasin.nature == Site.Nature.MAGASIN


def test_un_article_insere_en_sql_brut_prend_les_valeurs_par_defaut_de_la_base():
    sql("INSERT INTO referentiels_article (code, nom) VALUES ('X', 'Y')")
    sql("INSERT INTO referentiels_site (code, nom, nature) VALUES ('M8', 'Huit', 'magasin')")
    sql("INSERT INTO referentiels_client (code, nom) VALUES ('C1', 'Awa')")

    a = Article.objects.get(code="X")
    c = Client.objects.get(nom="Awa")
    assert (a.unite_id, a.archive) == ("pièce", False)
    assert Site.objects.get(code="M8").archive is False
    assert (c.telephone, c.quartier, c.archive) == ("", "", False)


# Unicité et champs non vides (T39)


def test_codes_et_noms_de_site_uniques():
    magasin()
    with pytest.raises(IntegrityError), transaction.atomic():
        magasin(nom="Autre nom")
    with pytest.raises(IntegrityError), transaction.atomic():
        magasin(code="M2")


def test_code_d_article_unique():
    Article.objects.create(code="RIZ25", nom="Riz 25 kg")
    with pytest.raises(IntegrityError), transaction.atomic():
        Article.objects.create(code="RIZ25", nom="Autre riz")


@pytest.mark.parametrize(
    "creer",
    [
        lambda: Site.objects.create(code=" ", nom="Magasin", nature=Site.Nature.MAGASIN),
        lambda: Site.objects.create(code="M1", nom="", nature=Site.Nature.MAGASIN),
        lambda: sql("INSERT INTO referentiels_article (code, nom) VALUES ('', 'Riz')"),
        lambda: Article.objects.create(code="RIZ", nom="  "),
        lambda: immediat(lambda: Article.objects.create(code="RIZ", nom="Riz", unite_id="")),
        lambda: Client.objects.create(nom=" "),
        lambda: sql("INSERT INTO referentiels_client (code, nom) VALUES (' ', 'Awa')"),
    ],
    ids=["code site", "nom site", "code article", "nom article", "unite", "nom client", "code"],
)
def test_un_champ_obligatoire_vide_est_refuse_par_la_base(creer):
    with pytest.raises(IntegrityError), transaction.atomic():
        creer()


def immediat(creer):
    """La clé vers l'unité est différée (Django) : la contrôler tout de suite."""
    sql("SET CONSTRAINTS ALL IMMEDIATE")
    creer()


def test_un_article_a_la_piece_pour_unite_par_defaut():
    assert Article.objects.create(code="RIZ25", nom="Riz 25 kg").unite_id == "pièce"


# Client : données personnelles réduites (H27)


def test_client_n_a_que_code_nom_telephone_quartier_et_archive():
    # `get_fields()` voit aussi un ManyToMany ; seules les relations inverses
    # (une commande qui pointe vers le client, M-6) sont écartées.
    champs = [
        champ.name
        for champ in Client._meta.get_fields()
        if not (champ.auto_created and not champ.concrete)
    ]

    assert champs == ["id", "code", "nom", "telephone", "quartier", "archive"]  # code : ADR 0018


def test_un_client_sans_telephone_ni_quartier_est_accepte():
    assert Client.objects.create(nom="Awa Traoré").telephone == ""


# Inventaire des déclencheurs (schéma, T39) : S-4 et M-2 allongeront la liste.

DECLENCHEURS_ATTENDUS = {
    "referentiels_article": {
        "t_referentiels_article_code_immuable",
        "t_referentiels_article_identite_immuable",
        "t_referentiels_article_unite_figee",  # posé par la migration de stock (B1, T54)
        "t_referentiels_article_archivage",  # idem (B3, T54)
        "t_referentiels_article_reste_a_livrer",  # posé par la migration de commandes (B3, M-7)
        "t_referentiels_article_audit",  # posé par la migration d'audit (ADR 0005)
    },
    "referentiels_client": {
        "t_referentiels_client_code_immuable",  # M-16 (ADR 0018)
        "t_referentiels_client_identite_immuable",
        "t_referentiels_client_archivage",  # posé par la migration de commandes (B3, T83)
        "t_referentiels_client_audit",  # idem
    },
    "referentiels_site": {
        "t_referentiels_site_controler",
        "t_referentiels_site_identite_immuable",
        "t_referentiels_site_archivage",  # posé par la migration de stock (B3, T54)
        "t_referentiels_site_reste_a_livrer",  # posé par la migration de commandes (H55, M-7)
        "t_referentiels_site_audit",  # posé par la migration d'audit (ADR 0005)
        "t_referentiels_site_reglage_par_defaut",  # ADR 0023, `0003` (M-22)
        "t_referentiels_site_dernier_depot",  # ADR 0023, `0003` (M-22)
    },
    "referentiels_societe": {  # M-26 (ADR 0029)
        "t_referentiels_societe_sans_suppression",
        "t_referentiels_societe_audit",  # fonction à elle : le logo résumé
    },
    "referentiels_unite": {  # M-16 (ADR 0017)
        "t_referentiels_unite_nom_immuable",
        "t_referentiels_unite_identite_immuable",
        "t_referentiels_unite_audit",
    },
}


def test_les_declencheurs_de_la_base_sont_ceux_attendus():
    with connection.cursor() as curseur:
        curseur.execute(
            """
            SELECT c.relname, t.tgname
            FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
            WHERE NOT t.tgisinternal AND c.relname LIKE 'referentiels\\_%%'
            """
        )
        presents = {table: set() for table in DECLENCHEURS_ATTENDUS}
        for table, nom in curseur.fetchall():
            presents.setdefault(table, set()).add(nom)

    assert presents == DECLENCHEURS_ATTENDUS


# Admin (H38, T37) : le formulaire arrête l'erreur, sans erreur 500.


def test_l_admin_ne_change_ni_la_nature_ni_le_code(admin_client):
    m = magasin()
    d = depot(m)

    reponse = admin_client.post(
        f"/admin/referentiels/site/{d.id}/change/",
        {"code": "M9", "nom": d.nom, "nature": "magasin", "magasin": "", "archive": ""},
    )

    assert reponse.status_code == 200  # formulaire renvoyé avec l'erreur, pas de 500
    assert "Un entrepôt doit être rattaché à un magasin." in reponse.content.decode()
    d.refresh_from_db()
    assert (d.code, d.nature, d.magasin) == ("D1", Site.Nature.DEPOT, m)


def test_l_admin_renomme_un_site_sans_toucher_code_ni_nature(admin_client):
    m = magasin()
    d = depot(m)

    reponse = admin_client.post(
        f"/admin/referentiels/site/{d.id}/change/",
        {"code": "M9", "nom": "Dépôt renommé", "nature": "magasin", "magasin": m.id},
    )

    assert reponse.status_code == 302
    d.refresh_from_db()
    assert (d.code, d.nom, d.nature) == ("D1", "Dépôt renommé", Site.Nature.DEPOT)


def test_l_admin_refuse_un_depot_rattache_a_un_depot(admin_client):
    d = depot(magasin())

    reponse = admin_client.post(
        "/admin/referentiels/site/add/",
        {"nom": "Dépôt second", "nature": "depot", "magasin": d.id},
    )

    assert reponse.status_code == 200
    assert not Site.objects.filter(nom="Dépôt second").exists()


def test_l_admin_modifie_un_depot_dont_le_magasin_est_archive(admin_client):
    m = magasin()
    d = depot(m)
    Site.objects.filter(id=m.id).update(archive=True)

    reponse = admin_client.post(
        f"/admin/referentiels/site/{d.id}/change/",
        {"nom": "Dépôt renommé", "magasin": m.id},
    )

    assert reponse.status_code == 302
    d.refresh_from_db()
    assert d.nom == "Dépôt renommé"


def test_l_admin_ne_propose_pas_un_magasin_archive_a_un_nouveau_depot(admin_client):
    m = magasin()
    Site.objects.filter(id=m.id).update(archive=True)

    reponse = admin_client.post(
        "/admin/referentiels/site/add/",
        {"nom": "Dépôt", "nature": "depot", "magasin": m.id},
    )

    assert reponse.status_code == 200
    assert not Site.objects.filter(nom="Dépôt").exists()


def test_l_admin_ne_change_pas_le_code_d_un_article(admin_client):
    a = Article.objects.create(code="RIZ25", nom="Riz 25 kg")
    Unite.objects.create(nom="sac")

    reponse = admin_client.post(
        f"/admin/referentiels/article/{a.id}/change/",
        {"code": "RIZ50", "nom": "Riz 25 kg", "unite": "sac"},
    )

    assert reponse.status_code == 302
    a.refresh_from_db()
    assert (a.code, a.unite_id) == ("RIZ25", "sac")


def test_l_admin_cree_un_site_et_un_article_sans_code(admin_client):
    site = admin_client.post(
        "/admin/referentiels/site/add/",
        {"nom": "Neuf", "nature": "magasin", "vend_son_stock": "false"},
    )
    article = admin_client.post(
        "/admin/referentiels/article/add/", {"nom": "Riz", "unite": "pièce"}
    )

    assert site.status_code == article.status_code == 302
    neuf = Site.objects.get(nom="Neuf")
    assert neuf.code.startswith("MAG-") and neuf.vend_son_stock is False
    # ADR 0023 : le magasin naît avec son premier entrepôt, nom proposé par défaut
    assert neuf.depots.get().nom == "Entrepôt Neuf"
    assert neuf.depots.get().code.startswith("DEP-")
    assert Article.objects.get(nom="Riz").code.startswith("ART-")


def test_l_admin_ne_propose_pas_une_unite_archivee_a_un_nouvel_article(admin_client):
    Unite.objects.create(nom="fût", archive=True)

    reponse = admin_client.post(
        "/admin/referentiels/article/add/", {"nom": "Huile", "unite": "fût"}
    )

    assert reponse.status_code == 200
    assert not Article.objects.filter(nom="Huile").exists()


def test_un_equipier_qui_ne_peut_que_voir_ouvre_la_fiche_d_un_site(client):
    from django.contrib.auth.models import Permission

    from comptes.models import Utilisateur

    d = depot(magasin())
    equipier = Utilisateur.objects.create_user("equipier", password="essai-local", is_staff=True)
    equipier.user_permissions.add(Permission.objects.get(codename="view_site"))
    client.force_login(equipier)

    reponse = client.get(f"/admin/referentiels/site/{d.id}/change/")

    assert reponse.status_code == 200


@pytest.mark.parametrize("modele", ["site", "article", "client"])
def test_l_admin_ne_supprime_aucun_referentiel(admin_client, modele):
    objet = {
        "site": magasin,
        "article": lambda: Article.objects.create(code="RIZ25", nom="Riz"),
        "client": lambda: Client.objects.create(nom="Awa Traoré"),
    }[modele]()

    reponse = admin_client.post(f"/admin/referentiels/{modele}/{objet.id}/delete/", {"post": "yes"})

    assert reponse.status_code == 403
    assert type(objet).objects.filter(id=objet.id).exists()
