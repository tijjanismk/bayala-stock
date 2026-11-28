"""M-11 : requêtes de stock et fiche article (ADR 0004, 0009 ; B4, B5, H46, T23).

Le scénario passe par le service de M-3 avec les natures directement, sauf
l'envoi et la réception, qui passent par leurs gestes (M-10) : seuls eux écrivent
du transit, avec leur `Transfert` et leur `Reception` (T73, T96).
Bamako est en UTC+0 toute l'année : la borne d'un jour est minuit.

Scénario, stocks calculés à la main (M1 magasin, D1 dépôt) :
  02/11 08:00  stock initial M1 : riz +100, mil +40 ; stock initial D1 : riz +50
  02/11 10:00  entrée M1 : riz +20
  02/11 23:59:59 livraison M1 : riz -30          fin du 02 : M1 riz 90, mil 40 ; D1 riz 50
  03/11 00:00  correction M1 : mil -5
  03/11 09:00  annulation M1 : aucun mouvement
  03/11 10:00  retour M1 : riz +4
  03/11 11:00  envoi D1 : D1 riz -20, M1 riz +20 en transit
                fin du 03 : M1 riz 94 (+20 en transit), mil 35 ; D1 riz 30
  04/11 09:00  réception M1 : M1 riz -20 en transit, M1 riz +18 (écart de 2)
  04/11 10:00  correction M1 : mil +2
                fin du 04 : M1 riz 112, mil 37 ; D1 riz 30 ; plus de transit
"""

import io
import uuid
from dataclasses import fields
from datetime import date, datetime
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from unites import unite

from commandes.livraisons import livrer
from commandes.models import Annulation, Commande, Livraison
from commandes.retours import recevoir_retour
from commandes.services import LigneDemandee, creer_commande
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.dates import FUSEAU
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.models import Nature, Solde
from stock.requetes import (
    LigneFiche,
    StockSite,
    StockTotal,
    fiche_article,
    stock_a_date,
    stock_present,
    stock_total,
    transit,
)
from stock.services import Ligne, enregistrer_operation
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db

J1, J2, J3 = date(2026, 11, 2), date(2026, 11, 3), date(2026, 11, 4)


def a(jour, heure, minute=0, seconde=0):
    return datetime(jour.year, jour.month, jour.day, heure, minute, seconde, tzinfo=FUSEAU)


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
def chef(django_user_model):
    return django_user_model.objects.create_superuser("chef", password="essai-local")


def utilisateur_du_depot(django_user_model, depot, nom, *, voir_tous=False):
    utilisateur = django_user_model.objects.create_user(nom, password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=depot)
    if voir_tous:
        utilisateur.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="comptes", codename="voir_stock_tous_sites"
            )
        )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


@pytest.fixture
def moussa(django_user_model, depot):
    """Gestionnaire du dépôt, sans `voir_stock_tous_sites`."""
    return utilisateur_du_depot(django_user_model, depot, "moussa")


@pytest.fixture
def fanta(django_user_model, depot):
    """Gestionnaire du dépôt, avec `voir_stock_tous_sites`."""
    return utilisateur_du_depot(django_user_model, depot, "fanta", voir_tous=True)


def jouer(utilisateur, nature, site, moment, *lignes, motif="", reference=""):
    """Un geste par le service de M-3, daté `moment` (la date du jour est `moment`)."""
    operation = enregistrer_operation(
        utilisateur,
        nature=nature,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[
            Ligne(
                article=article.pk,
                quantite=D(quantite),
                site=autre.pk if autre else None,
                en_transit=autre is not None,
            )
            for article, quantite, autre in (
                ligne if len(ligne) == 3 else (*ligne, None) for ligne in lignes
            )
        ],
        motif=motif,
        reference=reference,
        maintenant=moment,
    ).operation
    if nature in (Nature.LIVRAISON, Nature.ANNULATION):
        detail_de_commande(operation)
    return operation


