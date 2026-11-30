"""M-11 : la commande de développement `generer_volume` (réutilisée en D-5)."""

import io

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.models import F, Max, Sum
from django.utils import timezone
from unites import unite

from commandes.models import Commande, LigneAnnulation, Retour
from stock.models import Mouvement, Nature, Operation

pytestmark = pytest.mark.django_db

# Le générateur joue les huit gestes d'origine ; la contre-passation (M-18) vient du remplacement.
NATURES_JOUEES = set(Nature.values) - {Nature.CONTRE_PASSATION}
PETIT = {"mouvements": 600, "jours": 6, "magasins": 2, "depots_par_magasin": 1, "articles": 12}


def generer(**options):
    sortie = io.StringIO()
    call_command("generer_volume", base=connection.settings_dict["NAME"], stdout=sortie, **options)
    return sortie.getvalue()


@pytest.mark.lent
def test_un_petit_volume_joue_les_huit_natures_sans_ecart():
    sortie = generer(**PETIT)

    assert Mouvement.objects.count() >= PETIT["mouvements"]
    assert set(Operation.objects.values_list("nature", flat=True)) == NATURES_JOUEES
    assert "mouvements" in sortie
    # Le dernier jour simulé est la veille : rien n'est daté dans le futur.
    assert Operation.objects.aggregate(d=Max("date_reelle"))["d"] < timezone.now()
    call_command("verifier_soldes", stdout=io.StringIO())  # lève s'il y a un écart
    transits = (
        Mouvement.objects.filter(en_transit=True)
        .values("site", "article")
        .annotate(transit=Sum("quantite"))
    )
    assert all(ligne["transit"] >= 0 for ligne in transits)
    # Chaque livraison sert une vraie commande, livrée en entier (M-7, T102).
    livraisons = Operation.objects.filter(nature=Nature.LIVRAISON)
    assert livraisons.exists()
    assert not livraisons.filter(livraison__isnull=True).exists()
    assert not livraisons.exclude(site=F("livraison__commande__magasin")).exists()
    assert not Commande.objects.filter(soldee_le__isnull=True).exists()
    # Chaque annulation passe par son geste (M-8, T108) : une commande, aucun mouvement.
    annulations = Operation.objects.filter(nature=Nature.ANNULATION)
    assert annulations.exists()
    assert not annulations.filter(annulation__isnull=True).exists()
    assert not annulations.exclude(site=F("annulation__commande__magasin")).exists()
    assert not Mouvement.objects.filter(operation__nature=Nature.ANNULATION).exists()
    # Article et cause tournent par un compteur (T108) : plusieurs articles, trois causes.
    annulees = LigneAnnulation.objects.select_related("annulation", "ligne_commande")
    assert len({ligne.ligne_commande.article_id for ligne in annulees}) > 1
    assert {ligne.annulation.cause for ligne in annulees} == {"rupture", "client", "erreur"}
    # Chaque retour passe par son geste (M-9, T119) : une livraison du même magasin, les
    # deux causes ; chaque reprise a été relivrée (aucune commande non soldée, plus haut).
    retours = Operation.objects.filter(nature=Nature.RETOUR)
    assert retours.exists()
    assert not retours.filter(retour__isnull=True).exists()
    assert not retours.exclude(site=F("retour__livraison__operation__site")).exists()
    assert set(Retour.objects.values_list("cause", flat=True)) == {"client", "erreur_saisie"}


def test_refuse_une_autre_base_que_celle_connectee():
    with pytest.raises(CommandError, match="rien n'est écrit"):
        call_command("generer_volume", base="bayala_stock", stdout=io.StringIO(), **PETIT)
    assert not Operation.objects.exists()


def test_refuse_une_base_qui_a_deja_des_operations():
    # Le plus petit volume suffit à poser des opérations (T124) ; PETIT est vérifié plus haut.
    generer(**{**PETIT, "mouvements": 1, "jours": 1})
    avant = Operation.objects.count()
    assert avant > 0
    with pytest.raises(CommandError, match="déjà des opérations"):
        generer(**PETIT)
    assert Operation.objects.count() == avant


