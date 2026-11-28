"""M-15 : la base refuse une livraison qui ne part ni du magasin de la commande ni de
l'un de ses dépôts (ADR 0015, H2 révisée ; remplace T102 : le service seul le jugeait).

Aucune colonne ni donnée : le site reste porté par l'opération de la livraison. Le
déclencheur ne juge que l'insertion (la table est en insertion seule) : les livraisons
déjà écrites, toutes au magasin de leur commande, ne sont pas relues.
"""

from django.db import migrations

SITE_DE_LIVRAISON = """
CREATE FUNCTION commandes_livraison_site() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    site_livraison bigint;
    magasin bigint;
BEGIN
    SELECT site_id INTO site_livraison FROM stock_operation WHERE id = NEW.operation_id;
    SELECT magasin_id INTO magasin FROM commandes_commande WHERE id = NEW.commande_id;
    IF site_livraison IS DISTINCT FROM magasin AND NOT EXISTS (
        SELECT 1 FROM referentiels_site WHERE id = site_livraison AND magasin_id = magasin
    ) THEN
        RAISE EXCEPTION 'La commande n° % se livre depuis son magasin ou ses dépôts, pas depuis le site n° % (ADR 0015).',
            NEW.commande_id, site_livraison
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER t_commandes_livraison_site
    BEFORE INSERT ON commandes_livraison
    FOR EACH ROW EXECUTE FUNCTION commandes_livraison_site();
"""

SITE_DE_LIVRAISON_INVERSE = """
DROP TRIGGER t_commandes_livraison_site ON commandes_livraison;
DROP FUNCTION commandes_livraison_site();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("commandes", "0005_date_saisie_et_suppression"),
    ]

    operations = [
        migrations.RunSQL(SITE_DE_LIVRAISON, SITE_DE_LIVRAISON_INVERSE),
    ]
