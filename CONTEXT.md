# Bayala Stock — règles d'architecture, conventions, vocabulaire

Référence courte, 120 lignes au plus. Le périmètre est dans
`docs/cadrage.md`, les décisions dans `docs/adr/`, les hypothèses dans
`docs/hypotheses.md`, l'état dans `docs/plan/en-cours.md`.

## Architecture

- Stack (ADR 0001) : Python 3.14, Django 6.1, django-ninja 1.7, PostgreSQL
  18 ; React 19, TypeScript 5.9, Vite 8, Tailwind 4, shadcn/ui, TanStack
  Query 5. Node 26 sert à construire, jamais en production. Un seul domaine
  derrière Caddy : `/api` et `/admin` vont à Django, le reste sert
  l'application construite. Pas de Docker (décision du porteur).
- Arborescence :
  - `backend/config/` : réglages, routes, API racine (`api.py`), wsgi ; pas de métier ;
  - `backend/metier/` : règles pures (calcul du reste à livrer, états d'un
    transfert, contrôles de quantité…), sans import de Django, testées sans
    base ; créé avec la première règle ;
  - `backend/<domaine>/` : une application Django par domaine (nommées en
    phase 3) : modèles, schémas et routes d'API, admin, migrations ;
  - `backend/comptes/` : `Utilisateur` ; `backend/tests/` : tests du serveur ;
  - `frontend/src/` : écrans ; `src/api/` : client et types générés ;
    `src/components/ui/` : composants shadcn copiés ; `src/lib/` : utilitaires ;
  - `docs/`, `scripts/`, `.github/`.
- Le serveur seul juge : il valide toute saisie, applique les droits et
  écrit le stock. L'écran masque ce qui n'est pas permis mais ne protège
  rien ; aucune règle métier dans le navigateur.
- Contrat d'API : les types du navigateur sont générés depuis le schéma
  OpenAPI (`npm run api`), jamais écrits à la main ; `verifier` échoue s'ils
  sont périmés.
- Qui agit vient de la session (cookie protégé par CSRF), jamais d'un
  paramètre de la requête. Comptes créés par l'administrateur, sans
  inscription libre ; mots de passe en Argon2.
- Droits : un droit par geste (permissions Django), regroupés en groupes ;
  le périmètre par site est vérifié en un seul endroit du serveur (H17).
- Isolation par site : chaque opération et chaque mouvement porte son site ;
  toute requête passe par le filtre central des sites autorisés.
- Stock : jamais saisi ; c'est la somme des mouvements jusqu'à une date. Il
  ne descend jamais sous zéro : contrôle dans la transaction d'écriture,
  avec verrou de ligne PostgreSQL (H7).
- Traçabilité : rien de validé ne se modifie ni ne s'efface ; une erreur se
  répare par une opération inverse tracée (H24). Chaque opération garde son
  auteur, sa date réelle et sa date de saisie (H21). Référentiels et droits
  passent au journal d'audit : qui, quand, avant, après.
- Ce qui écrit plusieurs lignes tourne dans une transaction.
- Une migration par tâche ; on ne modifie jamais une migration appliquée.
- Refuser plutôt que faire semblant : ce qui ne sait pas faire lève une
  erreur qui le dit (exemple : `BAYALA_DEBUG=oui` est refusé au démarrage).
- Réglages par l'environnement, préfixe `BAYALA_` (README) ; aucun secret
  dans le dépôt ; la production passe `manage.py check --deploy`.

## Interface

- Allure de TailPanel (tailpanel.dashboardpack.com) : barre latérale,
  cartes de chiffres, tableaux. Composants shadcn/ui ; aucun code de
  TailPanel sans licence (H31).
- Responsive : utilisable sur téléphone, dès 320 px de large, comme sur le
  portable des sites ; la mise en page part de l'écran étroit (décision du
  porteur, 2026-11-22).
- Lisibilité : niveau d'accessibilité fixé au premier écran (skill `lisibilite`).
- Impression : feuille de style d'impression du navigateur. Export Excel :
  produit par le serveur, depuis la même requête que l'écran.

