"""M-13 : la base tient la date de saisie d'une commande et refuse de l'effacer.

Deux fonctions nouvelles ; `commandes_commande_figee()` (0001) ne se réécrit pas.
"""

from django.db import migrations

# Date de saisie (H58, ADR 0010, T170) : l'heure de l'insertion, `statement_timestamp()`
# comme le `db_default` de la colonne, sauf si l'auteur est superutilisateur actif (reprise
# de données, réparation ; même règle que `stock/0005`, T163) ; un auteur introuvable ou
# désactivé n'est pas superutilisateur.
DATE_SAISIE = """
CREATE FUNCTION commandes_commande_date_saisie() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM comptes_utilisateur
        WHERE id = NEW.auteur_id AND is_superuser AND is_active
    ) THEN
        NEW.date_saisie := statement_timestamp();
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_commandes_commande_date_saisie
    BEFORE INSERT ON commandes_commande
    FOR EACH ROW EXECUTE FUNCTION commandes_commande_date_saisie();
"""

DATE_SAISIE_INVERSE = """
DROP TRIGGER t_commandes_commande_date_saisie ON commandes_commande;
DROP FUNCTION commandes_commande_date_saisie();
"""

# Aucune commande ne s'efface, figée ou non (M-13) : une commande saisie par erreur se
# solde par l'annulation du non-livré (H51, H59). Le nom passe après
# `t_commandes_commande_figee` : une commande figée garde son message. Les lignes d'une
# commande non figée se retirent toujours (H51 : jamais la dernière, règle du service).
SANS_SUPPRESSION = """
CREATE FUNCTION commandes_commande_sans_suppression() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'La commande n° % ne s''efface pas : annulez le non-livré pour la solder.',
        OLD.id
        USING ERRCODE = 'check_violation';
END;
$$;
CREATE TRIGGER t_commandes_commande_sans_suppression
    BEFORE DELETE ON commandes_commande
    FOR EACH ROW EXECUTE FUNCTION commandes_commande_sans_suppression();
"""

SANS_SUPPRESSION_INVERSE = """
DROP TRIGGER t_commandes_commande_sans_suppression ON commandes_commande;
DROP FUNCTION commandes_commande_sans_suppression();
"""


class Migration(migrations.Migration):
    dependencies = [
        ('commandes', '0004_retours'),
    ]

    operations = [
        migrations.RunSQL(DATE_SAISIE, DATE_SAISIE_INVERSE),
        migrations.RunSQL(SANS_SUPPRESSION, SANS_SUPPRESSION_INVERSE),
    ]
