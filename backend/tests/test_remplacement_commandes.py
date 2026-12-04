"""M-19 : annuler et remplacer une livraison, une annulation du non-livré ou un retour
(ADR 0020 ; M-7, M-8, M-9, M-21 ; ADR 0008, 0015, 0016, 0022).

Critères de la ligne M-19 : livraison remplacée, reste à livrer et stock justes ; livraison qui
a déjà un retour refusée sans lui, remplacée avec lui ; mêmes refus qu'en M-18 (superutilisateur
seul, motif, remplacé une seule fois, rejeu de la clé, stock passé jamais négatif, rien d'écrit
sur un refus). `verifier_soldes` sans écart après chaque scénario.
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone
from fils import Fil
from restes import restes_par_article
from unites import unite

from commandes.annulations import annuler_non_livre
from commandes.livraisons import livrer, livrer_depuis_sites
from commandes.models import Annulation, Commande, Livraison, Retour
from commandes.remplacement import (
    RetourCorrige,
    remplacer_annulation,
    remplacer_livraison,
    remplacer_retour,
)
from commandes.retours import recevoir_retour
from commandes.services import (
    CleDejaUtilisee,
    LigneDemandee,
    creer_commande,
    restes_a_livrer,
    sommes_livrees,
    sommes_retournees,
)
from comptes.models import SiteAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.remplacement import remplacer_document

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
    return Client.objects.create(nom="Awa Traoré")


@pytest.fixture
def chef(django_user_model):
    """Superutilisateur actif : le seul qui annule et remplace."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def gestionnaire(django_user_model, magasin):
    """Gestionnaire du magasin : commande, livraison, annulation, retour, sans remplacer."""
    utilisateur = django_user_model.objects.create_user("moussa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    for codename in ("saisir_commande", "livrer", "annuler_non_livre", "recevoir_retour"):
        utilisateur.user_permissions.add(Permission.objects.get(codename=codename))
    return type(utilisateur).objects.get(pk=utilisateur.pk)


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(request, db):
    """`verifier_soldes` sans écart après chaque scénario (critère de M-19)."""
    yield
    if "ecart_provoque" not in request.fixturenames:
        call_command("verifier_soldes", stdout=io.StringIO())


@pytest.fixture
def ecart_provoque():
    """Marque un test qui écrit un écart exprès."""


def il_y_a(secondes):
    return timezone.now() - timedelta(seconds=secondes)


def entree(chef, site, *lignes):
    saisir_entree(
        chef,
        site=site,
        date_reelle=il_y_a(30),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    )


def commander(utilisateur, client, site, *lignes):
    return creer_commande(
        utilisateur,
        client=client,
        magasin=site,
        date_reelle=il_y_a(20),
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=a.pk, quantite=D(q)) for a, q in lignes],
    ).commande


def livraison(utilisateur, commande, *lignes, date=None):
    return livrer(
        utilisateur,
        commande.pk,
        site=commande.magasin_id,
        date_reelle=date or il_y_a(10),
        cle=uuid.uuid4(),
        lignes=[(a.pk, q) for a, q in lignes],
    ).livraison


def retour(utilisateur, livree, *lignes, cause="client"):
    return recevoir_retour(
        utilisateur,
        livree.pk,
        site=livree.operation.site_id,
        date_reelle=il_y_a(5),
        cle=uuid.uuid4(),
        cause=cause,
        motif="sacs abîmés",
        lignes=[(a.pk, q) for a, q in lignes],
    ).retour


def stock(site, article, jusqua=None):
    """Stock d'un site : somme des mouvements hors transit, jusqu'à une date au besoin."""
    mouvements = Mouvement.objects.filter(site=site, article=article, en_transit=False)
    if jusqua is not None:
        mouvements = mouvements.filter(date_reelle__lte=jusqua)
    return mouvements.aggregate(s=Sum("quantite"))["s"] or D("0")


def solde(site, article):
    trouve = Solde.objects.filter(site=site, article=article).first()
    return trouve.quantite if trouve else D("0")


def relue(commande):
    return Commande.objects.get(pk=commande.pk)


def operations():
    return Operation.objects.count()


def remplacer_une_livraison(chef, livree, *lignes, **options):
    options.setdefault("cle", uuid.uuid4())
    options.setdefault("motif", "quantité saisie à tort")
    return remplacer_livraison(
        chef, original=livree.operation_id, lignes=[(a.pk, q) for a, q in lignes], **options
    )


@pytest.fixture
def livree(gestionnaire, chef, client_awa, magasin, riz, mil):
    """Commande de 10 riz et 4 mil, livrée en entier (soldée) ; stock du magasin : 90 et 36."""
    entree(chef, magasin, (riz, "100"), (mil, "40"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "4"))
    return livraison(gestionnaire, commande, (riz, "10"), (mil, "4"))


# Livraison remplacée : reste à livrer et stock justes


