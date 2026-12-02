"""M-22 (ADR 0023) : une ligne de commande ne porte pas un magasin qui ne vend pas son propre
stock.

La fonction du déclencheur de `0008` (`commandes_lignecommande_site`) est remplacée : elle
refuse toujours un site qui n'est ni le magasin de la commande ni l'un de ses dépôts, et
refuse en plus le magasin lui-même quand son réglage `vend_son_stock` est faux, à
l'insertion et au changement de site. Les lignes déjà écrites ne sont pas relues : passer
un magasin à « non » exige qu'aucune ligne ouverte ne le porte (`Site.clean()`).
"""

from django.db import migrations

SITE_DE_LA_LIGNE = """
CREATE OR REPLACE FUNCTION commandes_lignecommande_site() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    magasin bigint;
BEGIN
    SELECT magasin_id INTO magasin FROM commandes_commande WHERE id = NEW.commande_id;
    IF NEW.site_id IS DISTINCT FROM magasin AND NOT EXISTS (
        SELECT 1 FROM referentiels_site WHERE id = NEW.site_id AND magasin_id = magasin
    ) THEN
        RAISE EXCEPTION 'Une ligne de la commande n° % se prend au magasin ou dans l''un de ses dépôts, pas au site n° % (ADR 0022).',
            NEW.commande_id, NEW.site_id
            USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.site_id = magasin AND EXISTS (
        SELECT 1 FROM referentiels_site WHERE id = magasin AND vend_son_stock IS FALSE
    ) THEN
        RAISE EXCEPTION 'Le magasin de la commande n° % ne vend pas son propre stock : une ligne se prend dans l''un de ses entrepôts (ADR 0023).',
            NEW.commande_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
"""

SITE_DE_LA_LIGNE_INVERSE = """
CREATE OR REPLACE FUNCTION commandes_lignecommande_site() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    magasin bigint;
BEGIN
    SELECT magasin_id INTO magasin FROM commandes_commande WHERE id = NEW.commande_id;
    IF NEW.site_id IS DISTINCT FROM magasin AND NOT EXISTS (
        SELECT 1 FROM referentiels_site WHERE id = NEW.site_id AND magasin_id = magasin
    ) THEN
        RAISE EXCEPTION 'Une ligne de la commande n° % se prend au magasin ou dans l''un de ses dépôts, pas au site n° % (ADR 0022).',
            NEW.commande_id, NEW.site_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("commandes", "0009_documents_remplaces"),
        ("referentiels", "0003_magasin_vend_son_stock"),
    ]

    operations = [
        migrations.RunSQL(SITE_DE_LA_LIGNE, SITE_DE_LA_LIGNE_INVERSE),
    ]
