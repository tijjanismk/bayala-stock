"""M-18 : annuler et remplacer (ADR 0020).

- nature `contre_passation` (motif obligatoire) ;
- deux liens uniques vers l'original, posés à l'insertion : `annule` (contre-passation) et
  `remplace` (document corrigé) ; un original ne se remplace qu'une fois ;
- un stock initial corrigé (`remplace` non nul) échappe à l'unicité du stock initial d'un
  site, par la contrainte et par l'index d'empreinte (H34, H61).
"""

import django.db.models.deletion
import django.db.models.functions.text
import django.db.models.lookups
from django.conf import settings
from django.db import migrations, models


EMPREINTE = r"""
CREATE UNIQUE INDEX stock_operation_empreinte_unique
    ON stock_operation ((substring(reference FROM '\(SHA-256 ([0-9a-f]{64})\)$')))
    WHERE nature = 'stock_initial' AND remplace_id IS NULL;
"""
EMPREINTE_ANCIENNE = r"""
CREATE UNIQUE INDEX stock_operation_empreinte_unique
    ON stock_operation ((substring(reference FROM '\(SHA-256 ([0-9a-f]{64})\)$')))
    WHERE nature = 'stock_initial';
"""
SUPPRIMER = "DROP INDEX stock_operation_empreinte_unique;"


class Migration(migrations.Migration):

    dependencies = [
        ('referentiels', '0002_unites_codes_generes'),
        ('stock', '0005_dates_et_empreinte'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='operation',
            name='stock_operation_nature_valide',
        ),
        migrations.RemoveConstraint(
            model_name='operation',
            name='stock_operation_motif_obligatoire',
        ),
        migrations.RemoveConstraint(
            model_name='operation',
            name='stock_operation_un_stock_initial_par_site',
        ),
        migrations.AddField(
            model_name='operation',
            name='annule',
            field=models.OneToOneField(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='contre_passee_par', to='stock.operation', verbose_name='annule'),
        ),
        migrations.AddField(
            model_name='operation',
            name='remplace',
            field=models.OneToOneField(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='remplacee_par', to='stock.operation', verbose_name='remplace'),
        ),
        migrations.AlterField(
            model_name='operation',
            name='nature',
            field=models.CharField(choices=[('stock_initial', 'stock initial'), ('entree', 'entrée'), ('correction', 'correction'), ('livraison', 'livraison'), ('annulation', 'annulation du non-livré'), ('retour', 'retour'), ('envoi', 'envoi'), ('reception', 'réception'), ('contre_passation', 'contre-passation')], max_length=20, verbose_name='nature'),
        ),
        migrations.AddConstraint(
            model_name='operation',
            constraint=models.CheckConstraint(condition=models.Q(('nature__in', ['stock_initial', 'entree', 'correction', 'livraison', 'annulation', 'retour', 'envoi', 'reception', 'contre_passation'])), name='stock_operation_nature_valide'),
        ),
        migrations.AddConstraint(
            model_name='operation',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('nature__in', ['correction', 'annulation', 'retour', 'contre_passation']), _negated=True), django.db.models.lookups.GreaterThan(django.db.models.functions.text.Length(django.db.models.functions.text.Trim('motif')), 0), _connector='OR'), name='stock_operation_motif_obligatoire', violation_error_message='Une correction, une annulation, un retour ou une contre-passation porte un motif.'),
        ),
        migrations.AddConstraint(
            model_name='operation',
            constraint=models.UniqueConstraint(condition=models.Q(('nature', 'stock_initial'), ('remplace__isnull', True)), fields=('site',), name='stock_operation_un_stock_initial_par_site', violation_error_message='Ce site a déjà son stock initial (H34).'),
        ),
        migrations.AddConstraint(
            model_name='operation',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('annule__isnull', False), ('nature', 'contre_passation')), models.Q(models.Q(('nature', 'contre_passation'), _negated=True), ('annule__isnull', True)), _connector='OR'), name='stock_operation_annule_si_contre_passation', violation_error_message='Seule une contre-passation annule un original.'),
        ),
        migrations.AddConstraint(
            model_name='operation',
            constraint=models.CheckConstraint(condition=models.Q(('remplace__isnull', True), models.Q(('nature', 'contre_passation'), _negated=True), _connector='OR'), name='stock_operation_contre_passation_sans_remplace', violation_error_message='Une contre-passation ne remplace rien.'),
        ),
        migrations.RunSQL(SUPPRIMER, EMPREINTE_ANCIENNE),
        migrations.RunSQL(EMPREINTE, SUPPRIMER),
    ]
