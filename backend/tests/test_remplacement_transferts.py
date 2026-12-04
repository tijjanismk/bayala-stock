"""M-20 : annuler et remplacer un envoi ou une réception de transfert (ADR 0020).

Critères de la ligne M-20 : transit et écarts justes après remplacement ; envoi reçu refusé
sans sa réception ; mêmes refus qu'en M-18 (superutilisateur seul, motif, remplacé une seule
fois, rejeu de la clé, rien d'écrit sur un refus). Le « stock passé jamais négatif » de M-18
ne tient plus (ADR 0027, M-25) : ces remplacements passent ; les refus de ligne qui restent
sont éprouvés par le plancher du stock (`plancher.creuser`). `verifier_soldes` sans écart
après chaque scénario.
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone
from fils import Fil
from plancher import creuser
from unites import unite

from comptes.models import SiteAutorise
from metier.erreurs import RefusMetier
from metier.numeros import numero_operation
from referentiels.models import Article, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Reception, Transfert
from stock.remplacement import remplacer_document
from stock.remplacement_transferts import ReceptionCorrigee, remplacer_transfert
from stock.requetes import envois_en_transit
from stock.services import CleDejaUtilisee, Ligne, enregistrer_operation
from stock.transferts import envoyer_transfert, recevoir_transfert

pytestmark = pytest.mark.django_db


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
    """Superutilisateur actif : le seul qui annule et remplace."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin, sans le droit de remplacer."""
    utilisateur = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    return utilisateur


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(request, db):
    """`verifier_soldes` sans écart après chaque scénario (critère de M-20)."""
    yield
    if "ecart_provoque" not in request.fixturenames:
        call_command("verifier_soldes", stdout=io.StringIO())


@pytest.fixture
def ecart_provoque():
    """Marque un test qui écrit un écart exprès."""


def il_y_a(minutes):
    return timezone.now() - timedelta(minutes=minutes)


def stocker(chef, site, article, quantite):
    saisir_entree(
        chef,
        site=site,
        date_reelle=il_y_a(10),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def envoyer(chef, origine, destination, *lignes, date=None):
    return envoyer_transfert(
        chef,
        site=origine,
        site_destination=destination,
        date_reelle=date or il_y_a(5),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
    ).operation


def recevoir(chef, envoi, site, *lignes, motif="", date=None):
    return recevoir_transfert(
        chef,
        transfert=envoi.pk,
        site=site,
        date_reelle=date or il_y_a(1),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite) for article, quantite in lignes],
        motif=motif,
    ).operation


def reception(*lignes, **options):
    return ReceptionCorrigee(
        lignes=[(article.pk, quantite) for article, quantite in lignes], **options
    )


def remplacer(chef, original, *lignes, motif="Erreur de saisie", **options):
    options.setdefault("cle", uuid.uuid4())
    if lignes:
        options["lignes"] = [(article.pk, quantite) for article, quantite in lignes]
    return remplacer_transfert(chef, original=original, motif=motif, **options)


def solde(site, article):
    """Stock présent : somme des mouvements hors transit."""
    filtre = Mouvement.objects.filter(site=site, article=article, en_transit=False)
    return filtre.aggregate(total=Sum("quantite"))["total"] or D("0")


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


@pytest.fixture
def non_recu(chef, magasin, depot, riz):
    """Le magasin a 20 riz et envoie 10 riz au dépôt : l'envoi n'est pas reçu."""
    stocker(chef, magasin, riz, "20")
    return envoyer(chef, magasin, depot, (riz, "10"))


@pytest.fixture
def recu(chef, magasin, depot, riz, mil):
    """20 riz et 5 mil au magasin ; envoi de 10 riz et 4 mil ; le dépôt reçoit 10 riz et 3 mil."""
    stocker(chef, magasin, riz, "20")
    stocker(chef, magasin, mil, "5")
    envoi = envoyer(chef, magasin, depot, (riz, "10"), (mil, "4"))
    return envoi, recevoir(chef, envoi, depot, (riz, "10"), (mil, "3"), motif="Sac déchiré")


# Un envoi non reçu se remplace seul


