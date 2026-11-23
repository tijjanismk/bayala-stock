"""M-11 : la commande de développement `generer_volume` (réutilisée en D-5)."""

import io

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.db.models import Max, Sum
from django.utils import timezone

from stock.models import Mouvement, Nature, Operation

pytestmark = pytest.mark.django_db

PETIT = {"mouvements": 600, "jours": 6, "magasins": 2, "depots_par_magasin": 1, "articles": 12}


def generer(**options):
    sortie = io.StringIO()
    call_command("generer_volume", base=connection.settings_dict["NAME"], stdout=sortie, **options)
    return sortie.getvalue()


def test_un_petit_volume_joue_les_huit_natures_sans_ecart():
    sortie = generer(**PETIT)

    assert Mouvement.objects.count() >= PETIT["mouvements"]
    assert set(Operation.objects.values_list("nature", flat=True)) == set(Nature.values)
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


def test_refuse_une_autre_base_que_celle_connectee():
    with pytest.raises(CommandError, match="rien n'est écrit"):
        call_command("generer_volume", base="bayala_stock", stdout=io.StringIO(), **PETIT)
    assert not Operation.objects.exists()


def test_refuse_une_base_qui_a_deja_des_operations():
    generer(**PETIT)
    avant = Operation.objects.count()
    with pytest.raises(CommandError, match="déjà des opérations"):
        generer(**PETIT)
    assert Operation.objects.count() == avant
