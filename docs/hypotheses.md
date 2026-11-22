# Bayala Stock — hypothèses

Une hypothèse est une réponse que le porteur n'a pas donnée et que le
projet prend pour avancer. Elle reste ici jusqu'à être confirmée ou
infirmée par le porteur ; une hypothèse infirmée se corrige dans le
cadrage et, s'il y a lieu, dans un ADR. Le projet n'est livré que
lorsqu'aucune ligne n'est « à confirmer ». La colonne Q renvoie à la
question de cadrage ; « — » = déduit de la description du projet.

**À regarder en premier** (elles décident d'une table ou d'une règle) :
H2, H4, H11, H15, H20.

| Id | Date | Q | Hypothèse | Ce que ça change | État |
|---|---|---|---|---|---|
| H1 | 2026-11-22 | 1 | « 5-10 - 10-15 » se lit : 5 à 10 magasins et 10 à 15 dépôts, tous à Bamako ; chaque dépôt dépend d'un seul magasin. | dimensionnement ; table des sites (magasin parent) | à confirmer |
| H2 | 2026-11-22 | 7 | « On ne vend que celui du magasin » se lit : seul un magasin livre les clients, depuis son propre stock ; un dépôt reçoit des entrées et fait des transferts, il ne livre pas. | règle de la livraison ; droits des postes de dépôt | à confirmer |
| H3 | 2026-11-22 | 2 | Aucun prix dans l'application, même caché ; tout se compte en quantités. Un ajout futur passe par un ADR. | aucune colonne prix | à confirmer |
| H4 | 2026-11-22 | 2 | Aucun lien avec le logiciel de vente, et aucune marchandise ne sort d'un site sans passer par cette application : toute vente donne une commande ici (double saisie assumée). | sinon le stock calculé est faux dès le premier jour | à confirmer |
| H5 | 2026-11-22 | 3 | L'annulation du non-livré est un geste explicite, jamais automatique, sur une ligne ou toute la commande, avec un motif ; l'écran de livraison la propose quand le stock manque. | règle ; droit « annuler le non-livré » ; rapport des ruptures | à confirmer |
| H6 | 2026-11-22 | 3 | Une ligne de commande se modifie tant que rien n'est livré dessus ; chaque modification est journalisée. | règle ; journal | à confirmer |
| H7 | 2026-11-22 | — | Le stock d'un site ne descend jamais sous zéro, y compris quand deux livraisons sont validées au même instant. | contrôle dans la transaction d'écriture | à confirmer |
| H8 | 2026-11-22 | 4 | Une entrée porte un site, des lignes article-quantité, une date et une référence libre (provenance, n° de conteneur) ; pas de table fournisseur. | table des entrées | à confirmer |
| H9 | 2026-11-22 | 4 | La correction de stock demande un droit dédié (par défaut, le groupe « chef seul ») et un motif obligatoire ; elle a son propre rapport. Pas de validation à deux personnes en V1. | droit ; rapport ; règle | à confirmer |
| H10 | 2026-11-22 | 4 | L'initialisation se fait une fois par site, le même jour pour tous, par import Excel (export du logiciel de vente ou feuille d'inventaire) ; elle écrit des mouvements « stock initial ». | écran d'import ; type de mouvement ; ordre du plan | à confirmer |
| H11 | 2026-11-22 | 5 | Un transfert se fait en deux temps : l'envoi sort la marchandise du site A, la réception l'entre au site B ; entre les deux elle est « en transit » et compte dans le stock total ; un écart à la réception est noté. | tables et états du transfert ; rapport du transit | à confirmer |
| H12 | 2026-11-22 | 5 | Un transfert relie deux sites quelconques (magasin ou dépôt, même magasin ou non). | règle | à confirmer |
| H13 | 2026-11-22 | 5 | Un retour se rattache à une livraison ; il ne dépasse pas le livré moins le déjà retourné ; il rentre dans le stock vendable du site qui le reçoit ; motif obligatoire. Pas de retour fournisseur. | table des retours ; règle | à confirmer |
| H14 | 2026-11-22 | 6 | Une seule unité par article (en général la pièce) ; pas de conversion carton/pièce en V1. | table des articles | à confirmer |
| H15 | 2026-11-22 | 6 | Les quantités acceptent jusqu'à 3 décimales (0,5 pièce), stockées exactement, jamais en nombre flottant. | type des colonnes de quantité ; choix de la base (phase 1) | à confirmer |
| H16 | 2026-11-22 | 6 | Moins de 5 000 articles ; 300 à 500 commandes par jour d'environ 10 lignes, soit 1 à 2 millions de lignes de mouvement par an. | index ; choix de la base | à confirmer |
| H17 | 2026-11-22 | 7 | Un utilisateur est rattaché à un ou plusieurs sites et n'agit que sur eux ; le chef les a tous. Les droits se donnent par geste, regroupés en groupes ; un utilisateur peut être dans plusieurs groupes. | tables utilisateur, groupe, droit, site autorisé | à confirmer |
| H18 | 2026-11-22 | 7 | Voir le stock des autres sites, en lecture seule, est un droit à part (utile pour préparer un transfert). | droit | à confirmer |
| H19 | 2026-11-22 | 7 | Environ 30 comptes, 25 connectés en même temps au plus. | taille du serveur | à confirmer |
| H20 | 2026-11-22 | 8 | Application web sur un serveur central, VPS de préférence, sinon serveur local exposé par tunnel ; chaque portable s'y connecte par navigateur. | type d'application ; ADR 0001 | à confirmer |
| H21 | 2026-11-22 | 10 | Si Internet tombe sur un site, il note sur papier et saisit plus tard. Chaque opération porte une date réelle et une date de saisie ; antidater demande un droit et reste limité à quelques jours. Pas de mode hors ligne en V1. | deux dates partout ; droit « antidater » | à confirmer |
| H22 | 2026-11-22 | 9 | La liste des rapports de la V1 est celle du cadrage (bloc 11) ; « tous les rapports nécessaires » ne va pas au-delà sans demande. | écrans ; ordre du plan | à confirmer |
| H23 | 2026-11-22 | 10 | Données reprises par import Excel : articles (code, nom), clients, stock initial par site. Articles et clients se créent aussi à la main. | écrans d'import | à confirmer |
| H24 | 2026-11-22 | — | Aucune opération validée ne se modifie ni ne se supprime ; une erreur se répare par une opération inverse tracée. | règle générale ; aucune suppression | à confirmer |
| H25 | 2026-11-22 | 1 | Un seul client, le grossiste. Si le produit est vendu à d'autres, chacun a son installation et sa base ; jamais plusieurs entreprises dans une base. | pas de colonne entreprise | à confirmer |
| H26 | 2026-11-22 | — | Les clients sont communs à tous les magasins ; un client peut commander dans n'importe lequel ; le rapport client les rassemble. | table des clients sans site | à confirmer |
| H27 | 2026-11-22 | — | Un client se réduit au nom, au téléphone et au quartier. | table des clients ; données personnelles | à confirmer |
| H28 | 2026-11-22 | 10 | Tout est conservé sans purge ; sauvegarde quotidienne copiée hors du serveur. | sauvegarde ; ADR | à confirmer |
| H29 | 2026-11-22 | — | Ni le livreur ni le véhicule ne sont suivis en V1 ; la livraison garde l'utilisateur qui la valide. | table des livraisons | à confirmer |
| H30 | 2026-11-22 | — | Pas de saisie d'inventaire complète d'un site en V1 (comptage, écarts, corrections en lot) ; les corrections une à une suffisent. | ordre du plan | à confirmer |
| H31 | 2026-11-22 | — | Le porteur n'a pas la source de TailPanel avec une licence qui permet de livrer l'application à un client ; l'interface part donc de shadcn/ui et reprend seulement l'allure de TailPanel. | composants de départ ; dépendances du navigateur | à confirmer |