def test_une_livraison_remplacee_laisse_un_reste_et_un_stock_justes(
    chef, livree, magasin, riz, mil
):
    avant = livree.operation.date_reelle
    assert relue(livree.commande).soldee_le is not None

    fait = remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"))

    assert not fait.deja_enregistre and fait.retours == ()
    original, contre, corrige = (
        fait.livraison.original,
        fait.livraison.contre_passation,
        fait.livraison.corrige,
    )
    assert original.pk == livree.operation_id and corrige.remplace_id == original.pk
    assert contre.nature == Nature.CONTRE_PASSATION and contre.annule_id == original.pk
    assert contre.date_reelle == original.date_reelle == avant  # date de l'original (T47x)
    assert Operation.objects.get(pk=original.pk).remplacee_par.pk == corrige.pk
    # Stock juste aujourd'hui et à chaque date : avant la livraison, après elle.
    assert solde(magasin, riz) == D("94") and solde(magasin, mil) == D("36")
    assert stock(magasin, riz, jusqua=avant - timedelta(seconds=1)) == D("100")
    assert stock(magasin, riz, jusqua=avant) == D("94")
    # Reste à livrer : seule la livraison corrigée compte ; la commande est rouverte.
    commande = relue(livree.commande)
    assert restes_par_article(commande) == {riz.pk: D("4"), mil.pk: D("0")}
    assert sommes_livrees(commande) == {
        ligne.pk: (D("6") if ligne.article_id == riz.pk else D("4"))
        for ligne in commande.lignes.all()
    }
    assert commande.soldee_le is None
    nouvelle = Livraison.objects.get(operation=corrige)
    assert {ll.ligne_commande.article_id: ll.quantite for ll in nouvelle.lignes.all()} == {
        riz.pk: D("6"),
        mil.pk: D("4"),
    }


def test_la_livraison_complete_apres_le_remplacement_solde_la_commande(
    gestionnaire, chef, livree, magasin, riz, mil
):
    remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"))
    livraison(gestionnaire, livree.commande, (riz, "4"))

    assert restes_par_article(livree.commande) == {riz.pk: D("0"), mil.pk: D("0")}
    assert relue(livree.commande).soldee_le is not None
    assert solde(magasin, riz) == D("90")


def test_une_livraison_remplacee_a_l_identique_garde_la_commande_soldee(
    chef, livree, magasin, riz, mil
):
    """Le reste est contrôlé sans l'original : 10 sur 10, commande soldée, passe (T621)."""
    fait = remplacer_une_livraison(chef, livree, (riz, "10"), (mil, "4"))

    assert relue(livree.commande).soldee_le is not None
    assert restes_par_article(livree.commande) == {riz.pk: D("0"), mil.pk: D("0")}
    assert solde(magasin, riz) == D("90")
    assert fait.livraison.corrige.date_reelle == livree.operation.date_reelle


def test_une_autre_date_donne_sa_date_a_la_commande_soldee(chef, livree, riz, mil):
    plus_tard = il_y_a(2)

    remplacer_une_livraison(chef, livree, (riz, "10"), (mil, "4"), date_reelle=plus_tard)

    assert relue(livree.commande).soldee_le == plus_tard  # recalculée, pas gardée (T621)


def test_le_corrige_part_d_un_autre_site_avec_le_motif_du_remplacement(
    chef, livree, magasin, depot, riz, mil
):
    entree(chef, depot, (riz, "20"), (mil, "20"))

    fait = remplacer_une_livraison(chef, livree, (riz, "10"), (mil, "4"), site=depot)

    corrige = fait.livraison.corrige
    assert corrige.site_id == depot.pk and fait.livraison.contre_passation.site_id == magasin.pk
    assert solde(magasin, riz) == D("100") and solde(depot, riz) == D("10")
    assert solde(depot, mil) == D("16") and solde(magasin, mil) == D("40")
    assert corrige.motif == "quantité saisie à tort"
    assert relue(livree.commande).soldee_le is not None


def test_le_corrige_depuis_un_depot_vide_passe_et_le_laisse_negatif(
    chef, livree, magasin, depot, riz, mil
):
    """Avant M-25 : « 2 lignes refusées », chacune avec son manque. Le corrigé part du
    dépôt vide, qui reste à un stock négatif ; le magasin retrouve le sien (ADR 0027)."""
    remplacer_une_livraison(chef, livree, (riz, "10"), (mil, "4"), site=depot)

    assert solde(depot, riz) == D("-10") and solde(depot, mil) == D("-4")
    assert solde(magasin, riz) == D("100") and solde(magasin, mil) == D("40")
    assert relue(livree.commande).soldee_le is not None


def test_un_site_d_un_autre_magasin_est_refuse(chef, livree, riz, mil):
    ailleurs = Site.objects.create(code="M2", nom="Magasin de Kalaban", nature=Site.Nature.MAGASIN)
    avant = operations()

    with pytest.raises(RefusMetier):
        remplacer_une_livraison(chef, livree, (riz, "10"), (mil, "4"), site=ailleurs)

    assert operations() == avant


def test_un_corrige_au_dela_du_reste_est_refuse_sans_rien_ecrire(chef, livree, riz, mil):
    avant = operations()

    with pytest.raises(RefusMetier, match="dépasse le reste"):
        remplacer_une_livraison(chef, livree, (riz, "11"), (mil, "4"))

    assert operations() == avant
    assert sommes_livrees(livree.commande)[
        livree.lignes.get(ligne_commande__article=riz).ligne_commande_id
    ] == D("10")


