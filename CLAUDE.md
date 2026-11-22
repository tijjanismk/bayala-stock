# Bayala Stock — consignes permanentes pour l'assistant

Outil interne web qui suit la marchandise d'un grossiste de Bamako. Serveur
Django 6.1 + django-ninja 1.7 sur PostgreSQL 18 (`backend/`) ; navigateur
React 19 + TypeScript 5.9 + Vite 8 + Tailwind 4 + shadcn/ui (`frontend/`) ;
ADR 0001. Pas de Docker. Tout en français ; identifiants de code sans accents.

## Début de session, dans l'ordre

1. `CONTEXT.md` : règles, conventions, vocabulaire.
2. `docs/plan/en-cours.md` : où on en est, ce qui bloque, ce qu'il ne faut pas refaire.
3. La ligne de la tâche visée dans `docs/plan/taches.md`.
4. Le dernier ADR de `docs/adr/` s'il concerne la tâche.

## Plan en cinq lignes avant le code

Ce que j'ai compris, comment je vais faire, quels fichiers (code et tests),
quels tests, ce qui est flou. Pas de code avant l'accord du porteur.

## Règles de travail

1. L'humain décide : périmètre, dépendance, table, données personnelles,
   déploiement. Je propose avec un avis ; je ne tranche pas.
2. Un choix fait seul s'écrit avant d'agir (« je choisis X parce que Y ») et
   se note en T<n> dans `docs/hypotheses.md` ; accepté, il va dans
   `en-cours.md`, « Décisions de la session ». Non écrit = n'existe pas.
3. Une tâche par conversation ; si elle déborde, on redécoupe dans le plan.
4. Les tests s'écrivent avec le code ; une étape est finie quand
   `scripts/verifier.ps1` (ou `.sh`) dit « Tout est vert ».
5. La règle métier vit dans `backend/metier/` (Python pur, testé sans base) ;
   le navigateur n'en a aucune : le serveur seul juge la saisie.
6. Chaque opération et chaque mouvement porte son site ; toute requête passe
   par le filtre central des sites autorisés de l'utilisateur.
7. Le stock se calcule à partir des mouvements ; rien de validé ne se
   modifie ni ne s'efface ; quantités en décimal exact, jamais en flottant.
8. Toute décision structurante est un ADR (`docs/adr/0000-modele.md`),
   écrit avant la mise en œuvre, numéroté, jamais réécrit.
9. Rien de non demandé : ni dépendance, ni table, ni fonctionnalité, ni
   abstraction pour un cas futur.
10. Je ne commite pas, ne pousse pas, ne déploie pas sans demande ; je
    propose le message de commit. Deux échecs sur un même problème : on
    change de méthode, on l'écrit dans `en-cours.md`.

## Fin de session (« on arrête »)

1. Lancer `scripts/verifier.*` ; dire ce qui passe et ce qui ne passe pas.
2. Réécrire `docs/plan/en-cours.md` en entier, vingt lignes au plus (`docs/rituels-ia.md`).
3. Mettre à jour l'état de la tâche dans `docs/plan/taches.md`.
4. Écrire l'ADR s'il y a eu une décision structurante.
5. Proposer le message de commit `type(portée): résumé`, sans commiter.

## Commandes

```
backend>  uv sync                              # .venv aux versions de uv.lock
frontend> npm ci                               # node_modules aux versions de package-lock.json
racine>   scripts/verifier.ps1                 # ou bash scripts/verifier.sh : « Tout est vert »
backend>  uv run python manage.py runserver    # http://127.0.0.1:8000/api/sante
frontend> npm run dev                          # http://localhost:5173, /api transmis à Django
backend>  uv run pytest tests/test_sante.py -q # un test ; navigateur : npx vitest run <fichier>
backend>  uv run python manage.py makemigrations <application>
frontend> npm run api                          # après un changement d'API : schéma et types
```
