"""M-16 (ADR 0017, 0018) : unités en table, codes générés pour articles, sites et clients.

Ordre : table `Unite` ; données (« pièce », « carton », puis chaque texte d'unité déjà
employé) ; clé `Article.unite` vers `Unite.nom` (la colonne `unite` garde le nom : la
règle B1 de `stock/0001` la lit telle quelle, T415) ; séquences et fonctions des codes ;
code des clients (colonne, remplie dans l'ordre des clés, puis unique et non vide) ;
déclencheurs (nom d'une unité et code d'un client immuables, audit des unités).

Le remplissage des codes des clients passe par le déclencheur d'audit : chaque client
existant reçoit une ligne « modification » sans auteur (hors application, ADR 0005).
"""

import django.db.models.deletion
import django.db.models.functions.text
import django.db.models.lookups
from django.db import migrations, models

UNITES = """
INSERT INTO referentiels_unite (nom, archive) VALUES ('pièce', false), ('carton', false);
INSERT INTO referentiels_unite (nom, archive)
    SELECT DISTINCT unite, false FROM referentiels_article
    ON CONFLICT (nom) DO NOTHING;
"""

# Un numéro sur cinq chiffres au moins (trois pour un site), jamais tronqué au-delà.
# Chaque séquence part après le plus grand code de sa forme déjà présent (aucun en
# production ; un essai local peut en avoir).
CODES = """
CREATE SEQUENCE referentiels_article_code_seq;
CREATE SEQUENCE referentiels_site_magasin_code_seq;
CREATE SEQUENCE referentiels_site_depot_code_seq;
CREATE SEQUENCE referentiels_client_code_seq;

SELECT setval('referentiels_article_code_seq', COALESCE(m, 1), m IS NOT NULL)
    FROM (SELECT MAX(substring(code FROM '^ART-([0-9]{1,18})$')::bigint) AS m
          FROM referentiels_article) AS x;
SELECT setval('referentiels_site_magasin_code_seq', COALESCE(m, 1), m IS NOT NULL)
    FROM (SELECT MAX(substring(code FROM '^MAG-([0-9]{1,6})$')::bigint) AS m
          FROM referentiels_site) AS x;
SELECT setval('referentiels_site_depot_code_seq', COALESCE(m, 1), m IS NOT NULL)
    FROM (SELECT MAX(substring(code FROM '^DEP-([0-9]{1,6})$')::bigint) AS m
          FROM referentiels_site) AS x;

CREATE FUNCTION referentiels_numero(prefixe text, n bigint, chiffres integer) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT prefixe || '-' || lpad(n::text, greatest(chiffres, length(n::text)), '0')
$$;

CREATE FUNCTION referentiels_code_article() RETURNS text
LANGUAGE sql AS $$
    SELECT referentiels_numero('ART', nextval('referentiels_article_code_seq'), 5)
$$;

CREATE FUNCTION referentiels_code_client() RETURNS text
LANGUAGE sql AS $$
    SELECT referentiels_numero('CLI', nextval('referentiels_client_code_seq'), 5)
$$;

CREATE FUNCTION referentiels_code_site(nature text) RETURNS text
LANGUAGE plpgsql AS $$
BEGIN
    IF nature = 'magasin' THEN
        RETURN referentiels_numero('MAG', nextval('referentiels_site_magasin_code_seq'), 3);
    ELSIF nature = 'depot' THEN
        RETURN referentiels_numero('DEP', nextval('referentiels_site_depot_code_seq'), 3);
    END IF;
    RAISE EXCEPTION 'Nature de site inconnue (%).', nature USING ERRCODE = 'check_violation';
END;
$$;
"""

CODES_INVERSE = """
DROP FUNCTION referentiels_code_site(text);
DROP FUNCTION referentiels_code_client();
DROP FUNCTION referentiels_code_article();
DROP FUNCTION referentiels_numero(text, bigint, integer);
DROP SEQUENCE referentiels_client_code_seq;
DROP SEQUENCE referentiels_site_depot_code_seq;
DROP SEQUENCE referentiels_site_magasin_code_seq;
DROP SEQUENCE referentiels_article_code_seq;
"""

CODES_DES_CLIENTS = """
DO $$
DECLARE
    ligne record;
BEGIN
    FOR ligne IN SELECT id FROM referentiels_client ORDER BY id LOOP
        UPDATE referentiels_client SET code = referentiels_code_client() WHERE id = ligne.id;
    END LOOP;
END;
$$;
"""

