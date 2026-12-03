"""E-30 (ADR 0023, D2) : le mot affiché est « entrepôt » ; le code garde `depot`.

Aucune colonne, aucune donnée, aucun nom de site : seuls des textes changent.

1. Les libellés du modèle `Site` : le choix affiché de la nature (`depot` se lit
   « entrepôt », la valeur en base reste `depot`), l'aide du rattachement, le message de
   la contrainte `referentiels_site_magasin_selon_nature` (`AlterConstraint` : rien n'est
   rejoué en base).
2. Le message du déclencheur de `0001` (`referentiels_site_controler`) : la fonction est
   remplacée, même corps, message seul changé ; l'inverse remet l'ancien message.
"""

import django.db.models.deletion
from django.db import migrations, models

SITE_CONTROLER = """
CREATE OR REPLACE FUNCTION referentiels_site_controler() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    nature_parent varchar(10);
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF NEW.code IS DISTINCT FROM OLD.code THEN
            RAISE EXCEPTION 'Le code d''un site ne se modifie pas (%).', OLD.code
                USING ERRCODE = 'check_violation';
        END IF;
        IF NEW.nature IS DISTINCT FROM OLD.nature THEN
            RAISE EXCEPTION 'La nature d''un site ne se modifie pas (%).', OLD.code
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF NEW.magasin_id IS NOT NULL THEN
        SELECT nature INTO nature_parent FROM referentiels_site WHERE id = NEW.magasin_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Le site de rattachement % n''existe pas (%).',
                NEW.magasin_id, NEW.code
                USING ERRCODE = 'check_violation';
        END IF;
        IF nature_parent <> 'magasin' THEN
            RAISE EXCEPTION 'Un entrepôt se rattache à un magasin, pas à un entrepôt (%).', NEW.code
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

MESSAGE = "Un entrepôt se rattache à un magasin, pas à un entrepôt (%)."
MESSAGE_D_AVANT = "Un dépôt se rattache à un magasin, pas à un dépôt (%)."
assert MESSAGE in SITE_CONTROLER
SITE_CONTROLER_INVERSE = SITE_CONTROLER.replace(MESSAGE, MESSAGE_D_AVANT)


class Migration(migrations.Migration):
    dependencies = [
        ("referentiels", "0003_magasin_vend_son_stock"),
    ]

    operations = [
        migrations.AlterField(
            model_name="site",
            name="magasin",
            field=models.ForeignKey(
                blank=True,
                help_text="Obligatoire pour un entrepôt, vide pour un magasin.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="depots",
                to="referentiels.site",
                verbose_name="magasin de rattachement",
            ),
        ),
        migrations.AlterField(
            model_name="site",
            name="nature",
            field=models.CharField(
                choices=[("magasin", "magasin"), ("depot", "entrepôt")],
                max_length=10,
                verbose_name="nature",
            ),
        ),
        migrations.AlterConstraint(
            model_name="site",
            name="referentiels_site_magasin_selon_nature",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("magasin__isnull", True), ("nature", "magasin")),
                    models.Q(("magasin__isnull", False), ("nature", "depot")),
                    _connector="OR",
                ),
                name="referentiels_site_magasin_selon_nature",
                violation_error_message=(
                    "Un entrepôt est rattaché à un magasin ; un magasin n'a pas de rattachement."
                ),
            ),
        ),
        migrations.RunSQL(SITE_CONTROLER, SITE_CONTROLER_INVERSE),
    ]