def test_un_corrige_qui_rend_le_stock_negatif_passe(gestionnaire, chef, client_awa, magasin, riz):
    """Avant M-25 : refusé sans rien écrire. Le corrigé de 15 passe et laisse −5."""
    entree(chef, magasin, (riz, "10"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "20"))
    livree = livraison(gestionnaire, commande, (riz, "10"))  # stock : 0

    remplacer_livraison(
        chef,
        original=livree.operation_id,
        cle=uuid.uuid4(),
        motif="erreur",
        lignes=[(riz.pk, "15")],
    )

    assert solde(magasin, riz) == D("-5")
    assert sommes_livrees(commande) == {commande.lignes.get().pk: D("15")}


# Mêmes refus qu'en M-18


def test_seul_le_superutilisateur_remplace(gestionnaire, livree, riz, mil):
    avant = operations()

    with pytest.raises(RefusMetier, match="superutilisateur"):
        remplacer_une_livraison(gestionnaire, livree, (riz, "6"), (mil, "4"))

    assert operations() == avant


def test_un_motif_vide_est_refuse(chef, livree, riz, mil):
    with pytest.raises(RefusMetier, match="motif"):
        remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"), motif="  ")


def test_un_original_n_est_remplace_qu_une_fois(chef, livree, riz, mil):
    premier = remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"))
    avant = operations()

    with pytest.raises(RefusMetier, match="déjà remplacée"):
        remplacer_une_livraison(chef, livree, (riz, "7"), (mil, "4"))

    assert operations() == avant
    # On remplace le corrigé : la chaîne continue.
    suite = remplacer_livraison(
        chef,
        original=premier.livraison.corrige,
        cle=uuid.uuid4(),
        motif="encore",
        lignes=[(riz.pk, "7"), (mil.pk, "4")],
    )
    assert suite.livraison.corrige.remplace_id == premier.livraison.corrige.pk
    assert restes_par_article(livree.commande)[riz.pk] == D("3")


def test_le_rejeu_de_la_cle_rend_le_remplacement_sans_rien_ecrire(chef, livree, riz, mil):
    cle = uuid.uuid4()
    premier = remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"), cle=cle)
    avant = operations()

    rejeu = remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"), cle=cle)

    assert rejeu.deja_enregistre and operations() == avant
    assert rejeu.livraison.corrige.pk == premier.livraison.corrige.pk
    assert rejeu.livraison.contre_passation.pk == premier.livraison.contre_passation.pk


def test_une_cle_deja_prise_par_un_autre_document_est_refusee(chef, livree, magasin, riz, mil):
    entree(chef, magasin, (riz, "1"))
    prise = Operation.objects.filter(nature=Nature.ENTREE).first().cle

    with pytest.raises(CleDejaUtilisee):
        remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"), cle=prise)


def test_ce_qui_n_est_pas_une_livraison_ou_une_contre_passation_est_refuse(
    chef, livree, magasin, riz, mil
):
    contre = remplacer_une_livraison(
        chef, livree, (riz, "6"), (mil, "4")
    ).livraison.contre_passation
    une_entree = Operation.objects.filter(nature=Nature.ENTREE).first()

    with pytest.raises(RefusMetier, match="n'est pas une livraison"):
        remplacer_livraison(
            chef, original=une_entree, cle=uuid.uuid4(), motif="x", lignes=[(riz.pk, "1")]
        )
    with pytest.raises(RefusMetier, match="contre-passation ne se remplace pas"):
        remplacer_livraison(
            chef, original=contre, cle=uuid.uuid4(), motif="x", lignes=[(riz.pk, "1")]
        )
    with pytest.raises(RefusMetier, match="Document inconnu"):
        remplacer_livraison(
            chef, original=999999, cle=uuid.uuid4(), motif="x", lignes=[(riz.pk, "1")]
        )


def test_le_geste_des_entrees_renvoie_vers_celui_des_commandes(chef, livree, riz):
    with pytest.raises(RefusMetier, match="geste des commandes"):
        remplacer_document(
            chef,
            original=livree.operation_id,
            cle=uuid.uuid4(),
            motif="x",
            lignes=[(riz.pk, "1")],
        )


