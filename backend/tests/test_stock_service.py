"""M-3 : le service unique qui enregistre une opération (ADR 0004, 0007, 0002 ; B6, B7).

Aucun geste métier encore : les tests passent par un geste d'essai, une entrée
pour les quantités positives et une correction motivée pour les retraits.
Les tests de concurrence tiennent une transaction dans le fil principal et
vérifient que la seconde, dans un autre fil, attend un verrou (T70).
"""

import io
import threading
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone
from fils import Fil
from plancher import creuser
from unites import unite

from commandes.models import Annulation, Commande, Livraison
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Client, Site
from stock.models import Mouvement, Nature, Operation, Solde, Transfert
from stock.services import CleDejaUtilisee, Ligne, StockApres, enregistrer_operation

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
def chef(django_user_model):
    """Superutilisateur : tous les sites et tous les droits, antidater compris."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin, sans droit d'antidater."""
    utilisateur = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    return utilisateur


def donner_droit(utilisateur, codename):
    utilisateur.user_permissions.add(
        Permission.objects.get(content_type__app_label="stock", codename=codename)
    )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


def geste(utilisateur, site, *lignes, date=None, cle=None, nature=None, maintenant=None):
    """Geste d'essai : `lignes` en (article, quantité) ou en `Ligne`."""
    lignes = [
        ligne if isinstance(ligne, Ligne) else Ligne(article=ligne[0].pk, quantite=D(ligne[1]))
        for ligne in lignes
    ]
    if nature is None and any(ligne.en_transit for ligne in lignes):
        nature = Nature.ENVOI  # seuls l'envoi et la réception écrivent du transit (T73, M-10)
    if nature is None:
        nature = Nature.ENTREE if all(ligne.quantite > 0 for ligne in lignes) else Nature.CORRECTION
    enregistrement = enregistrer_operation(
        utilisateur,
        nature=nature,
        site=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=lignes,
        motif="" if nature == Nature.ENTREE else "essai",
        maintenant=maintenant,
    )
    if nature == Nature.ENVOI and not enregistrement.deja_enregistree:
        # Le détail que `verifier_soldes` attend du transit (M-10).
        destination = next(ligne.site for ligne in lignes if ligne.en_transit)
        Transfert.objects.create(
            operation=enregistrement.operation, site_destination_id=destination
        )
    if nature in (Nature.LIVRAISON, Nature.ANNULATION) and not enregistrement.deja_enregistree:
        detail_de_commande(enregistrement.operation)
    return enregistrement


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


def solde(site, article):
    return (
        Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True).first()
    )