def test_un_envoi_non_recu_remplace_donne_un_transit_et_un_stock_justes(
    chef, non_recu, magasin, depot, riz
):
    resultat = remplacer(chef, non_recu, (riz, "6"))

    assert solde(magasin, riz) == D("14") and transit(depot, riz) == D("6")
    assert solde(depot, riz) == 0 and total(riz) == D("20")  # le stock total ne bouge pas
    assert resultat.reception is None and not resultat.deja_enregistre
    envoi = resultat.envoi
    assert envoi.original.remplacee_par == envoi.corrige  # lisible : « remplacé par »
    assert envoi.contre_passation.nature == Nature.CONTRE_PASSATION
    assert envoi.contre_passation.annule_id == non_recu.pk
    assert Transfert.objects.get(pk=envoi.corrige.pk).site_destination_id == depot.pk
    inverses = sorted(
        Mouvement.objects.filter(operation=envoi.contre_passation).values_list(
            "site__code", "quantite", "en_transit"
        )
    )
    assert inverses == [("D1", D("-10"), True), ("M1", D("10"), False)]


def test_le_corrige_reprend_les_lignes_de_l_envoi_si_on_n_en_donne_pas(
    chef, non_recu, magasin, depot, riz
):
    remplacer(chef, non_recu)

    assert solde(magasin, riz) == D("10") and transit(depot, riz) == D("10")


def test_la_destination_et_la_date_du_corrige_changent_a_la_demande(
    chef, non_recu, magasin, depot, tiers, riz
):
    jour = il_y_a(8)  # après l'entrée : le stock passé ne devient jamais négatif
    resultat = remplacer(chef, non_recu, site_destination=tiers, date_reelle=jour)

    assert transit(tiers, riz) == D("10") and transit(depot, riz) == 0
    corrige = resultat.envoi.corrige
    assert corrige.date_reelle == jour and corrige.transfert.site_destination_id == tiers.pk
    assert (
        resultat.envoi.contre_passation.date_reelle == non_recu.date_reelle
    )  # celle de l'original
    assert corrige.date_saisie >= non_recu.date_saisie  # la date de saisie ne change jamais


def test_le_motif_est_sur_les_contre_passations_et_sur_le_corrige(chef, non_recu, riz):
    resultat = remplacer(chef, non_recu, (riz, "6"), motif="Compté deux fois")

    assert resultat.envoi.contre_passation.motif == "Compté deux fois"
    assert resultat.envoi.corrige.motif == "Compté deux fois"
    assert resultat.envoi.corrige.auteur_id == chef.pk


def test_un_corrige_qui_depasse_le_stock_passe_et_laisse_l_origine_negative(
    chef, non_recu, magasin, depot, riz, mil
):
    """Avant M-25 : refusé au rang 2 sans rien écrire. L'envoi corrigé de 25 riz part d'un
    magasin qui en a 20 : il passe, l'origine reste à −5 (ADR 0027)."""
    stocker(chef, non_recu.site, mil, "2")

    remplacer(chef, non_recu, (mil, "1"), (riz, "25"))

    assert solde(magasin, riz) == D("-5") and transit(depot, riz) == D("25")
    assert solde(magasin, mil) == D("1") and transit(depot, mil) == D("1")


def test_un_corrige_refuse_l_est_au_rang_de_sa_ligne_sans_rien_ecrire(chef, non_recu, riz, mil):
    """Le refus de ligne qui reste (plancher du stock) garde le rang de la ligne reçue."""
    stocker(chef, non_recu.site, mil, "2")
    creuser(chef, non_recu.site, riz)
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        remplacer(chef, non_recu, (mil, "1"), (riz, "25"))

    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [2]
    assert comptes() == avant


def test_un_corrige_vers_le_site_d_origine_est_refuse(chef, non_recu, magasin):
    avant = comptes()

    with pytest.raises(RefusMetier, match="autre site"):
        remplacer(chef, non_recu, site_destination=magasin)

    assert comptes() == avant