def test_une_livraison_d_un_depot_se_remplace_sans_toucher_la_ligne_du_magasin(
    gestionnaire, chef, client_awa, magasin, depot, riz
):
    """Un article sur deux sites : deux lignes, deux livraisons d'un même geste ; remplacer
    celle du dépôt ne change que le reste de la ligne du dépôt (ADR 0022)."""
    entree(chef, magasin, (riz, "20"))
    entree(chef, depot, (riz, "20"))
    commande = creer_commande(
        gestionnaire,
        client=client_awa,
        magasin=magasin,
        date_reelle=il_y_a(20),
        cle=uuid.uuid4(),
        lignes=[
            LigneDemandee(article=riz.pk, quantite=D("6"), site=magasin.pk),
            LigneDemandee(article=riz.pk, quantite=D("4"), site=depot.pk),
        ],
    ).commande
    faites = livrer_depuis_sites(
        gestionnaire,
        commande.pk,
        date_reelle=il_y_a(10),
        cle=uuid.uuid4(),
        envois=[(magasin, [(riz.pk, "6")]), (depot, [(riz.pk, "4")])],
    )
    du_depot = next(x for x in faites.livraisons if x.operation.site_id == depot.pk)
    assert relue(commande).soldee_le is not None

    remplacer_livraison(
        chef,
        original=du_depot.operation_id,
        cle=uuid.uuid4(),
        motif="trois sacs seulement",
        lignes=[(riz.pk, "3", depot.pk)],  # la ligne est désignée par son site
    )

    par_site = {
        ligne.site_id: restes_a_livrer(commande)[ligne.pk] for ligne in commande.lignes.all()
    }
    assert par_site == {magasin.pk: D("0"), depot.pk: D("1")}
    assert solde(magasin, riz) == D("14") and solde(depot, riz) == D("17")
    assert relue(commande).soldee_le is None


# Une livraison qui a un retour


def test_une_livraison_qui_a_un_retour_ne_se_remplace_pas_sans_lui(
    gestionnaire, chef, livree, magasin, riz, mil
):
    rendu = retour(gestionnaire, livree, (riz, "2"))
    avant = operations()

    with pytest.raises(RefusMetier, match="retours") as refus:
        remplacer_une_livraison(chef, livree, (riz, "8"), (mil, "4"))

    assert refus.value.details["retours"] == [rendu.operation_id]
    assert operations() == avant and solde(magasin, riz) == D("92")


def test_une_livraison_remplacee_avec_son_retour_laisse_stock_reste_et_retournable_justes(
    gestionnaire, chef, livree, magasin, riz, mil
):
    rendu = retour(gestionnaire, livree, (riz, "2"))  # stock riz : 92

    fait = remplacer_une_livraison(
        chef,
        livree,
        (riz, "8"),
        (mil, "4"),
        retours=[RetourCorrige(original=rendu.operation_id, lignes=[(riz.pk, "1")])],
    )

    (retour_remplace,) = fait.retours
    assert retour_remplace.original.pk == rendu.operation_id
    assert retour_remplace.corrige.remplace_id == rendu.operation_id
    nouvelle = Livraison.objects.get(operation=fait.livraison.corrige)
    nouveau_retour = Retour.objects.get(operation=retour_remplace.corrige)
    assert nouveau_retour.livraison_id == nouvelle.pk and nouveau_retour.cause == "client"
    # Stock : 100 − 8 livrés + 1 rendu ; le reste ne tient pas compte d'un retour « client ».
    assert solde(magasin, riz) == D("93")
    assert restes_par_article(livree.commande)[riz.pk] == D("2")
    assert relue(livree.commande).soldee_le is None
    ligne = nouvelle.lignes.get(ligne_commande__article=riz)
    assert sommes_retournees(nouvelle)[ligne.pk] == D("1")
    # La livraison remplacée et son retour ne comptent plus : plus rien à rendre sur eux.
    assert sommes_retournees(livree)[livree.lignes.get(ligne_commande__article=riz).pk] == D("0")


def test_un_retour_corrige_de_cause_erreur_saisie_rouvre_le_reste(
    gestionnaire, chef, livree, magasin, riz, mil
):
    rendu = retour(gestionnaire, livree, (riz, "2"))

    remplacer_une_livraison(
        chef,
        livree,
        (riz, "8"),
        (mil, "4"),
        retours=[
            RetourCorrige(
                original=rendu.operation_id, lignes=[(riz.pk, "1")], cause="erreur_saisie"
            )
        ],
    )

    assert restes_par_article(livree.commande)[riz.pk] == D("3")  # 10 − 8 + 1


def test_un_retour_corrige_au_dela_de_la_livraison_corrigee_est_refuse(
    gestionnaire, chef, livree, riz, mil
):
    rendu = retour(gestionnaire, livree, (riz, "2"))
    avant = operations()

    with pytest.raises(RefusMetier, match="reste à rendre"):
        remplacer_une_livraison(
            chef,
            livree,
            (riz, "1"),
            (mil, "4"),
            retours=[RetourCorrige(original=rendu.operation_id, lignes=[(riz.pk, "2")])],
        )

    assert operations() == avant


def test_les_retours_donnes_sont_ceux_de_la_livraison_ni_plus_ni_moins(
    gestionnaire, chef, livree, riz, mil
):
    rendu = retour(gestionnaire, livree, (riz, "2"))
    autre = retour(gestionnaire, livree, (riz, "1"))
    avant = operations()

    with pytest.raises(RefusMetier, match="retours") as refus:  # un seul des deux
        remplacer_une_livraison(
            chef,
            livree,
            (riz, "8"),
            (mil, "4"),
            retours=[RetourCorrige(original=rendu.operation_id, lignes=[(riz.pk, "1")])],
        )
    assert refus.value.details["retours"] == [autre.operation_id]
    with pytest.raises(RefusMetier, match="n'est pas un retour"):  # un retour d'ailleurs
        remplacer_une_livraison(
            chef,
            livree,
            (riz, "8"),
            (mil, "4"),
            retours=[
                RetourCorrige(original=rendu.operation_id, lignes=[(riz.pk, "1")]),
                RetourCorrige(original=autre.operation_id, lignes=[(riz.pk, "1")]),
                RetourCorrige(original=livree.operation_id, lignes=[(riz.pk, "1")]),
            ],
        )
    assert operations() == avant


