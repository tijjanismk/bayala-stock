"""M-18 : annuler et remplacer une entrée, une correction ou un stock initial (ADR 0020)."""

import io
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import Sum
from django.utils import timezone
from unites import unite

from comptes.models import SiteAutorise
from metier.erreurs import RefusMetier
from metier.numeros import numero_operation
from referentiels.models import Article, Site
from stock.corrections import corriger_stock
from stock.entrees import saisir_entree
from stock.models import Mouvement, Nature, Operation, Solde
from stock.remplacement import cle_de_la_contre_passation, remplacer_document
from stock.services import CleDejaUtilisee, Ligne, enregistrer_operation
from stock.stock_initial import importer_stock_initial
from stock.transferts import envoyer_transfert

pytestmark = pytest.mark.django_db

EMPREINTE = "a" * 64
AUTRE_EMPREINTE = "b" * 64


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
    """Superutilisateur actif : le seul qui annule et remplace."""
    return django_user_model.objects.create_superuser("chef", password="essai-local")


@pytest.fixture
def awa(django_user_model, magasin):
    """Gestionnaire du magasin, avec les droits de la saisie : jamais celui de remplacer."""
    utilisateur = django_user_model.objects.create_user("awa", password="essai-local")
    SiteAutorise.objects.create(utilisateur=utilisateur, site=magasin)
    return utilisateur


@pytest.fixture(autouse=True)
def soldes_verifies_apres_chaque_test(db):
    """`verifier_soldes` sans écart après chaque scénario (critère de M-18)."""
    yield
    call_command("verifier_soldes", stdout=io.StringIO())


def jours(n):
    return timezone.now() - timedelta(days=n)


def entree(chef, site, *lignes, date=None, reference="BL-1"):
    return saisir_entree(
        chef,
        site=site,
        date_reelle=date or timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
        reference=reference,
    ).operation


def correction(chef, site, *lignes, date=None, motif="Comptage"):
    return corriger_stock(
        chef,
        site=site,
        date_reelle=date or timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
        motif=motif,
    ).operation


def remplacer(chef, original, *lignes, motif="Erreur de saisie", **options):
    options.setdefault("cle", uuid.uuid4())
    return remplacer_document(
        chef,
        original=original,
        motif=motif,
        lignes=[(article.pk, q) for article, q in lignes],
        **options,
    )


def stock_a(site, article, date):
    """Somme des mouvements hors transit jusqu'à `date` (ADR 0004)."""
    return Mouvement.objects.filter(
        site=site, article=article, en_transit=False, date_reelle__lte=date
    ).aggregate(total=Sum("quantite"))["total"] or D(0)


def comptes():
    return Operation.objects.count(), Mouvement.objects.count(), Solde.objects.count()


def solde(site, article):
    return Solde.objects.get(site=site, article=article).quantite


# Le cas de base : une entrée remplacée