def test_un_corrige_sans_quantite_ou_en_double_est_refuse(chef, non_recu, riz):
    with pytest.raises(RefusMetier, match="quantité"):
        remplacer(chef, non_recu, (riz, "0"))
    with pytest.raises(RefusMetier, match="une fois"):
        remplacer(chef, non_recu, (riz, "1"), (riz, "2"))


def test_un_envoi_remplace_ne_se_recoit_plus_mais_son_corrige_oui(
    chef, non_recu, magasin, depot, riz
):
    resultat = remplacer(chef, non_recu, (riz, "8"))

    with pytest.raises(RefusMetier, match="remplacé par ENV-"):
        recevoir(chef, non_recu, depot, (riz, "8"))
    recevoir(chef, resultat.envoi.corrige, depot, (riz, "7"), motif="Sac perdu")
    assert transit(depot, riz) == 0 and solde(depot, riz) == D("7")
    assert solde(magasin, riz) == D("12") and total(riz) == D("19")  # le total baisse de l'écart


# Un envoi reçu ne se remplace pas sans sa réception


def test_un_envoi_recu_refuse_d_etre_remplace_sans_sa_reception_et_le_dit(chef, recu, riz):
    envoi, recue = recu
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        remplacer(chef, envoi, (riz, "9"))

    assert "sans sa réception" in refus.value.message
    assert numero_operation(Nature.RECEPTION, recue.pk) in refus.value.message
    assert comptes() == avant


def test_une_reception_pour_un_envoi_non_recu_est_refusee(chef, non_recu, riz):
    with pytest.raises(RefusMetier, match="n'est pas encore reçu"):
        remplacer(chef, non_recu, (riz, "9"), reception=reception((riz, "9")))


def test_remplacer_une_reception_sans_donner_les_quantites_recues_est_refuse(chef, recu):
    _, recue = recu

    with pytest.raises(RefusMetier, match="sans sa réception"):
        remplacer(chef, recue)


def test_un_envoi_recu_se_remplace_avec_sa_reception_et_les_ecarts_sont_justes(
    chef, recu, magasin, depot, riz, mil
):
    envoi, recue = recu
    assert total(mil) == D("4")  # un mil de casse : l'écart a quitté le stock total

    resultat = remplacer(
        chef, envoi, (riz, "10"), (mil, "4"), reception=reception((riz, "10"), (mil, "4"))
    )

    assert resultat.reception is not None
    assert transit(depot, riz) == 0 and transit(depot, mil) == 0
    assert solde(depot, riz) == D("10") and solde(depot, mil) == D("4")
    assert solde(magasin, riz) == D("10") and solde(magasin, mil) == D("1")
    assert total(mil) == D("5")  # l'écart corrigé est revenu : plus d'écart


def test_un_envoi_recu_remplace_laisse_quatre_documents_lies(chef, recu):
    envoi, recue = recu
    avant = comptes()

    resultat = remplacer(chef, envoi, reception=ReceptionCorrigee(lignes=_lignes_recues(recue)))

    assert (
        comptes()[0] == avant[0] + 4
    )  # contre-passation de la réception et de l'envoi, deux corrigés
    nouvel_envoi = resultat.envoi.corrige
    nouvelle = resultat.reception.corrige
    assert Reception.objects.get(pk=nouvelle.pk).transfert_id == nouvel_envoi.pk
    assert envoi.remplacee_par == nouvel_envoi and recue.remplacee_par == nouvelle
    assert resultat.reception.contre_passation.annule_id == recue.pk
    assert resultat.envoi.contre_passation.annule_id == envoi.pk
    assert nouvelle.remplace_id == recue.pk and nouvel_envoi.remplace_id == envoi.pk


def _lignes_recues(recue):
    """Les quantités reçues d'une réception, telles qu'elle les a écrites, zéro compris."""
    mouvements = Mouvement.objects.filter(operation=recue)
    en_transit = {m.article_id: -m.quantite for m in mouvements if m.en_transit}
    recus = {m.article_id: m.quantite for m in mouvements if not m.en_transit}
    return [(article, recus.get(article, D(0))) for article in en_transit]


