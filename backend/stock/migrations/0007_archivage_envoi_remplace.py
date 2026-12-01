"""M-20 : un envoi remplacé ne bloque plus l'archivage de son site d'origine (ADR 0020).

L'archivage d'un site refuse un envoi de ce site « sans réception » (M-10, T97). Un envoi non
reçu puis remplacé (contre-passation et envoi corrigé) n'a jamais de réception : il faut le
laisser de côté, c'est l'envoi corrigé qui reste à recevoir. Seul le corps de la fonction
change, aucune table (la fonction et son déclencheur datent de `0001` et `0004`).
"""

from django.db import migrations

CORPS = """
CREATE OR REPLACE FUNCTION referentiels_site_archivage() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.archive AND NOT OLD.archive THEN
        IF EXISTS (SELECT 1 FROM stock_solde WHERE site_id = NEW.id AND quantite <> 0) THEN
            RAISE EXCEPTION 'On n''archive pas le site % : il a encore du stock.', NEW.code
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM stock_mouvement WHERE site_id = NEW.id AND en_transit
                   GROUP BY article_id HAVING SUM(quantite) <> 0) THEN
            RAISE EXCEPTION 'On n''archive pas le site % : il a de la marchandise en transit.', NEW.code
                USING ERRCODE = 'check_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM stock_transfert t
                   JOIN stock_operation o ON o.id = t.operation_id
                   WHERE o.site_id = NEW.id
                     AND NOT EXISTS (SELECT 1 FROM stock_reception r
                                     WHERE r.transfert_id = t.operation_id)
                     -- remplacé : le corrigé est l'envoi qui reste à recevoir (ADR 0020)
                     AND NOT EXISTS (SELECT 1 FROM stock_operation x
                                     WHERE x.remplace_id = t.operation_id)) THEN
            RAISE EXCEPTION 'On n''archive pas le site % : il a envoyé de la marchandise qui n''est pas encore reçue.', NEW.code
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

CORPS_ANCIEN = CORPS.replace(
    """
                     -- remplacé : le corrigé est l'envoi qui reste à recevoir (ADR 0020)
                     AND NOT EXISTS (SELECT 1 FROM stock_operation x
                                     WHERE x.remplace_id = t.operation_id)) THEN""",
    ") THEN",
)


class Migration(migrations.Migration):

    dependencies = [
        ("stock", "0006_annuler_et_remplacer"),
    ]

    operations = [
        migrations.RunSQL(CORPS, CORPS_ANCIEN),
    ]
