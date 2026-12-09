"""M-24 : inventaire d'un site, comptage puis validation (ADR 0025).

Chaque critère de la ligne M-24 du plan a son test ; `verifier_soldes` passe sans écart après
chaque scénario (fixture automatique). La correction manuelle n'est pas touchée : sa suite
(`test_entrees_corrections.py`, `test_rapports_mouvements.py`) reste verte sans retouche.
"""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.contrib.auth.models import Permission
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from fils import Fil
from unites import unite

from audit.models import JournalAudit
from comptes.models import SiteAutorise
from comptes.perimetre import SiteNonAutorise
from metier.erreurs import RefusMetier
from referentiels.models import Article, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.inventaires import (
    clore_inventaire,
    compter_ligne,
    inventaires_lisibles,
    ouvrir_inventaire,
    valider_inventaire,
)
from stock.models import Inventaire, LigneInventaire, Mouvement, Nature, Operation, Solde
from stock.services import CleDejaUtilisee, Ligne, enregistrer_operation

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
def sel():
    return Article.objects.create(code="SEL", nom="Sel 25 kg", unite_id=unite("sac"))


@pytest.fixture
def admin(django_user_model):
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
    """Gestionnaire du magasin : ouvre et compte, ne valide pas."""
    return utilisateur_avec(django_user_model, "awa", [magasin], "stock.saisir_inventaire")