def detail_de_commande(operation):
    """Le détail que `verifier_soldes` attend d'une livraison ou d'une annulation écrite
    par le service seul (M-8) : une commande soldée du magasin, sans ligne."""
    client, _ = Client.objects.get_or_create(nom="Client des essais")
    commande = Commande.objects.create(
        client=client,
        magasin_id=operation.site_id,
        auteur_id=operation.auteur_id,
        date_reelle=operation.date_reelle,
        cle=uuid.uuid4(),
        soldee_le=operation.date_reelle,
    )
    if operation.nature == Nature.LIVRAISON:
        Livraison.objects.create(operation=operation, commande=commande)
    else:
        Annulation.objects.create(operation=operation, commande=commande, cause="client")
    return operation


def livrer_par_le_geste(utilisateur, magasin, moment, article, quantite):
    """Une commande puis sa livraison par leurs gestes (M-6, M-7), datées `moment` : un
    retour (M-9) se rattache à une vraie ligne livrée."""
    client, _ = Client.objects.get_or_create(nom="Client des essais")
    commande = creer_commande(
        utilisateur,
        client=client,
        magasin=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[LigneDemandee(article=article.pk, quantite=D(quantite))],
        maintenant=moment,
    ).commande
    return livrer(
        utilisateur,
        commande,
        site=magasin,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
        maintenant=moment,
    ).livraison


def envoyer(utilisateur, origine, destination, moment, *lignes):
    """Un envoi par son geste (M-10), daté `moment`."""
    return envoyer_transfert(
        utilisateur,
        site=origine,
        site_destination=destination,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
        maintenant=moment,
    ).operation


def recevoir(utilisateur, envoi, site, moment, *lignes, motif=""):
    """La réception de `envoi` par son geste (M-10), datée `moment`."""
    return recevoir_transfert(
        utilisateur,
        transfert=envoi.pk,
        site=site,
        date_reelle=moment,
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
        motif=motif,
        maintenant=moment,
    ).operation