DECLENCHEURS = """
CREATE FUNCTION referentiels_client_code_immuable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.code IS DISTINCT FROM OLD.code THEN
        RAISE EXCEPTION 'Le code d''un client ne se modifie pas (%).', OLD.code
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_referentiels_client_code_immuable
    BEFORE UPDATE ON referentiels_client
    FOR EACH ROW EXECUTE FUNCTION referentiels_client_code_immuable();

CREATE FUNCTION referentiels_unite_nom_immuable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.nom IS DISTINCT FROM OLD.nom THEN
        RAISE EXCEPTION 'Le nom d''une unité ne se modifie pas (%) : on l''archive.', OLD.nom
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_referentiels_unite_nom_immuable
    BEFORE UPDATE ON referentiels_unite
    FOR EACH ROW EXECUTE FUNCTION referentiels_unite_nom_immuable();
CREATE TRIGGER t_referentiels_unite_identite_immuable
    BEFORE UPDATE OR DELETE ON referentiels_unite
    FOR EACH ROW EXECUTE FUNCTION referentiels_identite_immuable();
CREATE TRIGGER t_referentiels_unite_audit
    AFTER INSERT OR UPDATE OR DELETE ON referentiels_unite
    FOR EACH ROW EXECUTE FUNCTION audit_journaliser();
"""

DECLENCHEURS_INVERSE = """
DROP TRIGGER t_referentiels_unite_audit ON referentiels_unite;
DROP TRIGGER t_referentiels_unite_identite_immuable ON referentiels_unite;
DROP TRIGGER t_referentiels_unite_nom_immuable ON referentiels_unite;
DROP FUNCTION referentiels_unite_nom_immuable();
DROP TRIGGER t_referentiels_client_code_immuable ON referentiels_client;
DROP FUNCTION referentiels_client_code_immuable();
"""


def non_vide(champ, nom):
    return models.CheckConstraint(
        condition=django.db.models.lookups.GreaterThan(
            django.db.models.functions.text.Length(django.db.models.functions.text.Trim(champ)), 0
        ),
        name=nom,
        violation_error_message=f"Le champ « {champ} » ne peut pas être vide.",
    )


class Migration(migrations.Migration):

    dependencies = [
        ('referentiels', '0001_initial'),
        ('audit', '0001_initial'),  # audit_journaliser()
        ('stock', '0001_initial'),  # déclencheur B1, qui lit la colonne `unite`
    ]

    operations = [
        # 1. Table
        migrations.CreateModel(
            name='Unite',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nom', models.CharField(max_length=20, unique=True, verbose_name='nom')),
                ('archive', models.BooleanField(db_default=False, default=False, verbose_name='archivée')),
            ],
            options={
                'verbose_name': 'unité',
                'verbose_name_plural': 'unités',
                'ordering': ['nom'],
                'constraints': [non_vide('nom', 'referentiels_unite_nom_non_vide')],
            },
        ),
        # 2. Données
        migrations.RunSQL(UNITES, migrations.RunSQL.noop),
        # 3. Clé
        migrations.RemoveConstraint(
            model_name='article',
            name='referentiels_article_unite_non_vide',
        ),
        migrations.AlterField(
            model_name='article',
            name='unite',
            field=models.ForeignKey(
                db_column='unite',
                db_default='pièce',
                default='pièce',
                error_messages={'invalid': 'Unité inconnue : « %(value)s ».'},
                on_delete=django.db.models.deletion.PROTECT,
                related_name='articles',
                to='referentiels.unite',
                to_field='nom',
                verbose_name='unité',
            ),
        ),
        # 4. Séquences et fonctions des codes
        migrations.RunSQL(CODES, CODES_INVERSE),
        # 5. Code des clients
        migrations.AddField(
            model_name='client',
            name='code',
            field=models.CharField(max_length=20, null=True, verbose_name='code'),
        ),
        migrations.RunSQL(CODES_DES_CLIENTS, migrations.RunSQL.noop),
        migrations.AlterField(
            model_name='client',
            name='code',
            field=models.CharField(max_length=20, unique=True, verbose_name='code'),
        ),
        migrations.AddConstraint(
            model_name='client',
            constraint=non_vide('code', 'referentiels_client_code_non_vide'),
        ),
        # 6. Déclencheurs
        migrations.RunSQL(DECLENCHEURS, DECLENCHEURS_INVERSE),
    ]
