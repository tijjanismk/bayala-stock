"""A-31 : la liste des commandes à livrer, triable et complète (`GET /api/commandes`).

Champs en plus (quartier, lignes, lignes qui restent, livré réel), tri (`tri`, `sens`,
T700, T701), ordre par défaut des commandes ouvertes, filtre de livraison fondé sur le
livré réel, filtre de période à minuit de Bamako (T23), périmètre des sites.

Les commandes passent par les vrais services, datées en septembre 2026 ; `maintenant` suit
la date réelle pour que l'antidatage ne refuse rien (comme `gestes_rapports`).
"""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D

import pytest
from django.db import connection
from django.test import Client as Navigateur
from django.test.utils import CaptureQueriesContext
from unites import unite

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise, Utilisateur
from metier.dates import FUSEAU
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree

pytestmark = pytest.mark.django_db


# Données


def a(jour, heure=10, minute=0, seconde=0):
    return datetime(2026, 9, jour, heure, minute, seconde, tzinfo=FUSEAU)


def _apres(moment):
    return moment + timedelta(minutes=1)


@pytest.fixture
def chef():
    return Utilisateur.objects.create_superuser(username="chef-a31")


@pytest.fixture
def m1():
    return Site.objects.create(code="M1", nom="Magasin du marché", nature="magasin")


@pytest.fixture
def m2():
    return Site.objects.create(code="M2", nom="Magasin de Kalaban", nature="magasin")


@pytest.fixture
def articles():
    """Quatre articles, en stock dans les deux magasins par `stock`."""
    return [
        Article.objects.create(code=code, nom=nom, unite_id=unite("sac"))
        for code, nom in (("RIZ", "Riz"), ("MIL", "Mil"), ("SUC", "Sucre"), ("SEL", "Sel"))
    ]


@pytest.fixture
def stock(chef, m1, m2, articles):
    for site in (m1, m2):
        saisir_entree(
            chef,
            site=site,
            date_reelle=a(1, 6),
            cle=uuid.uuid4(),
            lignes=[(article.pk, "100") for article in articles],
            maintenant=_apres(a(1, 6)),
        )


@pytest.fixture
def awa():
    return Client.objects.create(nom="Awa Traoré", telephone="76001122", quartier="Bagadadji")


@pytest.fixture
def bintou():
    return Client.objects.create(nom="Bintou Diarra", telephone="66334455")


@pytest.fixture
def fanta():
    return Client.objects.create(nom="Fanta Koné", quartier="Medina Coura")


def commande(chef, magasin, client, moment, *lignes):
    return creer_commande(
        chef,
        client=client,
        magasin=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite=D(q)) for article, q in lignes],
        maintenant=_apres(moment),
    ).commande


def livraison(chef, cmd, moment, *lignes):
    return livrer(
        chef,
        cmd.pk,
        site=cmd.magasin_id,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
        maintenant=_apres(moment),
    ).livraison


def reprise(chef, livree, moment, *lignes):
    """Une reprise pour erreur de saisie : le livré diminue, le reste est rouvert (B12)."""
    recevoir_retour(
        chef,
        livree,
        site=livree.commande.magasin_id,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause="erreur_saisie",
        motif="Livraison saisie en trop",
        lignes=[(article.pk, q) for article, q in lignes],
        maintenant=_apres(moment),
    )


def annulation(chef, cmd, moment, *lignes):
    """Annule le non-livré des lignes données, ou de toute la commande sans ligne."""
    annuler_non_livre(
        chef,
        cmd.pk,
        date_reelle=moment,
        cle=uuid.uuid4(),
        cause="client",
        motif="Le client renonce",
        lignes=[(article.pk, q) for article, q in lignes] or None,
        toute_la_commande=not lignes,
        maintenant=_apres(moment),
    )