def comptes():
    return Operation.objects.count(), Mouvement.objects.count(), Solde.objects.count()


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` après chaque scénario (ADR 0004, T55)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


# Enregistrement


def test_une_entree_ecrit_l_operation_ses_mouvements_et_tient_le_solde(chef, magasin, riz, mil):
    resultat = geste(chef, magasin, (riz, "10"), (mil, "2.5"))

    assert not resultat.deja_enregistree
    operation = Operation.objects.get()
    assert resultat.operation == operation
    assert operation.auteur == chef and operation.site == magasin
    assert operation.date_saisie is not None  # posée par la base (H58)
    assert solde(magasin, riz) == D("10") and solde(magasin, mil) == D("2.5")


def test_la_date_reelle_est_recopiee_sur_chaque_mouvement(chef, magasin, depot, riz):
    date = timezone.now() - timedelta(minutes=5)
    geste(chef, magasin, (riz, "10"), date=date)
    resultat = geste(
        chef,
        magasin,
        Ligne(article=riz.pk, quantite=D("-4")),
        Ligne(article=riz.pk, quantite=D("4"), site=depot.pk, en_transit=True),
        nature=Nature.ENVOI,
    )

    operation = Operation.objects.get(pk=resultat.operation.pk)
    dates = set(operation.mouvements.values_list("date_reelle", flat=True))
    assert dates == {operation.date_reelle}
    assert operation.mouvements.count() == 2
    assert solde(magasin, riz) == D("6")


def test_une_operation_sans_ligne_est_permise(chef, magasin):
    # L'annulation du non-livré n'écrit aucun mouvement (M-8) ; chaque geste dira s'il en exige.
    resultat = geste(chef, magasin, nature=Nature.ANNULATION)

    assert resultat.operation.mouvements.count() == 0


# Refus


def test_un_retrait_au_dela_du_stock_passe_et_rend_le_stock_ecrit(chef, magasin, riz):
    """Avant M-25 : refusé avec l'article et le manque. Le stock ne refuse plus (ADR 0027)."""
    geste(chef, magasin, (riz, "3"))

    resultat = geste(chef, magasin, (riz, "-5"))

    assert solde(magasin, riz) == D("-2")
    assert resultat.stocks == (StockApres(1, magasin.pk, riz.pk, D("-2")),)


def test_les_refus_sont_donnes_ligne_par_ligne(chef, magasin, riz, mil):
    """Le stock ne refuse plus (ADR 0027) : le refus du rang 1 vient du plancher du riz, jugé
    sous le verrou des soldes, après ceux des articles archivés (rangs 2 et 4), jugés
    avant : les refus sont rendus triés par rang. La ligne du mil, au-delà de son stock,
    n'est pas refusée."""
    geste(chef, magasin, (riz, "1"))
    creuser(chef, magasin, riz)
    huile = Article.objects.create(code="HUILE", nom="Huile", unite_id=unite("sac"), archive=True)
    sel = Article.objects.create(code="SEL", nom="Sel", unite_id=unite("sac"), archive=True)
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        geste(chef, magasin, (riz, "-2"), (huile, "-1"), (mil, "-1"), (sel, "-1"))

    lignes = refus.value.details["lignes"]
    assert [(ligne["rang"], ligne["code"]) for ligne in lignes] == [
        (1, "RIZ50"),
        (2, "HUILE"),
        (4, "SEL"),
    ]
    assert "RIZ50" in lignes[0]["message"] and "ne descend pas sous" in lignes[0]["message"]
    assert "archivé" in lignes[1]["message"] and "archivé" in lignes[2]["message"]
    assert all(ligne["manque"] is None and ligne["disponible"] is None for ligne in lignes)
    assert all(ligne["site_id"] == magasin.pk and not ligne["en_transit"] for ligne in lignes)
    assert refus.value.message == "3 lignes refusées."
    assert comptes() == avant  # rien n'est écrit, la ligne du mil non plus


def test_une_operation_refusee_n_ecrit_rien(chef, magasin, depot, riz, mil):
    geste(chef, magasin, (riz, "1"))
    creuser(chef, magasin, riz)  # le retrait de 2 riz sera refusé au plancher
    avant = comptes()

    with pytest.raises(RefusMetier):
        # mil n'a encore aucun solde : le service le crée à zéro avant de refuser.
        geste(
            chef,
            magasin,
            (riz, "-2"),
            (mil, "-1"),
            Ligne(article=mil.pk, quantite=D("5"), site=depot.pk, en_transit=True),
        )

    assert comptes() == avant
    assert solde(magasin, mil) is None


def test_un_site_non_autorise_est_refuse(awa, depot, riz):
    with pytest.raises(SiteNonAutorise):
        geste(awa, depot, (riz, "1"))
    assert comptes() == (0, 0, 0)


def test_un_site_archive_est_refuse(chef, riz):
    ferme = Site.objects.create(code="M9", nom="Magasin fermé", nature="magasin", archive=True)

    with pytest.raises(SiteNonAutorise):
        geste(chef, ferme, (riz, "1"))


def test_une_ligne_en_transit_sur_un_site_hors_perimetre_n_est_pas_refusee(
    awa, magasin, depot, riz
):
    # Le transit chez le destinataire découle de l'opération (ADR 0002) : c'est au geste de juger.
    geste(awa, magasin, (riz, "5"))

    geste(
        awa,
        magasin,
        Ligne(article=riz.pk, quantite=D("-2")),
        Ligne(article=riz.pk, quantite=D("2"), site=depot.pk, en_transit=True),
        nature=Nature.ENVOI,
    )

    assert solde(magasin, riz) == D("3")


def test_un_article_archive_est_refuse(chef, magasin):
    sel = Article.objects.create(code="SEL", nom="Sel", unite_id=unite("sac"), archive=True)

    with pytest.raises(RefusMetier, match="archivé"):
        geste(chef, magasin, (sel, "1"))
    assert comptes() == (0, 0, 0)


def test_une_date_future_est_refusee(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="futur"):
        geste(chef, magasin, (riz, "1"), date=timezone.now() + timedelta(hours=1))


def test_la_veille_demande_le_droit_antidater(awa, magasin, riz):
    maintenant = timezone.now()
    veille = maintenant - timedelta(days=1)

    with pytest.raises(RefusMetier, match="antidater"):
        geste(awa, magasin, (riz, "1"), date=veille, maintenant=maintenant)

    awa = donner_droit(awa, "antidater")
    geste(awa, magasin, (riz, "1"), date=veille, maintenant=maintenant)
    with pytest.raises(RefusMetier, match="antidater long"):
        geste(awa, magasin, (riz, "1"), date=maintenant - timedelta(days=3), maintenant=maintenant)


def test_les_deux_droits_d_antidater_sont_declares():
    codes = set(
        Permission.objects.filter(content_type__app_label="stock").values_list(
            "codename", flat=True
        )
    )
    assert {"antidater", "antidater_long"} <= codes


def test_une_sortie_antidatee_qui_rend_un_jour_passe_negatif_passe(chef, magasin, riz):
    """Avant M-25 : refusée (« pas à la date choisie », T71). Une date passée ne refuse plus
    rien (ADR 0027) ; le constat est le stock présent, pas celui du jour visé (T1042)."""
    maintenant = timezone.now()
    avant_hier = maintenant - timedelta(days=2)
    geste(chef, magasin, (riz, "5"), date=avant_hier, maintenant=maintenant)
    geste(chef, magasin, (riz, "10"), date=maintenant - timedelta(days=1), maintenant=maintenant)

    resultat = geste(
        chef,
        magasin,
        (riz, "-8"),
        date=avant_hier + timedelta(minutes=1),
        maintenant=maintenant,
    )

    assert solde(magasin, riz) == D("7")
    assert resultat.stocks == (StockApres(1, magasin.pk, riz.pk, D("7")),)


def test_un_geste_date_avant_le_stock_initial_de_son_site_est_refuse(chef, magasin, depot, riz):
    maintenant = timezone.now()
    ouverture = maintenant - timedelta(hours=2)
    geste(
        chef,
        magasin,
        (riz, "10"),
        date=ouverture,
        nature=Nature.STOCK_INITIAL,
        maintenant=maintenant,
    )

    with pytest.raises(RefusMetier, match="stock initial du site"):
        geste(
            chef, magasin, (riz, "1"), date=ouverture - timedelta(minutes=1), maintenant=maintenant
        )

    geste(chef, magasin, (riz, "1"), date=ouverture, maintenant=maintenant)  # égalité permise
    # Un site sans stock initial n'impose rien.
    geste(chef, depot, (riz, "1"), date=ouverture - timedelta(minutes=1), maintenant=maintenant)


def test_le_meme_article_deux_fois_dans_une_operation_est_refuse(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="qu'une fois"):
        geste(chef, magasin, (riz, "1"), (riz, "2"))


def test_une_quantite_nulle_ou_flottante_est_refusee(chef, magasin, riz):
    with pytest.raises(RefusMetier):
        geste(chef, magasin, Ligne(article=riz.pk, quantite=D("0")))
    with pytest.raises(RefusMetier):
        geste(chef, magasin, Ligne(article=riz.pk, quantite=1.5))


def test_une_ligne_hors_transit_sur_un_autre_site_est_refusee(chef, magasin, depot, riz):
    # ADR 0002 et 0003 : hors transit, tout mouvement est sur le site de l'opération.
    with pytest.raises(RefusMetier) as refus:
        geste(chef, magasin, Ligne(article=riz.pk, quantite=D("1"), site=depot.pk))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 1 and ligne["site_id"] == depot.pk and not ligne["en_transit"]
    assert "site de l'opération" in ligne["message"]
    assert comptes() == (0, 0, 0)


def test_le_site_archive_d_une_ligne_est_refuse(chef, magasin, riz):
    ferme = Site.objects.create(
        code="D9", nom="Dépôt fermé", nature="depot", magasin=magasin, archive=True
    )

    with pytest.raises(RefusMetier) as refus:
        geste(chef, magasin, Ligne(article=riz.pk, quantite=D("1"), site=ferme.pk, en_transit=True))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["en_transit"] and "archivé" in ligne["message"]


@pytest.mark.parametrize("nature", [Nature.ENTREE, Nature.CORRECTION, Nature.RETOUR])
def test_une_ligne_en_transit_hors_envoi_et_reception_est_refusee_avant_toute_ecriture(
    chef, magasin, depot, riz, nature
):
    """Sinon le site de la ligne en transit lirait l'opération, son auteur et son motif (T73)."""
    geste(chef, magasin, (riz, "10"))
    avant = comptes()

    with pytest.raises(RefusMetier, match="Seuls l'envoi et la réception"):
        geste(
            chef,
            magasin,
            Ligne(article=riz.pk, quantite=D("-2")),
            Ligne(article=riz.pk, quantite=D("2"), site=depot.pk, en_transit=True),
            nature=nature,
        )

    assert comptes() == avant


@pytest.mark.parametrize("valeur", ["1.0005", "0.0004", "0.005", "1E+12", "-1E+12"])
def test_une_quantite_hors_de_numeric_12_3_est_refusee_avant_toute_ecriture(
    chef, magasin, riz, valeur
):
    with pytest.raises(RefusMetier):
        geste(chef, magasin, Ligne(article=riz.pk, quantite=D(valeur)))
    assert comptes() == (0, 0, 0)


def test_un_solde_qui_deborderait_numeric_12_3_est_refuse(chef, magasin, riz):
    geste(chef, magasin, (riz, "999999999.99"))

    with pytest.raises(RefusMetier, match="ne dépasse pas") as refus:
        geste(chef, magasin, (riz, "1"))
    assert refus.value.details["lignes"][0]["code"] == "RIZ50"
    assert comptes() == (1, 1, 1)


def test_une_correction_sans_motif_est_refusee(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="porte un motif"):
        enregistrer_operation(
            chef,
            nature=Nature.CORRECTION,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[Ligne(article=riz.pk, quantite=D("1"))],
            motif="  ",
        )


def test_un_article_inconnu_est_refuse(chef, magasin):
    with pytest.raises(RefusMetier, match="Article inconnu"):
        geste(chef, magasin, Ligne(article=987654, quantite=D("1")))


def test_une_nature_inconnue_est_refusee(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="Nature"):
        geste(chef, magasin, (riz, "1"), nature="vente")


def test_une_cle_qui_n_est_pas_un_uuid_est_refusee(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="UUID"):
        geste(chef, magasin, (riz, "1"), cle="pas-une-cle")


def test_un_utilisateur_inactif_est_refuse(awa, magasin, riz):
    awa.is_active = False
    awa.save()

    with pytest.raises(SiteNonAutorise):
        geste(awa, magasin, (riz, "1"))


# Clé d'idempotence (ADR 0007, B6)


def test_le_rejeu_rend_l_operation_comme_le_premier_envoi(chef, magasin, riz):
    cle = uuid.uuid4()
    premier = geste(chef, magasin, (riz, "40"), cle=cle).operation

    second = geste(chef, magasin, (riz, "40"), cle=cle).operation

    for champ in ("pk", "date_reelle", "date_saisie", "nature", "auteur_id", "cle"):
        assert getattr(premier, champ) == getattr(second, champ)
    assert premier.date_reelle.utcoffset() == second.date_reelle.utcoffset()


def test_la_meme_cle_pour_une_autre_nature_est_refusee(chef, magasin, riz):
    cle = uuid.uuid4()
    geste(chef, magasin, (riz, "40"), cle=cle)

    with pytest.raises(CleDejaUtilisee):
        geste(chef, magasin, (riz, "-1"), cle=cle)
    assert comptes() == (1, 1, 1)


def test_un_second_stock_initial_est_refuse_et_n_est_pas_pris_pour_un_doublon_de_cle(
    chef, magasin, riz
):
    geste(chef, magasin, (riz, "1"), nature=Nature.STOCK_INITIAL)

    with pytest.raises(RefusMetier, match="déjà son stock initial"):
        geste(chef, magasin, (riz, "1"), nature=Nature.STOCK_INITIAL)
    assert comptes() == (1, 1, 1)


def test_la_meme_cle_envoyee_deux_fois_rend_la_meme_operation(chef, magasin, riz):
    cle = uuid.uuid4()
    premier = geste(chef, magasin, (riz, "40"), cle=cle)

    second = geste(chef, magasin, (riz, "40"), cle=cle)

    assert second.deja_enregistree
    assert second.operation.pk == premier.operation.pk
    assert comptes() == (1, 1, 1)
    assert solde(magasin, riz) == D("40")


def test_la_meme_cle_par_un_autre_auteur_est_refusee(chef, awa, magasin, riz):
    cle = uuid.uuid4()
    geste(chef, magasin, (riz, "40"), cle=cle)

    with pytest.raises(CleDejaUtilisee):
        geste(awa, magasin, (riz, "40"), cle=cle)
    assert comptes() == (1, 1, 1)


# Concurrence (deux connexions)


concurrence = pytest.mark.django_db(transaction=True)


@concurrence
def test_deux_retraits_simultanes_du_dernier_carton_passent_l_un_apres_l_autre(chef, magasin, riz):
    """Avant M-25 : le second était refusé. Le verrou du solde reste, le refus non
    (ADR 0027) : le second attend, relit le solde à jour, puis passe ; aucun n'est perdu."""
    geste(chef, magasin, (riz, "1"))
    autre = Fil(lambda: geste(chef, magasin, (riz, "-1")))

    with transaction.atomic():
        geste(chef, magasin, (riz, "-1"))
        assert autre.bloque(insertion="stock_solde")

    fini = autre.fin()
    assert fini.erreur is None
    assert fini.resultat.stocks == (StockApres(1, magasin.pk, riz.pk, D("-1")),)
    assert solde(magasin, riz) == D("-1")
    assert Operation.objects.count() == 3


@concurrence
def test_deux_operations_croisees_sur_les_deux_memes_articles_ne_s_interbloquent_pas(
    chef, magasin, depot, riz, mil
):
    geste(chef, magasin, (riz, "5"), (mil, "5"))

    def croisee(premier, second):
        return geste(
            chef,
            magasin,
            Ligne(article=premier.pk, quantite=D("-1")),
            Ligne(article=second.pk, quantite=D("-1")),
            Ligne(article=premier.pk, quantite=D("1"), site=depot.pk, en_transit=True),
            Ligne(article=second.pk, quantite=D("1"), site=depot.pk, en_transit=True),
            nature=Nature.ENVOI,
        )

    # Mêmes articles, ordre inverse : la seconde attend le premier solde, sans interblocage.
    autre = Fil(lambda: croisee(mil, riz))
    with transaction.atomic():
        croisee(riz, mil)
        assert autre.bloque(insertion="stock_solde")

    assert autre.fin().erreur is None
    assert solde(magasin, riz) == D("3") and solde(magasin, mil) == D("3")


@concurrence
def test_la_meme_cle_envoyee_deux_fois_en_meme_temps_donne_une_seule_operation(chef, magasin, riz):
    cle = uuid.uuid4()
    autre = Fil(lambda: geste(chef, magasin, (riz, "40"), cle=cle))

    with transaction.atomic():
        premier = geste(chef, magasin, (riz, "40"), cle=cle)
        assert autre.bloque(insertion="stock_solde")

    second = autre.fin().resultat
    assert second.deja_enregistree and second.operation.pk == premier.operation.pk
    assert Operation.objects.count() == 1 and solde(magasin, riz) == D("40")


@concurrence
def test_la_meme_cle_en_meme_temps_sur_deux_sites_passe_par_l_index_unique(
    chef, magasin, depot, riz
):
    # Aucun verrou commun : c'est l'index unique qui fait attendre, puis échouer, le second.
    cle = uuid.uuid4()
    autre = Fil(lambda: geste(chef, depot, (riz, "7"), cle=cle))

    with transaction.atomic():
        premier = geste(chef, magasin, (riz, "40"), cle=cle)
        assert autre.bloque(insertion="stock_operation")

    second = autre.fin().resultat
    assert second.deja_enregistree and second.operation.pk == premier.operation.pk
    assert Operation.objects.count() == 1 and solde(depot, riz) is None


@concurrence
def test_deux_operations_croisees_lancees_ensemble_ne_s_interbloquent_jamais(
    chef, magasin, depot, riz, mil
):
    geste(chef, magasin, (riz, "20"), (mil, "20"))
    geste(chef, depot, (riz, "20"), (mil, "20"))

    def croisee(depart, site, autre_site, premier, second):
        def lancer():
            depart.wait(timeout=5)
            return geste(
                chef,
                site,
                Ligne(article=premier.pk, quantite=D("-1")),
                Ligne(article=second.pk, quantite=D("-1")),
                Ligne(article=premier.pk, quantite=D("1"), site=autre_site.pk, en_transit=True),
                Ligne(article=second.pk, quantite=D("1"), site=autre_site.pk, en_transit=True),
                nature=Nature.ENVOI,
            )

        return lancer

    for i in range(10):
        depart = threading.Barrier(2)
        # Même site et articles en ordre inverse, ou deux sites qui se citent l'un l'autre.
        site, destinataire = (magasin, depot) if i % 2 else (depot, magasin)
        fils = [
            Fil(croisee(depart, magasin, depot, riz, mil)),
            Fil(croisee(depart, site, destinataire, mil, riz)),
        ]
        for fil in fils:
            fil.start()
        # Un interblocage remonterait en `OperationalError` dans l'un des fils.
        assert [fil.fin().erreur for fil in fils] == [None, None]

    # Fils 1 : magasin −1 riz, −1 mil (×10) ; fil 2 : moitié sur le magasin, moitié sur le dépôt.
    assert solde(magasin, riz) == D("5") and solde(magasin, mil) == D("5")
    assert solde(depot, riz) == D("15") and solde(depot, mil) == D("15")


@concurrence
def test_deux_operations_sur_le_meme_site_et_des_articles_differents_ne_s_attendent_pas(
    chef, magasin, riz, mil
):
    geste(chef, magasin, (riz, "5"), (mil, "5"))
    autre = Fil(lambda: geste(chef, magasin, (mil, "-1")))

    with transaction.atomic():
        geste(chef, magasin, (riz, "-1"))
        # Le fil finit sans attendre de verrou, si lent soit-il : l'attente est par solde (T70).
        assert not autre.bloque(insertion="stock_solde")
        assert autre.fin().erreur is None

    assert solde(magasin, riz) == D("4") and solde(magasin, mil) == D("4")


@concurrence
def test_un_archivage_du_site_attend_la_fin_de_l_operation_puis_est_refuse(chef, magasin, riz):
    geste(chef, magasin, (riz, "3"))

    def archiver():
        Site.objects.filter(pk=magasin.pk).update(archive=True)

    autre = Fil(archiver)
    with transaction.atomic():
        # Sans mouvement, seul le verrou du service (T70) tient le site, pas celui de T56.
        geste(chef, magasin, nature=Nature.ANNULATION)
        assert autre.bloque(ligne="referentiels_site")

    erreur = autre.fin().erreur
    assert isinstance(erreur, IntegrityError) and "encore du stock" in str(erreur)
    assert not Site.objects.get(pk=magasin.pk).archive


# Date de saisie donnée par un superutilisateur (H58, T164)


def entree_datee(utilisateur, site, riz, date_saisie, date_reelle=None):
    return enregistrer_operation(
        utilisateur,
        nature=Nature.ENTREE,
        site=site,
        date_reelle=date_reelle or timezone.now() - timedelta(hours=2),
        cle=uuid.uuid4(),
        lignes=[Ligne(article=riz.pk, quantite=D("3"))],
        date_saisie=date_saisie,
    )


def test_le_service_garde_la_date_de_saisie_d_un_superutilisateur(chef, magasin, riz):
    date_reelle = timezone.now() - timedelta(hours=2)
    date_saisie = date_reelle + timedelta(minutes=30)

    operation = entree_datee(chef, magasin, riz, date_saisie, date_reelle).operation

    assert operation.date_saisie == date_saisie


def test_le_service_refuse_une_date_de_saisie_venue_d_un_autre_compte(awa, magasin, riz):
    awa = donner_droit(awa, "saisir_entree")
    avant = Operation.objects.count()

    # Date réelle « maintenant » : avec « maintenant − 2 h », entre 00 h et 02 h à Bamako,
    # le geste tombait la veille et le refus « antidater » passait devant celui-ci.
    maintenant = timezone.now()
    with pytest.raises(RefusMetier, match="Seul un superutilisateur"):
        entree_datee(awa, magasin, riz, maintenant - timedelta(hours=1), date_reelle=maintenant)

    assert Operation.objects.count() == avant


@pytest.mark.parametrize(
    ("decalage", "refus"),
    [
        (timedelta(hours=1), "dans le futur"),  # depuis maintenant
        (-timedelta(hours=3), "précéder la date réelle"),  # date réelle : il y a deux heures
    ],
)
def test_une_date_de_saisie_hors_bornes_est_refusee(chef, magasin, riz, decalage, refus):
    with pytest.raises(RefusMetier, match=refus):
        entree_datee(chef, magasin, riz, timezone.now() + decalage)

    assert not Operation.objects.exists()


def test_sans_date_de_saisie_le_superutilisateur_a_l_heure_de_l_insertion(chef, magasin, riz):
    avant = timezone.now()

    operation = entree_datee(chef, magasin, riz, None).operation

    assert operation.date_saisie >= avant
