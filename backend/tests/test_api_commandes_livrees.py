"""A-16 : une commande livrée dans le même geste (ADR 0007, 0015, 0022).

`POST /commandes` avec `livrer_maintenant` crée la commande, dont chaque ligne porte son site,
puis la livre depuis ces sites, dans une transaction et sous une clé (T660 à T663).
"""

import uuid
from decimal import Decimal as D
from uuid import uuid5

import pytest
from django.utils import timezone
from plancher import CREUX, creuser

from commandes.models import Commande, Livraison
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Mouvement, Operation, Solde
from tests.test_api_transferts import compte, connecte, poster

pytestmark = pytest.mark.django_db

SAISIR = "commandes.saisir_commande"
LIVRER = "commandes.livrer"


@pytest.fixture
def magasin():
    return Site.objects.create(code="MAG1", nom="Magasin 1", nature="magasin")


@pytest.fixture
def depot(magasin):
    return Site.objects.create(code="DEP1", nom="Dépôt 1", nature="depot", magasin=magasin)


@pytest.fixture
def autre_magasin():
    return Site.objects.create(code="MAG2", nom="Magasin 2", nature="magasin")


@pytest.fixture
def depot_ailleurs(autre_magasin):
    return Site.objects.create(code="DEP2", nom="Dépôt 2", nature="depot", magasin=autre_magasin)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ", nom="Riz 50 kg")


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg")


@pytest.fixture
def client_():
    return Client.objects.create(nom="Boutique Diarra")


@pytest.fixture
def chef():
    from comptes.models import Utilisateur

    return Utilisateur.objects.create_superuser(username="chef")


@pytest.fixture
def vendeur(magasin):
    """Rattaché au seul magasin, avec les droits de saisir et de livrer (ADR 0015 B1)."""
    return compte(magasin, droits=(SAISIR, LIVRER))


@pytest.fixture
def stock(chef, magasin, depot, riz, mil):
    """4 riz et 4 mil au magasin, 6 riz au dépôt."""
    for site, lignes in (
        (magasin, [(riz, "4"), (mil, "4")]),
        (depot, [(riz, "6")]),
    ):
        saisir_entree(
            chef,
            site=site,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[(a.pk, q) for a, q in lignes],
        )


def solde(site, article):
    trouve = Solde.objects.filter(site=site, article=article).first()
    return trouve.quantite if trouve else D("0")


def corps(client_, magasin, *lignes, livrer=True):
    """`lignes` : (article, site, quantité)."""
    return {
        "client": client_.pk,
        "magasin": magasin.pk,
        "livrer_maintenant": livrer,
        "lignes": [{"article": a.pk, "site": s.pk, "quantite": q} for a, s, q in lignes],
    }


def tout_ecrit():
    return (Commande.objects.count(), Operation.objects.count(), Livraison.objects.count())


# Critère : livrée depuis les sites des lignes, en un geste, sans répartition à part


def test_la_commande_se_cree_et_se_livre_depuis_les_sites_de_ses_lignes(
    vendeur, client_, magasin, depot, riz, mil, stock
):
    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (riz, magasin, "4"), (riz, depot, "6"), (mil, magasin, "4")),
    )

    assert reponse.status_code == 201
    sortie = reponse.json()
    assert sortie["figee_le"] is not None and sortie["soldee_le"] is not None
    assert [(x["site_code"], x["reste"]) for x in sortie["lignes"]] == [
        ("MAG1", "0.000"),
        ("DEP1", "0.000"),
        ("MAG1", "0.000"),
    ]
    assert [x["site_code"] for x in sortie["livraisons"]] == ["MAG1", "DEP1"]  # id croissant
    assert Commande.objects.count() == 1 and Livraison.objects.count() == 2
    assert {x["commande_id"] for x in sortie["livraisons"]} == {sortie["id"]}
    assert (solde(magasin, riz), solde(depot, riz), solde(magasin, mil)) == (0, 0, 0)
    assert Mouvement.objects.filter(quantite__lt=0).count() == 3


def test_la_livraison_a_la_date_de_la_commande_et_la_cle_derivee_de_celle_du_geste(
    vendeur, client_, magasin, depot, riz, stock
):
    cle = uuid.uuid4()
    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (riz, magasin, "1"), (riz, depot, "2")),
        str(cle),
    )

    sortie = reponse.json()
    assert {x["date_reelle"] for x in sortie["livraisons"]} == {sortie["date_reelle"]}
    assert Commande.objects.get().cle == cle
    cles = set(Operation.objects.filter(livraison__isnull=False).values_list("cle", flat=True))
    premiere = uuid5(cle, "livraison")
    assert premiere in cles and cle not in cles  # aucun UUID partagé entre les deux tables
    assert len(cles) == 2