def test_une_entree_remplacee_donne_un_stock_juste_a_chaque_date(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"), date=jours(2))
    sortie = correction(chef, magasin, (riz, "-80"), date=jours(1))

    resultat = remplacer(chef, original, (riz, "90"))

    assert resultat.deja_enregistre is False
    assert stock_a(magasin, riz, jours(2)) == D(90)  # la date de l'original est gardée
    assert stock_a(magasin, riz, jours(1)) == D(10)
    assert solde(magasin, riz) == D(10)
    # La trace : l'original est marqué remplacé, rien n'a bougé.
    original.refresh_from_db()
    assert original.remplacee_par == resultat.corrige
    assert original.contre_passee_par == resultat.contre_passation
    assert resultat.corrige.remplace == original
    assert resultat.contre_passation.annule == original
    assert resultat.contre_passation.nature == Nature.CONTRE_PASSATION
    assert resultat.corrige.nature == Nature.ENTREE
    assert resultat.corrige.reference == "BL-1"  # reprise de l'original
    assert resultat.contre_passation.date_reelle == original.date_reelle
    assert resultat.corrige.date_reelle == original.date_reelle
    assert resultat.contre_passation.auteur == chef
    assert Mouvement.objects.filter(operation=original).get().quantite == D(100)
    assert Mouvement.objects.filter(operation=resultat.contre_passation).get().quantite == D(-100)
    assert numero_operation(
        resultat.contre_passation.nature, resultat.contre_passation.pk
    ).startswith("CTR-")
    assert sortie.pk  # la sortie, elle, n'a pas changé


def test_le_motif_est_sur_la_contre_passation_et_sur_le_corrige(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"))
    resultat = remplacer(chef, original, (riz, "90"), motif="  Mauvais comptage  ")
    assert resultat.contre_passation.motif == "Mauvais comptage"
    assert resultat.corrige.motif == "Mauvais comptage"
    resultat = remplacer(
        chef,
        resultat.corrige,
        (riz, "95"),
        motif="Revu",
        motif_du_corrige="Avec le bon de livraison",
    )
    assert resultat.corrige.motif == "Avec le bon de livraison"


def test_le_corrige_peut_changer_de_date_et_de_site(chef, magasin, depot, riz):
    original = entree(chef, magasin, (riz, "100"), date=jours(2))
    resultat = remplacer(chef, original, (riz, "100"), site=depot, date_reelle=jours(1))
    assert resultat.corrige.site == depot
    assert resultat.corrige.date_reelle != original.date_reelle
    assert stock_a(magasin, riz, jours(0)) == D(0)
    assert solde(depot, riz) == D(100)
    assert stock_a(depot, riz, jours(2)) == D(0)  # le corrigé n'existe pas avant son jour


def test_la_date_de_saisie_de_l_original_ne_change_pas(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"), date=jours(2))
    saisie = original.date_saisie
    resultat = remplacer(chef, original, (riz, "90"))
    original.refresh_from_db()
    assert original.date_saisie == saisie
    assert resultat.corrige.date_saisie >= saisie


def test_aucun_plafond_d_antidatage_pour_le_remplacement(chef, magasin, riz):
    original = enregistrer_operation(
        chef,
        nature=Nature.ENTREE,
        site=magasin,
        date_reelle=jours(40),
        cle=uuid.uuid4(),
        lignes=[Ligne(article=riz.pk, quantite=D(100))],
        date_libre=True,
    ).operation
    resultat = remplacer(chef, original, (riz, "90"))
    assert resultat.contre_passation.date_reelle == original.date_reelle
    assert stock_a(magasin, riz, jours(39)) == D(90)
    assert solde(magasin, riz) == D(90)
    # Le futur reste refusé, même pour le superutilisateur.
    with pytest.raises(RefusMetier, match="futur"):
        remplacer(
            chef, resultat.corrige, (riz, "90"), date_reelle=timezone.now() + timedelta(days=1)
        )


def test_sans_date_libre_le_plafond_de_sept_jours_reste(chef, magasin, riz):
    with pytest.raises(RefusMetier, match="7 jours"):
        saisir_entree(
            chef,
            site=magasin,
            date_reelle=jours(40),
            cle=uuid.uuid4(),
            lignes=[(riz.pk, "10")],
        )


# Le stock passé peut devenir négatif (ADR 0027) ; le refus qui reste se dit en mots


def test_un_remplacement_qui_rend_un_stock_passe_negatif_passe(chef, magasin, riz):
    """Avant M-25 : refusé sans rien écrire (« Annuler ENT-… rendrait le stock négatif »).
    Le remplacement n'est plus refusé pour un stock passé négatif (ADR 0027)."""
    original = entree(chef, magasin, (riz, "100"), date=jours(2))
    correction(chef, magasin, (riz, "-80"), date=jours(1))

    resultat = remplacer(chef, original, (riz, "70"))

    assert solde(magasin, riz) == D(-10)
    assert stock_a(magasin, riz, jours(1)) == D(-10)
    assert resultat.corrige.remplace_id == original.pk


def test_une_contre_passation_refusee_se_dit_en_mots_sans_rien_ecrire(chef, magasin, riz, mil):
    """Le refus qui reste à la contre-passation : un article archivé depuis l'original."""
    original = entree(chef, magasin, (riz, "100"), date=jours(2))
    correction(chef, magasin, (riz, "-100"), date=jours(1))  # solde nul : archivable
    Article.objects.filter(pk=riz.pk).update(archive=True)
    avant = comptes()

    with pytest.raises(RefusMetier) as refus:
        remplacer(chef, original, (mil, "5"))

    assert "Annuler ENT-" in refus.value.message and "est refusé" in refus.value.message
    assert "archivé" in refus.value.message and "négatif" not in refus.value.message
    assert comptes() == avant
    assert not Operation.objects.filter(remplace=original).exists()


def test_le_corrige_refuse_est_refuse_avec_le_rang_de_sa_ligne(chef, magasin, riz, mil):
    original = entree(chef, magasin, (riz, "10"))
    avant = comptes()
    with pytest.raises(RefusMetier) as refus:
        remplacer(chef, original, (riz, "10"), (mil, "0"))
    assert refus.value.details["lignes"][0]["rang"] == 2
    assert comptes() == avant


def test_cent_remplace_par_quatre_vingt_dix_laisse_dix(chef, magasin, riz):
    """Avant M-25, le même test refusait d'abord un corrigé de 70 (stock négatif) : ce
    refus est retourné dans `test_un_remplacement_qui_rend_un_stock_passe_negatif_passe`."""
    original = entree(chef, magasin, (riz, "100"), date=jours(2))
    correction(chef, magasin, (riz, "-80"), date=jours(1))
    remplacer(chef, original, (riz, "90"))  # le corrigé d'abord, la contre-passation ensuite
    assert solde(magasin, riz) == D(10)


def test_remplacer_une_entree_deja_sortie_par_un_corrige_plus_grand(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"), date=jours(2))
    correction(chef, magasin, (riz, "-100"), date=jours(1))  # tout est parti
    remplacer(chef, original, (riz, "130"))
    assert solde(magasin, riz) == D(30)


# Une correction : le signe décide de l'ordre des écritures


def test_une_correction_negative_remplacee_par_une_plus_forte_passe_si_le_stock_suffit(
    chef, magasin, riz
):
    entree(chef, magasin, (riz, "10"), date=jours(2))
    original = correction(chef, magasin, (riz, "-5"), date=jours(1))
    resultat = remplacer(chef, original, (riz, "-8"))  # +5 puis -8 : net -3, il reste 2
    assert solde(magasin, riz) == D(2)
    assert resultat.corrige.nature == Nature.CORRECTION
    assert stock_a(magasin, riz, jours(1)) == D(2)


def test_une_correction_negative_remplacee_par_trop_passe(chef, magasin, riz):
    """Avant M-25 : refusée (10 en stock, −20 demandés). Elle passe et laisse −10."""
    entree(chef, magasin, (riz, "10"), date=jours(2))
    original = correction(chef, magasin, (riz, "-5"), date=jours(1))
    remplacer(chef, original, (riz, "-20"))  # +5 puis −20
    assert solde(magasin, riz) == D(-10)


def test_une_correction_remplacee_garde_un_motif_obligatoire(chef, magasin, riz):
    entree(chef, magasin, (riz, "10"))
    original = correction(chef, magasin, (riz, "-5"))
    with pytest.raises(RefusMetier, match="motif"):
        remplacer(chef, original, (riz, "-4"), motif="  ")
    resultat = remplacer(chef, original, (riz, "-4"), motif="Mauvais signe")
    assert resultat.corrige.motif == "Mauvais signe"


# Les refus de droit


def test_un_utilisateur_qui_n_est_pas_superutilisateur_est_refuse(chef, awa, magasin, riz):
    original = entree(chef, magasin, (riz, "100"))
    avant = comptes()
    with pytest.raises(RefusMetier) as refus:
        remplacer(awa, original, (riz, "90"))
    assert refus.value.details["droit"] == "superutilisateur"  # 403 pour l'API
    assert comptes() == avant


def test_un_superutilisateur_inactif_est_refuse(chef, django_user_model, magasin, riz):
    original = entree(chef, magasin, (riz, "100"))
    ancien = django_user_model.objects.create_superuser("ancien", password="essai-local")
    ancien.is_active = False
    ancien.save()
    with pytest.raises(RefusMetier):
        remplacer(ancien, original, (riz, "90"))


def test_le_service_refuse_les_liens_a_qui_n_est_pas_superutilisateur(awa, magasin, riz):
    with pytest.raises(RefusMetier, match="superutilisateur"):
        enregistrer_operation(
            awa,
            nature=Nature.ENTREE,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[Ligne(article=riz.pk, quantite=D(1))],
            date_libre=True,
        )
    with pytest.raises(RuntimeError):  # une contre-passation sans original n'existe pas
        enregistrer_operation(
            awa,
            nature=Nature.CONTRE_PASSATION,
            site=magasin,
            date_reelle=timezone.now(),
            cle=uuid.uuid4(),
            lignes=[],
            motif="x",
        )


# Un original ne se remplace qu'une fois


def test_un_original_remplace_deux_fois_est_refuse(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"))
    premier = remplacer(chef, original, (riz, "90"))
    avant = comptes()
    with pytest.raises(RefusMetier) as refus:
        remplacer(chef, original, (riz, "80"))
    assert "déjà remplacée" in refus.value.message
    assert numero_operation(Nature.ENTREE, premier.corrige.pk) in refus.value.message
    assert comptes() == avant


def test_le_document_corrige_se_remplace_a_son_tour(chef, magasin, riz):
    premier = remplacer(chef, entree(chef, magasin, (riz, "100")), (riz, "90"))
    second = remplacer(chef, premier.corrige, (riz, "95"))
    assert second.corrige.remplace == premier.corrige
    assert solde(magasin, riz) == D(95)


def test_la_base_garde_l_unicite_du_lien_meme_en_sql_brut(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"))
    remplacer(chef, original, (riz, "90"))
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, "
            "reference, cle, remplace_id) VALUES ('entree', %s, %s, now(), '', '', %s, %s)",
            [magasin.pk, chef.pk, uuid.uuid4(), original.pk],
        )


def test_on_ne_remplace_ni_une_contre_passation_ni_un_autre_geste(chef, magasin, riz):
    resultat = remplacer(chef, entree(chef, magasin, (riz, "100")), (riz, "90"))
    with pytest.raises(RefusMetier, match="contre-passation"):
        remplacer(chef, resultat.contre_passation, (riz, "1"))
    with pytest.raises(RefusMetier, match="Document inconnu"):
        remplacer(chef, 999_999, (riz, "1"))


def test_les_contrainte_de_la_base_sur_les_liens(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"))
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as curseur:
        curseur.execute(  # une contre-passation sans original
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, "
            "reference, cle) VALUES ('contre_passation', %s, %s, now(), 'x', '', %s)",
            [magasin.pk, chef.pk, uuid.uuid4()],
        )
    with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as curseur:
        curseur.execute(  # une entrée qui annule
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, "
            "reference, cle, annule_id) VALUES ('entree', %s, %s, now(), '', '', %s, %s)",
            [magasin.pk, chef.pk, uuid.uuid4(), original.pk],
        )


# Rejeu de la clé


def test_le_rejeu_de_la_cle_rend_le_meme_remplacement_sans_rien_ecrire(chef, magasin, riz):
    original = entree(chef, magasin, (riz, "100"))
    cle = uuid.uuid4()
    premier = remplacer(chef, original, (riz, "90"), cle=cle)
    avant = comptes()
    rejeu = remplacer(chef, original, (riz, "90"), cle=cle)
    assert rejeu.deja_enregistre is True
    assert rejeu.corrige.pk == premier.corrige.pk
    assert rejeu.contre_passation.pk == premier.contre_passation.pk
    assert comptes() == avant
    assert premier.contre_passation.cle == cle_de_la_contre_passation(cle)


def test_une_cle_qui_sert_a_un_autre_original_est_refusee(chef, magasin, riz):
    cle = uuid.uuid4()
    remplacer(chef, entree(chef, magasin, (riz, "100")), (riz, "90"), cle=cle)
    autre = entree(chef, magasin, (riz, "5"))
    with pytest.raises(CleDejaUtilisee):
        remplacer(chef, autre, (riz, "4"), cle=cle)


# Un stock initial remplacé


def stock_initial(chef, site, *lignes, date, empreinte=EMPREINTE):
    return importer_stock_initial(
        chef,
        site=site,
        date_reelle=date,
        cle=uuid.uuid4(),
        lignes=[(article.pk, q) for article, q in lignes],
        nom_fichier="stock.xlsx",
        empreinte=empreinte,
    ).operation


def remplacer_initial(chef, original, *lignes, empreinte=EMPREINTE, **options):
    options.setdefault("cle", uuid.uuid4())
    return remplacer_document(
        chef,
        original=original,
        motif="Fichier corrigé",
        lignes=[(article.pk, q) for article, q in lignes],
        nom_fichier="stock-corrige.xlsx",
        empreinte=empreinte,
        **options,
    )


def test_un_stock_initial_se_remplace_et_garde_un_seul_stock_initial_vivant(
    chef, magasin, riz, mil
):
    original = stock_initial(chef, magasin, (riz, "100"), (mil, "50"), date=jours(2))
    entree(chef, magasin, (riz, "10"), date=jours(1))

    resultat = remplacer_initial(chef, original, (riz, "90"), (mil, "60"))

    assert resultat.corrige.nature == Nature.STOCK_INITIAL
    assert resultat.corrige.remplace == original
    assert stock_a(magasin, riz, jours(2)) == D(90)
    assert solde(magasin, riz) == D(100)
    assert solde(magasin, mil) == D(60)
    # Une entrée datée du même jour que le stock initial reste permise (B7) ; une plus ancienne,
    # non : le vivant est le corrigé.
    entree(chef, magasin, (riz, "1"), date=jours(1))
    with pytest.raises(RefusMetier, match="stock initial"):
        entree(chef, magasin, (riz, "1"), date=jours(3))
    # Il se remplace encore : la chaîne ne s'arrête pas.
    remplacer_initial(chef, resultat.corrige, (riz, "80"), (mil, "60"))
    assert solde(magasin, riz) == D(91)


def test_un_stock_initial_remplace_garde_le_meme_site_et_son_fichier(chef, magasin, depot, riz):
    original = stock_initial(chef, magasin, (riz, "100"), date=jours(1))
    with pytest.raises(RefusMetier, match="même site"):
        remplacer_initial(chef, original, (riz, "100"), site=depot)
    with pytest.raises(RefusMetier, match="empreinte"):
        remplacer_document(
            chef,
            original=original,
            motif="x",
            lignes=[(riz.pk, "1")],
            cle=uuid.uuid4(),
        )
    stock_initial(chef, depot, (riz, "5"), date=jours(1), empreinte=AUTRE_EMPREINTE)
    with pytest.raises(RefusMetier, match="déjà servi"):
        remplacer_initial(chef, original, (riz, "100"), empreinte=AUTRE_EMPREINTE)


def test_un_stock_initial_remplace_ne_passe_pas_apres_le_premier_geste_du_site(chef, magasin, riz):
    original = stock_initial(chef, magasin, (riz, "100"), date=jours(2))
    entree(chef, magasin, (riz, "10"), date=jours(1))
    avant = comptes()
    with pytest.raises(RefusMetier, match="ENT-"):
        remplacer_initial(chef, original, (riz, "100"), date_reelle=timezone.now())
    assert comptes() == avant


def test_un_stock_initial_remplace_par_moins_que_ce_qui_est_sorti_passe(chef, magasin, riz):
    """Avant M-25 : refusé (50 remis, 80 sortis). Il passe et laisse −30 (ADR 0027)."""
    original = stock_initial(chef, magasin, (riz, "100"), date=jours(2))
    correction(chef, magasin, (riz, "-80"), date=jours(1))
    remplacer_initial(chef, original, (riz, "50"))
    assert solde(magasin, riz) == D(-30)


def test_un_stock_initial_remplace_ignore_une_ligne_a_zero_et_dit_les_rangs_recus(
    chef, magasin, riz, mil
):
    original = stock_initial(chef, magasin, (riz, "100"), date=jours(1))
    avant = comptes()
    with pytest.raises(RefusMetier, match="non nulle"):
        remplacer_initial(chef, original, (riz, "0"))
    assert comptes() == avant
    resultat = remplacer_initial(chef, original, (mil, "0"), (riz, "30"))
    assert Mouvement.objects.filter(operation=resultat.corrige).count() == 1


# Seules trois natures ici : l'envoi et la réception ont leur geste (M-20)


def test_un_envoi_ne_se_remplace_pas_par_ce_geste_mais_par_celui_des_transferts(
    chef, magasin, depot, riz
):
    entree(chef, magasin, (riz, "10"), date=jours(1))
    envoi = envoyer_transfert(
        chef,
        site=magasin,
        site_destination=depot,
        date_reelle=timezone.now() - timedelta(minutes=5),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "5")],
    ).operation
    with pytest.raises(RefusMetier, match="geste des transferts"):
        remplacer(chef, envoi, (riz, "1"))
