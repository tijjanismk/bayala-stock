"""M-10 : transferts, envoi et réception par le service de M-3 (H11, H12, H33, H37, B7, B8).

Critères de la ligne M-10, puis : droits, rejeu, insertion seule, archivage d'un
site d'origine (T97), contrôles du transit par `verifier_soldes` (T96),
réceptions simultanées (T98).
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from fils import Fil
from unites import unite

from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Reception, Solde, Transfert
from stock.services import CleDejaUtilisee
from stock.transferts import envoyer_transfert, recevoir_transfert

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
def tiers():
    return Site.objects.create(code="M2", nom="Magasin de Lafiabougou", nature=Site.Nature.MAGASIN)


@pytest.fixture
def riz():
    return Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))


@pytest.fixture
def mil():
    return Article.objects.create(code="MIL", nom="Mil 100 kg", unite_id=unite("sac"))


@pytest.fixture
def chef(django_user_model):
    """Superutilisateur : tous les sites et tous les droits."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


def gestionnaire(django_user_model, nom, site, *codenames):
    utilisateur = django_user_model.objects.create_user(nom, password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=site)
    for codename in codenames:
        utilisateur.user_permissions.add(
            Permission.objects.get(content_type__app_label="stock", codename=codename)
        )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin (site d'origine) : envoie et reçoit."""
    return gestionnaire(
        django_user_model, "awa", magasin, "envoyer_transfert", "recevoir_transfert"
    )


@pytest.fixture
def dia(django_user_model, depot):
    """Gestionnaire du dépôt (site de destination) : reçoit."""
    return gestionnaire(django_user_model, "dia", depot, "recevoir_transfert")


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(request, db):
    """`verifier_soldes` sans écart après chaque scénario (critère de M-10).

    Un test qui provoque un écart exprès demande la fixture `ecart_provoque`.
    """
    yield
    if "ecart_provoque" not in request.fixturenames:
        call_command("verifier_soldes", stdout=io.StringIO())


@pytest.fixture
def ecart_provoque():
    """Marque un test qui écrit un écart exprès."""


def stocker(chef, site, article, quantite):
    saisir_entree(
        chef,
        site=site,
        date_reelle=timezone.now() - timedelta(minutes=10),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def envoyer(utilisateur, origine, destination, *lignes, date=None, cle=None):
    return envoyer_transfert(
        utilisateur,
        site=origine,
        site_destination=destination,
        date_reelle=date or timezone.now() - timedelta(minutes=5),
        cle=cle or uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
    )


def recevoir(utilisateur, envoi, site, *lignes, motif="", date=None, cle=None):
    return recevoir_transfert(
        utilisateur,
        transfert=envoi.operation.pk,
        site=site,
        date_reelle=date or timezone.now(),
        cle=cle or uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
        motif=motif,
    )


def solde(site, article):
    valeur = Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True)
    return valeur.first() or D("0")


def transit(site, article):
    filtre = Mouvement.objects.filter(site=site, article=article, en_transit=True)
    return filtre.aggregate(total=Sum("quantite"))["total"] or D("0")


def total(article):
    """Stock total : tous les mouvements, transit compris (H11)."""
    filtre = Mouvement.objects.filter(article=article)
    return filtre.aggregate(total=Sum("quantite"))["total"] or D("0")


def comptes():
    return (
        Operation.objects.count(),
        Mouvement.objects.count(),
        Transfert.objects.count(),
        Reception.objects.count(),
    )


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


@pytest.fixture
def envoi(chef, awa, magasin, depot, riz, mil):
    """Le magasin a 20 riz et 5 mil ; il envoie 10 riz et 4 mil au dépôt."""
    stocker(chef, magasin, riz, "20")
    stocker(chef, magasin, mil, "5")
    return envoyer(awa, magasin, depot, (riz, "10"), (mil, "4"))


# Envoi


def test_l_envoi_baisse_le_solde_d_origine_garde_le_total_et_montre_le_transit_sur_b(
    envoi, magasin, depot, riz, mil
):
    assert envoi.operation.nature == Nature.ENVOI and envoi.operation.site == magasin
    assert envoi.operation.transfert.site_destination == depot
    assert solde(magasin, riz) == D("10") and solde(magasin, mil) == D("1")
    assert total(riz) == D("20") and total(mil) == D("5")
    assert transit(depot, riz) == D("10") and transit(depot, mil) == D("4")
    assert solde(depot, riz) == D("0")  # le transit n'est pas du stock disponible
    assert not Mouvement.objects.filter(site=magasin, en_transit=True).exists()  # T73


def test_un_envoi_vers_le_meme_site_est_refuse(chef, awa, magasin, riz):
    stocker(chef, magasin, riz, "5")
    avant = comptes()

    with pytest.raises(RefusMetier, match="autre site"):
        envoyer(awa, magasin, magasin, (riz, "1"))

    assert comptes() == avant


def test_un_envoi_vers_un_site_hors_du_perimetre_de_l_expediteur_est_permis(
    chef, awa, magasin, tiers, riz
):
    stocker(chef, magasin, riz, "5")

    envoyer(awa, magasin, tiers, (riz, "2"))

    assert transit(tiers, riz) == D("2")


def test_un_envoi_vers_le_meme_site_ecrit_autrement_est_refuse(chef, awa, magasin, riz):
    """H12 : l'origine est comparée une fois résolue (« 3 » et 3 sont le même site)."""
    stocker(chef, magasin, riz, "5")
    avant = comptes()

    with pytest.raises(RefusMetier, match="autre site"):
        envoyer(awa, str(magasin.pk), magasin.pk, (riz, "1"))

    assert comptes() == avant


def test_un_envoi_vers_une_destination_archivee_est_refuse_au_rang_de_la_saisie(
    chef, awa, magasin, tiers, riz, mil
):
    stocker(chef, magasin, riz, "5")
    stocker(chef, magasin, mil, "5")
    tiers.archive = True
    tiers.save()
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        envoyer(awa, magasin, tiers, (riz, "1"), (mil, "1"))

    lignes = refus.value.details["lignes"]
    assert [(x["rang"], x["site_id"], x["en_transit"]) for x in lignes] == [
        (1, tiers.pk, True), (2, tiers.pk, True)
    ]  # fmt: skip
    assert all("archivé" in x["message"] for x in lignes)
    assert comptes() == avant


def test_un_envoi_qui_depasse_le_stock_d_origine_est_refuse_sans_rien_ecrire(
    chef, awa, magasin, depot, riz
):
    stocker(chef, magasin, riz, "3")
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        envoyer(awa, magasin, depot, (riz, "4"))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 1 and ligne["manque"] == D("1")
    assert comptes() == avant


@pytest.mark.parametrize("destination", [None, "D1", 0])
def test_un_site_de_destination_inconnu_est_refuse(chef, awa, magasin, riz, destination):
    stocker(chef, magasin, riz, "3")
    avant = comptes()

    with pytest.raises(RefusMetier, match="inconnu"):
        envoyer(awa, magasin, destination, (riz, "1"))

    assert comptes() == avant


def test_un_envoi_sans_le_droit_est_refuse(django_user_model, chef, magasin, depot, riz):
    stocker(chef, magasin, riz, "3")
    sans_droit = gestionnaire(django_user_model, "ali", magasin, "recevoir_transfert")

    with pytest.raises(RefusMetier, match="pas le droit d'envoyer"):
        envoyer(sans_droit, magasin, depot, (riz, "1"))


def test_un_envoi_depuis_un_site_hors_perimetre_est_refuse(chef, dia, magasin, depot, riz):
    stocker(chef, magasin, riz, "3")
    dia.user_permissions.add(Permission.objects.get(codename="envoyer_transfert"))
    dia = type(dia).objects.get(pk=dia.pk)

    with pytest.raises(SiteNonAutorise):
        envoyer(dia, magasin, depot, (riz, "1"))


def test_un_envoi_dont_le_detail_echoue_ne_laisse_aucune_operation(
    chef, awa, magasin, depot, riz, monkeypatch
):
    stocker(chef, magasin, riz, "3")
    avant = comptes()

    def echoue(**_):
        raise RuntimeError("détail refusé")

    monkeypatch.setattr(Transfert.objects, "create", echoue)
    with pytest.raises(RuntimeError):
        envoyer(awa, magasin, depot, (riz, "1"))

    assert comptes() == avant and solde(magasin, riz) == D("3")


def test_un_envoi_rejoue_rend_la_meme_operation_sans_second_transfert(
    chef, awa, magasin, depot, riz
):
    stocker(chef, magasin, riz, "5")
    cle = uuid.uuid4()
    premier = envoyer(awa, magasin, depot, (riz, "2"), cle=cle)

    second = envoyer(awa, magasin, depot, (riz, "2"), cle=cle)

    assert second.deja_enregistree and second.operation.pk == premier.operation.pk
    assert Transfert.objects.count() == 1 and solde(magasin, riz) == D("3")


# Réception par le destinataire


def test_une_reception_complete_entre_l_envoye_sur_b_et_vide_le_transit(
    envoi, dia, depot, magasin, riz, mil
):
    resultat = recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))

    assert resultat.operation.nature == Nature.RECEPTION and resultat.operation.site == depot
    assert resultat.operation.reception.transfert.pk == envoi.operation.pk
    assert solde(depot, riz) == D("10") and solde(depot, mil) == D("4")
    assert transit(depot, riz) == D("0") and transit(depot, mil) == D("0")
    assert total(riz) == D("20") and total(mil) == D("5")