def lecteur(*sites):
    """Un compte sans droit, rattaché aux sites : la liste ne demande que la session."""
    utilisateur = Utilisateur.objects.create_user(username=f"u{uuid.uuid4().hex[:8]}")
    for site in sites:
        SiteAutorise.objects.create(utilisateur=utilisateur, site=site)
    navigateur = Navigateur()
    navigateur.force_login(utilisateur)
    return navigateur


def page(navigateur, requete=""):
    reponse = navigateur.get(f"/api/commandes?{requete}")
    assert reponse.status_code == 200, reponse.content
    return reponse.json()


def ids(navigateur, requete=""):
    return [element["id"] for element in page(navigateur, requete)["elements"]]


def element_de(navigateur, cmd, requete=""):
    (element,) = [e for e in page(navigateur, requete)["elements"] if e["id"] == cmd.pk]
    return element


# Champs en plus


def test_chaque_commande_porte_le_quartier_et_ses_comptes_de_lignes(
    chef, m1, stock, articles, awa, bintou
):
    """À la main : riz 10, livré 4 → reste 6 ; mil 4, livré 4 puis 4 repris pour erreur →
    reste 4 ; sucre 2, annulé 2 → reste 0 ; sel 3, livré 3 → reste 0. Quatre lignes, deux
    qui restent, du livré réel (riz, sel)."""
    riz, mil, sucre, sel = articles
    cmd = commande(chef, m1, awa, a(2), (riz, "10"), (mil, "4"), (sucre, "2"), (sel, "3"))
    livree = livraison(chef, cmd, a(3), (riz, "4"), (mil, "4"), (sel, "3"))
    reprise(chef, livree, a(4), (mil, "4"))
    annulation(chef, cmd, a(5), (sucre, "2"))
    neuve = commande(chef, m1, bintou, a(6), (riz, "1"), (mil, "1"))
    vendeur = lecteur(m1)

    element = element_de(vendeur, cmd)
    autre = element_de(vendeur, neuve)

    assert element["client_quartier"] == "Bagadadji"
    assert (element["nombre_lignes"], element["lignes_a_livrer"]) == (4, 2)
    assert element["livraison_commencee"] is True
    assert element["soldee_le"] is None and element["figee_le"] is not None
    assert autre["client_quartier"] == ""  # un client sans quartier : vide, jamais nul
    assert (autre["nombre_lignes"], autre["lignes_a_livrer"]) == (2, 2)
    assert autre["livraison_commencee"] is False
    # Ce que la liste rendait déjà reste rendu.
    assert (element["numero"], element["client_nom"]) == (f"CMD-{cmd.pk}", "Awa Traoré")
    assert (element["magasin_code"], element["reference"]) == ("M1", None)


def test_la_liste_ne_donne_jamais_le_telephone(chef, m1, articles, awa):
    commande(chef, m1, awa, a(2), (articles[0], "1"))

    reponse = lecteur(m1).get("/api/commandes")

    assert "telephone" not in reponse.json()["elements"][0]
    assert "76001122" not in reponse.content.decode()


def test_une_commande_soldee_n_a_plus_de_ligne_a_livrer(chef, m1, stock, articles, awa):
    riz, mil, *_ = articles
    cmd = commande(chef, m1, awa, a(2), (riz, "5"), (mil, "2"))
    livraison(chef, cmd, a(3), (riz, "5"), (mil, "2"))

    element = element_de(lecteur(m1), cmd)

    assert (element["nombre_lignes"], element["lignes_a_livrer"]) == (2, 0)
    assert element["livraison_commencee"] is True and element["soldee_le"] is not None