def test_une_ligne_sur_deux_sites_est_livree_de_chacun_sans_choix_a_part(
    vendeur, client_, magasin, depot, riz, stock
):
    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (riz, magasin, "3"), (riz, depot, "5")),
    )

    assert reponse.status_code == 201
    assert (solde(magasin, riz), solde(depot, riz)) == (1, 1)
    par_site = {x["site_code"]: x["lignes"] for x in reponse.json()["livraisons"]}
    assert [(x["site_code"], x["quantite"]) for x in par_site["MAG1"]] == [("MAG1", "3.000")]
    assert [(x["site_code"], x["quantite"]) for x in par_site["DEP1"]] == [("DEP1", "5.000")]


# Critère (M-25, ADR 0027) : le stock d'un site ne suffit pas : la commande est livrée quand
# même, le stock écrit devient négatif. Tout ou rien (T662) reste vrai des autres refus de
# ligne : ils sont éprouvés ici par le plancher du stock (`plancher.creuser`).


def test_un_stock_insuffisant_ne_refuse_plus_la_commande_livree(
    vendeur, client_, magasin, depot, riz, mil, stock
):
    """Avant M-25 : 422, la ligne et son site, rien d'écrit."""
    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (mil, magasin, "2"), (riz, depot, "7")),
    )

    assert reponse.status_code == 201, reponse.json()
    assert len(reponse.json()["livraisons"]) == 2
    assert (solde(magasin, mil), solde(depot, riz)) == (2, -1)


def test_une_ligne_refusee_refuse_tout_et_dit_la_ligne_et_son_site(
    vendeur, chef, client_, magasin, depot, riz, mil, stock
):
    creuser(chef, depot, riz)
    avant = tout_ecrit()

    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (mil, magasin, "2"), (riz, depot, "7")),
    )

    assert reponse.status_code == 422
    lignes = reponse.json()["lignes"]
    assert [(x["rang"], x["site_id"], x["article_id"]) for x in lignes] == [(2, depot.pk, riz.pk)]
    assert "ne descend pas sous" in lignes[0]["message"] and lignes[0]["manque"] is None
    assert tout_ecrit() == avant  # ni commande, ni opération, ni livraison
    assert (solde(magasin, mil), solde(depot, riz)) == (4, 6 - CREUX)


def test_deux_sites_refuses_sont_dits_chacun_au_rang_saisi(
    vendeur, chef, client_, magasin, depot, riz, mil, stock
):
    """Avant M-25 : deux sites qui manquaient de stock."""
    creuser(chef, depot, riz)
    creuser(chef, magasin, riz)

    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (riz, depot, "9"), (mil, magasin, "1"), (riz, magasin, "9")),
    )

    assert reponse.status_code == 422
    lignes = reponse.json()["lignes"]
    assert sorted((x["rang"], x["site_id"]) for x in lignes) == [(1, depot.pk), (3, magasin.pk)]
    assert Commande.objects.count() == 0


def test_la_meme_cle_reussit_apres_un_refus_de_ligne_car_rien_n_a_ete_ecrit(
    vendeur, chef, client_, magasin, depot, riz, stock
):
    """Avant M-25 : le refus était un manque de stock."""
    creuser(chef, depot, riz)
    cle = str(uuid.uuid4())
    navigateur = connecte(vendeur)
    donnees = corps(client_, magasin, (riz, depot, "8"))
    assert poster(navigateur, "/commandes", donnees, cle).status_code == 422
    saisir_entree(
        chef, site=depot, date_reelle=timezone.now(), cle=uuid.uuid4(), lignes=[(riz.pk, "2")]
    )

    reponse = poster(navigateur, "/commandes", donnees, cle)

    assert reponse.status_code == 201 and len(reponse.json()["livraisons"]) == 1
    assert Commande.objects.count() == 1


def test_une_ligne_d_un_site_hors_du_magasin_est_refusee_sans_rien_ecrire(
    vendeur, client_, magasin, depot_ailleurs, riz, stock
):
    avant = tout_ecrit()

    reponse = poster(
        connecte(vendeur), "/commandes", corps(client_, magasin, (riz, depot_ailleurs, "1"))
    )

    assert reponse.status_code == 422
    assert tout_ecrit() == avant