@pytest.fixture
def scenario(chef, magasin, depot, riz, mil):
    """Les huit natures (ADR 0003), dans l'ordre du docstring du module."""
    jouer(chef, Nature.STOCK_INITIAL, magasin, a(J1, 8), (riz, "100"), (mil, "40"),
          reference="ouverture.xlsx")  # fmt: skip
    jouer(chef, Nature.STOCK_INITIAL, depot, a(J1, 8), (riz, "50"), reference="depot.xlsx")
    jouer(chef, Nature.ENTREE, magasin, a(J1, 10), (riz, "20"), reference="BL 17")
    livree = livrer_par_le_geste(chef, magasin, a(J1, 23, 59, 59), riz, "30")
    jouer(chef, Nature.CORRECTION, magasin, a(J2, 0), (mil, "-5"), motif="sacs percés")
    jouer(chef, Nature.ANNULATION, magasin, a(J2, 9), motif="client parti")
    recevoir_retour(
        chef, livree.pk, site=magasin, date_reelle=a(J2, 10), cle=uuid.uuid4(), cause="client",
        motif="erreur de client", lignes=[(riz.pk, "4")], maintenant=a(J2, 10),
    )  # fmt: skip
    envoi = envoyer(chef, depot, magasin, a(J2, 11), (riz, "20"))
    recevoir(chef, envoi, magasin, a(J3, 9), (riz, "18"), motif="deux sacs manquent")
    jouer(chef, Nature.CORRECTION, magasin, a(J3, 10), (mil, "2"), motif="recompte")


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` après chaque scénario (ADR 0004, T55)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


def par_site(lignes):
    return {(x.site_id, x.article_id): (x.disponible, x.transit, x.total) for x in lignes}


def par_article(lignes):
    return {x.article_id: (x.disponible, x.transit, x.total) for x in lignes}


# Stocks à trois dates (critère 1)


def test_stock_a_trois_dates_egal_au_calcul_a_la_main(scenario, chef, magasin, depot, riz, mil):
    m, d, r, mi = magasin.pk, depot.pk, riz.pk, mil.pk
    assert par_site(stock_a_date(chef, J1)) == {
        (m, r): (D(90), D(0), D(90)),
        (m, mi): (D(40), D(0), D(40)),
        (d, r): (D(50), D(0), D(50)),
    }
    assert par_site(stock_a_date(chef, J2)) == {
        (m, r): (D(94), D(20), D(114)),
        (m, mi): (D(35), D(0), D(35)),
        (d, r): (D(30), D(0), D(30)),
    }
    assert par_site(stock_a_date(chef, J3)) == {
        (m, r): (D(112), D(0), D(112)),
        (m, mi): (D(37), D(0), D(37)),
        (d, r): (D(30), D(0), D(30)),
    }


def test_la_borne_du_jour_est_minuit_a_bamako(scenario, chef, magasin, mil, riz):
    """23:59:59 du jour compte (livraison), 00:00:00 du lendemain non (correction)."""
    au_j1 = par_site(stock_a_date(chef, J1, sites=[magasin.pk]))
    assert au_j1[(magasin.pk, riz.pk)][0] == D(90)  # livraison de 23:59:59 comptée
    assert au_j1[(magasin.pk, mil.pk)][0] == D(40)  # correction de 00:00 du 03 non comptée
    assert stock_a_date(chef, date(2026, 11, 1)) == []


def test_stock_total_compte_le_transit(scenario, chef, riz, mil):
    assert par_article(stock_total(chef, J2)) == {
        riz.pk: (D(124), D(20), D(144)),
        mil.pk: (D(35), D(0), D(35)),
    }
    # La réception sort l'écart de 2 du stock total (H37).
    assert par_article(stock_total(chef, J3))[riz.pk] == (D(142), D(0), D(142))


def test_transit_par_site(scenario, chef, magasin, riz):
    assert par_site(transit(chef, J2)) == {(magasin.pk, riz.pk): (D(0), D(20), D(20))}
    assert transit(chef, J3) == []
    assert transit(chef) == []


def test_restreindre_aux_sites_et_aux_articles(scenario, chef, depot, riz):
    lignes = stock_a_date(chef, J3, sites=[depot.pk], articles=[riz.pk])
    assert par_site(lignes) == {(depot.pk, riz.pk): (D(30), D(0), D(30))}


def test_l_annulation_n_ecrit_aucun_mouvement(scenario, chef, magasin):
    lignes = fiche_article(chef, Article.objects.get(code="MIL"), magasin)
    assert Nature.ANNULATION not in {ligne.nature for ligne in lignes}


# Fiche article (critère 2)


def test_fiche_article_d_un_site(scenario, chef, magasin, riz):
    lignes = fiche_article(chef, riz, magasin)

    assert [ligne.stock_apres for ligne in lignes] == [
        D(100), D(120), D(90), D(94), D(94), D(94), D(112)
    ]  # fmt: skip
    assert [ligne.nature for ligne in lignes] == [
        Nature.STOCK_INITIAL, Nature.ENTREE, Nature.LIVRAISON, Nature.RETOUR,
        Nature.ENVOI, Nature.RECEPTION, Nature.RECEPTION,
    ]  # fmt: skip
    assert [ligne.en_transit for ligne in lignes] == [False] * 4 + [True, True, False]
    reception = lignes[-1]
    assert reception.auteur == "chef"
    assert reception.motif == "deux sacs manquent"
    assert reception.date_reelle == a(J3, 9)
    assert reception.date_saisie is not None
    assert lignes[1].reference == "BL 17"
    assert all(ligne.site_id == magasin.pk for ligne in lignes)


def test_stock_apres_jamais_negatif_et_derniere_ligne_egale_au_solde(scenario, chef, riz, mil):
    for article in (riz, mil):
        lignes = fiche_article(chef, article)
        assert all(ligne.stock_apres >= 0 for ligne in lignes)
        derniers = {ligne.site_id: ligne.stock_apres for ligne in lignes}
        soldes = dict(Solde.objects.filter(article=article).values_list("site_id", "quantite"))
        assert derniers == soldes


def test_fiche_tous_sites_dans_l_ordre_des_dates(scenario, chef, magasin, depot, riz):
    lignes = fiche_article(chef, riz)
    assert {ligne.site_id for ligne in lignes} == {magasin.pk, depot.pk}
    cles = [(ligne.date_reelle, ligne.mouvement_id) for ligne in lignes]
    assert cles == sorted(cles)
    assert [x.stock_apres for x in lignes if x.site_id == depot.pk] == [D(50), D(30)]


def test_fiche_bornee_garde_le_stock_apres_de_tout_l_historique(scenario, chef, magasin, riz):
    lignes = fiche_article(chef, riz, magasin, depuis=J2, jusqua=J2)
    assert [ligne.stock_apres for ligne in lignes] == [D(94), D(94)]
    assert fiche_article(chef, riz, magasin, jusqua=J1)[-1].stock_apres == D(90)


# Périmètre (critères 3 et 4 : B5, H46)


def test_sans_le_droit_un_utilisateur_de_depot_ne_lit_pas_un_autre_site(
    scenario, moussa, magasin, depot, riz
):
    assert {ligne.site_id for ligne in stock_a_date(moussa, J2)} == {depot.pk}
    with pytest.raises(SiteNonAutorise):
        stock_a_date(moussa, J2, sites=[magasin.pk])
    assert par_article(stock_total(moussa, J2)) == {riz.pk: (D(30), D(0), D(30))}
    assert transit(moussa, J2) == []
    with pytest.raises(SiteNonAutorise):
        fiche_article(moussa, riz, magasin)
    # Hors du dépôt, seuls son envoi et la réception qui le solde (ADR 0009, M-10).
    ailleurs = [x for x in fiche_article(moussa, riz) if x.site_id != depot.pk]
    assert [(x.nature, x.site_id) for x in ailleurs] == [
        (Nature.ENVOI, magasin.pk), (Nature.RECEPTION, magasin.pk), (Nature.RECEPTION, magasin.pk)
    ]  # fmt: skip


def test_avec_le_droit_il_lit_les_quantites_sans_auteur_ni_motif(
    scenario, fanta, magasin, depot, riz, mil
):
    assert par_site(stock_a_date(fanta, J2)) == {
        (magasin.pk, riz.pk): (D(94), D(20), D(114)),
        (magasin.pk, mil.pk): (D(35), D(0), D(35)),
        (depot.pk, riz.pk): (D(30), D(0), D(30)),
    }
    assert par_site(transit(fanta, J2)) == {(magasin.pk, riz.pk): (D(0), D(20), D(20))}
    assert par_article(stock_total(fanta, J2))[riz.pk] == (D(124), D(20), D(144))
    for classe in (StockSite, StockTotal):
        noms = {champ.name for champ in fields(classe)}
        assert not noms & {"auteur", "motif", "operation_id", "reference"}
    # Le droit ne donne pas la fiche détaillée des autres sites (ADR 0009).
    with pytest.raises(SiteNonAutorise):
        fiche_article(fanta, riz, magasin)
    ailleurs = [x for x in fiche_article(fanta, riz) if x.site_id != depot.pk]
    assert {x.nature for x in ailleurs} == {Nature.ENVOI, Nature.RECEPTION}  # ADR 0009
    assert not fiche_article(fanta, Article.objects.get(code="MIL"))  # le mil n'a pas voyagé
    assert {"auteur", "motif"} <= {champ.name for champ in fields(LigneFiche)}


def test_un_compte_inactif_ou_un_site_mal_forme_ne_lit_rien(scenario, moussa, riz):
    with pytest.raises(SiteNonAutorise):
        fiche_article(moussa, riz, "abc")
    moussa.is_active = False
    moussa.save()
    assert stock_a_date(moussa, J3) == []
    assert stock_total(moussa, J3) == []
    assert fiche_article(moussa, riz) == []


# Site archivé (critère 5 : B4)


def test_le_stock_total_d_une_date_passee_compte_un_site_archive_depuis(chef, fanta, magasin, riz):
    ferme = Site.objects.create(
        code="D2", nom="Dépôt fermé", nature=Site.Nature.DEPOT, magasin=magasin
    )
    jouer(chef, Nature.STOCK_INITIAL, magasin, a(J1, 8), (riz, "5"))
    jouer(chef, Nature.STOCK_INITIAL, ferme, a(J1, 8), (riz, "10"))
    jouer(chef, Nature.CORRECTION, ferme, a(J2, 8), (riz, "-10"), motif="dépôt vidé")
    ferme.archive = True
    ferme.save()

    for utilisateur in (chef, fanta):
        assert par_article(stock_total(utilisateur, J1))[riz.pk] == (D(15), D(0), D(15))
        assert par_article(stock_total(utilisateur, J2))[riz.pk] == (D(5), D(0), D(5))
    assert par_site(stock_a_date(chef, J1))[(ferme.pk, riz.pk)] == (D(10), D(0), D(10))
    assert [x.stock_apres for x in fiche_article(chef, riz, ferme)] == [D(10), D(0)]


# Stock présent par `Solde` (ADR 0004)


def sans_zero_disponible(lignes):
    return {(x.site_id, x.article_id): x.disponible for x in lignes if x.disponible}


def test_stock_present_egal_au_stock_a_date_du_jour(scenario, chef, moussa, fanta, depot, riz):
    aujourdhui = date.today()
    for utilisateur in (chef, moussa, fanta):
        present = stock_present(utilisateur)
        assert sans_zero_disponible(present) == sans_zero_disponible(
            stock_a_date(utilisateur, aujourdhui)
        )
        assert all(x.transit == 0 for x in present)
    assert par_site(stock_present(moussa)) == {(depot.pk, riz.pk): (D(30), D(0), D(30))}
    assert len(stock_present(fanta)) == 3  # quantités des autres sites (H46)


# Site demandé hors périmètre, saisies mal formées (T49)


def test_un_site_demande_et_non_lisible_est_refuse_partout(scenario, moussa, magasin, depot, riz):
    inconnu = 999_999
    for site in (magasin.pk, inconnu, "abc", None):
        with pytest.raises(SiteNonAutorise):
            stock_a_date(moussa, J2, sites=[depot.pk, site])
        with pytest.raises(SiteNonAutorise):
            transit(moussa, J2, sites=[site])
        with pytest.raises(SiteNonAutorise):
            stock_present(moussa, sites=[site])
        with pytest.raises(SiteNonAutorise):
            fiche_article(moussa, riz, site if site is not None else "")


def test_un_article_mal_forme_est_un_refus_lisible(scenario, chef):
    with pytest.raises(RefusMetier, match="Article inconnu"):
        fiche_article(chef, "abc")
    with pytest.raises(RefusMetier, match="Article inconnu"):
        stock_a_date(chef, J2, articles=["abc"])


def test_un_jour_hors_du_calendrier_est_un_refus_lisible(scenario, chef, riz):
    with pytest.raises(RefusMetier, match="hors du calendrier"):
        stock_a_date(chef, date.max)
    with pytest.raises(RefusMetier, match="hors du calendrier"):
        stock_total(chef, date.max)
    with pytest.raises(RefusMetier, match="hors du calendrier"):
        fiche_article(chef, riz, jusqua=date.max)


# « Stock après » : ordre par date réelle, puis par id (T23, T85)


def test_une_livraison_saisie_apres_coup_se_range_a_sa_date_reelle(chef, magasin, riz):
    jouer(chef, Nature.STOCK_INITIAL, magasin, a(J1, 10), (riz, "10"))
    jouer(chef, Nature.ENTREE, magasin, a(J1, 12), (riz, "5"))
    jouer(chef, Nature.LIVRAISON, magasin, a(J1, 11), (riz, "-3"))  # saisie en dernier

    lignes = fiche_article(chef, riz, magasin)

    assert [x.nature for x in lignes] == [Nature.STOCK_INITIAL, Nature.LIVRAISON, Nature.ENTREE]
    assert [x.stock_apres for x in lignes] == [D(10), D(7), D(12)]
    assert lignes[1].mouvement_id > lignes[2].mouvement_id  # l'id ne décide pas ici


def test_a_date_reelle_egale_l_id_departage(chef, magasin, riz):
    moment = a(J1, 9)
    for quantite in ("10", "-2", "5", "-1"):
        nature = Nature.ENTREE if not quantite.startswith("-") else Nature.LIVRAISON
        jouer(chef, nature, magasin, moment, (riz, quantite))

    lignes = fiche_article(chef, riz, magasin)

    assert [x.mouvement_id for x in lignes] == sorted(x.mouvement_id for x in lignes)
    assert [x.stock_apres for x in lignes] == [D(10), D(8), D(13), D(12)]


def test_l_origine_lit_son_envoi_et_la_reception_qui_le_solde(
    scenario, moussa, magasin, depot, riz
):
    """ADR 0009 (T88, M-10) : quantités, opération, auteur et motif ; pas le stock du
    magasin (`stock_apres` vide)."""
    lignes = fiche_article(moussa, riz)
    depot_seul = [x for x in lignes if x.site_id == depot.pk]
    ailleurs = [x for x in lignes if x.site_id == magasin.pk]

    assert [x.stock_apres for x in depot_seul] == [D(50), D(30)]
    assert [(x.quantite, x.en_transit, x.stock_apres) for x in ailleurs] == [
        (D(20), True, None), (D(-20), True, None), (D(18), False, None)
    ]  # fmt: skip
    assert ailleurs[-1].motif == "deux sacs manquent" and ailleurs[-1].auteur == "chef"
    # Bornée à la période, et rien des autres gestes du magasin (livraison, retour…).
    assert {x.nature for x in ailleurs} == {Nature.ENVOI, Nature.RECEPTION}
    assert [x.nature for x in fiche_article(moussa, riz, depuis=J3) if x.site_id == magasin.pk] == [
        Nature.RECEPTION, Nature.RECEPTION
    ]  # fmt: skip
    assert [x.site_id for x in fiche_article(moussa, riz, depot)] == [depot.pk] * 2 + [
        magasin.pk
    ] * 3


def test_un_tiers_ne_lit_ni_l_envoi_ni_sa_reception(scenario, django_user_model, riz):
    tiers = Site.objects.create(code="M9", nom="Magasin tiers", nature=Site.Nature.MAGASIN)
    awa = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=awa, site=tiers)

    assert fiche_article(awa, riz) == []


def test_un_site_qui_n_a_que_du_transit(chef, magasin, depot, riz):
    jouer(chef, Nature.STOCK_INITIAL, magasin, a(J1, 8), (riz, "10"))
    envoyer(chef, magasin, depot, a(J1, 9), (riz, "4"))

    lignes = fiche_article(chef, riz, depot)

    assert [(x.en_transit, x.stock_apres) for x in lignes] == [(True, D(0))]
    assert not Solde.objects.filter(site=depot, article=riz).exists()
    assert (depot.pk, riz.pk) not in par_site(stock_present(chef))
    assert par_site(transit(chef, J1)) == {(depot.pk, riz.pk): (D(0), D(4), D(4))}
