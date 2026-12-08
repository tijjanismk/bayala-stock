"""M-23 : déplacement en brouillon, validé par un droit (ADR 0024).

Critères de la ligne M-23, dans l'ordre, puis : préparation (droit, périmètre, lignes),
modification, journal d'audit, clés (ADR 0007).
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from unites import unite

from audit.models import JournalAudit
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Site
from stock.deplacements import (
    DEPLACEMENT_INCONNU,
    modifier_deplacement,
    preparer_deplacement,
    rejeter_deplacement,
    valider_deplacement,
)
from stock.entrees import saisir_entree
from stock.models import (
    Deplacement,
    LigneDeplacement,
    Mouvement,
    Nature,
    Operation,
    Reception,
    Solde,
    Transfert,
)
from stock.services import CleDejaUtilisee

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
def admin(django_user_model):
    """Superutilisateur : tous les sites et tous les droits."""
    return django_user_model.objects.create_superuser("admin", password="essai-local")


def utilisateur_avec(django_user_model, nom, sites, *droits):
    utilisateur = django_user_model.objects.create_user(nom, password="essai-local")
    for site in sites:
        SiteAutorise.objects.create(utilisateur=utilisateur, site=site)
    for droit in droits:
        app_label, _, codename = droit.partition(".")
        utilisateur.user_permissions.add(
            Permission.objects.get(content_type__app_label=app_label, codename=codename)
        )
    return type(utilisateur).objects.get(pk=utilisateur.pk)  # sans cache de droits


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin : prépare, ne valide pas."""
    return utilisateur_avec(django_user_model, "awa", [magasin], "stock.envoyer_transfert")