def test_le_livre_reel_ne_se_lit_pas_de_la_date_de_figeage(chef, m1, stock, articles, awa):
    """Une annulation seule, ou une livraison toute reprise pour erreur, fige la commande
    sans rien avoir livré : `livraison_commencee` reste faux."""
    riz, mil, *_ = articles
    annulee = commande(chef, m1, awa, a(2), (riz, "5"), (mil, "2"))
    annulation(chef, annulee, a(3), (riz, "5"))
    reprise_ = commande(chef, m1, awa, a(2, 11), (riz, "5"))
    reprise(chef, livraison(chef, reprise_, a(3), (riz, "5")), a(4), (riz, "5"))
    vendeur = lecteur(m1)

    une, deux = element_de(vendeur, annulee), element_de(vendeur, reprise_)

    assert une["figee_le"] is not None and deux["figee_le"] is not None
    assert (une["livraison_commencee"], deux["livraison_commencee"]) == (False, False)
    assert (une["nombre_lignes"], une["lignes_a_livrer"]) == (2, 1)
    assert (deux["nombre_lignes"], deux["lignes_a_livrer"]) == (1, 1)


def test_les_comptes_se_lisent_sans_requete_par_commande(chef, m1, stock, articles, awa):
    riz, mil, *_ = articles
    vendeur = lecteur(m1)
    livraison(chef, commande(chef, m1, awa, a(2), (riz, "5")), a(3), (riz, "2"))
    with CaptureQueriesContext(connection) as pour_une:
        assert page(vendeur)["total"] == 1
    for jour in range(3, 9):
        cmd = commande(chef, m1, awa, a(jour), (riz, "5"), (mil, "2"))
        livraison(chef, cmd, a(jour, 12), (riz, "1"))

    with CaptureQueriesContext(connection) as pour_sept:
        assert page(vendeur)["total"] == 7

    assert len(pour_sept) == len(pour_une)


# Tri (T700, T701)


@pytest.fixture
def trois(chef, m1, articles, awa, bintou, fanta):
    """Trois commandes dont l'ordre de création, de date et de nom de client diffèrent :
    `b` (Bintou, le 3), `f` (Fanta, le 1er), `w` (Awa, le 2)."""
    riz = articles[0]
    b = commande(chef, m1, bintou, a(3), (riz, "1"))
    f = commande(chef, m1, fanta, a(1), (riz, "1"))
    w = commande(chef, m1, awa, a(2), (riz, "1"))
    return {"b": b.pk, "f": f.pk, "w": w.pk}


@pytest.mark.parametrize(
    ("requete", "ordre", "applique"),
    [
        ("", "bwf", ("date_reelle", "desc")),  # inchangé : récentes d'abord
        ("sens=asc", "fwb", ("date_reelle", "asc")),  # `sens` seul renverse le défaut
        ("tri=date_reelle", "bwf", ("date_reelle", "desc")),
        ("tri=date_reelle&sens=asc", "fwb", ("date_reelle", "asc")),
        ("tri=date_reelle&sens=desc", "bwf", ("date_reelle", "desc")),
        ("tri=client_nom", "wbf", ("client_nom", "asc")),  # une autre colonne : croissante
        ("tri=client_nom&sens=asc", "wbf", ("client_nom", "asc")),
        ("tri=client_nom&sens=desc", "fbw", ("client_nom", "desc")),
        ("tri=numero", "bfw", ("numero", "asc")),
        ("tri=numero&sens=asc", "bfw", ("numero", "asc")),
        ("tri=numero&sens=desc", "wfb", ("numero", "desc")),
    ],
)
def test_la_liste_se_trie_par_date_client_ou_numero_dans_les_deux_sens(
    m1, trois, requete, ordre, applique
):
    corps = page(lecteur(m1), requete)

    assert [e["id"] for e in corps["elements"]] == [trois[lettre] for lettre in ordre]
    assert (corps["tri"], corps["sens"]) == applique  # la page redit le tri appliqué


