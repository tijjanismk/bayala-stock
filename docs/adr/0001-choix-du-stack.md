# ADR 0001 — Choix du stack

Statut : proposé le 2026-11-22 | accepté le 2026-11-22

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

Historique de la proposition : une première version recommandait des
pages rendues côté serveur avec htmx (option A). Le porteur a choisi
React le 2026-11-22. La présente version propose donc l'option B. A
reste ci-dessous comme contre-argument conservé.

## Contexte

Bayala Stock est un outil interne web pour un grossiste de Bamako
([cadrage](../cadrage.md)). Il compte 5 à 10 magasins et 10 à 15 dépôts,
avec un portable par site et un chef qui voit tout. Il traite 300 à 500
commandes par jour et une vingtaine de postes connectés en même temps
(H1, H16, H19). Il tourne sur un serveur central, un VPS de préférence,
sinon un serveur local exposé par tunnel (H20).

Exigences qui pèsent sur le choix :
- un droit par geste, regroupés en groupes, limités aux sites de
  l'utilisateur (H17) ;
- des quantités décimales exactes (H15) ;
- un stock qui ne descend jamais sous zéro, même quand deux livraisons
  sont validées au même instant (H7) ;
- aucune suppression (H24) ;
- l'import et l'export Excel, et l'impression ;
- une saisie rapide (une commande de 10 lignes en moins de 2 minutes).

Terrain et machine, relevés le 2026-11-22 :
- **Postes des sites** : des portables Windows qui n'ont besoin que d'un
  navigateur. Il n'y a ni installeur ni exécutable à signer, donc Smart
  App Control et SmartScreen n'interviennent pas.
- **Connexion** : Internet et courant coupent par moments à Bamako.
  L'application doit se charger une fois ; ensuite, seules les données
  circulent.
- **Machine du porteur** : Windows 11, Python 3.14.7, uv 0.13.0, Docker
  29.7.2, PostgreSQL 18 installé (`psql` hors du PATH), Node 24.18 (il
  faudra installer Node 26), Rust 1.97, git 2.55, gh.
- **Ce que le porteur exploite déjà** :
  - Sugu (Django 6.1, PostgreSQL 18, Docker, Caddy, VPS) ;
  - Gescom (React, Vite, TypeScript, shadcn/ui, Tailwind, avec Tauri et
    Rust).
- **Modèle d'interface envoyé** : TailPanel (tailpanel.dashboardpack.com),
  vu le 2026-11-22. C'est une application React (Vite, React, Tailwind) :
  barre latérale, cartes de chiffres, tableaux, graphiques. Sa licence
  n'a pas été trouvée.

## Options

| | A. Django + gabarits serveur + htmx | B. Django (API) + React | C. Rust (Axum) + React |
|---|---|---|---|
| Composition | Django 6.1, PostgreSQL 18, gabarits rendus côté serveur, htmx 2, Tailwind 4 | Django 6.1 + django-ninja (API JSON), PostgreSQL 18, React 19 + Vite + TypeScript + Tailwind 4 + shadcn/ui | Axum 0.8 + sqlx 0.9, PostgreSQL 18, la même interface React |
| Apprentissage | nul : c'est la pile de Sugu | faible : Django par Sugu, React, shadcn/ui et Tailwind par Gescom ; django-ninja est nouveau | moyen : Rust connu (Gescom), pas en serveur web ; il faut écrire l'authentification, les droits, les migrations et l'administration |
| Exploitation | un conteneur applicatif, PostgreSQL et Caddy | la même chose, plus une étape Node à la construction (aucun Node en production) | un binaire Linux léger, mais toute la plomberie est maison |
| Maturité, support | Django depuis 2005 ; 6.2 LTS jusqu'en avril 2030 | même socle ; React depuis 2013 ; l'écosystème npm bouge vite | Rust stable ; Axum encore en 0.x, son API peut changer |
| Agent de code | excellent ; une seule langue | bon : deux langages, mais des types générés depuis l'API ; deux suites de tests rapides | correct ; compilation lente, tests plus longs |
| Plus gros risque | des écrans de saisie rapide laborieux | la logique qui glisse côté navigateur ; la dérive des paquets npm sur des années | le temps passé sur la plomberie plutôt que sur le métier |

Options écartées sans tableau :
- **Tauri + SQLite par poste, comme Gescom** : une base par site oblige à
  synchroniser 15 à 25 bases, ce que le cadrage exclut.
- **SQLite sur le serveur** : une vingtaine de postes écrivent en même
  temps ; SQLite reste réservé au monoposte et aux tests.
- **Next.js de bout en bout** : un serveur Node en production, et une
  logique métier en TypeScript que le porteur n'a jamais exploitée côté
  serveur.
- **Django REST Framework au lieu de django-ninja** : plus ancien, mais
  il faut un second paquet (drf-spectacular) pour décrire l'API, et ce
  paquet ne déclare pas encore Django 6.1.

## Décision