def test_deux_retours_corriges_sont_juges_ensemble_contre_le_livre(
    gestionnaire, chef, livree, magasin, riz, mil
):
    r1 = retour(gestionnaire, livree, (riz, "2"))
    r2 = retour(gestionnaire, livree, (riz, "1"))

    fait = remplacer_une_livraison(
        chef,
        livree,
        (riz, "5"),
        (mil, "4"),
        retours=[
            RetourCorrige(original=r1.operation_id, lignes=[(riz.pk, "3")]),
            RetourCorrige(original=r2.operation_id, lignes=[(riz.pk, "2")]),
        ],
    )

    assert len(fait.retours) == 2 and solde(magasin, riz) == D("100") - 5 + 5
    with pytest.raises(RefusMetier, match="reste à rendre"):  # 3 + 3 > 5
        remplacer_livraison(
            chef,
            original=fait.livraison.corrige,
            cle=uuid.uuid4(),
            motif="x",
            lignes=[(riz.pk, "5"), (mil.pk, "4")],
            retours=[
                RetourCorrige(original=fait.retours[0].corrige, lignes=[(riz.pk, "3")]),
                RetourCorrige(original=fait.retours[1].corrige, lignes=[(riz.pk, "3")]),
            ],
        )


def test_un_retour_ne_se_rattache_plus_a_une_livraison_remplacee(
    gestionnaire, chef, livree, riz, mil
):
    remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"))

    with pytest.raises(RefusMetier, match="remplacée par"):
        retour(gestionnaire, livree, (riz, "1"))


def test_le_rejeu_d_une_livraison_avec_retours_rend_tout_sans_rien_ecrire(
    gestionnaire, chef, livree, riz, mil
):
    rendu = retour(gestionnaire, livree, (riz, "2"))
    cle = uuid.uuid4()
    options = {
        "cle": cle,
        "retours": [RetourCorrige(original=rendu.operation_id, lignes=[(riz.pk, "1")])],
    }
    premier = remplacer_une_livraison(chef, livree, (riz, "8"), (mil, "4"), **options)
    avant = operations()

    rejeu = remplacer_une_livraison(chef, livree, (riz, "8"), (mil, "4"), **options)

    assert rejeu.deja_enregistre and operations() == avant
    assert [r.corrige.pk for r in rejeu.retours] == [r.corrige.pk for r in premier.retours]


# Annulation du non-livré remplacée


