"""E-30 (ADR 0023, D2) : les messages de deux déclencheurs disent « entrepôts ».

Aucune colonne, aucune donnée. Les fonctions de `0006` (`commandes_livraison_site`) et de
`0010` (`commandes_lignecommande_site`) sont remplacées : même corps, message seul changé
(« ses dépôts » devient « ses entrepôts ») ; l'inverse remet les anciens messages. Une
migration appliquée ne se réécrit pas : c'est pourquoi le texte change ici.
"""

from django.db import migrations

SITE_DE_LIVRAISON = """
CREATE OR REPLACE FUNCTION commandes_livraison_site() RETURNS trigger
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
        RAISE EXCEPTION 'La commande n° % se livre depuis son magasin ou ses entrepôts, pas depuis le site n° % (ADR 0015).',
            NEW.commande_id, site_livraison
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
"""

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
        RAISE EXCEPTION 'Une ligne de la commande n° % se prend au magasin ou dans l''un de ses entrepôts, pas au site n° % (ADR 0022).',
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

# L'inverse : les mêmes fonctions avec le mot d'avant, là où il était (pas dans le message
# de l'ADR 0023, qui disait déjà « entrepôts » dans `0010`).
MOT = "son magasin ou ses entrepôts, pas"
MOT_D_AVANT = "son magasin ou ses dépôts, pas"
MOT_DE_LA_LIGNE = "dans l''un de ses entrepôts, pas"
MOT_DE_LA_LIGNE_D_AVANT = "dans l''un de ses dépôts, pas"
assert MOT in SITE_DE_LIVRAISON and MOT_DE_LA_LIGNE in SITE_DE_LA_LIGNE
SITE_DE_LIVRAISON_INVERSE = SITE_DE_LIVRAISON.replace(MOT, MOT_D_AVANT)
SITE_DE_LA_LIGNE_INVERSE = SITE_DE_LA_LIGNE.replace(MOT_DE_LA_LIGNE, MOT_DE_LA_LIGNE_D_AVANT)


class Migration(migrations.Migration):
    dependencies = [
        ("commandes", "0010_ligne_hors_magasin_sans_stock"),
    ]

    operations = [
        migrations.RunSQL(SITE_DE_LIVRAISON, SITE_DE_LIVRAISON_INVERSE),
        migrations.RunSQL(SITE_DE_LA_LIGNE, SITE_DE_LA_LIGNE_INVERSE),
    ]
