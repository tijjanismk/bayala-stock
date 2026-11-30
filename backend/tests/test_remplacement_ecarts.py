"""M-18 : `verifier_soldes` voit les remplacements incohérents (ADR 0020).

Hors de `test_remplacement.py` : celui-ci vérifie « aucun écart » après chaque test.
"""

import io
import uuid

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.utils import timezone
from unites import unite

from referentiels.models import Article, Site
from stock.entrees import saisir_entree
from stock.remplacement import remplacer_document

pytestmark = pytest.mark.django_db


@pytest.fixture
def monde(django_user_model):
    magasin = Site.objects.create(code="M1", nom="Magasin", nature=Site.Nature.MAGASIN)
    riz = Article.objects.create(code="RIZ", nom="Riz", unite_id=unite("sac"))
    chef = django_user_model.objects.create_superuser("chef", password="essai-local")
    original = saisir_entree(
        chef,
        site=magasin,
        date_reelle=timezone.now(),
        cle=uuid.uuid4(),
        lignes=[(riz.pk, "10")],
    ).operation
    return {"magasin": magasin, "riz": riz, "chef": chef, "original": original}


def ecarts():
    sortie = io.StringIO()
    with pytest.raises(CommandError):
        call_command("verifier_soldes", stdout=sortie)
    return sortie.getvalue()


def test_un_remplacement_correct_ne_laisse_aucun_ecart(monde):
    remplacer_document(
        monde["chef"],
        original=monde["original"],
        cle=uuid.uuid4(),
        motif="Erreur",
        lignes=[(monde["riz"].pk, "8")],
    )
    call_command("verifier_soldes", stdout=io.StringIO())


def test_une_contre_passation_sans_document_corrige_est_un_ecart(monde):
    # Insérée en SQL brut : le geste, lui, écrit toujours les deux.
    with connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, "
            "reference, cle, annule_id) VALUES ('contre_passation', %s, %s, %s, 'x', '', %s, %s) "
            "RETURNING id",
            [
                monde["magasin"].pk,
                monde["chef"].pk,
                monde["original"].date_reelle,
                uuid.uuid4(),
                monde["original"].pk,
            ],
        )
        contre = curseur.fetchone()[0]
        curseur.execute(
            "INSERT INTO stock_mouvement (operation_id, site_id, article_id, quantite, "
            "en_transit, date_reelle) VALUES (%s, %s, %s, -10, false, %s)",
            [contre, monde["magasin"].pk, monde["riz"].pk, monde["original"].date_reelle],
        )
    texte = ecarts()
    assert "contre-passation sans document corrigé" in texte
    assert "document corrigé sans contre-passation" not in texte
    assert "mouvements ne sont pas l'inverse" not in texte


def test_un_corrige_sans_contre_passation_est_un_ecart(monde):
    with connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, "
            "reference, cle, remplace_id) VALUES ('entree', %s, %s, %s, '', '', %s, %s)",
            [
                monde["magasin"].pk,
                monde["chef"].pk,
                monde["original"].date_reelle,
                uuid.uuid4(),
                monde["original"].pk,
            ],
        )
    assert "document corrigé sans contre-passation de son original" in ecarts()


def test_une_contre_passation_qui_n_inverse_pas_est_un_ecart(monde):
    date = monde["original"].date_reelle
    with connection.cursor() as curseur:
        curseur.execute(
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, "
            "reference, cle, annule_id) VALUES ('contre_passation', %s, %s, %s, 'x', '', %s, %s) "
            "RETURNING id",
            [monde["magasin"].pk, monde["chef"].pk, date, uuid.uuid4(), monde["original"].pk],
        )
        contre = curseur.fetchone()[0]
        curseur.execute(  # sept au lieu de dix
            "INSERT INTO stock_mouvement (operation_id, site_id, article_id, quantite, "
            "en_transit, date_reelle) VALUES (%s, %s, %s, -7, false, %s)",
            [contre, monde["magasin"].pk, monde["riz"].pk, date],
        )
        curseur.execute(  # le corrigé existe : seul l'écart d'inverse reste
            "INSERT INTO stock_operation (nature, site_id, auteur_id, date_reelle, motif, "
            "reference, cle, remplace_id) VALUES ('entree', %s, %s, %s, '', '', %s, %s)",
            [monde["magasin"].pk, monde["chef"].pk, date, uuid.uuid4(), monde["original"].pk],
        )
    texte = ecarts()
    assert "mouvements ne sont pas l'inverse" in texte
    assert "sans document corrigé" not in texte
    assert "sans contre-passation" not in texte