def test_ce_que_le_tri_ne_departage_pas_suit_la_date_puis_l_identifiant(
    chef, m1, articles, awa, bintou
):
    """Deux commandes d'Awa à la même date réelle, une plus ancienne, et une de Bintou."""
    riz = articles[0]
    w2 = commande(chef, m1, awa, a(5), (riz, "1")).pk
    b = commande(chef, m1, bintou, a(4), (riz, "1")).pk
    w3 = commande(chef, m1, awa, a(5), (riz, "1")).pk
    w1 = commande(chef, m1, awa, a(2), (riz, "1")).pk
    vendeur = lecteur(m1)

    assert ids(vendeur, "tri=client_nom") == [w1, w2, w3, b]
    assert ids(vendeur, "tri=client_nom&sens=desc") == [b, w3, w2, w1]
    assert ids(vendeur) == [w3, w2, b, w1]
    assert ids(vendeur, "sens=asc") == [w1, b, w2, w3]
    # L'ordre est total : page par page, rien ne se répète ni ne manque.
    pages = [ids(vendeur, f"tri=client_nom&par_page=1&page={n}") for n in (1, 2, 3, 4)]
    assert pages == [[w1], [w2], [w3], [b]]


@pytest.mark.parametrize(
    "requete",
    [
        "tri=date",
        "tri=reference",
        "tri=magasin_code",
        "tri=lignes_a_livrer",
        "sens=haut",
        "tri=numero&sens=DESC",
        "livraison=entiere",
    ],
)
def test_un_tri_un_sens_ou_un_filtre_de_livraison_inconnu_repond_422(m1, trois, requete):
    reponse = lecteur(m1).get(f"/api/commandes?{requete}")

    assert reponse.status_code == 422, reponse.content
    assert reponse.json()["detail"]


# Ordre par défaut des commandes ouvertes


def test_les_commandes_ouvertes_viennent_de_la_plus_ancienne_a_la_plus_recente(
    chef, m1, stock, trois, articles, awa
):
    soldee = commande(chef, m1, awa, a(1, 8), (articles[0], "1"))
    livraison(chef, soldee, a(1, 9), (articles[0], "1"))
    vendeur = lecteur(m1)
    b, f, w = trois["b"], trois["f"], trois["w"]

    ouvertes = page(vendeur, "etat=ouvertes")

    assert [e["id"] for e in ouvertes["elements"]] == [f, w, b]
    assert (ouvertes["tri"], ouvertes["sens"]) == ("date_reelle", "asc")
    # `sens` seul renverse ce défaut ; une colonne demandée suit la règle commune.
    assert ids(vendeur, "etat=ouvertes&sens=desc") == [b, w, f]
    assert ids(vendeur, "etat=ouvertes&tri=client_nom") == [w, b, f]
    assert ids(vendeur, "etat=ouvertes&tri=numero&sens=desc") == [w, f, b]
    # Les autres états gardent « récentes d'abord ».
    assert ids(vendeur, "etat=toutes") == [b, w, f, soldee.pk]
    assert ids(vendeur) == [b, w, f, soldee.pk]
    assert page(vendeur, "etat=soldees")["sens"] == "desc"


# Filtre de livraison, sur le livré réel


@pytest.fixture
def livraisons(chef, m1, stock, articles, awa, bintou):
    """Sept commandes de M1, une par cas :
    - `neuve` : rien de fait ;
    - `annulee_en_partie` : une annulation seule, il reste à livrer (figée, rien de livré) ;
    - `reprise` : livrée puis toute reprise pour erreur (figée, livré réel nul) ;
    - `partielle` : du livré, et un reste ;
    - `entiere` : tout livré, soldée ;
    - `abandonnee` : tout annulé sans rien livrer, soldée ;
    - `livree_puis_annulee` : du livré, le reste annulé, soldée."""
    riz, mil, *_ = articles
    neuve = commande(chef, m1, awa, a(2), (riz, "5"))
    annulee_en_partie = commande(chef, m1, awa, a(3), (riz, "5"), (mil, "2"))
    annulation(chef, annulee_en_partie, a(3, 11), (mil, "2"))
    reprise_ = commande(chef, m1, awa, a(4), (riz, "5"))
    reprise(chef, livraison(chef, reprise_, a(4, 11), (riz, "5")), a(4, 12), (riz, "5"))
    partielle = commande(chef, m1, bintou, a(5), (riz, "5"), (mil, "2"))
    livraison(chef, partielle, a(5, 11), (riz, "2"))
    entiere = commande(chef, m1, awa, a(6), (riz, "5"))
    livraison(chef, entiere, a(6, 11), (riz, "5"))
    abandonnee = commande(chef, m1, awa, a(7), (riz, "5"))
    annulation(chef, abandonnee, a(7, 11))
    livree_puis_annulee = commande(chef, m1, awa, a(8), (riz, "5"))
    livraison(chef, livree_puis_annulee, a(8, 11), (riz, "2"))
    annulation(chef, livree_puis_annulee, a(8, 12))
    return {
        "neuve": neuve.pk,
        "annulee_en_partie": annulee_en_partie.pk,
        "reprise": reprise_.pk,
        "partielle": partielle.pk,
        "entiere": entiere.pk,
        "abandonnee": abandonnee.pk,
        "livree_puis_annulee": livree_puis_annulee.pk,
    }