def test_la_reception_corrigee_reprend_par_defaut_le_motif_et_la_date_de_l_originale(
    chef, recu, riz, mil
):
    envoi, recue = recu

    resultat = remplacer(chef, recue, reception=reception((riz, "10"), (mil, "2")))

    nouvelle = resultat.reception.corrige
    assert nouvelle.motif == "Sac déchiré" and nouvelle.date_reelle == recue.date_reelle
    assert nouvelle.site_id == recue.site_id


def test_une_reception_remplacee_reprend_les_lignes_de_l_envoi_et_corrige_l_ecart(
    chef, recu, magasin, depot, riz, mil
):
    envoi, recue = recu

    resultat = remplacer(
        chef, recue, reception=reception((riz, "9"), (mil, "4"), motif="Un sac mouillé")
    )

    assert resultat.envoi.original == envoi and resultat.reception.original == recue
    assert solde(depot, riz) == D("9") and solde(depot, mil) == D("4")
    assert solde(magasin, riz) == D("10") and solde(magasin, mil) == D("1")
    assert total(riz) == D("19") and total(mil) == D("5")  # écart du riz, plus de celui du mil
    assert transit(depot, riz) == 0 and transit(depot, mil) == 0


def test_la_reception_corrigee_est_rejugee_contre_l_envoi_corrige(chef, recu, riz, mil):
    envoi, recue = recu
    avant = comptes()

    with pytest.raises(RefusMetier, match="dépasse l'envoyé"):
        remplacer(chef, recue, reception=reception((riz, "11"), (mil, "4")))
    with pytest.raises(RefusMetier, match="porte un motif"):
        remplacer(chef, recue, reception=reception((riz, "9"), (mil, "4"), motif=""))
    with pytest.raises(RefusMetier, match="chaque article"):
        remplacer(chef, recue, reception=reception((riz, "10")))
    with pytest.raises(RefusMetier, match="ne peut pas précéder"):
        remplacer(
            chef,
            recue,
            reception=reception((riz, "10"), (mil, "4"), date_reelle=il_y_a(30)),
        )
    assert comptes() == avant


def test_l_envoi_corrige_plus_petit_oblige_la_reception_a_le_suivre(chef, recu, riz, mil):
    envoi, recue = recu

    with pytest.raises(RefusMetier, match="dépasse l'envoyé"):
        remplacer(chef, envoi, (riz, "6"), (mil, "4"), reception=reception((riz, "10"), (mil, "4")))
    resultat = remplacer(
        chef, envoi, (riz, "6"), (mil, "4"), reception=reception((riz, "6"), (mil, "4"))
    )

    assert resultat.envoi.corrige.pk > envoi.pk
    assert solde(recue.site, riz) == D("6") and solde(envoi.site, riz) == D("14")


def test_un_retour_a_l_expediteur_se_remplace_et_reste_un_retour(chef, magasin, depot, riz):
    stocker(chef, magasin, riz, "20")
    envoi = envoyer(chef, magasin, depot, (riz, "10"))
    retour = recevoir(chef, envoi, magasin, (riz, "6"), motif="Refusé par le dépôt")
    assert solde(magasin, riz) == D("16") and total(riz) == D("16")

    resultat = remplacer(chef, retour, reception=reception((riz, "8"), motif="Deux sacs gardés"))

    assert resultat.reception.corrige.site_id == magasin.pk  # même rôle : le site d'origine
    assert solde(magasin, riz) == D("18") and solde(depot, riz) == 0
    assert transit(depot, riz) == 0 and total(riz) == D("18")


def test_un_remplacement_qui_rend_le_stock_passe_negatif_passe(chef, recu, depot, riz, mil):
    """Avant M-25 : refusé (« Annuler REC-… rendrait le stock négatif »). Les 10 riz reçus
    sont déjà repartis du dépôt ; n'en recevoir que 5 passe et laisse −5 (ADR 0027)."""
    envoi, recue = recu
    corriger_stock(
        chef,
        site=depot,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "-10")],
        motif="Vendu",
    )

    remplacer(chef, recue, reception=reception((riz, "5"), (mil, "3"), motif="Cinq sacs"))

    assert solde(depot, riz) == D("-5") and solde(depot, mil) == D("3")