@pytest.mark.parametrize("option", ["magasins", "depots_par_magasin", "articles", "jours"])
def test_refuse_une_option_a_zero(option):
    with pytest.raises(CommandError, match="entier positif"):
        generer(**{**PETIT, option: 0})
    assert not Operation.objects.exists()


@pytest.mark.parametrize("etranger", ["site", "article"])
def test_refuse_une_base_qui_a_des_sites_ou_articles_d_ailleurs(etranger):
    """Garde contre une base neuve de production nommée comme la cible."""
    from referentiels.models import Article, Site

    if etranger == "site":
        Site.objects.create(code="M1", nom="Magasin du marché", nature=Site.Nature.MAGASIN)
    else:
        Article.objects.create(code="RIZ50", nom="Riz brisé 50 kg", unite_id=unite("sac"))
    with pytest.raises(CommandError, match="ne viennent pas de cette commande"):
        generer(**PETIT)
    assert not Operation.objects.exists()


def test_echoue_si_le_volume_demande_n_est_pas_atteint(monkeypatch):
    from stock.management.commands.generer_volume import Generateur

    monkeypatch.setattr(Generateur, "un_geste", lambda self, moment, tous: None)
    with pytest.raises(CommandError, match="volume non atteint"):
        generer(**PETIT)


def test_la_cadence_suit_le_volume_demande(monkeypatch):
    """20 000 mouvements en un jour (D-5 : 5 500 par jour) ; l'ancienne cadence fixe
    (20 à 90 s entre deux gestes) plafonnait vers 1 100 gestes. Gestes simulés : deux
    mouvements chacun, sans base, pour mesurer la cadence seule."""
    from stock.management.commands.generer_volume import Generateur

    moments = []

    def geste_simule(self, moment, tous):
        moments.append(moment)
        self.mouvements += 2

    monkeypatch.setattr(Generateur, "un_geste", geste_simule)
    generer(**{**PETIT, "mouvements": 20_000, "jours": 1})

    assert len(moments) >= (20_000 - Mouvement.objects.count()) // 2
    assert moments == sorted(moments)
    assert len({moment.date() for moment in moments}) == 1
    assert max(moments) < timezone.now()


def empreinte():
    """Le volume écrit, sans aucune clé primaire : natures, codes, quantités, dates."""
    return list(
        Mouvement.objects.order_by("id").values_list(
            "operation__nature", "site__code", "article__code", "quantite", "en_transit",
            "date_reelle",
        )
    )  # fmt: skip


def vider_et_decaler_les_sequences(decalage):
    """Base vidée (TRUNCATE n'est pas bloqué, ADR 0003), séquences décalées."""
    with connection.cursor() as curseur:
        curseur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # déclencheurs différés joués avant
        curseur.execute(
            "TRUNCATE stock_mouvement, stock_solde, stock_operation, "
            "referentiels_site, referentiels_article CASCADE"
        )
        for table in ("referentiels_site", "referentiels_article", "stock_operation"):
            curseur.execute(
                "SELECT setval(pg_get_serial_sequence(%s, 'id'), "
                "(SELECT last_value FROM pg_sequences WHERE sequencename = %s) + %s)",
                [table, f"{table}_id_seq", decalage],
            )


@pytest.mark.lent
def test_la_meme_graine_donne_le_meme_volume_quelles_que_soient_les_cles():
    """Deux passages sur une base vidée, clés primaires décalées entre les deux."""
    petit = {**PETIT, "mouvements": 120, "jours": 2}
    vider_et_decaler_les_sequences(7)
    generer(**petit)
    premier = empreinte()
    vider_et_decaler_les_sequences(1013)
    generer(**petit)

    assert empreinte() == premier
    assert len(premier) >= 120


def test_chaque_nature_des_le_plus_petit_volume():
    generer(**{**PETIT, "mouvements": 1, "jours": 1})
    assert set(Operation.objects.values_list("nature", flat=True)) == NATURES_JOUEES
    assert not Operation.objects.filter(nature=Nature.LIVRAISON, livraison__isnull=True).exists()
    assert not Operation.objects.filter(nature=Nature.ANNULATION, annulation__isnull=True).exists()