def cles(livraisons, *noms):
    return {livraisons[nom] for nom in noms}


def test_jamais_livree_se_fonde_sur_le_livre_reel_pas_sur_le_figeage(m1, livraisons):
    vendeur = lecteur(m1)

    ouvertes = page(vendeur, "etat=ouvertes&livraison=jamais")
    toutes = page(vendeur, "livraison=jamais")

    # Une annulation seule ou une livraison toute reprise n'ont rien livré.
    attendues = cles(livraisons, "neuve", "annulee_en_partie", "reprise")
    assert {e["id"] for e in ouvertes["elements"]} == attendues
    assert ouvertes["total"] == 3
    assert all(e["livraison_commencee"] is False for e in ouvertes["elements"])
    # Hors des ouvertes, une commande soldée sans rien avoir livré en est aussi.
    assert {e["id"] for e in toutes["elements"]} == attendues | cles(livraisons, "abandonnee")
    assert toutes["total"] == 4


def test_livree_en_partie_a_du_livre_reel_et_n_est_pas_soldee(m1, livraisons):
    vendeur = lecteur(m1)

    ouvertes = page(vendeur, "etat=ouvertes&livraison=partielle")
    toutes = page(vendeur, "livraison=partielle")
    soldees = page(vendeur, "etat=soldees&livraison=partielle")

    assert [e["id"] for e in ouvertes["elements"]] == [livraisons["partielle"]]
    assert ouvertes["total"] == 1
    assert ouvertes["elements"][0]["livraison_commencee"] is True
    assert ouvertes["elements"][0]["lignes_a_livrer"] == 2
    # Choix d'A-31 : une commande soldée, entièrement livrée ou livrée puis annulée, n'est
    # plus « livrée en partie » ; `etat=toutes` rend donc la même chose.
    assert [e["id"] for e in toutes["elements"]] == [livraisons["partielle"]]
    assert (soldees["elements"], soldees["total"]) == ([], 0)


def test_le_filtre_de_livraison_se_combine_et_compte_avant_de_paginer(m1, livraisons, awa, bintou):
    vendeur = lecteur(m1)

    d_awa = page(vendeur, f"livraison=jamais&client={awa.pk}&etat=ouvertes&par_page=1&page=2")
    de_bintou = page(vendeur, f"livraison=jamais&client={bintou.pk}")

    assert d_awa["total"] == 3 and [e["id"] for e in d_awa["elements"]] == [
        livraisons["annulee_en_partie"]  # la deuxième des ouvertes, de la plus ancienne
    ]
    assert (de_bintou["elements"], de_bintou["total"]) == ([], 0)
    assert ids(vendeur, f"livraison=partielle&client={bintou.pk}") == [livraisons["partielle"]]


# Filtre de période, à minuit de Bamako (T23)


