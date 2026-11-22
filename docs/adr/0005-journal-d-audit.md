# ADR 0005 — Journal d'audit

Statut : proposé le 2026-11-22 | accepté le 2026-11-22

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Le [cadrage](../cadrage.md) demande que les changements de référentiel et
de droits gardent qui, quand, avant et après. H6 ajoute que chaque
modification d'une commande, permise tant que rien n'est livré, est
journalisée. Les opérations n'en ont pas besoin : elles ne changent jamais
(ADR 0003), et leur ligne est leur propre trace.

À suivre :
- les référentiels : sites, articles, clients ;
- les droits : utilisateurs (actif, membre de l'équipe, superutilisateur),
  leurs groupes et leurs droits individuels, les groupes et leurs droits,
  les sites autorisés ;
- les commandes et leurs lignes, pour leurs modifications.

Contraintes :
- en V1, les droits se gèrent dans l'administration de Django (H38) :
  l'admin est un chemin d'écriture qui ne passe pas par nos services ;
- groupes et droits sont des tables plusieurs-à-plusieurs, que le signal
  `post_save` ne voit pas (il faut `m2m_changed`) ;
- le hachage du mot de passe n'entre jamais au journal ;
- chaque connexion met à jour `last_login` : ce n'est pas un changement de
  droit ;
- le journal lui-même ne doit pas pouvoir se modifier.

## Options

| | A. Écriture explicite par les services | B. Paquet tiers (django-simple-history, django-auditlog, django-pghistory) | C. Déclencheurs PostgreSQL vers une table `JournalAudit` |
|---|---|---|---|
| Principe | une fonction `journaliser(avant, apres)` appelée par chaque service qui modifie | une table d'historique par modèle (simple-history), ou une table unique remplie par signaux (auditlog) ou par déclencheurs (pghistory) | une fonction PL/pgSQL générique, posée sur chaque table suivie, écrit l'avant et l'après en JSONB ; l'auteur arrive par un réglage de session posé à chaque requête |
| Apprentissage | nul | moyen : le modèle propre à chaque paquet | moyen : un déclencheur et `set_config` |
| Exploitation | rien | une dépendance à suivre | des migrations, rien d'autre |
| Maturité | sans objet | paquets anciens et répandus ; compatibilité avec Django 6.1 non vérifiée | mécanismes PostgreSQL anciens |
| Agent de code | excellent : visible dans chaque service | bon | bon, si `CONTEXT.md` dit que la base tient le journal |
| Plus gros risque | l'admin, la console ou un oubli écrivent sans journal, en silence | `queryset.update()` et les écritures hors ORM échappent aux paquets fondés sur les signaux ; une dépendance de plus pendant des années | une table suivie oubliée dans sa migration ; un auteur absent |

## Décision

On retient C : une table `audit.JournalAudit`, remplie par une fonction
PL/pgSQL `audit_journaliser()` posée en déclencheur `AFTER INSERT OR UPDATE
OR DELETE … FOR EACH ROW` sur chaque table suivie. L'auteur passe par un
réglage de session posé au début de chaque requête.

Aucune brique nouvelle : Django 6.1 et PostgreSQL 18 (ADR 0001, versions
vérifiées le 2026-11-22). Non vérifié : la compatibilité des paquets de
l'option B avec Django 6.1, à contrôler sur PyPI si elle était retenue.

Le détail :
- **Tables suivies** : `referentiels_site`, `referentiels_article`,
  `referentiels_client`, `comptes_utilisateur`,
  `comptes_utilisateur_groups`, `comptes_utilisateur_user_permissions`,
  `auth_group`, `auth_group_permissions`, `comptes_siteautorise`,
  `commandes_commande`, `commandes_lignecommande` et, après la V1,
  `assistant_jetonmcp` (ADR 0006). La liste vit dans
  `docs/schema-donnees.md`. Les tables qui existent avant la fonction
  (utilisateurs, groupes, droits, sites, articles, clients, sites
  autorisés) reçoivent leur déclencheur par la migration qui crée le
  journal (tâche S-4) ; toute table suivie créée ensuite (commandes, tâche
  M-6) pose le sien dans sa propre migration.
- **Ce qui est écrit** : quand, l'auteur, la table, l'identifiant de la
  ligne, l'action (création, modification, suppression), l'avant et l'après
  en JSONB.
- **Ce qui ne l'est pas** :
  - le mot de passe et l'empreinte d'un jeton MCP, retirés des deux
    instantanés ;
  - une mise à jour qui ne change rien, ou qui ne change que `last_login` ou
    la dernière utilisation d'un jeton ;
  - la création d'une commande et de ses premières lignes : la commande garde
    son auteur et ses dates, et seules ses modifications vont au journal
    (H6) ; de même pour `soldee_le`, un état dérivé (T28).
- **L'auteur** : un middleware placé après celui de l'authentification
  exécute `set_config('bayala.auteur_id', <id ou vide>, false)` au début de
  chaque requête, et le vide à la fin, même en cas d'erreur. Les commandes de
  gestion (import) le posent à l'utilisateur qui les lance. Sans auteur, la
  ligne s'écrit quand même, avec un auteur vide, affiché « hors application
  (console, migration) ».
- **Le journal ne change jamais** : un déclencheur `BEFORE UPDATE OR DELETE`
  lève une erreur, comme pour les opérations (ADR 0003).
- **Lecture** : droit `audit.voir_journal_audit`. Le rapport « journal
  d'audit » (cadrage, bloc 11) se filtre par table, objet, auteur et
  période.

## Justification

1. Tout chemin d'écriture est couvert : écrans, admin, console, script, et
   les tables plusieurs-à-plusieurs des droits.
2. Une seule fonction générique ; l'instantané en JSONB suit tout seul les
   colonnes ajoutées.
3. Aucune dépendance de plus à suivre pendant des années.
4. C'est le mécanisme de l'immuabilité des opérations (ADR 0003) : la base
   protège ce que l'application promet.
5. L'admin de Django devient un outil de production acceptable (H38),
   parce qu'il est journalisé.

## Conséquences

Positives :
- « qui a donné ce droit, quand, et qu'y avait-il avant » se lit dans un
  rapport ;
- un changement fait à la main en console laisse une trace, même sans
  auteur ;
- les modifications de commandes avant livraison (H6) passent par le même
  journal.

Négatives :
- une partie de la traçabilité vit en PL/pgSQL, dans des migrations ;
  `CONTEXT.md` le dira ;
- un déclencheur oublié sur une nouvelle table suivie ne se verrait pas :
  un test compare la liste des tables suivies aux déclencheurs présents
  dans la base ;
- une requête SQL de plus (`set_config`) par requête HTTP ;
- les instantanés gardent pour toujours le nom, le téléphone et le quartier
  des clients (H27, H28) : une demande d'effacement ne pourrait pas être
  honorée sans revoir ce journal.

## Contre-argument conservé

A, l'écriture explicite par les services, se lit tout entière en Python et
se teste sans SQL. Elle n'a pas gagné parce que l'admin de Django (H38) et
les tables plusieurs-à-plusieurs des droits écrivent sans passer par nos
services. Un oubli y serait silencieux, et c'est justement là que se jouent
les droits.

## Conditions de reconsidération

- Une demande d'effacement de données personnelles doit être honorée.
- Les droits quittent l'admin pour des écrans dédiés (H38 infirmée) : A
  redevient possible, sans obligation de changer.
- Le journal dépasse un million de lignes par an (modifications de
  commandes plus nombreuses que prévu).
- Le produit doit tourner sur une autre base que PostgreSQL.