## Conventions

- Français partout ; identifiants de code sans accents ; fichiers Python en
  minuscules, composants React en `PascalCase.tsx` (ceux de shadcn gardent
  leur nom) ; les fichiers que le cadre attend gardent leur nom.
- Textes affichés écrits en français dans le code, sans outil de traduction.
- Unités : quantités en `NUMERIC` exact à 3 décimales (H15), `Decimal` en
  Python, chaînes décimales dans le JSON, jamais de flottant ; aucun prix
  (H3). Dates et heures stockées en UTC, affichées en Africa/Bamako, ISO
  8601 dans l'API.
- Identifiants métier attribués une fois, jamais modifiés ; pas de
  suppression physique : état « archivé ».
- Tests : pytest + pytest-django (base de test créée par l'outil) ;
  `backend/metier/` testé sans base ; Vitest + Testing Library, réseau
  simulé. Chaque tâche livre ses critères d'acceptation en tests.
- Qualité : ruff (lint, format) ; ESLint, Prettier, `tsc` strict.
  `scripts/verifier.*` est la seule définition de « vert ».
- Fins de ligne LF (`.gitattributes`) ; scripts PowerShell sans accent.
- Commits en français, `type(portée): résumé` (`docs/git.md`).
- Limites : `CLAUDE.md` 60 lignes, ce fichier 120, `en-cours.md` 20.

## Vocabulaire

Un terme = un sens = un modèle. Pas de synonyme dans le code : ni
« boutique » ou « point de vente » (magasin), ni « entrepôt » (dépôt), ni
« produit » (article), ni « revendeur » (client), ni « sortie »
(livraison). Les noms de modèles se fixent en phase 3
(`docs/schema-donnees.md`).

| Terme | Sens | Modèle |
|---|---|---|
| Site | lieu qui détient du stock : magasin ou dépôt (H1) | phase 3 |
| Magasin | site qui livre les clients depuis son propre stock (H2) | phase 3 |
| Dépôt | site rattaché à un magasin ; reçoit, transfère, ne livre pas (H1, H2) | phase 3 |
| Article | marchandise suivie : code, nom, une seule unité (H14) | phase 3 |
| Client | revendeur commun à tous les magasins : nom, téléphone, quartier (H26, H27) | phase 3 |
| Commande | demande d'un client à un magasin, en quantités, sans prix (H3, H6) | phase 3 |
| Ligne de commande | un article et sa quantité ; reste à livrer = commandé − livré − annulé | phase 3 |
| Livraison | marchandise remise au client pour une commande ; plusieurs par commande | phase 3 |
| Annulation du non-livré | geste explicite, avec motif, qui solde le reste d'une ligne (H5) | phase 3 |
| Retour | marchandise rendue, rattachée à une livraison, remise en stock (H13) | phase 3 |
| Entrée | arrivée de marchandise sur un site, référence libre, sans fournisseur (H8) | phase 3 |
| Transfert | d'un site à un autre : envoi, transit, réception, écart noté (H11, H12) | phase 3 |
| Correction | ajustement de stock, droit dédié et motif obligatoire (H9) | phase 3 |
| Stock initial | stock d'un site à l'ouverture, importé une fois (H10) | phase 3 |
| Opération | geste validé et tracé : site, auteur, date réelle, date de saisie | phase 3 |
| Mouvement | variation de stock écrite par une opération : site, article, quantité signée | phase 3 |
| Stock | somme des mouvements jusqu'à une date ; le total compte le transit | calculé |
| Utilisateur | personne qui se connecte | `comptes.Utilisateur` |
| Groupe | ensemble de droits donné à des utilisateurs (H17) | `auth.Group` |
| Droit | permission d'accomplir un geste (H17) | `auth.Permission` |
| Site autorisé | site sur lequel un utilisateur peut agir (H17) | phase 3 |
| Journal d'audit | changements de référentiel et de droits : qui, quand, avant, après | phase 3 |
