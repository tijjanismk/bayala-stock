"""M-17 : la référence de la commande (ADR 0019).

`Commande.reference` : texte de 50 caractères au plus, nul par défaut, non unique,
indexé ; la base refuse `''` (une chaîne vide se dit `NULL`). Une commande figée
garde tout (ADR 0008) sauf `soldee_le` et `reference` : la fonction du déclencheur
de figeage est remplacée, corps de `0001` recopié avec la seconde colonne permise.
La base laisse changer `reference` à tout rôle SQL, comme `soldee_le` ; le service
réserve ce changement au superutilisateur actif (ADR 0020).
Le journal d'audit n'a rien à changer : seule `soldee_le` y est masquée, `reference`
y figure donc dans l'avant et l'après de toute modification (ADR 0005).
"""

from django.db import migrations, models

_CORPS = """
CREATE OR REPLACE FUNCTION commandes_commande_figee() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.figee_le IS NOT NULL THEN
        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'La commande n° % est figée : elle ne s''efface pas.', OLD.id
                USING ERRCODE = 'check_violation';
        END IF;
        IF (to_jsonb(NEW){masques}) IS DISTINCT FROM (to_jsonb(OLD){masques}) THEN
            RAISE EXCEPTION 'La commande n° % est figée : elle ne se modifie plus.', OLD.id
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;
"""

COMMANDE_FIGEE = _CORPS.format(masques=" - 'soldee_le' - 'reference'")
COMMANDE_FIGEE_INVERSE = _CORPS.format(masques=" - 'soldee_le'")


class Migration(migrations.Migration):
    dependencies = [
        ("commandes", "0006_site_de_livraison"),
    ]

    operations = [
        migrations.AddField(
            model_name="commande",
            name="reference",
            field=models.CharField(blank=True, max_length=50, null=True, verbose_name="référence"),
        ),
        migrations.AddIndex(
            model_name="commande",
            index=models.Index(fields=["reference"], name="cmd_reference"),
        ),
        migrations.AddConstraint(
            model_name="commande",
            constraint=models.CheckConstraint(
                condition=models.Q(("reference", ""), _negated=True),
                name="commandes_commande_reference_non_vide",
                violation_error_message="La référence d'une commande n'est jamais vide (ADR 0019).",
            ),
        ),
        migrations.RunSQL(COMMANDE_FIGEE, COMMANDE_FIGEE_INVERSE),
    ]