def test_une_reception_partielle_avec_motif_baisse_le_total_de_l_ecart(envoi, dia, depot, riz, mil):
    resultat = recevoir(dia, envoi, depot, (riz, "8.5"), (mil, "4"), motif="  sacs déchirés ")

    assert resultat.operation.motif == "sacs déchirés"
    assert solde(depot, riz) == D("8.5") and transit(depot, riz) == D("0")
    assert total(riz) == D("18.5") and total(mil) == D("5")


def test_un_article_non_arrive_se_recoit_a_zero_avec_un_motif(envoi, dia, depot, riz, mil):
    recevoir(dia, envoi, depot, (riz, "10"), (mil, "0"), motif="mil perdu en route")

    assert solde(depot, mil) == D("0") and transit(depot, mil) == D("0")
    assert total(mil) == D("1")  # 5 − 4 perdus
    reception = Operation.objects.get(nature=Nature.RECEPTION)
    assert not reception.mouvements.filter(article=mil, en_transit=False).exists()


def test_un_recu_superieur_a_l_envoye_est_refuse(envoi, dia, depot, riz, mil):
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        recevoir(dia, envoi, depot, (riz, "11"), (mil, "4"))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 1 and ligne["code"] == "RIZ50" and ligne["site_id"] == depot.pk
    assert "dépasse l'envoyé" in ligne["message"]
    assert comptes() == avant


