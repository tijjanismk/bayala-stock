"""M-26 (ADR 0029) : fiche de la société, une seule ligne, logo gardé dans la base.

Table `Societe` (identifiant 1 seul, CHECK ; logo et type ensemble, CHECK), puis deux
déclencheurs :
- la fiche ne se supprime pas (TRUNCATE permis, pour les tests, comme `0001`) ;
- le journal d'audit la suit par une fonction à elle : le logo y est remplacé par sa taille
  et son empreinte SHA-256, pour qu'un changement de logo se voie sans recopier l'image
  (en hexadécimal, avant et après) à chaque changement de la fiche. Même règle que
  `audit_journaliser()` sinon : auteur du réglage de la transaction, rien d'écrit si rien
  ne change.
"""

import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models


DECLENCHEURS = """
CREATE FUNCTION referentiels_societe_sans_suppression() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'La fiche de la société ne se supprime pas : on la modifie.'
        USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER t_referentiels_societe_sans_suppression
    BEFORE DELETE ON referentiels_societe
    FOR EACH ROW EXECUTE FUNCTION referentiels_societe_sans_suppression();

CREATE FUNCTION referentiels_societe_journaliser() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    instantane_avant jsonb;
    instantane_apres jsonb;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        instantane_avant := (to_jsonb(OLD) - 'logo') || jsonb_build_object('logo',
            CASE WHEN OLD.logo IS NULL THEN NULL ELSE jsonb_build_object(
                'octets', octet_length(OLD.logo),
                'sha256', encode(sha256(OLD.logo), 'hex')) END);
    END IF;
    IF TG_OP <> 'DELETE' THEN
        instantane_apres := (to_jsonb(NEW) - 'logo') || jsonb_build_object('logo',
            CASE WHEN NEW.logo IS NULL THEN NULL ELSE jsonb_build_object(
                'octets', octet_length(NEW.logo),
                'sha256', encode(sha256(NEW.logo), 'hex')) END);
    END IF;
    IF TG_OP = 'UPDATE' AND instantane_avant = instantane_apres THEN
        RETURN NULL;
    END IF;
    INSERT INTO public.audit_journalaudit (auteur_id, table_suivie, objet_id, action, avant, apres)
    VALUES (
        NULLIF(current_setting('bayala.auteur_id', true), '')::bigint,
        TG_TABLE_NAME,
        (COALESCE(instantane_apres, instantane_avant) ->> 'id')::bigint,
        CASE TG_OP WHEN 'INSERT' THEN 'creation' WHEN 'UPDATE' THEN 'modification'
            ELSE 'suppression' END,
        instantane_avant,
        instantane_apres
    );
    RETURN NULL;
END;
$$;
CREATE TRIGGER t_referentiels_societe_audit
    AFTER INSERT OR UPDATE OR DELETE ON referentiels_societe
    FOR EACH ROW EXECUTE FUNCTION referentiels_societe_journaliser();
"""

DECLENCHEURS_INVERSE = """
DROP TRIGGER t_referentiels_societe_audit ON referentiels_societe;
DROP FUNCTION referentiels_societe_journaliser();
DROP TRIGGER t_referentiels_societe_sans_suppression ON referentiels_societe;
DROP FUNCTION referentiels_societe_sans_suppression();
"""


class Migration(migrations.Migration):

    dependencies = [
        ('referentiels', '0004_mot_entrepot'),
        ('audit', '0002_mot_de_passe_et_droits'),  # table audit_journalaudit
    ]

    operations = [
        migrations.CreateModel(
            name='Societe',
            fields=[
                ('id', models.BigIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ('nom', models.CharField(max_length=200, verbose_name='nom')),
                ('adresse', models.CharField(blank=True, db_default='', default='', max_length=300, verbose_name='adresse')),
                ('telephone', models.CharField(blank=True, db_default='', default='', max_length=30, verbose_name='téléphone')),
                ('nif', models.CharField(blank=True, db_default='', default='', max_length=30, verbose_name='NIF')),
                ('rccm', models.CharField(blank=True, db_default='', default='', max_length=50, verbose_name='RCCM')),
                ('logo', models.BinaryField(blank=True, null=True, verbose_name='logo')),
                ('logo_type', models.CharField(blank=True, choices=[('image/png', 'PNG'), ('image/jpeg', 'JPEG')], db_default='', default='', editable=False, max_length=20, verbose_name='type du logo')),
            ],
            options={
                'verbose_name': 'société',
                'verbose_name_plural': 'société',
                'permissions': [('gerer_societe', 'Modifier la fiche de la société')],
                'constraints': [models.CheckConstraint(condition=models.Q(('id', 1)), name='referentiels_societe_une_seule_ligne', violation_error_message="La société n'a qu'une fiche."), models.CheckConstraint(condition=django.db.models.lookups.GreaterThan(django.db.models.functions.text.Length(django.db.models.functions.text.Trim('nom')), 0), name='referentiels_societe_nom_non_vide', violation_error_message='Le champ « nom » ne peut pas être vide.'), models.CheckConstraint(condition=models.Q(models.Q(('logo__isnull', True), ('logo_type', '')), models.Q(('logo__isnull', False), ('logo_type__in', ['image/png', 'image/jpeg'])), _connector='OR'), name='referentiels_societe_logo_et_type', violation_error_message='Le logo et son type vont ensemble.')],
            },
        ),
        migrations.RunSQL(DECLENCHEURS, DECLENCHEURS_INVERSE),
    ]