@pytest.fixture
def kadi(django_user_model, magasin):
    """Chef : compte et valide sur le magasin et son entrepôt ; antidate par un droit
    donné à la main, qu'aucun groupe proposé ne porte plus (H35 du 2026-12-03)."""
    return utilisateur_avec(
        django_user_model,
        "kadi",
        [magasin],
        "stock.antidater",
        "stock.saisir_inventaire",
        "stock.valider_inventaire",
    )


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` sans écart après chaque scénario (critère de M-24)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


def stocker(qui, site, article, quantite, *, il_y_a=timedelta(hours=1)):
    saisir_entree(
        qui,
        site=site,
        date_reelle=timezone.now() - il_y_a,
        cle=uuid.uuid4(),
        lignes=[(article.pk, quantite)],
    )


def ouvrir(qui, site, cle=None):
    return ouvrir_inventaire(qui, site=site.pk, cle=cle or uuid.uuid4()).inventaire


def compter(qui, inventaire, article, quantite, **options):
    return compter_ligne(qui, inventaire.pk, article=article.pk, quantite=quantite, **options)


def valider(qui, inventaire, cle=None):
    return valider_inventaire(qui, inventaire.pk, cle=cle or uuid.uuid4())


def solde(site, article):
    valeur = Solde.objects.filter(site=site, article=article).values_list("quantite", flat=True)
    return valeur.first() or D("0")


def comptes():
    return Operation.objects.count(), Mouvement.objects.count()


@pytest.fixture
def stock(admin, magasin, riz, mil, sel):
    stocker(admin, magasin, riz, "40")
    stocker(admin, magasin, mil, "10")
    stocker(admin, magasin, sel, "5")


# Critères de M-24


def test_compter_n_ecrit_aucun_mouvement_et_lit_le_solde(awa, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    avant = comptes()

    ligne = compter(awa, inventaire, riz, "37")

    assert comptes() == avant
    assert ligne.stock_lu == solde(magasin, riz) == D("40")
    assert ligne.quantite_comptee == D("37")
    assert ligne.compte_le == ligne.saisi_le  # l'heure du comptage : celle du relevé (T841)
    assert ligne.valide_le is None and ligne.auteur == awa


def test_compter_un_article_sans_stock_lit_zero(awa, magasin, riz):
    ligne = compter(awa, ouvrir(awa, magasin), riz, "3")
    assert ligne.stock_lu == 0


def test_un_article_au_stock_negatif_se_compte_et_la_validation_l_amene_au_compte(
    admin, awa, kadi, magasin, riz, mil
):
    """M-25 (ADR 0027, T1041) : le stock lu peut être négatif ; le compté, jamais. L'écart
    est compté moins lu : 2 − (−3) = 5 entrent, et le stock négatif disparaît."""
    corriger_stock(
        admin,
        site=magasin,
        date_reelle=timezone.now() - timedelta(hours=1),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "-3"), (mil.pk, "-1")],
        motif="Sorti avant la saisie de son entrée",
    )
    inventaire = ouvrir(awa, magasin)

    ligne = compter(awa, inventaire, riz, "2")
    compter(awa, inventaire, mil, "0")
    assert ligne.stock_lu == solde(magasin, riz) == D("-3")

    resultat = valider(kadi, inventaire)

    assert resultat.refusees == []
    assert solde(magasin, riz) == D("2") and solde(magasin, mil) == D("0")
    assert sorted(resultat.operation.mouvements.values_list("article__code", "quantite")) == [
        ("MIL", D("1")),
        ("RIZ50", D("5")),
    ]


def test_la_validation_amene_le_stock_de_chaque_article_au_compte(
    awa, kadi, magasin, riz, mil, stock
):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "37.5")
    compter(awa, inventaire, mil, "12")

    resultat = valider(kadi, inventaire)

    assert solde(magasin, riz) == D("37.5")
    assert solde(magasin, mil) == D("12")
    operation = resultat.operation
    assert operation.nature == Nature.INVENTAIRE
    assert operation.site == magasin and operation.auteur == kadi
    assert operation.reference == inventaire.numero
    assert sorted(operation.mouvements.values_list("article__code", "quantite")) == [
        ("MIL", D("2")),
        ("RIZ50", D("-2.5")),
    ]
    assert resultat.refusees == []
    lignes = LigneInventaire.objects.filter(inventaire=inventaire)
    assert all(ligne.valide_par == kadi and ligne.operation == operation for ligne in lignes)
    # `verifier_soldes` sans écart : fixture automatique


def test_une_ligne_sans_ecart_est_validee_sans_mouvement(awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "40")
    avant = comptes()

    resultat = valider(kadi, inventaire)

    assert comptes() == avant
    assert resultat.operation is None
    ligne = LigneInventaire.objects.get(inventaire=inventaire)
    assert ligne.valide_le is not None and ligne.operation is None


def test_un_article_saisi_apres_le_comptage_est_refuse_les_autres_valides(
    admin, awa, kadi, magasin, riz, mil, stock
):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "37")
    compter(awa, inventaire, mil, "8")
    # Saisi après le comptage, mais daté d'avant : seule la saisie le trahit.
    stocker(admin, magasin, riz, "1", il_y_a=timedelta(minutes=30))

    resultat = valider(kadi, inventaire)

    assert [refus["code"] for refus in resultat.refusees] == ["RIZ50"]
    (refus,) = resultat.refusees
    assert refus["rang"] == 1 and "recomptez la ligne" in refus["message"]
    assert solde(magasin, riz) == D("41")  # intact
    assert solde(magasin, mil) == D("8")
    riz_ligne = LigneInventaire.objects.get(inventaire=inventaire, article=riz)
    assert riz_ligne.valide_le is None


def test_un_article_date_apres_le_comptage_est_refuse_les_autres_valides(
    admin, kadi, magasin, riz, mil, monkeypatch
):
    midi = timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)
    monkeypatch.setattr(timezone, "now", lambda: midi)
    stocker(admin, magasin, riz, "40")
    stocker(admin, magasin, mil, "10")
    inventaire = ouvrir(kadi, magasin)
    # Saisi avant le relevé, mais daté après l'heure du comptage (papier d'il y a 30 min).
    stocker(admin, magasin, riz, "1", il_y_a=timedelta(minutes=10))
    compte_le = timezone.now() - timedelta(minutes=30)
    compter(kadi, inventaire, riz, "40", compte_le=compte_le)
    compter(kadi, inventaire, mil, "9", compte_le=compte_le)

    resultat = valider(kadi, inventaire)

    assert [refus["code"] for refus in resultat.refusees] == ["RIZ50"]
    assert solde(magasin, riz) == D("41")
    assert solde(magasin, mil) == D("9")


def test_toutes_les_lignes_a_recompter_rien_n_est_ecrit(admin, awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    stocker(admin, magasin, riz, "1", il_y_a=timedelta(minutes=5))
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        valider(kadi, inventaire)

    assert [ligne["code"] for ligne in refus.value.details["lignes"]] == ["RIZ50"]
    assert comptes() == avant
    assert not LigneInventaire.objects.filter(valide_le__isnull=False).exists()


def test_une_ligne_recomptee_est_validable(admin, awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    stocker(admin, magasin, riz, "2", il_y_a=timedelta(minutes=5))

    ligne = compter(awa, inventaire, riz, "33")
    resultat = valider(kadi, inventaire)

    assert ligne.stock_lu == D("42")
    assert resultat.refusees == []
    assert solde(magasin, riz) == D("33")
    assert LigneInventaire.objects.count() == 1  # recompter remplace, n'ajoute pas


def test_un_article_non_compte_n_est_jamais_touche(awa, kadi, magasin, riz, mil, sel, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "0")

    valider(kadi, inventaire)

    assert solde(magasin, riz) == 0
    assert solde(magasin, mil) == D("10") and solde(magasin, sel) == D("5")
    assert not Mouvement.objects.filter(operation__nature=Nature.INVENTAIRE, article=mil).exists()


def test_rejouer_la_cle_de_la_validation_n_ecrit_rien_de_plus(awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    cle = uuid.uuid4()
    premier = valider(kadi, inventaire, cle)
    avant = comptes()

    second = valider(kadi, inventaire, cle)

    assert second.deja_enregistree and not premier.deja_enregistree
    assert second.operation == premier.operation and second.validees == premier.validees
    assert comptes() == avant
    assert solde(magasin, riz) == D("30")


def test_rejouer_la_cle_d_une_validation_sans_ecart(awa, kadi, magasin, riz, mil, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "40")
    cle = uuid.uuid4()
    valider(kadi, inventaire, cle)
    compter(awa, inventaire, mil, "3")  # compté après : le rejeu ne le valide pas

    second = valider(kadi, inventaire, cle)

    assert second.deja_enregistree and second.operation is None
    assert LigneInventaire.objects.get(article=mil).valide_le is None


def test_la_cle_de_validation_d_un_autre_est_refusee(
    django_user_model, awa, kadi, magasin, riz, stock
):
    autre = utilisateur_avec(
        django_user_model,
        "moussa",
        [magasin],
        "stock.valider_inventaire",
        "stock.saisir_inventaire",
    )
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    cle = uuid.uuid4()
    valider(kadi, inventaire, cle)

    with pytest.raises(CleDejaUtilisee):
        valider(autre, inventaire, cle)


def test_la_cle_d_une_validation_sur_un_autre_inventaire_est_refusee(
    awa, kadi, magasin, riz, mil, stock
):
    premier, second = ouvrir(awa, magasin), ouvrir(awa, magasin)
    compter(awa, premier, riz, "30")
    compter(awa, second, mil, "3")
    cle = uuid.uuid4()
    valider(kadi, premier, cle)

    with pytest.raises(CleDejaUtilisee):
        valider(kadi, second, cle)
    assert LigneInventaire.objects.get(inventaire=second).valide_le is None


def test_une_cle_d_un_autre_geste_est_refusee(admin, awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    cle = uuid.uuid4()
    saisir_entree(admin, site=magasin, date_reelle=timezone.now(), cle=cle, lignes=[(riz.pk, "1")])

    with pytest.raises(CleDejaUtilisee):
        valider(kadi, inventaire, cle)


def test_la_validation_sans_le_droit_est_refusee(awa, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")

    with pytest.raises(RefusMetier) as refus:
        valider(awa, inventaire)

    assert refus.value.details["droit"] == "stock.valider_inventaire"
    assert solde(magasin, riz) == D("40")


def test_clore_sans_le_droit_est_refuse(awa, magasin):
    inventaire = ouvrir(awa, magasin)
    with pytest.raises(RefusMetier) as refus:
        clore_inventaire(awa, inventaire.pk)
    assert refus.value.details["droit"] == "stock.valider_inventaire"


def test_ouvrir_et_compter_demandent_le_droit_de_saisir(django_user_model, magasin, riz):
    sans = utilisateur_avec(django_user_model, "sans", [magasin])
    with pytest.raises(RefusMetier) as refus:
        ouvrir(sans, magasin)
    assert refus.value.details["droit"] == "stock.saisir_inventaire"

    valideur = utilisateur_avec(
        django_user_model, "valideur", [magasin], "stock.valider_inventaire"
    )
    inventaire = ouvrir(
        utilisateur_avec(django_user_model, "x", [magasin], "stock.saisir_inventaire"), magasin
    )
    with pytest.raises(RefusMetier) as refus:
        compter(valideur, inventaire, riz, "1")
    assert refus.value.details["droit"] == "stock.saisir_inventaire"


def test_une_ligne_validee_ne_se_recompte_plus_par_le_service(awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    valider(kadi, inventaire)

    with pytest.raises(RefusMetier, match="validée, elle ne change plus"):
        compter(awa, inventaire, riz, "31")


@pytest.mark.parametrize(
    "geste",
    [
        lambda qui, inv, article: compter(qui, inv, article, "1"),
        lambda qui, inv, article: valider(qui, inv),
        lambda qui, inv, article: clore_inventaire(qui, inv.pk),
    ],
    ids=["compter", "valider", "clore"],
)
def test_un_inventaire_clos_ne_change_plus_par_le_service(kadi, magasin, riz, mil, stock, geste):
    inventaire = ouvrir(kadi, magasin)
    compter(kadi, inventaire, mil, "10")
    clos = clore_inventaire(kadi, inventaire.pk)
    assert clos.etat == "clos" and clos.clos_par == kadi and clos.clos_le is not None

    with pytest.raises(RefusMetier, match="est clos : il ne change plus"):
        geste(kadi, inventaire, riz)
    assert LigneInventaire.objects.get(inventaire=inventaire).valide_le is None  # gardée


SQL_FIGES = {
    "ligne validée, quantité": "UPDATE stock_ligneinventaire SET quantite_comptee = 1 "
    "WHERE id = {ligne}",
    "ligne validée, effacée": "DELETE FROM stock_ligneinventaire WHERE id = {ligne}",
    "inventaire clos, rouvert": "UPDATE stock_inventaire SET etat = 'ouvert', clos_par_id = NULL, "
    "clos_le = NULL WHERE id = {inventaire}",
    "inventaire clos, effacé": "DELETE FROM stock_inventaire WHERE id = {inventaire}",
    "ligne non validée d'un clos": "UPDATE stock_ligneinventaire SET quantite_comptee = 1 "
    "WHERE id = {autre}",
    "ligne ajoutée à un clos": "INSERT INTO stock_ligneinventaire (inventaire_id, article_id, "
    "quantite_comptee, stock_lu, compte_le, saisi_le, auteur_id) SELECT {inventaire}, {sel}, 1, "
    "0, now(), now(), auteur_id FROM stock_inventaire WHERE id = {inventaire}",
}


@pytest.mark.parametrize("cas", list(SQL_FIGES))
def test_ligne_validee_et_inventaire_clos_figes_par_la_base(
    awa, kadi, magasin, riz, mil, sel, stock, cas
):
    inventaire = ouvrir(awa, magasin)
    ligne = compter(awa, inventaire, riz, "30")
    valider(kadi, inventaire)
    autre = compter(awa, inventaire, mil, "9")
    clore_inventaire(kadi, inventaire.pk)
    sql = SQL_FIGES[cas].format(
        ligne=ligne.pk, autre=autre.pk, inventaire=inventaire.pk, sel=sel.pk
    )

    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as curseur:
        curseur.execute(sql)


def test_une_ligne_validee_ne_change_plus_par_la_base_meme_ouvert(awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    ligne = compter(awa, inventaire, riz, "30")
    valider(kadi, inventaire)

    with pytest.raises(IntegrityError), transaction.atomic():
        LigneInventaire.objects.filter(pk=ligne.pk).update(quantite_comptee=D("31"))


def test_une_ligne_non_validee_ne_s_efface_pas_par_la_base(awa, magasin, riz):
    ligne = compter(awa, ouvrir(awa, magasin), riz, "1")
    with pytest.raises(IntegrityError), transaction.atomic():
        LigneInventaire.objects.filter(pk=ligne.pk).delete()


def test_la_base_refuse_une_validation_incoherente(awa, magasin, riz, stock):
    """Un écart validé sans opération : la contrainte de cohérence le refuse."""
    ligne = compter(awa, ouvrir(awa, magasin), riz, "30")
    with pytest.raises(IntegrityError), transaction.atomic():
        LigneInventaire.objects.filter(pk=ligne.pk).update(
            valide_par=awa, valide_le=timezone.now(), cle_validation=uuid.uuid4()
        )


def test_la_base_refuse_une_quantite_negative(awa, magasin, riz):
    ligne = compter(awa, ouvrir(awa, magasin), riz, "1")
    with pytest.raises(IntegrityError), transaction.atomic():
        LigneInventaire.objects.filter(pk=ligne.pk).update(quantite_comptee=D("-1"))


def test_un_magasin_qui_ne_vend_pas_son_stock_n_a_pas_d_inventaire(awa, admin, magasin, riz):
    Site.objects.filter(pk=magasin.pk).update(vend_son_stock=False)
    Site.objects.create(code="D9", nom="Entrepôt", nature=Site.Nature.DEPOT, magasin=magasin)

    with pytest.raises(RefusMetier, match="ne vend pas son propre stock") as refus:
        ouvrir(awa, magasin)
    assert "site" in refus.value.details["champs"]


def test_un_inventaire_ouvert_avant_le_passage_a_non_ne_compte_plus(kadi, magasin, depot, riz):
    inventaire = ouvrir(kadi, magasin)
    Site.objects.filter(pk=magasin.pk).update(vend_son_stock=False)
    with pytest.raises(RefusMetier, match="ne vend pas son propre stock"):
        compter(kadi, inventaire, riz, "1")


def test_un_entrepot_a_son_inventaire(kadi, depot, riz, admin):
    stocker(admin, depot, riz, "6")
    inventaire = ouvrir(kadi, depot)
    compter(kadi, inventaire, riz, "4")
    valider(kadi, inventaire)
    assert solde(depot, riz) == D("4")


def test_ouvrir_hors_de_son_site_est_refuse(awa):
    autre = Site.objects.create(code="M2", nom="Autre magasin", nature="magasin")
    with pytest.raises(SiteNonAutorise):
        ouvrir(awa, autre)


def test_un_inventaire_d_ailleurs_repond_comme_un_inconnu(awa, admin, riz):
    autre = Site.objects.create(code="M2", nom="Autre magasin", nature="magasin")
    inventaire = ouvrir(admin, autre)
    with pytest.raises(RefusMetier, match="Inventaire inconnu"):
        compter(awa, inventaire, riz, "1")
    assert inventaire not in inventaires_lisibles(awa)
    assert inventaire in inventaires_lisibles(admin)


def test_rejouer_la_cle_d_ouverture_ne_cree_pas_de_doublon(django_user_model, awa, magasin):
    cle = uuid.uuid4()
    premier = ouvrir_inventaire(awa, site=magasin.pk, cle=cle)
    second = ouvrir_inventaire(awa, site=magasin.pk, cle=cle)
    assert second.deja_enregistre and second.inventaire == premier.inventaire
    assert Inventaire.objects.count() == 1
    autre = utilisateur_avec(django_user_model, "moussa", [magasin], "stock.saisir_inventaire")
    with pytest.raises(CleDejaUtilisee):
        ouvrir_inventaire(autre, site=magasin.pk, cle=cle)


@pytest.mark.parametrize(
    ("quantite", "message"),
    [("-1", None), ("1.234", None), ("abc", None), (None, None)],
)
def test_une_quantite_comptee_refusee_dit_son_champ(awa, magasin, riz, quantite, message):
    inventaire = ouvrir(awa, magasin)
    with pytest.raises(RefusMetier) as refus:
        compter(awa, inventaire, riz, quantite)
    assert "quantite" in refus.value.details["champs"]


def test_un_article_inconnu_ou_archive_est_refuse(awa, magasin, riz):
    inventaire = ouvrir(awa, magasin)
    with pytest.raises(RefusMetier, match="Article inconnu"):
        compter_ligne(awa, inventaire.pk, article=999999, quantite="1")
    Article.objects.filter(pk=riz.pk).update(archive=True)
    with pytest.raises(RefusMetier) as refus:
        compter(awa, inventaire, riz, "1")
    assert "article" in refus.value.details["champs"]


def test_l_heure_du_comptage_n_est_jamais_future(kadi, magasin, riz):
    inventaire = ouvrir(kadi, magasin)
    with pytest.raises(RefusMetier, match="futur") as refus:
        compter(kadi, inventaire, riz, "1", compte_le=timezone.now() + timedelta(minutes=5))
    assert "compte_le" in refus.value.details["champs"]


def test_antidater_le_comptage_demande_le_superutilisateur(awa, magasin, riz):
    inventaire = ouvrir(awa, magasin)
    with pytest.raises(RefusMetier, match="superutilisateur"):
        compter(awa, inventaire, riz, "1", compte_le=timezone.now() - timedelta(days=2))


def test_valider_sans_ligne_en_attente_est_refuse(kadi, magasin):
    inventaire = ouvrir(kadi, magasin)
    with pytest.raises(RefusMetier, match="n'attend sa validation"):
        valider(kadi, inventaire)


def test_la_validation_se_fait_en_plusieurs_fois(awa, kadi, magasin, riz, mil, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "39")
    premier = valider(kadi, inventaire)
    compter(awa, inventaire, mil, "11")
    second = valider(kadi, inventaire)

    assert premier.operation != second.operation
    assert solde(magasin, riz) == D("39") and solde(magasin, mil) == D("11")
    assert Operation.objects.filter(nature=Nature.INVENTAIRE).count() == 2


def test_les_changements_d_un_inventaire_vont_au_journal_d_audit(awa, kadi, magasin, riz, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    compter(awa, inventaire, riz, "31")
    valider(kadi, inventaire)
    clore_inventaire(kadi, inventaire.pk)

    actions = list(
        JournalAudit.objects.filter(table_suivie__in=["stock_inventaire", "stock_ligneinventaire"])
        .order_by("id")
        .values_list("table_suivie", "action")
    )
    assert actions == [
        ("stock_inventaire", "creation"),
        ("stock_ligneinventaire", "creation"),
        ("stock_ligneinventaire", "modification"),
        ("stock_ligneinventaire", "modification"),
        ("stock_inventaire", "modification"),
    ]


def test_la_correction_manuelle_reste_a_part(admin, awa, kadi, magasin, riz, stock):
    """La correction garde sa nature et son motif ; l'inventaire n'en écrit pas (ADR 0025)."""
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "30")
    valider(kadi, inventaire)
    corriger_stock(
        admin,
        site=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "-1")],
        motif="sac percé",
    )
    natures = list(Operation.objects.order_by("id").values_list("nature", flat=True))
    assert natures[-2:] == [Nature.INVENTAIRE, Nature.CORRECTION]
    assert solde(magasin, riz) == D("29")


class _Annuler(Exception):
    pass


def test_verifier_soldes_voit_une_operation_inventaire_sans_ses_lignes(admin, magasin, riz, stock):
    """Une opération `inventaire` écrite hors du geste (sans lignes qui la justifient) est un
    écart de `verifier_soldes` (M-24)."""
    with pytest.raises(_Annuler), transaction.atomic():
        enregistrer_operation(
            admin,
            nature=Nature.INVENTAIRE,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[Ligne(article=riz.pk, quantite=D("-1"))],
        )
        sortie = io.StringIO()
        with pytest.raises(CommandError, match="1 écart"):
            call_command("verifier_soldes", stdout=sortie)
        assert "Écart des inventaires" in sortie.getvalue()
        raise _Annuler


# Concurrence (deux connexions)


concurrence = pytest.mark.django_db(transaction=True)


@concurrence
def test_deux_validations_simultanees_une_seule_ecrit(awa, kadi, magasin, riz, mil, stock):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "37")
    compter(awa, inventaire, mil, "12")
    autre = Fil(lambda: valider(kadi, inventaire))

    with transaction.atomic():
        premiere = valider(kadi, inventaire)
        # la seconde attend le verrou de l'inventaire
        assert autre.bloque(ligne="stock_inventaire")

    second = autre.fin()
    assert isinstance(second.erreur, RefusMetier)
    assert "n'attend sa validation" in second.erreur.message
    assert Operation.objects.filter(nature=Nature.INVENTAIRE).count() == 1
    assert premiere.operation.mouvements.count() == 2
    assert solde(magasin, riz) == D("37") and solde(magasin, mil) == D("12")


@concurrence
def test_la_meme_cle_validee_deux_fois_en_meme_temps_n_ecrit_qu_une_fois(
    awa, kadi, magasin, riz, stock
):
    inventaire = ouvrir(awa, magasin)
    compter(awa, inventaire, riz, "37")
    cle = uuid.uuid4()
    autre = Fil(lambda: valider(kadi, inventaire, cle))

    with transaction.atomic():
        premiere = valider(kadi, inventaire, cle)
        assert autre.bloque(ligne="stock_inventaire")

    second = autre.fin()
    assert second.erreur is None and second.resultat.deja_enregistree
    assert second.resultat.operation == premiere.operation
    assert Operation.objects.filter(nature=Nature.INVENTAIRE).count() == 1


@concurrence
def test_un_comptage_attend_le_geste_en_cours_sur_le_solde(admin, awa, magasin, riz, stock):
    """Le relevé lit le solde `FOR SHARE` : un geste en cours finit d'abord, son mouvement
    est dans le stock lu."""
    inventaire = ouvrir(awa, magasin)
    autre = Fil(lambda: compter(awa, inventaire, riz, "41"))

    with transaction.atomic():
        stocker(admin, magasin, riz, "1", il_y_a=timedelta(minutes=1))
        assert autre.bloque(ligne="stock_solde")

    ligne = autre.fin().resultat
    assert ligne.stock_lu == D("41")