def test_un_ecart_sans_motif_est_refuse(envoi, dia, depot, riz, mil):
    avant = comptes()

    with pytest.raises(RefusMetier, match="porte un motif"):
        recevoir(dia, envoi, depot, (riz, "9"), (mil, "4"), motif="   ")

    assert comptes() == avant


def test_une_reception_qui_porte_un_article_absent_de_l_envoi_est_refusee(
    envoi, dia, depot, riz, mil
):
    sorgho = Article.objects.create(code="SORGHO", nom="Sorgho", unite_id=unite("sac"))

    with pytest.raises(RefusMetier) as refus:
        recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"), (sorgho, "1"))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 3 and "pas dans l'envoi (B8)" in ligne["message"]


def test_une_reception_qui_omet_un_article_de_l_envoi_est_refusee(envoi, dia, depot, riz):
    with pytest.raises(RefusMetier, match="chaque article de l'envoi"):
        recevoir(dia, envoi, depot, (riz, "10"), motif="le mil manque")


def test_une_reception_datee_avant_son_envoi_est_refusee(envoi, chef, depot, riz, mil):
    avant_l_envoi = envoi.operation.date_reelle - timedelta(seconds=1)

    with pytest.raises(RefusMetier, match="précéder"):
        recevoir(chef, envoi, depot, (riz, "10"), (mil, "4"), date=avant_l_envoi)