@pytest.fixture
def autour_de_minuit(chef, m1, articles, awa):
    """Autour du 15 septembre à Bamako : la veille à 23 h 59, le jour à 0 h et à 23 h 59 min
    59 s, le lendemain à 0 h ; `decalee` s'écrit le 15 à 0 h 30 avec un fuseau d'une heure
    d'avance : c'est le 14 à 23 h 30 à Bamako. `juin` : plus de 90 jours avant."""
    riz = articles[0]
    plus_une_heure = timezone(timedelta(hours=1))
    moments = {
        "juin": datetime(2026, 6, 1, 10, tzinfo=FUSEAU),
        "veille": a(14, 23, 59),
        "decalee": datetime(2026, 9, 15, 0, 30, tzinfo=plus_une_heure),
        "minuit": a(15, 0, 0),
        "soir": a(15, 23, 59, 59),
        "lendemain": a(16, 0, 0),
    }
    return {nom: commande(chef, m1, awa, moment, (riz, "1")).pk for nom, moment in moments.items()}


@pytest.mark.parametrize(
    ("requete", "attendues"),
    [
        ("depuis=2026-09-15&jusqua=2026-09-15", ["minuit", "soir"]),
        ("depuis=2026-09-15", ["minuit", "soir", "lendemain"]),
        ("jusqua=2026-09-14", ["juin", "decalee", "veille"]),
        ("depuis=2026-09-14&jusqua=2026-09-14", ["decalee", "veille"]),
        ("depuis=2026-09-16&jusqua=2026-09-30", ["lendemain"]),
        ("depuis=2026-09-17", []),
        # Sans borne : aucune période par défaut, les vieilles commandes ouvertes restent.
        ("", ["juin", "decalee", "veille", "minuit", "soir", "lendemain"]),
    ],
)
def test_la_periode_porte_sur_la_date_reelle_jours_compris_a_bamako(
    m1, autour_de_minuit, requete, attendues
):
    corps = page(lecteur(m1), f"{requete}&sens=asc")

    assert [e["id"] for e in corps["elements"]] == [autour_de_minuit[nom] for nom in attendues]
    assert corps["total"] == len(attendues)


@pytest.mark.parametrize(
    "requete",
    [
        "depuis=2026-09-16&jusqua=2026-09-15",  # période inversée
        "depuis=15/09/2026",
        "jusqua=2026-09-15T10:00:00Z",
        "depuis=0",
    ],
)
def test_une_periode_inversee_ou_mal_ecrite_repond_422(m1, autour_de_minuit, requete):
    reponse = lecteur(m1).get(f"/api/commandes?{requete}")

    assert reponse.status_code == 422, reponse.content
    assert reponse.json()["detail"]


# Périmètre des sites


def test_tris_filtres_et_comptes_restent_dans_les_magasins_lus(
    chef, m1, m2, stock, articles, awa, bintou
):
    riz, mil, *_ = articles
    ici = commande(chef, m1, awa, a(15), (riz, "5"), (mil, "2"))
    livraison(chef, ici, a(15, 11), (riz, "2"))
    ailleurs = commande(chef, m2, bintou, a(15), (riz, "5"))
    livraison(chef, ailleurs, a(15, 11), (riz, "2"))
    jamais_ailleurs = commande(chef, m2, awa, a(15, 12), (riz, "5"))
    vendeur, voisin, les_deux = lecteur(m1), lecteur(m2), lecteur(m1, m2)

    for requete in (
        "",
        "etat=ouvertes",
        "livraison=partielle",
        "tri=client_nom",
        "tri=numero&sens=desc",
        "depuis=2026-09-15&jusqua=2026-09-15",
    ):
        assert ids(vendeur, requete) == [ici.pk], requete
    assert ids(vendeur, "livraison=jamais") == []
    assert ids(vendeur, f"livraison=partielle&magasin={m2.pk}") == []  # T197 : vide, sans 403
    assert ids(voisin, "livraison=jamais") == [jamais_ailleurs.pk]
    assert ids(voisin, "livraison=partielle") == [ailleurs.pk]
    assert set(ids(les_deux, "livraison=partielle")) == {ici.pk, ailleurs.pk}
    element = element_de(les_deux, ici)
    assert (element["nombre_lignes"], element["lignes_a_livrer"]) == (2, 2)
