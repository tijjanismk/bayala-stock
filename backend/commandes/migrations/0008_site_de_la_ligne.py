"""M-21 : le site de chaque ligne de commande (ADR 0022, A2).

`LigneCommande.site` : le magasin de la commande ou l'un de ses dépôts, obligatoire.
H36 devient « pas deux fois le même article au même site » : l'unicité (commande,
article) est remplacée par (commande, article, site). Ordre :

1. la colonne est ajoutée nulle ;
2. les lignes d'avant prennent le magasin de leur commande (aucune donnée de
   production : D-8 n'a pas commencé). Une ligne d'une commande figée ne se modifie
   plus (`0001`) : la fonction du déclencheur laisse passer, le temps du remplissage,
   la ligne dont le site est encore nul, puis `0001` est remise telle quelle ; le
   déclencheur d'audit écrit, lui, une modification par ligne, sans auteur ;
   `SET CONSTRAINTS ALL IMMEDIATE` règle les clés étrangères en attente, sans quoi
   le `ALTER TABLE` qui suit échoue ;
3. la colonne devient obligatoire, l'unicité change ;
4. un déclencheur refuse un site qui n'est ni le magasin de la commande ni l'un de ses
   dépôts, à l'insertion et au changement (comme `0006` pour la livraison).

Le déclencheur de figeage de `0001` refuse déjà toute modification d'une ligne d'une
commande figée : le site ne change plus après la première livraison ou annulation.
"""

from django.db import migrations, models
import django.db.models.deletion

_FIGEE = """
CREATE OR REPLACE FUNCTION commandes_lignecommande_figee() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    fige timestamptz;
BEGIN
{exemption}    IF TG_OP <> 'INSERT' THEN
        SELECT figee_le INTO fige FROM commandes_commande WHERE id = OLD.commande_id FOR SHARE;
        IF fige IS NOT NULL THEN
            RAISE EXCEPTION 'La commande n° % est figée : ses lignes ne changent plus.',
                OLD.commande_id
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    SELECT figee_le INTO fige FROM commandes_commande WHERE id = NEW.commande_id FOR SHARE;
    IF fige IS NOT NULL THEN
        RAISE EXCEPTION 'La commande n° % est figée : ses lignes ne changent plus.',
            NEW.commande_id
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
"""

_EXEMPTION = """    IF TG_OP = 'UPDATE' AND OLD.site_id IS NULL THEN
        RETURN NEW;
    END IF;
"""

REMPLISSAGE = (
    _FIGEE.format(exemption=_EXEMPTION)
    + """
UPDATE commandes_lignecommande l
SET site_id = c.magasin_id
FROM commandes_commande c
WHERE c.id = l.commande_id AND l.site_id IS NULL;
SET CONSTRAINTS ALL IMMEDIATE;
"""
    + _FIGEE.format(exemption="")
)

SITE_DE_LA_LIGNE = """
CREATE FUNCTION commandes_lignecommande_site() RETURNS trigger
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
CREATE TRIGGER t_commandes_lignecommande_site
    BEFORE INSERT OR UPDATE OF site_id, commande_id ON commandes_lignecommande
    FOR EACH ROW EXECUTE FUNCTION commandes_lignecommande_site();
"""

SITE_DE_LA_LIGNE_INVERSE = """
DROP TRIGGER t_commandes_lignecommande_site ON commandes_lignecommande;
DROP FUNCTION commandes_lignecommande_site();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("commandes", "0007_reference"),
        ("referentiels", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="lignecommande",
            name="site",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="lignes_commande",
                to="referentiels.site",
                verbose_name="site",
            ),
        ),
        migrations.RunSQL(REMPLISSAGE, migrations.RunSQL.noop),
        migrations.AlterField(
            model_name="lignecommande",
            name="site",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="lignes_commande",
                to="referentiels.site",
                verbose_name="site",
            ),
        ),
        migrations.RemoveConstraint(
            model_name="lignecommande",
            name="commandes_lignecommande_article_une_fois",
        ),
        migrations.AddConstraint(
            model_name="lignecommande",
            constraint=models.UniqueConstraint(
                fields=("commande", "article", "site"),
                name="commandes_lignecommande_article_site_une_fois",
                violation_error_message=(
                    "Un article ne figure qu'une fois par site dans une commande (H36, ADR 0022)."
                ),
            ),
        ),
        migrations.RunSQL(SITE_DE_LA_LIGNE, SITE_DE_LA_LIGNE_INVERSE),
    ]
