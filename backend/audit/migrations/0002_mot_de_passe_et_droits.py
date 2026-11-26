"""S-8 : changement de mot de passe et liste des droits au journal (ADR 0005, T64 refusé).

`audit_journaliser()` est remplacée ; tout ce que M-6 y a mis est gardé
(`password` retiré des instantanés, `last_login` et `soldee_le` ignorés,
création d'une commande et de ses premières lignes non journalisée, T80).
Deux ajouts :
- un changement du hachage (T135) écrit une ligne, sans la clé `password`,
  avec `"mot_de_passe_modifie": true` dans l'après ; s'il est le seul
  changement et qu'aucun auteur n'est posé, rien n'est écrit (T136) : c'est le
  rehachage de Django à la connexion (requête anonyme, le middleware ne pose
  pas d'auteur), mais aussi `changepassword` en console ;
- `auth_permission` est suivie (T138) : les droits créés par `migrate` y
  entrent avec un auteur vide.
L'inverse recopie le corps de M-6 (`commandes/0001_initial`), figé comme la
migration. A-8 repartira du corps ci-dessous (consigne A-8).
"""

from django.db import migrations

JOURNALISER = """
CREATE OR REPLACE FUNCTION audit_journaliser() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    instantane_avant jsonb;
    instantane_apres jsonb;
    geste varchar(12);
    auteur bigint := NULLIF(current_setting('bayala.auteur_id', true), '')::bigint;
    mot_de_passe_modifie boolean;
BEGIN
    IF TG_OP = 'INSERT' AND TG_TABLE_NAME = 'commandes_commande' THEN
        PERFORM set_config('bayala.commande_naissante', NEW.id::text, true);
        RETURN NULL;
    END IF;
    IF TG_OP <> 'INSERT' THEN
        instantane_avant := to_jsonb(OLD);
    END IF;
    IF TG_OP <> 'DELETE' THEN
        instantane_apres := to_jsonb(NEW);
    END IF;
    mot_de_passe_modifie := TG_OP = 'UPDATE'
        AND (instantane_avant -> 'password') IS DISTINCT FROM (instantane_apres -> 'password');
    instantane_avant := instantane_avant - 'password';
    instantane_apres := instantane_apres - 'password';
    IF TG_OP = 'INSERT' AND TG_TABLE_NAME = 'commandes_lignecommande'
        AND (instantane_apres ->> 'commande_id')
            = NULLIF(current_setting('bayala.commande_naissante', true), '') THEN
        RETURN NULL;
    END IF;
    IF TG_OP = 'UPDATE'
        AND (instantane_avant - 'last_login' - 'soldee_le')
            = (instantane_apres - 'last_login' - 'soldee_le')
        AND (NOT mot_de_passe_modifie OR auteur IS NULL) THEN
        RETURN NULL;
    END IF;
    IF mot_de_passe_modifie THEN
        instantane_apres := instantane_apres || '{"mot_de_passe_modifie": true}'::jsonb;
    END IF;
    geste := CASE TG_OP
        WHEN 'INSERT' THEN 'creation'
        WHEN 'UPDATE' THEN 'modification'
        ELSE 'suppression'
    END;
    INSERT INTO public.audit_journalaudit (auteur_id, table_suivie, objet_id, action, avant, apres)
    VALUES (
        auteur,
        TG_TABLE_NAME,
        (COALESCE(instantane_apres, instantane_avant) ->> 'id')::bigint,
        geste,
        instantane_avant,
        instantane_apres
    );
    RETURN NULL;
END;
$$;
CREATE TRIGGER t_auth_permission_audit
    AFTER INSERT OR UPDATE OR DELETE ON auth_permission
    FOR EACH ROW EXECUTE FUNCTION audit_journaliser();
"""

# Corps de M-6, recopié tel quel.
JOURNALISER_INVERSE = """
DROP TRIGGER t_auth_permission_audit ON auth_permission;
CREATE OR REPLACE FUNCTION audit_journaliser() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
    instantane_avant jsonb;
    instantane_apres jsonb;
    geste varchar(12);
BEGIN
    IF TG_OP = 'INSERT' AND TG_TABLE_NAME = 'commandes_commande' THEN
        PERFORM set_config('bayala.commande_naissante', NEW.id::text, true);
        RETURN NULL;
    END IF;
    IF TG_OP <> 'INSERT' THEN
        instantane_avant := to_jsonb(OLD) - 'password';
    END IF;
    IF TG_OP <> 'DELETE' THEN
        instantane_apres := to_jsonb(NEW) - 'password';
    END IF;
    IF TG_OP = 'INSERT' AND TG_TABLE_NAME = 'commandes_lignecommande'
        AND (instantane_apres ->> 'commande_id')
            = NULLIF(current_setting('bayala.commande_naissante', true), '') THEN
        RETURN NULL;
    END IF;
    IF TG_OP = 'UPDATE'
        AND (instantane_avant - 'last_login' - 'soldee_le') = (instantane_apres - 'last_login' - 'soldee_le') THEN
        RETURN NULL;
    END IF;
    geste := CASE TG_OP
        WHEN 'INSERT' THEN 'creation'
        WHEN 'UPDATE' THEN 'modification'
        ELSE 'suppression'
    END;
    INSERT INTO public.audit_journalaudit (auteur_id, table_suivie, objet_id, action, avant, apres)
    VALUES (
        NULLIF(current_setting('bayala.auteur_id', true), '')::bigint,
        TG_TABLE_NAME,
        (COALESCE(instantane_apres, instantane_avant) ->> 'id')::bigint,
        geste,
        instantane_avant,
        instantane_apres
    );
    RETURN NULL;
END;
$$;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("commandes", "0004_retours"),  # dernier corps de audit_journaliser() : M-6
    ]

    operations = [
        migrations.RunSQL(JOURNALISER, JOURNALISER_INVERSE),
    ]