## Choix techniques de l'assistant (squelette, phase 2), à valider

Choix faits faute de consigne, écrits avant d'agir. Un choix validé
remonte dans « Décisions de la session » de `plan/en-cours.md` ; un
choix refusé est corrigé ici et dans les fichiers.

Consigne du porteur du 2026-11-22, qui n'est pas un choix de l'assistant :
**pas de Docker**. Le développement utilise le service PostgreSQL 18 déjà
installé sur la machine.

| Id | Date | Choix | Pourquoi | État |
|---|---|---|---|---|
| T1 | 2026-11-22 | Arborescence : `backend/` (projet uv : `pyproject.toml`, `uv.lock`, `.venv`, `.python-version`) et `frontend/` (projet npm : `package.json`, `package-lock.json`) ; `docs/`, `scripts/` et `.github/` à la racine. | Un dépôt en deux moitiés (ADR 0001). Chaque moitié garde son outil et son fichier de verrou. | validé le 2026-11-22 |
| T2 | 2026-11-22 | Le projet Django s'appelle `config` (réglages, routes, API racine, wsgi) et ne contient aucun métier. La règle métier pure ira dans `backend/metier/`, sans import de Django, créé avec la première règle. Une application Django par domaine, nommée en phase 3. | Le cadre reste séparé de la règle, et la règle se teste sans base. | validé le 2026-11-22 |
| T3 | 2026-11-22 | Modèle utilisateur personnalisé `comptes.Utilisateur` (hérite d'`AbstractUser`, sans champ ajouté), créé dès le squelette. | Il ne se change plus après la première migration réelle sans recréer la base. Les sites autorisés (H17) s'y rattacheront. C'est une table : la décision revient au porteur. | validé le 2026-11-22 |
| T4 | 2026-11-22 | Réglages lus dans l'environnement avec le préfixe `BAYALA_` : `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`. Lecture par `os.environ`, sans paquet en plus. Les valeurs par défaut sont celles du développement. La production les remplace et doit passer `manage.py check --deploy` (tâche de déploiement). | Rien à régler pour démarrer. `check --deploy` refuse déjà une clé `django-insecure-…` et un `DEBUG` actif. | validé le 2026-11-22 |
| T5 | 2026-11-22 | Base de développement sur le service local `postgresql-x64-18` (port 5432) : rôle `bayala_stock` avec le droit `CREATEDB` (pour la base de test), mot de passe de développement `bayala_stock`, base `bayala_stock`. Le porteur crée le rôle avec son compte `postgres` ; l'assistant ne saisit pas ce mot de passe. | Pas de Docker. La base de test est créée et détruite par pytest-django. | validé le 2026-11-22 |
| T6 | 2026-11-22 | Pilote PostgreSQL `psycopg[binary]` 3.3. Mots de passe hachés en Argon2 dès le squelette (`argon2-cffi` 25.1, prévu par l'ADR 0001). | psycopg 3 est le pilote de Django 6.1 ; la variante binaire évite un compilateur sous Windows. Avec Argon2 tout de suite, aucun compte n'est haché avec un autre algorithme. | validé le 2026-11-22 |
| T7 | 2026-11-22 | Routes de départ : `GET /api/sante` (django-ninja) exécute `SELECT 1` et répond `{"etat": "ok"}`, ou une erreur 503 si la base ne répond pas ; `/admin/` ; la documentation de l'API (`/api/docs`) seulement quand `DEBUG` est actif. Langue `fr`, fuseau `Africa/Bamako`. | La sonde prouve que la chaîne fonctionne jusqu'à la base. Le découpage `/api` et `/admin` est celui de Caddy. | validé le 2026-11-22 |
| T8 | 2026-11-22 | Qualité du serveur : ruff 0.17, lignes de 100 caractères, règles `E F W I B UP DJ SIM` ; pytest 9.2 avec pytest-django 4.14 ; tests dans `backend/tests/`. | Outils de l'ADR 0001, avec les règles Django classiques et peu de bruit. | validé le 2026-11-22 |
| T9 | 2026-11-22 | Qualité du navigateur, laissée ouverte par l'ADR 0001 : ESLint 10 avec typescript-eslint 8, react-hooks et react-refresh (le gabarit officiel de Vite), plus Prettier 3 pour le format. Ce choix est noté ici et non dans un ADR : ce sont des outils de développement, absents de la production. Autre option : Biome, un seul outil, mais moins complet pour React. | Les outils les plus répandus. typescript-eslint accepte TypeScript 5.9. | validé le 2026-11-22 |
| T10 | 2026-11-22 | Le squelette du navigateur installe seulement : react 19.3, react-dom, @tanstack/react-query 5, openapi-fetch ; vite 8, @vitejs/plugin-react, typescript 5.9, tailwindcss 4.3 avec @tailwindcss/vite, openapi-typescript 7 ; vitest 5, @testing-library/react et @testing-library/dom, jsdom. shadcn/ui est préparé à la main : `components.json`, `src/lib/utils.ts` (clsx, tailwind-merge) et les variables de thème. React Router et chaque composant shadcn n'arrivent qu'à leur premier usage. | Rien d'installé tant qu'aucune tâche ne s'en sert (règle 9). | validé le 2026-11-22 |
| T11 | 2026-11-22 | Contrat d'API : `manage.py export_openapi_schema` écrit `frontend/src/api/openapi.json` ; openapi-typescript en génère `frontend/src/api/schema.d.ts` ; les deux fichiers sont commités. `npm run api` les régénère. `verifier` les régénère dans un dossier temporaire et échoue s'ils diffèrent des fichiers commités. | C'est l'exigence de l'ADR 0001. Le JSON commité rend les changements d'API visibles en revue. | validé le 2026-11-22 |
| T12 | 2026-11-22 | En développement, un seul domaine comme en production : Vite (port 5173) transmet `/api` et `/admin` à Django (port 8000). Le client de l'API vise l'origine de la page. | Pas de CORS. Cookies et CSRF se comportent comme en production. | validé le 2026-11-22 |
| T13 | 2026-11-22 | `scripts/verifier.*` enchaîne trois parties. Serveur : ruff, format, migrations manquantes, migrations, `check`, pytest. Contrat d'API. Navigateur : Node 26 exigé, ESLint, Prettier, Vitest, puis construction (`tsc -b && vite build`). La dernière ligne dit « Tout est vert ». Le script n'installe rien. | Une seule définition de « vert ». Il échoue tant que Node 26 n'est pas installé : il ne fait pas semblant. | validé le 2026-11-22 |
| T14 | 2026-11-22 | Node 26 : `engines` à `>=26 <27` dans `package.json`, et `.nvmrc` à `26`, lu par la CI. Sur la machine, Node 24.18 vient du paquet winget `OpenJS.NodeJS.24` ; la LTS 26.13.1 s'installe avec `winget install OpenJS.NodeJS.LTS`, à lancer par le porteur. | Version fixée par l'ADR 0001. Installer un logiciel sur le poste revient au porteur. | validé le 2026-11-22 |
| T15 | 2026-11-22 | CI GitHub Actions sur `ubuntu-24.04` : PostgreSQL 18 installé par apt (dépôt PGDG) plutôt que par un conteneur de service, pour suivre « pas de Docker » ; uv installe Python 3.14 ; `actions/setup-node` installe Node 26 ; puis `bash scripts/verifier.sh`. Versions des actions vérifiées le 2026-11-22 : checkout v7, setup-node v7, setup-uv v10. | La CI lance le même script qu'en local. Si « pas de Docker » ne vise que le poste du porteur, le conteneur `postgres:18` serait plus simple et plus rapide. | validé le 2026-11-22 |
| T16 | 2026-11-22 | Fins de ligne LF partout (`.gitattributes` : `* text=auto eol=lf`) ; scripts PowerShell sans caractère accentué. | bash refuse les `.sh` en CRLF. PowerShell 5.1 lit en ANSI un fichier sans BOM. La comparaison du contrat d'API ne dépend pas de la machine. | validé le 2026-11-22 |
| T17 | 2026-11-22 | Git : `git init -b main` ; branches `tache/<id>-<mots-cles>` ; commits `type(portée): résumé` en français (`docs/git.md`) ; aucun commit sans demande du porteur. | Gabarit de la méthode. | validé le 2026-11-22 |
| T18 | 2026-11-22 | Les migrations générées par Django sont exclues de ruff (lint et format). | C'est Django qui les écrit, et une migration appliquée ne se modifie plus. | à valider |
| T19 | 2026-11-22 | Conventions du navigateur : les textes affichés sont écrits en français dans le code, sans outil de traduction ; les composants React sont en `PascalCase.tsx`, sauf ceux de shadcn/ui, qui gardent leur nom. Le `tsconfig.json` racine déclare aussi l'alias `@/`, que la CLI de shadcn y lit. | Une seule langue en V1, et aucune dépendance en plus. Ce sont les conventions de Vite et de shadcn. | à valider |
| T20 | 2026-11-22 | `.claude/launch.json` décrit deux configurations, « serveur » (`runserver` sur le port 8000) et « navigateur » (`npm run dev` sur le port 5173). Elles servent au panneau de prévisualisation de l'application Claude. Le fichier est commité. | Il permet de lancer et de regarder l'application, y compris en largeur de téléphone, sans rien retaper. | à valider |