def test_une_reception_a_la_date_de_son_envoi_est_permise(envoi, chef, depot, riz, mil):
    recevoir(chef, envoi, depot, (riz, "10"), (mil, "4"), date=envoi.operation.date_reelle)

    assert solde(depot, riz) == D("10")


def test_une_seconde_reception_est_refusee_par_le_geste(envoi, dia, awa, depot, magasin, riz, mil):
    recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))
    avant = comptes()

    with pytest.raises(RefusMetier, match="déjà sa réception"):
        recevoir(awa, envoi, magasin, (riz, "10"), (mil, "4"))

    assert comptes() == avant


def test_une_seconde_reception_est_refusee_par_la_base(envoi, dia, chef, depot, riz, mil):
    premiere = recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))
    autre = Operation.objects.create(
        nature=Nature.RECEPTION,
        site=depot,
        auteur=chef,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        sql(
            "INSERT INTO stock_reception (operation_id, transfert_id) VALUES (%s, %s)",
            autre.pk,
            envoi.operation.pk,
        )

    assert Reception.objects.get().pk == premiere.operation.pk


def test_une_reception_par_un_site_qui_n_est_ni_l_origine_ni_la_destination_est_refusee(
    envoi, chef, tiers, riz, mil
):
    avant = comptes()

    with pytest.raises(RefusMetier, match="^Envoi inconnu.$"):
        recevoir(chef, envoi, tiers, (riz, "10"), (mil, "4"))

    assert comptes() == avant


def test_un_tiers_lit_le_meme_refus_quel_que_soit_l_etat_de_l_envoi(
    envoi, chef, dia, depot, tiers, riz, mil
):
    """ADR 0009 : ni l'existence, ni l'état d'un envoi ne se lisent d'un site tiers."""
    messages = []
    for transfert in (envoi.operation.pk, 999999):  # en transit, inconnu
        with pytest.raises(RefusMetier) as refus:
            recevoir_transfert(
                chef,
                transfert=transfert,
                site=tiers,
                date_reelle=timezone.now(),
                cle=uuid.uuid4(),
                lignes=[(riz.pk, "10"), (mil.pk, "4")],
            )
        messages.append(refus.value.message)
    recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))
    with pytest.raises(RefusMetier) as refus:  # déjà reçu
        recevoir(chef, envoi, tiers, (riz, "10"), (mil, "4"))
    messages.append(refus.value.message)

    assert messages == ["Envoi inconnu."] * 3


def test_un_refus_du_service_a_la_reception_garde_le_rang_de_la_saisie(
    envoi, chef, dia, depot, riz, mil
):
    """Le service numérote ses lignes (transit d'abord) : ramenées au rang saisi."""
    stocker(chef, depot, riz, "999999995")  # plafond : 999 999 999,999

    with pytest.raises(RefusMetier) as refus:
        recevoir(dia, envoi, depot, (mil, "4"), (riz, "10"))

    (ligne,) = refus.value.details["lignes"]
    assert ligne["rang"] == 2 and ligne["code"] == "RIZ50" and not ligne["en_transit"]
    assert "ne dépasse pas" in ligne["message"]


def test_une_reception_sur_un_site_hors_perimetre_est_refusee_avant_de_lire_l_envoi(
    envoi, dia, magasin, riz, mil
):
    with pytest.raises(SiteNonAutorise):
        recevoir(dia, envoi, magasin, (riz, "10"), (mil, "4"))