On retient l'option B :
- **Côté serveur** : Django 6.1 et django-ninja sur PostgreSQL 18. Le
  serveur est le seul à valider, à appliquer les droits et à écrire le
  stock.
- **Côté navigateur** : une application React 19 en TypeScript,
  construite par Vite. Elle parle à l'API sur le même domaine, et son
  allure suit TailPanel.

| Brique | Version retenue | Fin de support | Relais prévu |
|---|---|---|---|
| Python | 3.14 (3.14.10) | 2030-10-31 | 3.15 (sortie le 2026-10-09, trop récente) |
| Django | 6.1 (6.1.3) | décembre 2027 (voir l'exception ci-dessous) | 6.2 LTS, prévue en avril 2027 et supportée jusqu'en avril 2030 ; migration entre mai et septembre 2027 |
| django-ninja | 1.7 (1.7.2), avec pydantic 2 | — | 1.8 (sortie le 2026-11-08, trop récente) |
| PostgreSQL | 18 (18.7) | 2030-11-14 | 19 (sortie le 2026-11-19, trop récente) |
| Node (construction et outils seulement) | 26 LTS (26.13) | 2029-04-30 | 24 LTS écartée : support jusqu'en avril 2028, soit 17 mois |
| React | 19 (19.3) | pas de calendrier publié | — |
| TypeScript | 5.9 (5.9.3) | pas de calendrier publié | 6.0 puis 7, quand openapi-typescript et les outils de lint les accepteront (aujourd'hui : TypeScript 5 seulement) |
| Vite | 8 | — | — |
| Tailwind CSS | 4.3, par `@tailwindcss/vite` | — | — |
| Composants | shadcn/ui (copiés dans le dépôt, comme Gescom), sauf si la source de TailPanel est disponible avec une licence suffisante (H31) | — | — |
| Routage, données | React Router 8, TanStack Query 5 | — | — |
| Contrat d'API | schéma OpenAPI produit par django-ninja ; types TypeScript générés par openapi-typescript 7, appels par openapi-fetch | — | — |
| Tests | pytest 9.2 + pytest-django 4.14 ; Vitest 5 + Testing Library | — | — |
| Qualité | ruff 0.17 côté serveur ; outil de lint du navigateur choisi en phase 2 | — | — |
| Service | gunicorn 26.2.0 derrière Caddy 2.11.9 | — | gunicorn 27.0 (sortie le 2026-11-10, trop récente) |
| Paquets | uv 0.13.0 (Python), npm (navigateur) | — | — |

Les versions exactes sont figées en phase 2 dans `uv.lock` et
`package-lock.json`. On prend une mineure publiée depuis plus d'un mois.

**Exception à la règle des dix-huit mois.** Aucune version de Django ne
la remplit aujourd'hui : 6.1 s'arrête dans 13 mois, 5.2 LTS dans 17 mois.
On prend 6.1, qui n'a qu'une version d'écart avec 6.2 LTS. Passer à 6.2
devient une tâche datée du plan, à faire avant septembre 2027.

**Ce que la décision fixe** (le détail vient en phase 2) :
- **Un seul domaine** : Caddy sert les fichiers construits de
  l'application React et transmet `/api` et `/admin` à Django. Ni CORS,
  ni Node en production.
- **Authentification** : `django.contrib.auth`, avec des comptes créés
  par l'administrateur, sans inscription libre. Session par cookie
  protégée contre le CSRF, sans jetons JWT ; mots de passe en Argon2
  (argon2-cffi 25.1.0).
- **Droits** : les groupes et permissions de Django font les « groupes
  de droits » (H17). Le périmètre par site est vérifié en un seul endroit
  côté serveur. L'interface masque ce qui n'est pas permis, mais seul le
  serveur fait foi.
- **Contrat** : les types du navigateur sont générés depuis le schéma de
  l'API, jamais écrits à la main. `verifier` échoue si le schéma a changé
  sans que les types soient régénérés.
- **Quantités** : `NUMERIC` exact dans PostgreSQL (H15). Elles
  transitent en chaînes décimales dans le JSON, jamais en nombres
  flottants.
- **Stock jamais négatif** : contrôle dans la transaction, avec verrou de
  ligne PostgreSQL (H7).
- **Excel** : l'export est produit par le serveur (openpyxl 3.1.5),
  à partir de la même requête que l'écran ; l'import passe aussi par le
  serveur.
- **Impression** : la feuille de style d'impression du navigateur, sans
  outil PDF en V1.
- **Ce qui demandera chacun son ADR** : graphiques, formulaires
  (react-hook-form), tableaux (TanStack Table), Playwright, mode hors
  ligne.
- **Dépôt** : un seul, avec `backend/` et `frontend/`.
- **Déploiement** : une image construite en deux étapes (Node construit
  l'application, Caddy la sert), plus l'image Python et PostgreSQL. Le
  même compose sert sur un VPS ou derrière un tunnel ; ce choix et la
  sauvegarde auront leur propre ADR (H20, H28).

## Justification

1. Le porteur a choisi React (2026-11-22). Il le connaît par Gescom,
   avec la même chaîne (Vite, TypeScript, shadcn/ui, Tailwind), et
   connaît Django par Sugu.
2. Elle tourne sur ce qui existe : un VPS comme pour Sugu, ou un tunnel.
   Les postes n'ont besoin que d'un navigateur, et la production n'a pas
   de Node.
3. Les tests passent en moins d'une minute : pytest-django côté serveur,
   Vitest côté navigateur.
4. Elle a dix ans d'avenir : Django depuis 2005, React depuis 2013,
   PostgreSQL 18 jusqu'en 2030.
5. Il y a plus de pièces mobiles qu'avec A, et c'est accepté. Trois
   garde-fous :
   - un seul langage côté serveur ;
   - le serveur est le seul à valider ;
   - les types du navigateur sont générés depuis l'API.
6. Django fournit déjà l'essentiel du métier : groupes et permissions,
   transactions et verrous, `NUMERIC` exact, et une administration pour
   dépanner.
7. React rend naturelle la saisie rapide d'une commande de 10 lignes :
   ajout de ligne et recherche d'article au clavier, sans aller-retour
   au serveur.
8. Les composants de TailPanel sont réutilisables si sa licence le
   permet ; sinon, shadcn/ui, déjà connu, donne la même allure.

## Conséquences

Positives :
- La saisie est fluide : commandes, livraisons partielles et transferts
  se font sans recharger la page.
- Le porteur retrouve ses habitudes de Gescom pour l'interface et de
  Sugu pour le serveur et le déploiement.
- Les droits, les sessions, les mots de passe et les migrations sont
  fournis et éprouvés.
- Le contrat d'API est typé de bout en bout.
- Rien à installer sur les sites.

Négatives :
- Il y a deux langages, deux suites de tests et deux gestionnaires de
  paquets. La dérive des paquets npm demande une mise à jour régulière.
- La tentation de mettre de la logique métier dans le navigateur ;
  CONTEXT.md l'interdira.
- Il faudra passer à Django 6.2 LTS en 2027 : une tâche obligatoire,
  datée.
- Le premier chargement est plus lourd qu'avec des pages serveur ;
  ensuite, l'application reste en cache.
- Il n'y a pas de mode hors ligne en V1 (H21). React n'y ferme pas la
  porte, mais la synchronisation coûterait très cher.
- Si le serveur tombe, tous les sites s'arrêtent. La sauvegarde et la
  restauration doivent être jouées avant la mise en service.
- django-ninja repose sur un mainteneur principal.
- openpyxl évolue lentement : sa dernière version date de juin 2024.

## Contre-argument conservé

L'option A : des pages rendues par Django avec htmx, la pile exacte de
Sugu. Un seul langage, une seule suite de tests, aucune API ni chaîne
Node à tenir pendant des années par une seule personne. Pour des
formulaires et des tableaux, htmx suffit.

Elle n'a pas gagné parce que le porteur veut React. React tient mieux la
saisie rapide qui fait le quotidien du produit, et il réutilise le
savoir-faire de Gescom.

## Conditions de reconsidération

- La logique métier se retrouve dupliquée dans le navigateur malgré la
  règle, ou les types divergent. On resserre, ou on revient vers A par
  un ADR.
- Le mode hors ligne devient exigé (H21 infirmée) : la décision se
  rouvre entièrement.
- Plusieurs grossistes doivent partager une même installation (H25
  infirmée).
- Django 6.2 LTS n'est pas sortie en juillet 2027, ou sa migration
  échoue.
- django-ninja n'est plus maintenu (aucune version depuis douze mois) :
  on migre vers Django REST Framework.
- Une charge dix fois plus forte que prévue (5 000 commandes par jour)
  se révèle lente à la mesure.

## Sources vérifiées le 2026-11-22

- endoflife.date : Python, Django, PostgreSQL, Node.js, React.
- djangoproject.com/download : calendrier 6.2 LTS (prévision) et
  politique de versions à partir de 2028.
- Compatibilité Python et Django : FAQ d'installation de Django 6.1.
- PyPI : django, django-ninja (Django 6.1 déclaré dès 1.7), pydantic,
  djangorestframework, drf-spectacular (Django 6.1 non déclaré),
  psycopg, gunicorn, openpyxl, pytest, pytest-django, argon2-cffi, ruff.
- npm : react, react-dom, vite, @vitejs/plugin-react, typescript (et les
  plages de TypeScript acceptées par openapi-typescript et
  typescript-eslint), @tailwindcss/vite, react-router,
  @tanstack/react-query, vitest, @testing-library/react,
  openapi-typescript, openapi-fetch, shadcn.
- GitHub : Caddy.
- crates.io : axum, sqlx.

Non vérifié : la licence de TailPanel (aucun dépôt public ni page de
licence trouvés). La date de sortie de Django 6.2 est une prévision.
