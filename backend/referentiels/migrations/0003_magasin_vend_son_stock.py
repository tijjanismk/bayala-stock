"""M-22 (ADR 0023) : le magasin dit s'il vend son propre stock, et garde toujours un entrepôt.

1. `Site.vend_son_stock`, ajoutée nulle ; les magasins d'avant la prennent à vrai (aucune
   donnée de production : D-8 n'a pas commencé ; le déclencheur d'audit écrit une
   modification par magasin, sans auteur ; `SET CONSTRAINTS ALL IMMEDIATE` règle les
   clés étrangères en attente avant le `ALTER TABLE`, comme `commandes/0008`) ; un CHECK :
   un magasin a le réglage, un dépôt ne l'a pas. La valeur par défaut est tenue par la base
   (T47) : un magasin inséré sans réglage le prend à vrai (déclencheur, comme
   `Site.save()`, T800) ; `db_default` ne le peut pas, un dépôt devant rester vide.
2. Un déclencheur refuse d'archiver le dernier dépôt non archivé d'un magasin non archivé,
   ou de le rattacher à un autre magasin (B1 de l'ADR 0023, T803). Un verrou consultatif par
   magasin, pris dans la transaction, fait passer l'un après l'autre deux archivages
   simultanés des deux derniers dépôts, sans prendre de verrou de ligne sur le magasin
   (les gestes le tiennent en `FOR SHARE`, T70 : un `FOR UPDATE` ici les croiserait).

Le passage à « non » (stock nul, aucune ligne ouverte) se juge dans `Site.clean()` et le
geste du superutilisateur (`referentiels/services.py`) ; la ligne de commande sur un
magasin à « non » est refusée par la base dans `commandes/0010`.
"""

from django.db import migrations, models

MAGASINS_D_AVANT = """
UPDATE referentiels_site SET vend_son_stock = true WHERE nature = 'magasin';
SET CONSTRAINTS ALL IMMEDIATE;
"""

REGLAGE_PAR_DEFAUT = """
CREATE FUNCTION referentiels_site_reglage_par_defaut() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.nature = 'magasin' AND NEW.vend_son_stock IS NULL THEN
        NEW.vend_son_stock := true;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_referentiels_site_reglage_par_defaut
    BEFORE INSERT ON referentiels_site
    FOR EACH ROW EXECUTE FUNCTION referentiels_site_reglage_par_defaut();
"""

REGLAGE_PAR_DEFAUT_INVERSE = """
DROP TRIGGER t_referentiels_site_reglage_par_defaut ON referentiels_site;
DROP FUNCTION referentiels_site_reglage_par_defaut();
"""

DERNIER_DEPOT = """
CREATE FUNCTION referentiels_site_dernier_depot() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.nature = 'depot' AND NOT OLD.archive
        AND (NEW.archive OR NEW.magasin_id IS DISTINCT FROM OLD.magasin_id) THEN
        PERFORM pg_advisory_xact_lock(23, OLD.magasin_id::integer);
        IF EXISTS (SELECT 1 FROM referentiels_site WHERE id = OLD.magasin_id AND NOT archive)
            AND NOT EXISTS (
                SELECT 1 FROM referentiels_site
                WHERE magasin_id = OLD.magasin_id AND id <> OLD.id AND NOT archive
            ) THEN
            RAISE EXCEPTION 'Le site % est le dernier entrepôt de son magasin : un magasin garde toujours un entrepôt (ADR 0023).',
                OLD.code
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_referentiels_site_dernier_depot
    BEFORE UPDATE OF archive, magasin_id ON referentiels_site
    FOR EACH ROW EXECUTE FUNCTION referentiels_site_dernier_depot();
"""

DERNIER_DEPOT_INVERSE = """
DROP TRIGGER t_referentiels_site_dernier_depot ON referentiels_site;
DROP FUNCTION referentiels_site_dernier_depot();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("referentiels", "0002_unites_codes_generes"),
    ]

    operations = [
        migrations.AddField(
            model_name="site",
            name="vend_son_stock",
            field=models.BooleanField(
                blank=True,
                help_text=(
                    "Magasin seulement : « oui » s'il vend aussi ce qu'il garde sur place, "
                    "« non » si tout sort de ses entrepôts. Vide pour un entrepôt."
                ),
                null=True,
                verbose_name="vend aussi son propre stock",
            ),
        ),
        migrations.RunSQL(MAGASINS_D_AVANT, migrations.RunSQL.noop),
        migrations.AddConstraint(
            model_name="site",
            constraint=models.CheckConstraint(
                condition=models.Q(("nature", "magasin"), ("vend_son_stock__isnull", False))
                | models.Q(("nature", "depot"), ("vend_son_stock__isnull", True)),
                name="referentiels_site_reglage_selon_nature",
                violation_error_message=(
                    "Un magasin dit s'il vend son propre stock ; un entrepôt n'a pas ce réglage."
                ),
            ),
        ),
        migrations.RunSQL(REGLAGE_PAR_DEFAUT, REGLAGE_PAR_DEFAUT_INVERSE),
        migrations.RunSQL(DERNIER_DEPOT, DERNIER_DEPOT_INVERSE),
    ]