def test_une_reception_sans_le_droit_est_refusee(django_user_model, envoi, depot, riz, mil):
    sans_droit = gestionnaire(django_user_model, "ali", depot, "envoyer_transfert")

    with pytest.raises(RefusMetier, match="pas le droit de recevoir"):
        recevoir(sans_droit, envoi, depot, (riz, "10"), (mil, "4"))


@pytest.mark.parametrize("transfert", [999999, "1", None])
def test_un_envoi_inconnu_est_refuse(dia, depot, riz, transfert):
    with pytest.raises(RefusMetier, match="Envoi inconnu"):
        recevoir_transfert(
            dia,
            transfert=transfert,
            site=depot,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[(riz.pk, "1")],
        )


def test_une_reception_rejouee_rend_la_meme_operation_sans_seconde_reception(
    envoi, dia, depot, riz, mil
):
    cle = uuid.uuid4()
    premiere = recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"), cle=cle)

    seconde = recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"), cle=cle)

    assert seconde.deja_enregistree and seconde.operation.pk == premiere.operation.pk
    assert Reception.objects.count() == 1 and solde(depot, riz) == D("10")


def test_la_cle_d_un_autre_geste_est_refusee(envoi, dia, awa, depot, riz, mil):
    with pytest.raises(CleDejaUtilisee):
        recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"), cle=envoi.operation.cle)


# Retour à l'expéditeur (H33, H60)


def test_le_retour_a_l_expediteur_est_une_reception_faite_par_l_origine(
    envoi, awa, magasin, depot, riz, mil
):
    resultat = recevoir(awa, envoi, magasin, (riz, "10"), (mil, "4"), motif="refusé par le dépôt")

    assert resultat.operation.site == magasin
    assert resultat.operation.reception.transfert.site_destination == depot
    assert solde(magasin, riz) == D("20") and solde(magasin, mil) == D("5")
    assert transit(depot, riz) == D("0") and solde(depot, riz) == D("0")
    assert total(riz) == D("20")
    assert not Mouvement.objects.filter(site=depot, en_transit=False).exists()


@pytest.mark.parametrize("motif", ["", "   "])
def test_un_retour_a_l_expediteur_sans_motif_est_refuse_meme_sans_ecart(
    envoi, awa, magasin, riz, mil, motif
):
    avant = comptes()

    with pytest.raises(RefusMetier, match="retour à l'expéditeur porte un motif"):
        recevoir(awa, envoi, magasin, (riz, "10"), (mil, "4"), motif=motif)

    assert comptes() == avant


def test_la_destination_recoit_sans_motif_quand_il_n_y_a_pas_d_ecart(envoi, dia, depot, riz, mil):
    recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))

    assert solde(depot, riz) == D("10")


def test_un_retour_a_l_expediteur_avec_un_ecart_sans_corriger_stock_est_refuse(
    envoi, awa, magasin, depot, riz, mil
):
    avant = comptes()

    with pytest.raises(RefusMetier, match="corriger le stock") as refus:
        recevoir(awa, envoi, magasin, (riz, "9"), (mil, "4"), motif="un sac volé")

    assert refus.value.details["droit"] == "stock.corriger_stock"
    assert comptes() == avant and transit(depot, riz) == D("10")


def test_un_retour_a_l_expediteur_avec_un_ecart_et_le_droit_est_accepte(
    envoi, django_user_model, magasin, depot, riz, mil
):
    awa_corrige = gestionnaire(
        django_user_model, "awa2", magasin, "recevoir_transfert", "corriger_stock"
    )

    recevoir(awa_corrige, envoi, magasin, (riz, "9"), (mil, "4"), motif="un sac volé")

    # L'écart d'un sac quitte le stock total ; le reste revient au magasin.
    assert total(riz) == D("19") and solde(magasin, riz) == D("19")
    assert transit(depot, riz) == D("0")


def test_la_destination_recoit_un_ecart_avec_un_motif_sans_corriger_stock(
    envoi, dia, depot, riz, mil
):
    recevoir(dia, envoi, depot, (riz, "9"), (mil, "4"), motif="un sac volé")

    assert total(riz) == D("19") and solde(depot, riz) == D("9")