def test_une_contre_passation_refusee_dit_le_numero_de_la_reception_sans_rien_ecrire(
    chef, recu, depot, riz, mil
):
    """Le refus qui reste à la contre-passation d'une réception (plancher du stock) : il se
    dit en mots, avec le numéro de la réception annulée ; rien n'est écrit."""
    envoi, recue = recu
    corriger_stock(
        chef,
        site=depot,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "-10")],
        motif="Vendu",
    )
    creuser(chef, depot, riz)
    avant = comptes()

    with pytest.raises(RefusMetier, match="est refusé") as refus:
        remplacer(chef, recue, reception=reception((riz, "5"), (mil, "3"), motif="Cinq sacs"))

    assert numero_operation(Nature.RECEPTION, recue.pk) in refus.value.message
    assert comptes() == avant
    # Le même stock reçu, lui, ne change rien et passe : le corrigé passe avant la contre-passation.
    remplacer(chef, recue, reception=reception((riz, "10"), (mil, "3")))


# Les refus de M-18


def test_un_utilisateur_qui_n_est_pas_superutilisateur_est_refuse(awa, non_recu, riz):
    avant = comptes()

    with pytest.raises(RefusMetier, match="superutilisateur") as refus:
        remplacer(awa, non_recu, (riz, "6"))

    assert refus.value.details["droit"] == "superutilisateur" and comptes() == avant


def test_un_superutilisateur_inactif_est_refuse(chef, non_recu, riz):
    chef.is_active = False
    chef.save()

    with pytest.raises(RefusMetier, match="superutilisateur"):
        remplacer(chef, non_recu, (riz, "6"))


def test_le_motif_et_la_cle_sont_obligatoires(chef, non_recu, riz):
    with pytest.raises(RefusMetier, match="motif"):
        remplacer(chef, non_recu, (riz, "6"), motif="  ")
    with pytest.raises(RefusMetier, match="UUID"):
        remplacer(chef, non_recu, (riz, "6"), cle="pas-un-uuid")


def test_un_original_remplace_deux_fois_est_refuse(chef, non_recu, riz):
    premier = remplacer(chef, non_recu, (riz, "6"))
    avant = comptes()

    with pytest.raises(RefusMetier, match="déjà remplacée par") as refus:
        remplacer(chef, non_recu, (riz, "5"))

    assert refus.value.details["remplace_par"] == premier.envoi.corrige.pk
    assert comptes() == avant


def test_le_document_corrige_se_remplace_a_son_tour(chef, non_recu, magasin, depot, riz):
    premier = remplacer(chef, non_recu, (riz, "6"))
    second = remplacer(chef, premier.envoi.corrige, (riz, "4"))

    assert solde(magasin, riz) == D("16") and transit(depot, riz) == D("4")
    assert second.envoi.corrige.remplace_id == premier.envoi.corrige.pk


def test_une_reception_corrigee_se_remplace_a_son_tour_avec_son_envoi(chef, recu, depot, riz, mil):
    _, recue = recu
    premier = remplacer(chef, recue, reception=reception((riz, "9"), (mil, "4"), motif="Un sac"))

    second = remplacer(
        chef, premier.reception.corrige, reception=reception((riz, "10"), (mil, "4"))
    )

    assert solde(depot, riz) == D("10") and solde(depot, mil) == D("4")
    assert second.envoi.original == premier.envoi.corrige


def test_une_contre_passation_et_un_autre_geste_ne_se_remplacent_pas_ici(
    chef, non_recu, magasin, riz
):
    contre = remplacer(chef, non_recu, (riz, "6")).envoi.contre_passation
    entree = saisir_entree(
        chef, site=magasin, date_reelle=il_y_a(2), cle=uuid.uuid4(), lignes=[(riz.pk, "1")]
    ).operation

    with pytest.raises(RefusMetier, match="défait l'original"):
        remplacer(chef, contre, (riz, "1"))
    with pytest.raises(RefusMetier, match="seuls l'envoi et la réception"):
        remplacer(chef, entree, (riz, "1"))
    with pytest.raises(RefusMetier, match="inconnu"):
        remplacer(chef, 999_999, (riz, "1"))


