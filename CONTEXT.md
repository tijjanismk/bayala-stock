# Bayala Stock — règles d'architecture, conventions, vocabulaire

Référence courte, 120 lignes au plus. Le périmètre est dans
`docs/cadrage.md`, les décisions dans `docs/adr/` (index : `README.md`), ce qui reste à trancher dans
`docs/hypotheses.md`, les choix validés dans `docs/choix-techniques.md`, l'état dans `docs/plan/en-cours.md`, les consignes par tâche dans `docs/plan/consignes.md`.

## Architecture

- Stack (ADR 0001) : Python 3.14, Django 6.1, django-ninja 1.7, PostgreSQL 18 ; React 19,
  TypeScript 5.9, Vite 8, Tailwind 4, shadcn/ui, TanStack Query 5. Node 26 construit, jamais
  en production. Un domaine derrière Caddy : `/api` et `/admin` vont à Django, le reste sert
  l'application construite. Sans Docker en développement et en CI ; production en compose (ADR 0030).
- Arborescence : `backend/config/` (réglages, routes, API racine `api.py`, erreurs,
  pagination ; pas de métier) ; `backend/metier/` (règles pures, sans Django ni horloge,
  testées sans base) ; `backend/<domaine>/` : `referentiels`, `stock`, `commandes`,
  `audit` (et `assistant` après la V1) : modèles, schémas et routes, admin, migrations ;
  `backend/comptes/` : `Utilisateur`, `SiteAutorise`, `perimetre.py`, `portes.py` ;
  `backend/rapports/`, `backend/imports/`, `backend/documents/` (sans modèle) ; `backend/tests/` ; `frontend/src/` : écrans, `api/` (client, types générés),
  `components/ui/` (shadcn copiés), `lib/` ; `docs/`, `scripts/`, `.github/`.
- Le serveur seul juge : il valide toute saisie, applique les droits et écrit le stock.
  L'écran masque ce qui n'est pas permis mais ne protège rien ; aucune règle métier.
- Contrat d'API : types du navigateur générés par `npm run api` depuis le
  schéma OpenAPI, jamais à la main ; `verifier` échoue s'ils sont périmés.
- Routes (A-1) : chaque route déclare `auth=porte("app.droit", site=...)`, `porte_publique()`
  ou `porte_superutilisateur()` (superutilisateur actif seul, ADR 0020, A-18 ; `comptes/portes.py`)
  et un exemple dans `tests/balayage.py`, que le balayage essaie : 401 sans session, 403 sans le
  droit (un compte à tous les droits, pour la porte superutilisateur) ou hors du site. Ni DELETE, ni
  PUT ou PATCH sur une table à insertion seule. Listes : `?page=&par_page=` (200 au plus),
  `{"elements", "total"}` ; archivés exclus sauf `archives=inclus` (T178, T180).
- Erreurs (T177, `config/erreurs.py`) : la route lève, la réponse se construit seule :
  `{"detail" en français, "champs": {nom: message}, "lignes", "droit"}` ; 422 saisie
  (`RefusMetier`, `ValidationError`), 403 sans le droit ou `SiteNonAutorise`, 404 objet
  inconnu ou d'un autre site, même message (T183), 409 `CleDejaUtilisee`.
- Créer une opération ou une commande exige une clé d'idempotence, créée par l'écran (ADR 0007).
- Qui agit vient de la session (cookie protégé par CSRF), jamais d'un paramètre de la
  requête. Comptes créés par l'administrateur, sans inscription libre ; Argon2.
- Droits : un droit par geste (permissions Django), regroupés en groupes ;
  liste dans `docs/schema-donnees.md` ; seul le superutilisateur lit tous les sites (ADR 0032).
- Isolation (ADR 0002, 0009) : opérations et mouvements portent leur site ;
  `comptes/perimetre.py` dit où lire et où écrire ; routes et outils MCP déclarent leur porte (test).
- Stock (ADR 0003, 0004) : jamais saisi ; somme des mouvements jusqu'à une
  date. Stock présent : `stock.Solde`, tenu par la base, jamais écrit par
  Python ; un seul service écrit les opérations. Le stock peut devenir négatif, partout
  et à toute date : rien n'est refusé faute de stock, le service le constate (ADR 0027).