# Insertion seule (ADR 0003)


@pytest.mark.parametrize(
    "requete",
    [
        "UPDATE stock_transfert SET site_destination_id = site_destination_id",
        "DELETE FROM stock_transfert",
        "UPDATE stock_reception SET transfert_id = transfert_id",
        "DELETE FROM stock_reception",
    ],
)
def test_transfert_et_reception_ne_se_modifient_ni_ne_s_effacent(
    envoi, dia, depot, riz, mil, requete
):
    recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))

    with pytest.raises(IntegrityError, match="ne se modifie ni ne s'efface"), transaction.atomic():
        sql(requete)


# Archivage d'un site d'origine (B3, T54, T97)


@pytest.fixture
def tout_envoye(chef, awa, magasin, tiers, riz):
    """Le magasin envoie tout son riz : solde nul, mais un envoi non reçu."""
    stocker(chef, magasin, riz, "3")
    return envoyer(awa, magasin, tiers, (riz, "3"))


def test_un_site_qui_a_un_envoi_non_recu_ne_s_archive_pas_en_base(tout_envoye, magasin):
    with pytest.raises(IntegrityError, match="pas encore reçue"), transaction.atomic():
        sql("UPDATE referentiels_site SET archive = true WHERE id = %s", magasin.pk)


def test_un_site_qui_a_un_envoi_non_recu_ne_s_archive_pas_par_clean(tout_envoye, magasin):
    magasin.archive = True

    with pytest.raises(ValidationError, match="pas encore reçue"):
        magasin.clean()


def test_apres_la_reception_le_site_d_origine_s_archive(tout_envoye, chef, magasin, tiers, riz):
    recevoir(chef, tout_envoye, tiers, (riz, "3"))
    magasin.archive = True

    magasin.clean()
    magasin.save()

    assert Site.objects.get(pk=magasin.pk).archive


# verifier_soldes : le transit (T96)


def operation_brute(site, auteur, nature):
    return Operation.objects.create(
        nature=nature,
        site=site,
        auteur=auteur,
        date_reelle=timezone.now(),
        motif="essai",
        cle=uuid.uuid4(),
    )


def mouvement_brut(operation, site, article, quantite):
    Mouvement.objects.create(
        operation=operation,
        site=site,
        article=article,
        quantite=D(quantite),
        en_transit=True,
        date_reelle=operation.date_reelle,
    )


def ecarts_signales(capsys):
    with pytest.raises(CommandError, match="écart"):
        call_command("verifier_soldes")
    return capsys.readouterr().out


def test_verifier_soldes_signale_un_transit_negatif(ecart_provoque, chef, depot, riz, capsys):
    mouvement_brut(operation_brute(depot, chef, Nature.CORRECTION), depot, riz, "-2")

    sortie = ecarts_signales(capsys)

    assert "transit négatif : site D1, article RIZ50, quantité -2.000" in sortie


def test_verifier_soldes_signale_un_envoi_recu_dont_le_transit_ne_s_annule_pas(
    ecart_provoque, envoi, dia, depot, riz, mil, capsys
):
    resultat = recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))
    sorgho = Article.objects.create(code="SORGHO", nom="Sorgho", unite_id=unite("sac"))
    mouvement_brut(resultat.operation, depot, sorgho, "1")

    sortie = ecarts_signales(capsys)

    assert (
        f"envoi reçu dont le transit ne s'annule pas (envoi n° {envoi.operation.pk}) : "
        "site D1, article SORGHO" in sortie
    )


def test_verifier_soldes_signale_un_transit_hors_de_la_destination(
    ecart_provoque, envoi, tiers, riz, capsys
):
    mouvement_brut(envoi.operation, tiers, riz, "1")

    sortie = ecarts_signales(capsys)

    assert (
        f"transit hors de la destination de son envoi (envoi n° {envoi.operation.pk}) : "
        "site M2, article RIZ50" in sortie
    )