# Critère : sans « livrer maintenant », l'effet est celui de la création seule


def test_sans_livrer_maintenant_la_commande_s_enregistre_au_dela_du_stock(
    vendeur, client_, magasin, depot, riz, stock
):
    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (riz, depot, "50"), livrer=False),
    )

    assert reponse.status_code == 201
    sortie = reponse.json()
    assert sortie["livraisons"] == [] and sortie["figee_le"] is None
    assert [(x["site_code"], D(x["quantite"]), D(x["livre"])) for x in sortie["lignes"]] == [
        ("DEP1", 50, 0)
    ]
    assert Livraison.objects.count() == 0 and solde(depot, riz) == 6


def test_le_champ_est_facultatif_et_vaut_non(vendeur, client_, magasin, riz, stock):
    donnees = corps(client_, magasin, (riz, magasin, "99"))
    del donnees["livrer_maintenant"]

    reponse = poster(connecte(vendeur), "/commandes", donnees)

    assert reponse.status_code == 201 and reponse.json()["livraisons"] == []
    assert Livraison.objects.count() == 0


# Critère : sans le droit de livrer, 403 et rien d'écrit


def test_sans_le_droit_de_livrer_refus_403_et_rien_n_est_ecrit(client_, magasin, depot, riz, stock):
    saisisseur = compte(magasin, droits=(SAISIR,))
    avant = tout_ecrit()

    reponse = poster(
        connecte(saisisseur), "/commandes", corps(client_, magasin, (riz, magasin, "1"))
    )

    assert reponse.status_code == 403
    assert reponse.json()["droit"] == LIVRER
    assert tout_ecrit() == avant

    seule = poster(
        connecte(saisisseur),
        "/commandes",
        corps(client_, magasin, (riz, magasin, "1"), livrer=False),
    )
    assert seule.status_code == 201  # la commande seule n'exige pas le droit de livrer


def test_sans_le_droit_de_saisir_refus_403(client_, magasin, riz, stock):
    livreur = compte(magasin, droits=(LIVRER,))

    reponse = poster(connecte(livreur), "/commandes", corps(client_, magasin, (riz, magasin, "1")))

    assert reponse.status_code == 403 and Commande.objects.count() == 0


def test_un_compte_d_un_autre_magasin_est_refuse_sans_rien_ecrire(
    client_, magasin, autre_magasin, riz, stock
):
    etranger = compte(autre_magasin, droits=(SAISIR, LIVRER))
    avant = tout_ecrit()

    reponse = poster(connecte(etranger), "/commandes", corps(client_, magasin, (riz, magasin, "1")))

    assert reponse.status_code == 403 and tout_ecrit() == avant


# Critère : rejeu de la clé, même réponse, rien en double


def test_le_rejeu_rend_la_meme_reponse_sans_rien_ecrire_de_plus(
    vendeur, client_, magasin, depot, riz, stock
):
    navigateur = connecte(vendeur)
    cle = str(uuid.uuid4())
    donnees = corps(client_, magasin, (riz, magasin, "2"), (riz, depot, "3"))
    premiere = poster(navigateur, "/commandes", donnees, cle)
    apres_la_premiere = (tout_ecrit(), Mouvement.objects.count(), solde(depot, riz))

    seconde = poster(navigateur, "/commandes", donnees, cle)

    assert premiere.status_code == seconde.status_code == 201
    assert seconde.json() == premiere.json()
    assert (tout_ecrit(), Mouvement.objects.count(), solde(depot, riz)) == apres_la_premiere


def test_le_rejeu_d_une_commande_seule_rend_la_commande_sans_livraison(
    vendeur, client_, magasin, riz, stock
):
    navigateur = connecte(vendeur)
    cle = str(uuid.uuid4())
    donnees = corps(client_, magasin, (riz, magasin, "99"), livrer=False)
    premiere = poster(navigateur, "/commandes", donnees, cle)

    seconde = poster(navigateur, "/commandes", donnees, cle)

    assert seconde.status_code == 201 and seconde.json() == premiere.json()
    assert Commande.objects.count() == 1 and Livraison.objects.count() == 0