def test_le_geste_des_documents_renvoie_un_envoi_vers_celui_des_transferts(chef, non_recu, riz):
    with pytest.raises(RefusMetier, match="geste des transferts"):
        remplacer_document(
            chef,
            original=non_recu,
            cle=uuid.uuid4(),
            motif="Erreur",
            lignes=[(riz.pk, "1")],
        )


# Rejeu et clés


def test_le_rejeu_de_la_cle_rend_le_meme_remplacement_sans_rien_ecrire(chef, recu, riz, mil):
    envoi, recue = recu
    cle = uuid.uuid4()
    premier = remplacer(chef, envoi, reception=reception((riz, "10"), (mil, "4")), cle=cle)
    avant = comptes()

    # Une fois remplacé, l'envoi se lit avec son corrigé : le rejeu vient avant « déjà remplacé ».
    rejeu = remplacer(chef, envoi, reception=reception((riz, "10"), (mil, "4")), cle=cle)

    assert rejeu.deja_enregistre and comptes() == avant
    assert rejeu.envoi.corrige == premier.envoi.corrige
    assert rejeu.reception.corrige == premier.reception.corrige
    assert rejeu.envoi.contre_passation == premier.envoi.contre_passation
    assert rejeu.reception.contre_passation == premier.reception.contre_passation


def test_le_rejeu_d_un_envoi_non_recu_rend_le_meme_remplacement(chef, non_recu, riz):
    cle = uuid.uuid4()
    premier = remplacer(chef, non_recu, (riz, "6"), cle=cle)

    rejeu = remplacer(chef, non_recu, (riz, "6"), cle=cle)

    assert rejeu.deja_enregistre and rejeu.reception is None
    assert rejeu.envoi.corrige == premier.envoi.corrige


def test_une_cle_qui_sert_a_un_autre_geste_est_refusee(chef, non_recu, magasin, riz):
    autre = envoyer(chef, magasin, non_recu.transfert.site_destination, (riz, "1"))
    cle = uuid.uuid4()
    remplacer(chef, non_recu, (riz, "6"), cle=cle)

    with pytest.raises(CleDejaUtilisee):
        remplacer(chef, autre, (riz, "1"), cle=cle)


def test_une_cle_deja_donnee_a_une_entree_est_refusee(chef, non_recu, magasin, riz):
    entree = saisir_entree(
        chef, site=magasin, date_reelle=il_y_a(2), cle=uuid.uuid4(), lignes=[(riz.pk, "1")]
    ).operation

    with pytest.raises(CleDejaUtilisee):
        remplacer(chef, non_recu, (riz, "6"), cle=entree.cle)


# Le service : du transit pour la contre-passation d'un envoi ou d'une réception, pas d'autre


def test_la_contre_passation_d_une_entree_n_ecrit_pas_de_transit(chef, magasin, depot, riz):
    entree = saisir_entree(
        chef, site=magasin, date_reelle=il_y_a(2), cle=uuid.uuid4(), lignes=[(riz.pk, "5")]
    ).operation

    with pytest.raises(RefusMetier, match="Seuls l'envoi et la réception"):
        enregistrer_operation(
            chef,
            nature=Nature.CONTRE_PASSATION,
            site=magasin,
            date_reelle=entree.date_reelle,
            cle=uuid.uuid4(),
            lignes=[Ligne(article=riz.pk, quantite=D("-5"), site=depot.pk, en_transit=True)],
            motif="Essai",
            annule=entree.pk,
            date_libre=True,
        )


# Le compte des envois en transit (A-11) ne prend pas une contre-passation pour un envoi


def test_le_compte_des_envois_en_transit_ignore_l_envoi_remplace_et_ses_contre_passations(
    chef, non_recu, riz
):
    assert envois_en_transit(chef) == 1

    remplacer(chef, non_recu, (riz, "6"))

    assert envois_en_transit(chef) == 1  # le corrigé seul est en transit


def test_le_compte_des_envois_en_transit_est_juste_apres_le_remplacement_d_un_envoi_recu(
    chef, recu, riz, mil
):
    envoi, _ = recu
    assert envois_en_transit(chef) == 0

    remplacer(chef, envoi, reception=reception((riz, "10"), (mil, "4")))

    assert envois_en_transit(chef) == 0