def test_verifier_soldes_signale_un_transit_hors_envoi_ou_reception(
    ecart_provoque, chef, depot, riz, capsys
):
    mouvement_brut(operation_brute(depot, chef, Nature.CORRECTION), depot, riz, "1")

    sortie = ecarts_signales(capsys)

    assert "mouvement en transit hors envoi ou réception : site D1, article RIZ50" in sortie
    assert "transit négatif" not in sortie


def test_verifier_soldes_signale_un_envoi_dont_la_somme_n_est_pas_nulle(
    ecart_provoque, envoi, depot, capsys
):
    sorgho = Article.objects.create(code="SORGHO", nom="Sorgho", unite_id=unite("sac"))
    mouvement_brut(envoi.operation, depot, sorgho, "1")  # transit sans sortie de l'origine

    sortie = ecarts_signales(capsys)

    assert (
        f"envoi dont la somme des mouvements n'est pas nulle (envoi n° {envoi.operation.pk}) : "
        "site M1, article SORGHO, quantité 1.000" in sortie
    )


def test_verifier_soldes_signale_un_detail_lie_a_une_operation_d_une_autre_nature(
    ecart_provoque, envoi, chef, magasin, depot, capsys
):
    correction = operation_brute(magasin, chef, Nature.CORRECTION)
    Transfert.objects.create(operation=correction, site_destination=depot)
    entree = operation_brute(depot, chef, Nature.ENTREE)
    Reception.objects.create(operation=entree, transfert=envoi.operation.transfert)

    sortie = ecarts_signales(capsys)

    libelle = "Transfert ou Reception lié à une opération d'une autre nature"
    assert f"{libelle} (envoi n° {correction.pk}) : site M1" in sortie
    assert f"{libelle} (envoi n° {envoi.operation.pk}) : site D1" in sortie


def test_verifier_soldes_ne_trouve_rien_apres_envoi_et_reception(
    envoi, dia, depot, riz, mil, capsys
):
    recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))

    call_command("verifier_soldes")

    assert "Aucun écart" in capsys.readouterr().out


# Réceptions simultanées (T98) : la destination et l'origine en même temps


@pytest.mark.django_db(transaction=True)
def test_deux_receptions_simultanees_d_un_envoi_une_seule_passe(
    chef, awa, dia, magasin, depot, riz, mil
):
    stocker(chef, magasin, riz, "20")
    stocker(chef, magasin, mil, "5")
    envoi = envoyer(awa, magasin, depot, (riz, "10"), (mil, "4"))
    retour = Fil(lambda: recevoir(awa, envoi, magasin, (riz, "10"), (mil, "4"), motif="refusé"))

    with transaction.atomic():
        recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"))
        assert retour.bloque(ligne="stock_transfert")  # attend le verrou du transfert

    erreur = retour.fin().erreur
    assert isinstance(erreur, RefusMetier) and "déjà sa réception" in erreur.message
    assert Reception.objects.count() == 1
    assert solde(depot, riz) == D("10") and solde(magasin, riz) == D("10")


@pytest.mark.django_db(transaction=True)
def test_la_meme_reception_envoyee_deux_fois_en_meme_temps_est_rendue_une_fois(
    chef, awa, dia, magasin, depot, riz, mil
):
    stocker(chef, magasin, riz, "20")
    stocker(chef, magasin, mil, "5")
    envoi = envoyer(awa, magasin, depot, (riz, "10"), (mil, "4"))
    cle = uuid.uuid4()
    double = Fil(lambda: recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"), cle=cle))

    with transaction.atomic():
        premiere = recevoir(dia, envoi, depot, (riz, "10"), (mil, "4"), cle=cle)
        assert double.bloque(ligne="stock_transfert")

    seconde = double.fin().resultat
    assert seconde.deja_enregistree and seconde.operation.pk == premiere.operation.pk
    assert Reception.objects.count() == 1 and solde(depot, riz) == D("10")