- Traçabilité : rien de validé ne se modifie ni ne s'efface ; une erreur se répare par un
  geste inverse tracé (H24), ou par le superutilisateur seul en « annuler et remplacer »
  (ADR 0020). Chaque opération garde son auteur, sa date réelle et sa date de saisie
  (H21). Référentiels, droits et commandes modifiables passent au journal d'audit (ADR 0005).
- La base tient une partie des règles (déclencheurs PL/pgSQL des migrations,
  liste dans `docs/schema-donnees.md`) : insertion seule, solde, audit.
- Plusieurs lignes écrites = une transaction ; verrous dans l'ordre : commande (ADR 0008), déplacement (ADR 0024), inventaire (ADR 0025), transfert (T98) ou document remplacé (ADR 0020, T477 ; envoi remplacé : transfert, puis ses opérations, T604), client d'une reprise (T116), puis sites, articles, soldes, triés (T70).
- Une migration par tâche ; on ne modifie jamais une migration appliquée.
- Refuser plutôt que faire semblant : ce qui ne sait pas faire lève une
  erreur qui le dit (exemple : `BAYALA_DEBUG=oui` est refusé au démarrage).
- Réglages par l'environnement, préfixe `BAYALA_` (README) ; aucun secret
  dans le dépôt ; la production passe `manage.py check --deploy`.

## Interface

- Allure de TailPanel (tailpanel.dashboardpack.com) : barre latérale, cartes de
  chiffres, tableaux ; composants shadcn/ui, aucun code de TailPanel sans licence (H31).
- Responsive dès 320 px, téléphone comme portable ; la mise en page part de l'écran étroit (porteur, 2026-11-22).
- Lisibilité (porteur, 2026-11-26) : AA partout, texte à 7:1, cibles de 44 px ; bleu principal ; ni emoji ni signe d'alerte dessiné dans un message ou sous un champ, l'état se dit en mots (ADR 0021) ; règles et clics : `docs/interface.md`.
- Impression : feuille de style du navigateur ; bons en PDF par le serveur (`backend/documents/`, ADR 0028).
  Export Excel : produit par le serveur, depuis la même requête que l'écran.

## Conventions

- Français partout ; identifiants de code sans accents ; fichiers Python en
  minuscules, composants React en `PascalCase.tsx` (ceux de shadcn gardent
  leur nom) ; les fichiers que le cadre attend gardent leur nom.
- Textes affichés écrits en français dans le code, sans outil de traduction.
- Unités : quantités en `NUMERIC(12,3)`, deux décimales au plus (H15, ADR 0017), `Decimal` en
  Python, chaînes décimales dans le JSON, jamais de flottant ; aucun prix
  (H3). Dates et heures stockées en UTC, affichées en Africa/Bamako, ISO
  8601 dans l'API.
- Identifiants métier attribués une fois, jamais modifiés ; pas de
  suppression physique : état « archivé ».
