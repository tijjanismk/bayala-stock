"""M-12 : dates tenues par la base (H58, ADR 0003, ADR 0010) et empreinte unique d'un
stock initial (H61).

- `date_saisie` d'une opération : l'heure de l'instruction d'insertion
  (`statement_timestamp()`, comme le défaut de la colonne, T163), sauf si l'auteur
  est un superutilisateur actif, dont la date est gardée ; le service la borne (T164).
- Un mouvement porte la date réelle de son opération, ou la base le refuse.
- Un même fichier (même empreinte SHA-256, lue à la fin de la référence) ne sert
  qu'à un stock initial : index unique partiel (T165).
"""

from django.db import migrations

DATE_SAISIE = """
CREATE FUNCTION stock_operation_date_saisie() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT COALESCE(
        (SELECT u.is_superuser AND u.is_active FROM comptes_utilisateur u
         WHERE u.id = NEW.auteur_id),
        false
    ) THEN
        NEW.date_saisie := statement_timestamp();
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_stock_operation_date_saisie
    BEFORE INSERT ON stock_operation
    FOR EACH ROW EXECUTE FUNCTION stock_operation_date_saisie();
"""

DATE_SAISIE_INVERSE = """
DROP TRIGGER t_stock_operation_date_saisie ON stock_operation;
DROP FUNCTION stock_operation_date_saisie();
"""

DATE_REELLE = """
CREATE FUNCTION stock_mouvement_date_reelle() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    date_operation timestamptz;
BEGIN
    SELECT o.date_reelle INTO date_operation FROM stock_operation o WHERE o.id = NEW.operation_id;
    IF date_operation IS DISTINCT FROM NEW.date_reelle THEN
        RAISE EXCEPTION 'Un mouvement porte la date réelle de son opération n° % (ADR 0003).',
            NEW.operation_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_stock_mouvement_date_reelle
    BEFORE INSERT ON stock_mouvement
    FOR EACH ROW EXECUTE FUNCTION stock_mouvement_date_reelle();
"""

DATE_REELLE_INVERSE = """
DROP TRIGGER t_stock_mouvement_date_reelle ON stock_mouvement;
DROP FUNCTION stock_mouvement_date_reelle();
"""

# Nom repris par le geste et le service pour traduire le refus (`constraint_name`).
EMPREINTE = r"""
CREATE UNIQUE INDEX stock_operation_empreinte_unique
    ON stock_operation ((substring(reference FROM '\(SHA-256 ([0-9a-f]{64})\)$')))
    WHERE nature = 'stock_initial';
"""

EMPREINTE_INVERSE = "DROP INDEX stock_operation_empreinte_unique;"


class Migration(migrations.Migration):
    dependencies = [
        ("stock", "0004_transfert_reception"),
    ]

    operations = [
        migrations.RunSQL(DATE_SAISIE, DATE_SAISIE_INVERSE),
        migrations.RunSQL(DATE_REELLE, DATE_REELLE_INVERSE),
        migrations.RunSQL(EMPREINTE, EMPREINTE_INVERSE),
    ]