@pytest.fixture
def annulee(gestionnaire, chef, client_awa, magasin, riz):
    """Commande de 10 riz : 4 livrés, 6 annulés (rupture) : soldée ; stock du magasin : 0."""
    entree(chef, magasin, (riz, "4"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    livraison(gestionnaire, commande, (riz, "4"))
    return annuler_non_livre(
        gestionnaire,
        commande.pk,
        date_reelle=il_y_a(8),
        cle=uuid.uuid4(),
        cause="rupture",
        motif="plus de riz",
        lignes=[(riz.pk, "6")],
    ).annulation


def remplacer_une_annulation(chef, annulee, *lignes, **options):
    options.setdefault("cle", uuid.uuid4())
    options.setdefault("motif", "quantité annulée à tort")
    return remplacer_annulation(
        chef, original=annulee.operation_id, lignes=[(a.pk, q) for a, q in lignes], **options
    )


def test_une_annulation_remplacee_rouvre_un_reste_juste_sans_toucher_au_stock(
    chef, annulee, magasin, riz
):
    assert relue(annulee.commande).soldee_le is not None

    fait = remplacer_une_annulation(chef, annulee, (riz, "2"), cause="client")

    assert fait.contre_passation.nature == Nature.CONTRE_PASSATION
    assert not Mouvement.objects.filter(
        operation__in=[fait.contre_passation, fait.corrige]
    ).exists()
    nouvelle = Annulation.objects.get(operation=fait.corrige)
    assert nouvelle.cause == "client" and nouvelle.lignes.get().quantite == D("2")
    assert restes_par_article(annulee.commande) == {riz.pk: D("4")}  # 10 − 4 − 2
    assert relue(annulee.commande).soldee_le is None
    assert solde(magasin, riz) == D("0")


def test_une_annulation_remplacee_a_l_identique_garde_la_commande_soldee(chef, annulee, riz):
    remplacer_une_annulation(chef, annulee, (riz, "6"))

    assert relue(annulee.commande).soldee_le is not None
    assert restes_par_article(annulee.commande) == {riz.pk: D("0")}


def test_une_annulation_au_dela_du_reste_est_refusee(chef, annulee, riz):
    avant = operations()

    with pytest.raises(RefusMetier, match="dépasse le reste"):
        remplacer_une_annulation(chef, annulee, (riz, "7"))

    assert operations() == avant


def test_une_annulation_remplacee_garde_les_refus_de_m18(gestionnaire, chef, annulee, riz):
    with pytest.raises(RefusMetier, match="superutilisateur"):
        remplacer_une_annulation(gestionnaire, annulee, (riz, "2"))
    with pytest.raises(RefusMetier, match="motif"):
        remplacer_une_annulation(chef, annulee, (riz, "2"), motif="")
    cle = uuid.uuid4()
    remplacer_une_annulation(chef, annulee, (riz, "2"), cle=cle)
    avant = operations()
    with pytest.raises(RefusMetier, match="déjà remplacée"):
        remplacer_une_annulation(chef, annulee, (riz, "3"))
    assert remplacer_une_annulation(chef, annulee, (riz, "2"), cle=cle).deja_enregistre
    assert operations() == avant


def test_rouvrir_la_commande_d_un_client_archive_est_refuse(chef, annulee, client_awa, riz):
    Client.objects.filter(pk=client_awa.pk).update(archive=True)
    avant = operations()

    with pytest.raises(RefusMetier, match=r"archivé.*\(H57\)"):
        remplacer_une_annulation(chef, annulee, (riz, "2"))

    assert operations() == avant and relue(annulee.commande).soldee_le is not None


def test_rouvrir_le_reste_d_un_article_archive_est_refuse(chef, annulee, riz):
    Article.objects.filter(pk=riz.pk).update(archive=True)
    avant = operations()

    with pytest.raises(RefusMetier, match=r"archivé.*\(B3\)"):
        remplacer_une_annulation(chef, annulee, (riz, "2"))

    assert operations() == avant


def test_un_remplacement_qui_ne_rouvre_rien_passe_meme_avec_un_client_archive(
    chef, annulee, client_awa, riz
):
    Client.objects.filter(pk=client_awa.pk).update(archive=True)

    remplacer_une_annulation(chef, annulee, (riz, "6"), cause="erreur")

    assert relue(annulee.commande).soldee_le is not None


# Retour remplacé


def remplacer_un_retour(chef, rendu, *lignes, **options):
    options.setdefault("cle", uuid.uuid4())
    options.setdefault("motif", "quantité rendue à tort")
    return remplacer_retour(
        chef, original=rendu.operation_id, lignes=[(a.pk, q) for a, q in lignes], **options
    )


def test_un_retour_remplace_laisse_le_stock_et_le_retournable_justes(
    gestionnaire, chef, livree, magasin, riz
):
    rendu = retour(gestionnaire, livree, (riz, "2"))  # stock riz : 92

    fait = remplacer_un_retour(chef, rendu, (riz, "3"))

    assert solde(magasin, riz) == D("93")
    assert fait.corrige.remplace_id == rendu.operation_id
    nouveau = Retour.objects.get(operation=fait.corrige)
    assert nouveau.livraison_id == livree.pk and nouveau.cause == "client"
    ligne = livree.lignes.get(ligne_commande__article=riz)
    assert sommes_retournees(livree)[ligne.pk] == D("3")  # seul le corrigé compte
    assert relue(livree.commande).soldee_le is not None


def test_un_retour_remplace_ne_depasse_pas_le_livre_moins_les_autres_retours(
    gestionnaire, chef, livree, riz
):
    rendu = retour(gestionnaire, livree, (riz, "2"))
    retour(gestionnaire, livree, (riz, "3"))
    avant = operations()

    remplacer_un_retour(chef, rendu, (riz, "7"))  # 10 − 3 : permis, car l'original s'écarte
    with pytest.raises(RefusMetier, match="reste à rendre"):
        remplacer_un_retour(
            chef, Retour.objects.get(operation__remplace=rendu.operation_id), (riz, "8")
        )

    assert operations() == avant + 2


def test_changer_la_cause_d_un_retour_rouvre_ou_ferme_le_reste(gestionnaire, chef, livree, riz):
    rendu = retour(gestionnaire, livree, (riz, "2"))
    assert restes_par_article(livree.commande)[riz.pk] == D("0")

    rouvert = remplacer_un_retour(chef, rendu, (riz, "2"), cause="erreur_saisie")
    assert restes_par_article(livree.commande)[riz.pk] == D("2")
    assert relue(livree.commande).soldee_le is None

    remplacer_un_retour(
        chef, Retour.objects.get(operation=rouvert.corrige), (riz, "2"), cause="client"
    )
    assert restes_par_article(livree.commande)[riz.pk] == D("0")
    assert relue(livree.commande).soldee_le is not None


def test_un_retour_remplace_passe_meme_s_il_rend_un_stock_passe_negatif(
    gestionnaire, chef, livree, magasin, riz, client_awa
):
    """Avant M-25 : refusé (« rendrait le stock négatif »). Un sac de moins rendu alors que
    tout est reparti : le remplacement passe et laisse −1 (ADR 0027)."""
    rendu = retour(gestionnaire, livree, (riz, "2"))  # stock 92
    entree_vide = commander(gestionnaire, client_awa, magasin, (riz, "92"))
    livraison(gestionnaire, entree_vide, (riz, "92"), date=il_y_a(1))

    remplacer_un_retour(chef, rendu, (riz, "1"))

    assert solde(magasin, riz) == D("-1")


def test_un_retour_remplace_garde_les_refus_de_m18(gestionnaire, chef, livree, riz):
    rendu = retour(gestionnaire, livree, (riz, "2"))
    avant = operations()

    with pytest.raises(RefusMetier, match="superutilisateur"):
        remplacer_un_retour(gestionnaire, rendu, (riz, "1"))
    with pytest.raises(RefusMetier, match="motif"):
        remplacer_un_retour(chef, rendu, (riz, "1"), motif="")
    with pytest.raises(RefusMetier, match="Un retour porte au moins un article"):
        remplacer_retour(chef, original=rendu.operation_id, cle=uuid.uuid4(), motif="x", lignes=[])
    with pytest.raises(RefusMetier, match="précéder"):
        remplacer_un_retour(chef, rendu, (riz, "1"), date_reelle=il_y_a(3600))
    assert operations() == avant

    cle = uuid.uuid4()
    remplacer_un_retour(chef, rendu, (riz, "1"), cle=cle)
    assert remplacer_un_retour(chef, rendu, (riz, "1"), cle=cle).deja_enregistre
    with pytest.raises(RefusMetier, match="déjà remplacée"):
        remplacer_un_retour(chef, rendu, (riz, "1"))


def test_ce_qui_n_est_pas_un_retour_est_refuse(chef, livree, riz):
    with pytest.raises(RefusMetier, match="n'est pas un retour"):
        remplacer_retour(
            chef, original=livree.operation_id, cle=uuid.uuid4(), motif="x", lignes=[(riz.pk, "1")]
        )


# Concurrence (ADR 0008)


concurrence = pytest.mark.django_db(transaction=True)


@concurrence
def test_un_retour_en_cours_est_vu_par_le_remplacement_de_sa_livraison(
    gestionnaire, chef, livree, riz, mil
):
    """Le remplacement attend le verrou de la commande, puis voit le retour enregistré entre
    temps : la livraison n'est plus remplaçable sans lui (T620)."""
    autre = Fil(lambda: remplacer_une_livraison(chef, livree, (riz, "8"), (mil, "4")))

    with transaction.atomic():
        retour(gestionnaire, livree, (riz, "2"))
        assert autre.bloque(ligne="commandes_commande")

    erreur = autre.fin().erreur
    assert isinstance(erreur, RefusMetier) and "retours" in erreur.message
    assert Operation.objects.filter(nature=Nature.CONTRE_PASSATION).count() == 0


# `verifier_soldes` voit les écarts propres aux remplacements de commandes


def test_verifier_soldes_voit_un_retour_reste_sur_une_livraison_remplacee(
    gestionnaire, chef, livree, riz, mil, ecart_provoque
):
    remplacer_une_livraison(chef, livree, (riz, "6"), (mil, "4"))
    # Un chemin qui contourne le geste : le retour, vivant, rattaché à la livraison remplacée.
    from commandes.models import LigneRetour
    from stock.services import Ligne, enregistrer_operation

    ecrit = enregistrer_operation(
        chef,
        nature=Nature.RETOUR,
        site=livree.operation.site_id,
        date_reelle=il_y_a(4),
        cle=uuid.uuid4(),
        lignes=[Ligne(article=riz.pk, quantite=D("1"))],
        motif="contourné",
    ).operation
    rendu = Retour.objects.create(operation=ecrit, livraison=livree, cause="client")
    LigneRetour.objects.create(
        retour=rendu, ligne_livraison=livree.lignes.get(ligne_commande__article=riz), quantite=1
    )

    sortie = io.StringIO()
    with pytest.raises(CommandError):
        call_command("verifier_soldes", stdout=sortie)
    assert "retour non remplacé d'une livraison remplacée" in sortie.getvalue()


def test_verifier_soldes_voit_un_livre_au_dela_du_commande(chef, livree, riz, ecart_provoque):
    from commandes.models import LigneLivraison
    from stock.services import Ligne, enregistrer_operation

    ecrit = enregistrer_operation(
        chef,
        nature=Nature.LIVRAISON,
        site=livree.operation.site_id,
        date_reelle=il_y_a(4),
        cle=uuid.uuid4(),
        lignes=[Ligne(article=riz.pk, quantite=D("-1"))],
    ).operation
    en_trop = Livraison.objects.create(operation=ecrit, commande=livree.commande)
    LigneLivraison.objects.create(
        livraison=en_trop,
        ligne_commande=livree.lignes.get(ligne_commande__article=riz).ligne_commande,
        quantite=1,
    )

    sortie = io.StringIO()
    with pytest.raises(CommandError):
        call_command("verifier_soldes", stdout=sortie)
    assert "livré et annulé au-delà du commandé" in sortie.getvalue()


def test_un_document_remplace_ne_compte_plus_dans_l_archivage_d_un_article(
    gestionnaire, chef, client_awa, magasin, riz
):
    """Le déclencheur de `commandes/0009` et `controler_reste_a_livrer` lisent le reste sans
    l'original : une livraison remplacée par une plus petite laisse un reste qui bloque
    l'archivage ; un original compté avec son corrigé le cacherait (B3, T107)."""
    entree(chef, magasin, (riz, "10"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    livree = livraison(gestionnaire, commande, (riz, "10"))
    remplacer_livraison(
        chef, original=livree.operation_id, cle=uuid.uuid4(), motif="x", lignes=[(riz.pk, "6")]
    )
    autre = commander(gestionnaire, client_awa, magasin, (riz, "4"))
    livraison(gestionnaire, autre, (riz, "4"))  # le stock est nul : seul le reste retient
    assert restes_a_livrer(commande) == {commande.lignes.get().pk: D("4")}

    riz.archive = True
    with pytest.raises(ValidationError, match="reste à livrer"):  # le modèle
        riz.full_clean()
    with pytest.raises(IntegrityError, match="reste à livrer"), transaction.atomic():  # la base
        riz.save()


# L'état final se juge, pas un état intermédiaire (B12)


@pytest.fixture
def reprise(gestionnaire, chef, client_awa, magasin, riz):
    """Commande de 10 riz : livrée 10, reprise de 2 pour erreur de saisie, puis 2 livrés encore :
    livré 12, repris 2, reste nul, commande soldée ; stock du magasin : 10."""
    entree(chef, magasin, (riz, "20"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"))
    livree = livraison(gestionnaire, commande, (riz, "10"))
    rendu = retour(gestionnaire, livree, (riz, "2"), cause="erreur_saisie")
    livraison(gestionnaire, commande, (riz, "2"), date=il_y_a(3))
    assert relue(commande).soldee_le is not None
    return livree, rendu


def test_une_reprise_se_remplace_a_l_identique_meme_si_le_livre_depasse_le_commande_sans_elle(
    chef, reprise, magasin, riz
):
    _, rendu = reprise

    fait = remplacer_un_retour(chef, rendu, (riz, "2"), date_reelle=il_y_a(4))

    assert fait.corrige.remplace_id == rendu.operation_id
    assert relue(rendu.livraison.commande).soldee_le is not None
    assert solde(magasin, riz) == D("10")


def test_une_reprise_remplacee_par_un_retour_client_est_refusee_avec_son_motif(chef, reprise, riz):
    _, rendu = reprise
    avant = operations()

    with pytest.raises(RefusMetier, match="dépassent le commandé"):
        remplacer_un_retour(chef, rendu, (riz, "2"), cause="client")

    assert operations() == avant


def test_une_livraison_remplacee_a_l_identique_avec_sa_reprise_passe(chef, reprise, magasin, riz):
    livree, rendu = reprise

    fait = remplacer_une_livraison(
        chef,
        livree,
        (riz, "10"),
        retours=[RetourCorrige(original=rendu.operation_id, lignes=[(riz.pk, "2")])],
    )

    assert len(fait.retours) == 1 and solde(magasin, riz) == D("10")
    assert relue(livree.commande).soldee_le is not None
    assert restes_par_article(livree.commande) == {riz.pk: D("0")}


def test_la_reprise_corrigee_en_retour_client_ne_rend_plus_le_reste_a_la_livraison(
    chef, reprise, riz
):
    livree, rendu = reprise
    avant = operations()

    with pytest.raises(RefusMetier, match="dépasse le reste"):
        remplacer_une_livraison(
            chef,
            livree,
            (riz, "10"),
            retours=[
                RetourCorrige(original=rendu.operation_id, lignes=[(riz.pk, "2")], cause="client")
            ],
        )

    assert operations() == avant


def test_rouvrir_un_reste_d_article_archive_est_refuse_meme_si_la_commande_n_est_pas_soldee(
    gestionnaire, chef, client_awa, magasin, riz, mil
):
    entree(chef, magasin, (riz, "4"))
    commande = commander(gestionnaire, client_awa, magasin, (riz, "10"), (mil, "5"))
    livraison(gestionnaire, commande, (riz, "4"))
    annulee = annuler_non_livre(
        gestionnaire,
        commande.pk,
        date_reelle=il_y_a(8),
        cle=uuid.uuid4(),
        cause="rupture",
        motif="plus de riz",
        lignes=[(riz.pk, "6")],
    ).annulation
    assert relue(commande).soldee_le is None  # le mil reste à livrer
    Article.objects.filter(pk=riz.pk).update(archive=True)
    avant = operations()

    with pytest.raises(RefusMetier, match=r"archivé.*\(B3\)"):
        remplacer_une_annulation(chef, annulee, (riz, "2"))

    assert operations() == avant


def test_un_retour_remplace_par_un_autre_article_verrouille_les_deux(
    gestionnaire, chef, livree, magasin, riz, mil
):
    """Le corrigé peut porter d'autres articles que l'original : tout se verrouille d'un coup
    (ordre de `CONTEXT.md`) et le stock suit."""
    rendu = retour(gestionnaire, livree, (riz, "2"))

    remplacer_un_retour(chef, rendu, (mil, "1"))

    assert solde(magasin, riz) == D("90") and solde(magasin, mil) == D("37")
