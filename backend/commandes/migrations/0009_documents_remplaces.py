"""M-19 : annuler et remplacer les documents d'une commande (ADR 0020).

Aucune table : seul le corps de `referentiels_article_reste_a_livrer()` change. Un document
remplacé garde ses lignes (insertion seule) ; il ne compte plus ni dans le livré, ni dans
l'annulé, ni dans le repris : sa ligne de remplacement (`stock_operation.remplace_id`) le
dit. Sans ce filtre, le reste d'un article dont une livraison a été remplacée se lirait deux
fois livré, et l'article pourrait s'archiver avec un reste dû (B3). Mêmes règles dans
`controler_reste_a_livrer` (`referentiels/models.py`) et `restes_a_livrer`
(`commandes/services.py`) ; un test compare les trois.
"""

from django.db import migrations

# Reste = commandé − livré − annulé + repris pour erreur, des documents vivants seulement.
VIVANT = "NOT EXISTS (SELECT 1 FROM stock_operation x WHERE x.remplace_id = {operation})"

CORPS = """
CREATE OR REPLACE FUNCTION referentiels_article_reste_a_livrer() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.archive AND NOT OLD.archive
        AND EXISTS (
            SELECT 1
            FROM commandes_lignecommande l
            JOIN commandes_commande c ON c.id = l.commande_id
            WHERE l.article_id = NEW.id AND c.soldee_le IS NULL
              AND l.quantite > COALESCE(
                  (SELECT SUM(ll.quantite) FROM commandes_lignelivraison ll
                   WHERE ll.ligne_commande_id = l.id{livre}), 0)
                + COALESCE(
                  (SELECT SUM(la.quantite) FROM commandes_ligneannulation la
                   WHERE la.ligne_commande_id = l.id{annule}), 0)
                - COALESCE(
                  (SELECT SUM(lr.quantite) FROM commandes_ligneretour lr
                   JOIN commandes_retour r ON r.operation_id = lr.retour_id
                   JOIN commandes_lignelivraison lv ON lv.id = lr.ligne_livraison_id
                   WHERE lv.ligne_commande_id = l.id AND r.cause = 'erreur_saisie'{repris}), 0)
        ) THEN
        RAISE EXCEPTION 'On n''archive pas l''article % : il a un reste à livrer sur une commande.', NEW.code
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;
"""

AVEC_FILTRE = CORPS.format(**{
    "livre": " AND " + VIVANT.format(operation="ll.livraison_id"),
    "annule": " AND " + VIVANT.format(operation="la.annulation_id"),
    "repris": " AND " + VIVANT.format(operation="r.operation_id"),
})
SANS_FILTRE = CORPS.format(livre="", annule="", repris="")  # le corps de `0004`


class Migration(migrations.Migration):

    dependencies = [
        ('commandes', '0008_site_de_la_ligne'),
        ('stock', '0007_archivage_envoi_remplace'),
    ]

    operations = [
        migrations.RunSQL(AVEC_FILTRE, reverse_sql=SANS_FILTRE),
    ]