def test_la_cle_d_un_autre_auteur_est_refusee_en_409_sans_rien_ecrire(
    vendeur, client_, magasin, riz, stock
):
    cle = str(uuid.uuid4())
    donnees = corps(client_, magasin, (riz, magasin, "1"))
    assert poster(connecte(vendeur), "/commandes", donnees, cle).status_code == 201
    autre = compte(magasin, droits=(SAISIR, LIVRER))
    avant = tout_ecrit()

    reponse = poster(connecte(autre), "/commandes", donnees, cle)

    assert reponse.status_code == 409 and tout_ecrit() == avant


def test_la_cle_est_exigee(vendeur, client_, magasin, riz, stock):
    reponse = poster(
        connecte(vendeur), "/commandes", corps(client_, magasin, (riz, magasin, "1")), None
    )

    assert reponse.status_code == 400 and Commande.objects.count() == 0


# Relecture du 2026-12-02 : rang saisi, annulation jamais proposée, clé dérivée déjà prise


def test_le_refus_rend_le_rang_saisi_quand_les_sites_s_entremelent(
    vendeur, chef, client_, magasin, depot, riz, mil, stock
):
    creuser(chef, magasin, mil)  # le mil du magasin : seul refus (le stock ne refuse plus)
    reponse = poster(
        connecte(vendeur),
        "/commandes",
        corps(client_, magasin, (riz, magasin, "1"), (riz, depot, "1"), (mil, magasin, "9")),
    )

    # envois : le magasin (lignes 1 et 3), puis le dépôt (ligne 2) ; le mil reste la 3e
    assert reponse.status_code == 422
    lignes = reponse.json()["lignes"]
    assert [(x["rang"], x["site_id"], x["article_id"]) for x in lignes] == [(3, magasin.pk, mil.pk)]


def test_le_refus_ne_propose_pas_d_annuler_une_commande_qui_n_existe_pas(
    chef, client_, magasin, depot, riz, stock
):
    """Plus aucun refus ne propose l'annulation du non-livré (ADR 0027, T1044)."""
    creuser(chef, depot, riz)
    avant = tout_ecrit()

    reponse = poster(connecte(chef), "/commandes", corps(client_, magasin, (riz, depot, "7")))

    assert reponse.status_code == 422  # le chef peut annuler le non-livré (H59), mais rien n'existe
    sortie = reponse.json()
    assert not sortie.get("annulation_possible")
    assert "annulation" not in sortie["detail"]
    assert [(x["rang"], x["site_id"]) for x in sortie["lignes"]] == [(1, depot.pk)]
    assert tout_ecrit() == avant


def livrer_avec_la_cle(navigateur, commande_id, article, site, cle):
    lignes = [{"article": article.pk, "site": site.pk, "quantite": "1"}]
    chemin = f"/commandes/{commande_id}/livraisons/sites"
    return poster(navigateur, chemin, {"lignes": lignes}, str(cle))


def test_la_cle_derivee_deja_prise_est_refusee_en_409_sans_rien_ecrire(
    vendeur, client_, magasin, riz, stock
):
    navigateur = connecte(vendeur)
    cle = uuid.uuid4()
    ailleurs = poster(
        navigateur, "/commandes", corps(client_, magasin, (riz, magasin, "1"), livrer=False)
    )
    prise = livrer_avec_la_cle(
        navigateur, ailleurs.json()["id"], riz, magasin, uuid5(cle, "livraison")
    )
    assert prise.status_code == 201
    avant = (tout_ecrit(), solde(magasin, riz))

    reponse = poster(
        navigateur, "/commandes", corps(client_, magasin, (riz, magasin, "1")), str(cle)
    )

    assert reponse.status_code == 409
    assert (tout_ecrit(), solde(magasin, riz)) == avant  # ni commande, ni livraison


def test_le_rejeu_ne_rend_que_les_livraisons_de_sa_commande(vendeur, client_, magasin, riz, stock):
    navigateur = connecte(vendeur)
    cle = uuid.uuid4()
    seule = corps(client_, magasin, (riz, magasin, "1"), livrer=False)
    premiere = poster(navigateur, "/commandes", seule, str(cle))
    ailleurs = poster(navigateur, "/commandes", seule)
    prise = livrer_avec_la_cle(
        navigateur, ailleurs.json()["id"], riz, magasin, uuid5(cle, "livraison")
    )
    assert prise.status_code == 201

    seconde = poster(navigateur, "/commandes", seule, str(cle))

    assert seconde.status_code == 201
    assert seconde.json() == premiere.json()  # sans la livraison de l'autre commande