- Tests : pytest + pytest-django (base de test créée par l'outil ; une base par worktree, `BAYALA_DB_NAME`) ;
  `backend/metier/` testé sans base ; Vitest + Testing Library, réseau
  simulé. Chaque tâche livre ses critères d'acceptation en tests.
- Qualité : ruff (lint, format) ; ESLint, Prettier, `tsc` strict.
  `scripts/verifier.*` est la seule définition de « vert ».
- Fins de ligne LF (`.gitattributes`) ; scripts PowerShell sans accent ; commits en français, `type(portée): résumé` (`docs/git.md`).
- Limites : `CLAUDE.md` 60 lignes, ce fichier 120, `en-cours.md` 20 lignes de 200 caractères au plus.

## Vocabulaire

Un terme = un sens = un modèle. Pas de synonyme dans le code : ni
« boutique » ou « point de vente » (magasin), ni « produit » (article), ni « revendeur » (client), ni « sortie »
(livraison). Deux mots pour le dépôt (ADR 0023, E-30) : le code écrit `depot` (champs, fichiers, nature, `DEP-001`) ; tout texte montré ou produit dit « entrepôt », jamais « dépôt » (`test_mot_entrepot.py`, `mot-entrepot.test.ts`). Tables : `docs/schema-donnees.md`.

| Terme | Sens | Modèle |
|---|---|---|
| Site | lieu qui détient du stock : magasin ou dépôt (H1) | `referentiels.Site` |
| Magasin | site qui livre les clients depuis ses dépôts, et depuis son propre stock s'il le vend (`vend_son_stock`, choisi à la création, superutilisateur seul ensuite) ; garde toujours un dépôt (H2, ADR 0015, 0023) | `Site`, nature `magasin` |
| Dépôt | mot du code (`depot`) ; affiché « entrepôt », le nom d'un site saisi n'est jamais renommé ; site rattaché à un magasin, le premier créé avec lui ; reçoit, transfère, livré par le magasin, ne livre pas lui-même (H1, H2, ADR 0015, 0023) | `Site`, nature `depot` |
| Article | marchandise suivie : code donné par le serveur (ADR 0017), nom, une seule unité choisie dans `Unite` (H14) | `referentiels.Article` |
| Client | revendeur commun à tous les magasins : nom, téléphone, quartier (H26, H27) | `referentiels.Client` |
| Commande | demande d'un client à un magasin, en quantités, sans prix (H3, H6) | `commandes.Commande` |
| Ligne de commande | un article, son site (magasin ou dépôt) et sa quantité ; une ligne se livre depuis son site, un autre est au superutilisateur, avec motif (ADR 0022) ; reste = commandé − livré + repris − annulé | `commandes.LigneCommande` |
| Livraison | marchandise remise au client pour une commande ; plusieurs par commande | `commandes.Livraison` |
| Annulation du non-livré | geste explicite, avec motif, qui solde le reste d'une ligne (H5) | `commandes.Annulation` |
| Retour | marchandise rendue, rattachée à une livraison, remise en stock ; cause : client ou erreur de saisie (H13, H42) | `commandes.Retour` |
| Entrée | arrivée de marchandise sur un site, référence libre, sans fournisseur (H8) | `Operation`, nature `entree` |
| Déplacement | d'un site à un autre : brouillon sans stock, puis validé par `stock.valider_deplacement` (envoi et réception entière écrits ensemble, `Transfert` et `Reception`, sans transit) ou rejeté avec motif (ADR 0024, remplace H11) | `stock.Deplacement` |
| Correction | ajustement de stock, droit dédié et motif obligatoire (H9) | `Operation`, nature `correction` |
| Inventaire | comptage d'un site, article par article, hors stock ; une ligne dont l'article a bougé depuis se recompte ; validé par `stock.valider_inventaire`, ses écarts s'écrivent sous la nature `inventaire`, jamais en correction ; partiel permis ; écrans montrés selon ces droits (ADR 0025, 0026) | `stock.Inventaire`, `LigneInventaire` |
| Stock initial | stock d'un site à l'ouverture, importé une fois (H10) | `Operation`, nature `stock_initial` |
| Opération | geste validé et tracé : site, auteur, date réelle, date de saisie | `stock.Operation` |
| Mouvement | variation de stock écrite par une opération : site, article, quantité signée | `stock.Mouvement` |
| Stock | somme des mouvements jusqu'à une date ; plus de transit depuis l'ADR 0024 | calculé |
| Solde | stock présent d'un article sur un site, tenu par la base (ADR 0004) | `stock.Solde` |
| Utilisateur | personne qui se connecte | `comptes.Utilisateur` |
| Groupe | ensemble de droits donné à des utilisateurs (H17) | `auth.Group` |
| Droit | permission d'accomplir un geste (H17) | `auth.Permission` |
| Site autorisé | site sur lequel un utilisateur peut agir (H17) | `comptes.SiteAutorise` |
| Journal d'audit | changements de référentiel et de droits : qui, quand, avant, après | `audit.JournalAudit` |
| Brouillon de commande | écriture proposée par MCP, validée ou rejetée par une personne (après la V1) | `assistant.BrouillonCommande` |
| Jeton MCP | clé d'un client MCP, au nom d'un utilisateur (après la V1) | `assistant.JetonMCP` |