# Archivage du site d'origine (B3, T97 ; stock/0007)


@pytest.fixture
def tout_envoye(chef, magasin, depot, riz):
    """Le magasin envoie tout son riz : solde nul, mais un envoi non reçu."""
    stocker(chef, magasin, riz, "3")
    return envoyer(chef, magasin, depot, (riz, "3"))


def test_un_envoi_remplace_non_recu_garde_le_site_d_origine_ouvert_par_son_corrige(
    chef, tout_envoye, magasin, depot, riz
):
    resultat = remplacer(chef, tout_envoye)
    magasin.archive = True

    with pytest.raises(ValidationError, match="pas encore reçue"):  # le corrigé reste à recevoir
        magasin.clean()
    recevoir(chef, resultat.envoi.corrige, depot, (riz, "3"))
    magasin.clean()  # l'envoi remplacé, sans réception, ne bloque plus
    magasin.save()
    assert Site.objects.get(pk=magasin.pk).archive


def test_la_base_laisse_de_cote_l_envoi_remplace_pour_l_archivage(
    chef, tout_envoye, magasin, depot, riz
):
    resultat = remplacer(chef, tout_envoye)

    with pytest.raises(IntegrityError, match="pas encore reçue"), transaction.atomic():
        Site.objects.filter(pk=magasin.pk).update(archive=True)
    recevoir(chef, resultat.envoi.corrige, depot, (riz, "3"))
    Site.objects.filter(pk=magasin.pk).update(archive=True)  # le déclencheur laisse passer
    assert Site.objects.get(pk=magasin.pk).archive


# Verrous : une réception et un remplacement du même envoi s'attendent (T98)


@pytest.mark.django_db(transaction=True)
def test_une_reception_qui_arrive_pendant_le_remplacement_attend_puis_est_refusee(
    chef, magasin, depot, riz
):
    stocker(chef, magasin, riz, "20")
    envoi = envoyer(chef, magasin, depot, (riz, "10"))

    with transaction.atomic():
        resultat = remplacer(chef, envoi, (riz, "6"))
        tardive = Fil(lambda: recevoir(chef, envoi, depot, (riz, "10")))
        assert tardive.bloque(ligne="stock_transfert")  # attend le verrou du transfert

    erreur = tardive.fin().erreur
    assert isinstance(erreur, RefusMetier) and "remplacé par" in erreur.message
    assert Reception.objects.count() == 0 and transit(depot, riz) == D("6")
    assert resultat.envoi.corrige.pk > envoi.pk


# verifier_soldes voit les remplacements de transfert incohérents


def test_verifier_soldes_voit_un_envoi_remplace_dont_la_reception_ne_l_est_pas(
    ecart_provoque, chef, recu, magasin, depot, riz, mil
):
    envoi, recue = recu
    # Un envoi corrigé écrit en direct, sans contre-passation de la réception de l'original.
    corrige = Operation.objects.create(
        nature=Nature.ENVOI,
        site=magasin,
        auteur=chef,
        date_reelle=envoi.date_reelle,
        cle=uuid.uuid4(),
        remplace=envoi,
    )
    Transfert.objects.create(operation=corrige, site_destination=depot)

    sortie = io.StringIO()
    with pytest.raises(CommandError):
        call_command("verifier_soldes", stdout=sortie)

    assert "envoi remplacé dont la réception n'est pas remplacée" in sortie.getvalue()


def test_verifier_soldes_voit_un_envoi_corrige_sans_son_detail(
    ecart_provoque, chef, non_recu, magasin
):
    Operation.objects.create(
        nature=Nature.ENVOI,
        site=magasin,
        auteur=chef,
        date_reelle=non_recu.date_reelle,
        cle=uuid.uuid4(),
        remplace=non_recu,
    )

    sortie = io.StringIO()
    with pytest.raises(CommandError):
        call_command("verifier_soldes", stdout=sortie)

    assert "envoi ou réception corrigé sans son détail" in sortie.getvalue()