@pytest.fixture
def kadi(django_user_model, magasin):
    """Chef du magasin : prépare et valide sur son périmètre."""
    return utilisateur_avec(
        django_user_model,
        "kadi",
        [magasin],
        "stock.envoyer_transfert",
        "stock.valider_deplacement",
    )


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` sans écart après chaque scénario (critère de M-23)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


def stocker(qui, site, article, quantite):
    saisir_entree(
        qui,
        site=site,
        date_reelle=timezone.now() - timedelta(minutes=10),
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def preparer(qui, origine, destination, *lignes, cle=None):
    return preparer_deplacement(
        qui,
        origine=origine.pk,
        destination=destination.pk,
        lignes=[(article.pk, quantite) for article, quantite in lignes],
        cle=cle or uuid.uuid4(),
    ).deplacement


def valider(qui, deplacement, *, cle=None, date=None):
    return valider_deplacement(
        qui,
        deplacement.pk,
        cle=cle or uuid.uuid4(),
        date_reelle=date or timezone.now() - timedelta(minutes=1),
    )


def solde(site, article):
    valeur = Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True)
    return valeur.first() or D("0")


def transit(article):
    filtre = Mouvement.objects.filter(article=article, en_transit=True)
    return filtre.aggregate(total=Sum("quantite"))["total"] or D("0")


def comptes():
    return (Operation.objects.count(), Mouvement.objects.count(), Transfert.objects.count())


def lignes_de(deplacement):
    return list(
        LigneDeplacement.objects.filter(deplacement=deplacement)
        .order_by("id")
        .values_list("article__code", "quantite")
    )


@pytest.fixture
def brouillon(admin, awa, magasin, depot, riz, mil):
    stocker(admin, magasin, riz, "40")
    stocker(admin, magasin, mil, "10")
    return preparer(awa, magasin, depot, (riz, "12.5"), (mil, "3"))


# Critères de M-23


def test_un_brouillon_n_ecrit_aucun_mouvement(admin, awa, magasin, depot, riz):
    stocker(admin, magasin, riz, "40")
    avant = comptes()

    deplacement = preparer(awa, magasin, depot, (riz, "12.5"))

    assert comptes() == avant
    assert (solde(magasin, riz), solde(depot, riz)) == (D("40"), D("0"))
    assert deplacement.etat == "brouillon"
    assert (deplacement.origine, deplacement.destination, deplacement.auteur) == (
        magasin,
        depot,
        awa,
    )
    assert deplacement.envoi is None and deplacement.validateur is None
    assert lignes_de(deplacement) == [("RIZ50", D("12.500"))]


def test_la_validation_sort_de_l_origine_et_entre_a_la_destination_sans_transit(
    kadi, brouillon, magasin, depot, riz, mil
):
    resultat = valider(kadi, brouillon)

    assert (solde(magasin, riz), solde(depot, riz)) == (D("27.5"), D("12.5"))
    assert (solde(magasin, mil), solde(depot, mil)) == (D("7"), D("3"))
    assert transit(riz) == transit(mil) == D("0")
    deplacement = resultat.deplacement
    assert not resultat.deja_enregistre
    assert (deplacement.etat, deplacement.validateur, deplacement.motif_rejet) == (
        "valide",
        kadi,
        "",
    )
    envoi = deplacement.envoi.operation
    reception = deplacement.envoi.reception.operation
    assert (envoi.nature, envoi.site, envoi.auteur) == (Nature.ENVOI, magasin, kadi)
    assert (reception.nature, reception.site, reception.auteur) == (Nature.RECEPTION, depot, kadi)
    assert envoi.date_reelle == reception.date_reelle  # même date réelle
    assert reception.motif == ""  # aucun écart
    out = io.StringIO()
    call_command("verifier_soldes", stdout=out)  # sans écart : ne lève pas


def test_rejouer_la_cle_de_la_validation_n_ecrit_rien_de_plus(kadi, brouillon, magasin, riz):
    cle = uuid.uuid4()
    premier = valider(kadi, brouillon, cle=cle)
    avant = comptes()

    rejeu = valider(kadi, brouillon, cle=cle)

    assert rejeu.deja_enregistre
    assert rejeu.deplacement.pk == premier.deplacement.pk
    assert comptes() == avant
    assert solde(magasin, riz) == D("27.5")


def test_la_cle_de_validation_d_un_autre_est_refusee(django_user_model, kadi, brouillon):
    cle = uuid.uuid4()
    valider(kadi, brouillon, cle=cle)
    autre = utilisateur_avec(
        django_user_model, "issa", [], "comptes.acces_tous_sites", "stock.valider_deplacement"
    )

    with pytest.raises(CleDejaUtilisee):
        valider(autre, brouillon, cle=cle)


def test_une_cle_d_un_autre_geste_est_refusee(admin, brouillon, magasin, riz):
    cle = uuid.uuid4()
    saisir_entree(
        admin,  # même auteur que la validation, autre geste
        site=magasin,
        date_reelle=timezone.now() - timedelta(minutes=2),
        cle=cle,
        lignes=[(riz.pk, "1")],
    )

    with pytest.raises(CleDejaUtilisee):
        valider(admin, brouillon, cle=cle)
    assert Deplacement.objects.get(pk=brouillon.pk).etat == "brouillon"


def test_un_manque_de_stock_ne_refuse_plus_la_validation(
    admin, awa, kadi, magasin, depot, riz, mil
):
    """Avant M-25 : refus par ligne (rang, manque), brouillon laissé tel quel. L'origine
    peut rester à un stock négatif (ADR 0027) ; rien ne reste en transit."""
    stocker(admin, magasin, riz, "5")
    stocker(admin, magasin, mil, "10")
    deplacement = preparer(awa, magasin, depot, (mil, "2"), (riz, "8"))

    valider(kadi, deplacement)

    relu = Deplacement.objects.get(pk=deplacement.pk)
    assert (relu.etat, relu.validateur_id) == ("valide", kadi.pk)
    assert solde(magasin, riz) == D("-3") and solde(depot, riz) == D("8")
    assert solde(magasin, mil) == D("8") and solde(depot, mil) == D("2")
    assert transit(riz) == D("0") and transit(mil) == D("0")


def test_une_ligne_refusee_garde_son_rang_et_laisse_le_brouillon(
    admin, awa, kadi, magasin, depot, riz, mil
):
    """Le refus par ligne qui reste : un article archivé depuis la préparation."""
    stocker(admin, magasin, mil, "10")
    deplacement = preparer(awa, magasin, depot, (mil, "2"), (riz, "8"))
    Article.objects.filter(pk=riz.pk).update(archive=True)
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        valider(kadi, deplacement)

    lignes = refus.value.details["lignes"]
    # La sortie de l'origine et son transit vers la destination sont refusés tous deux,
    # au rang de la ligne du déplacement.
    assert sorted(
        (ligne["rang"], ligne["code"], ligne["en_transit"], ligne["site_id"]) for ligne in lignes
    ) == [(2, "RIZ50", False, magasin.pk), (2, "RIZ50", True, depot.pk)]
    assert all("archivé" in ligne["message"] for ligne in lignes)
    assert comptes() == avant
    relu = Deplacement.objects.get(pk=deplacement.pk)
    assert (relu.etat, relu.envoi_id, relu.validateur_id) == ("brouillon", None, None)
    assert lignes_de(relu) == [("MIL", D("2.000")), ("RIZ50", D("8.000"))]
    assert solde(magasin, mil) == D("10") and solde(depot, mil) == D("0")


def test_la_validation_sans_le_droit_est_refusee(awa, brouillon):
    with pytest.raises(RefusMetier) as refus:
        valider(awa, brouillon)

    assert refus.value.details["droit"] == "stock.valider_deplacement"
    assert Deplacement.objects.get(pk=brouillon.pk).etat == "brouillon"
    assert not Transfert.objects.exists()


def test_le_titulaire_du_droit_valide_son_propre_brouillon(admin, kadi, magasin, depot, riz):
    stocker(admin, magasin, riz, "40")
    deplacement = preparer(kadi, magasin, depot, (riz, "4"))

    resultat = valider(kadi, deplacement)

    assert resultat.deplacement.auteur == resultat.deplacement.validateur == kadi
    assert resultat.deplacement.etat == "valide"


def test_le_superutilisateur_valide_sans_droit_donne(admin, brouillon):
    assert valider(admin, brouillon).deplacement.etat == "valide"


@pytest.mark.parametrize("decision", ["valider", "rejeter"])
def test_un_deplacement_decide_ne_se_modifie_plus_par_le_service(
    decision, kadi, brouillon, depot, tiers, riz
):
    if decision == "valider":
        valider(kadi, brouillon)
    else:
        rejeter_deplacement(kadi, brouillon.pk, motif="doublon")
    etat = Deplacement.objects.get(pk=brouillon.pk).etat

    with pytest.raises(RefusMetier, match="ne change plus"):
        modifier_deplacement(kadi, brouillon.pk, destination=tiers.pk, lignes=[(riz.pk, "1")])
    with pytest.raises(RefusMetier, match="ne change plus"):
        rejeter_deplacement(kadi, brouillon.pk, motif="encore")
    with pytest.raises(RefusMetier, match="ne change plus"):
        valider(kadi, brouillon)

    relu = Deplacement.objects.get(pk=brouillon.pk)
    assert (relu.etat, relu.destination) == (etat, depot)
    assert lignes_de(relu) == [("RIZ50", D("12.500")), ("MIL", D("3.000"))]


def sql(requete, *parametres):
    with connection.cursor() as curseur:
        curseur.execute(requete, parametres)


@pytest.mark.parametrize("decision", ["valider", "rejeter"])
@pytest.mark.parametrize(
    "requete",
    [
        "UPDATE stock_deplacement SET destination_id = %s WHERE id = %s",
        "UPDATE stock_lignedeplacement SET quantite = 1 WHERE deplacement_id = %s",
        "DELETE FROM stock_lignedeplacement WHERE deplacement_id = %s",
        "INSERT INTO stock_lignedeplacement (deplacement_id, article_id, quantite)"
        " VALUES (%s, %s, 1)",
    ],
)
def test_un_deplacement_decide_ne_se_modifie_plus_par_la_base(
    decision, requete, kadi, brouillon, tiers, riz
):
    if decision == "valider":
        valider(kadi, brouillon)
    else:
        rejeter_deplacement(kadi, brouillon.pk, motif="doublon")
    parametres = {
        "UPDATE stock_deplacement": (tiers.pk, brouillon.pk),
        "INSERT": (
            brouillon.pk,
            Article.objects.create(code="SUC", nom="Sucre", unite_id=unite("sac")).pk,
        ),
    }
    valeurs = next(
        (valeur for debut, valeur in parametres.items() if requete.startswith(debut)),
        (brouillon.pk,),
    )

    with pytest.raises(IntegrityError, match="n'est plus un brouillon"), transaction.atomic():
        sql(requete, *valeurs)


def test_un_deplacement_ne_s_efface_jamais_par_la_base(brouillon):
    with pytest.raises(IntegrityError, match="ne s'efface pas"), transaction.atomic():
        sql("DELETE FROM stock_deplacement WHERE id = %s", brouillon.pk)


def test_un_rejet_sans_motif_est_refuse(kadi, brouillon):
    with pytest.raises(RefusMetier) as refus:
        rejeter_deplacement(kadi, brouillon.pk, motif="   ")

    assert list(refus.value.details["champs"]) == ["motif"]
    assert Deplacement.objects.get(pk=brouillon.pk).etat == "brouillon"


def test_un_rejet_avec_motif_garde_le_deplacement_sans_stock(kadi, brouillon, magasin, riz):
    avant = comptes()

    rejete = rejeter_deplacement(kadi, brouillon.pk, motif="  mauvais dépôt ")

    assert (rejete.etat, rejete.motif_rejet, rejete.validateur) == ("rejete", "mauvais dépôt", kadi)
    assert rejete.decide_le is not None and rejete.envoi is None
    assert comptes() == avant and solde(magasin, riz) == D("40")


def test_la_base_refuse_un_rejet_sans_motif(kadi, brouillon):
    with pytest.raises(IntegrityError), transaction.atomic():
        sql(
            "UPDATE stock_deplacement SET etat = 'rejete', validateur_id = %s,"
            " decide_le = now() WHERE id = %s",
            kadi.pk,
            brouillon.pk,
        )


def test_rejeter_demande_le_droit_de_valider(awa, brouillon):
    with pytest.raises(RefusMetier) as refus:
        rejeter_deplacement(awa, brouillon.pk, motif="doublon")
    assert refus.value.details["droit"] == "stock.valider_deplacement"


# Préparation


def test_preparer_demande_le_droit_d_envoyer(django_user_model, magasin, depot, riz):
    sans_droit = utilisateur_avec(django_user_model, "moussa", [magasin])
    with pytest.raises(RefusMetier) as refus:
        preparer(sans_droit, magasin, depot, (riz, "1"))
    assert refus.value.details["droit"] == "stock.envoyer_transfert"


def test_preparer_hors_de_son_site_est_refuse(awa, depot, tiers, riz):
    with pytest.raises(SiteNonAutorise):
        preparer(awa, tiers, depot, (riz, "1"))


def test_un_deplacement_intermagasins_demande_la_visibilite_de_la_destination(
    awa, admin, magasin, tiers, riz
):
    with pytest.raises(RefusMetier, match="Site de destination inconnu"):
        preparer(awa, magasin, tiers, (riz, "1"))
    deplacement = preparer(admin, magasin, tiers, (riz, "1"))
    assert deplacement.destination == tiers


@pytest.mark.parametrize("cas", ["origine", "inconnue", "archivee"])
def test_une_destination_refusee(cas, awa, magasin, tiers, riz):
    if cas == "archivee":
        tiers.archive = True
        tiers.save()
    destination = {"origine": magasin.pk, "inconnue": 999999, "archivee": tiers.pk}[cas]
    with pytest.raises(RefusMetier) as refus:
        preparer_deplacement(
            awa,
            origine=magasin.pk,
            destination=destination,
            lignes=[(riz.pk, "1")],
            cle=uuid.uuid4(),
        )
    assert list(refus.value.details["champs"]) == ["destination"]
    assert not Deplacement.objects.exists()


def sans_stock_propre(site):
    """Passe un magasin à « ne vend pas son propre stock » sans les contrôles du geste
    (ADR 0023) : ici seul compte ce que le déplacement en fait."""
    Site.objects.filter(pk=site.pk).update(vend_son_stock=False)


@pytest.mark.parametrize("cote", ["origine", "destination"])
def test_un_magasin_qui_ne_vend_pas_son_stock_est_refuse_des_le_brouillon(
    cote, admin, magasin, depot, tiers, riz
):
    sans_stock_propre(magasin if cote == "origine" else tiers)
    with pytest.raises(RefusMetier) as refus:
        preparer_deplacement(
            admin,
            origine=magasin.pk,
            destination=depot.pk if cote == "origine" else tiers.pk,
            lignes=[(riz.pk, "1")],
            cle=uuid.uuid4(),
        )
    assert list(refus.value.details["champs"]) == [cote]
    assert "ne vend pas son propre stock" in refus.value.message
    assert not Deplacement.objects.exists()


def test_modifier_vers_un_magasin_qui_ne_vend_pas_son_stock_est_refuse(awa, brouillon, tiers, riz):
    sans_stock_propre(tiers)
    with pytest.raises(RefusMetier) as refus:
        modifier_deplacement(awa, brouillon.pk, destination=tiers.pk, lignes=[(riz.pk, "1")])
    assert list(refus.value.details["champs"]) == ["destination"]
    assert Deplacement.objects.get(pk=brouillon.pk).destination_id != tiers.pk


def test_la_validation_refuse_une_destination_passee_a_non_et_laisse_le_brouillon(
    admin, magasin, tiers, riz
):
    stocker(admin, magasin, riz, "5")
    deplacement = preparer(admin, magasin, tiers, (riz, "2"))
    sans_stock_propre(tiers)  # le réglage change entre le brouillon et la validation
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        valider(admin, deplacement)

    assert "ne vend pas son propre stock" in str(refus.value.details)
    assert comptes() == avant
    relu = Deplacement.objects.get(pk=deplacement.pk)
    assert (relu.etat, relu.envoi_id) == ("brouillon", None)
    assert solde(magasin, riz) == D("5") and solde(tiers, riz) == D("0")


def test_les_lignes_fautives_sont_refusees_a_leur_rang(awa, magasin, depot, riz, mil):
    mil.archive = True
    mil.save()
    with pytest.raises(RefusMetier) as refus:
        preparer(awa, magasin, depot, (riz, "1"), (mil, "2"))
    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [2]

    with pytest.raises(RefusMetier) as refus:
        preparer_deplacement(
            awa,
            origine=magasin.pk,
            destination=depot.pk,
            lignes=[(riz.pk, "0"), (riz.pk, "1.505")],
            cle=uuid.uuid4(),
        )
    assert [ligne["rang"] for ligne in refus.value.details["lignes"]] == [1, 2]

    with pytest.raises(RefusMetier, match="au moins un article"):
        preparer(awa, magasin, depot)
    assert not Deplacement.objects.exists()


def test_rejouer_la_cle_de_preparation_ne_cree_pas_de_doublon(
    django_user_model, awa, magasin, depot, riz
):
    cle = uuid.uuid4()
    premier = preparer(awa, magasin, depot, (riz, "1"), cle=cle)

    rejeu = preparer_deplacement(
        awa, origine=magasin.pk, destination=depot.pk, lignes=[(riz.pk, "9")], cle=cle
    )

    assert rejeu.deja_enregistre and rejeu.deplacement.pk == premier.pk
    assert Deplacement.objects.count() == 1
    assert lignes_de(premier) == [("RIZ50", D("1.000"))]
    autre = utilisateur_avec(django_user_model, "dia", [magasin], "stock.envoyer_transfert")
    with pytest.raises(CleDejaUtilisee):
        preparer(autre, magasin, depot, (riz, "1"), cle=cle)


# Modification


def test_modifier_un_brouillon(awa, brouillon, magasin, riz, mil):
    destination = Site.objects.create(
        code="D2", nom="Entrepôt secondaire", nature="depot", magasin=magasin
    )
    sucre = Article.objects.create(code="SUC", nom="Sucre 50 kg", unite_id=unite("sac"))
    ligne_riz = LigneDeplacement.objects.get(deplacement=brouillon, article=riz)

    modifie = modifier_deplacement(
        awa, brouillon.pk, destination=destination.pk, lignes=[(sucre.pk, "2"), (riz.pk, "6")]
    )

    assert (modifie.etat, modifie.destination, modifie.origine_id) == (
        "brouillon",
        destination,
        brouillon.origine_id,
    )
    assert modifie.modifie_le > brouillon.modifie_le
    assert lignes_de(modifie) == [("RIZ50", D("6.000")), ("SUC", D("2.000"))]
    assert LigneDeplacement.objects.get(deplacement=brouillon, article=riz).pk == ligne_riz.pk
    assert not Mouvement.objects.filter(article=mil, en_transit=True).exists()


def test_modifier_hors_perimetre_repond_comme_un_inconnu(django_user_model, brouillon, tiers, riz):
    ailleurs = utilisateur_avec(django_user_model, "sali", [tiers], "stock.envoyer_transfert")
    for identifiant in (brouillon.pk, 999999):
        with pytest.raises(RefusMetier) as refus:
            modifier_deplacement(
                ailleurs, identifiant, destination=tiers.pk, lignes=[(riz.pk, "1")]
            )
        assert refus.value.message == DEPLACEMENT_INCONNU


def test_la_destination_lit_le_brouillon_mais_ne_le_modifie_pas(
    django_user_model, brouillon, depot, riz
):
    dia = utilisateur_avec(django_user_model, "dia", [depot], "stock.envoyer_transfert")
    with pytest.raises(SiteNonAutorise):
        modifier_deplacement(dia, brouillon.pk, destination=depot.pk, lignes=[(riz.pk, "1")])


def test_valider_demande_la_destination_dans_le_perimetre(
    django_user_model, admin, magasin, tiers, riz
):
    """Le validateur est l'auteur de la réception : il écrit sur la destination (T824)."""
    seul_magasin = utilisateur_avec(
        django_user_model, "bina", [magasin], "stock.valider_deplacement", "stock.envoyer_transfert"
    )
    brouillon = preparer(admin, magasin, tiers, (riz, "1"))
    with pytest.raises(SiteNonAutorise):
        valider(seul_magasin, brouillon)
    assert Deplacement.objects.get(pk=brouillon.pk).etat == "brouillon"
    assert not Operation.objects.filter(nature=Nature.ENVOI).exists()


# Journal d'audit (ADR 0005)


def test_les_changements_d_un_deplacement_vont_au_journal_d_audit(
    awa, kadi, brouillon, magasin, riz
):
    autre = Site.objects.create(
        code="D2", nom="Entrepôt secondaire", nature="depot", magasin=magasin
    )
    modifier_deplacement(awa, brouillon.pk, destination=autre.pk, lignes=[(riz.pk, "6")])
    rejeter_deplacement(kadi, brouillon.pk, motif="doublon")

    journal = JournalAudit.objects.filter(
        table_suivie__in=["stock_deplacement", "stock_lignedeplacement"]
    )
    actions = list(journal.order_by("id").values_list("table_suivie", "action"))
    assert actions == [
        ("stock_deplacement", "creation"),
        ("stock_lignedeplacement", "creation"),
        ("stock_lignedeplacement", "creation"),
        ("stock_lignedeplacement", "suppression"),
        ("stock_lignedeplacement", "modification"),
        ("stock_deplacement", "modification"),
        ("stock_deplacement", "modification"),
    ]
    assert journal.order_by("id").last().apres["motif_rejet"] == "doublon"


def test_une_reception_par_envoi_reste_tenue(kadi, brouillon):
    """La réception de la validation est la seule de son envoi (H11, index unique)."""
    envoi = valider(kadi, brouillon).deplacement.envoi
    assert Reception.objects.filter(transfert=envoi).count() == 1


def test_la_cle_d_une_validation_sur_un_autre_deplacement_est_refusee(
    admin, awa, kadi, brouillon, magasin, depot, riz
):
    autre = preparer(awa, magasin, depot, (riz, "1"))
    cle = uuid.uuid4()
    valider(kadi, brouillon, cle=cle)
    avant = comptes()

    with pytest.raises(CleDejaUtilisee):
        valider(kadi, autre, cle=cle)

    assert comptes() == avant
    assert Deplacement.objects.get(pk=autre.pk).etat == "brouillon"
