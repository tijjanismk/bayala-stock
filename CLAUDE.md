# Bayala Stock — consignes permanentes pour l'assistant

Outil interne web qui suit la marchandise d'un grossiste de Bamako. Serveur
Django 6.1 + django-ninja 1.7 sur PostgreSQL 18 (`backend/`) ; navigateur
React 19 + TypeScript 5.9 + Vite 8 + Tailwind 4 + shadcn/ui (`frontend/`) ;
ADR 0001. Pas de Docker. Tout en français ; identifiants de code sans accents.

## Début de session, dans l'ordre

1. `CONTEXT.md` : règles, conventions, vocabulaire.
2. `docs/plan/en-cours.md` : où on en est, ce qui bloque, ce qu'il ne faut pas refaire.
3. La ligne de la tâche dans `docs/plan/taches.md`, sa section dans `docs/plan/consignes.md`.
4. Les ADR que l'index `docs/adr/README.md` désigne pour la tâche, et eux seuls.

## Règles communes : `~/.claude/skills/REGLES.md` (le lire s'il manque)

J'annonce en trois lignes et je fais ; je ne m'arrête avant d'agir que
pour un des quatre points de « Quand tu t'arrêtes ».

## Règles de travail

1. Le métier (périmètre, règles) est au porteur, la technique à moi. Un geste du
   point 3 des règles communes (dépendance du produit, table, données personnelles,
   déploiement) : il décide.
2. Un choix fait seul se note en une ligne (« je choisis X parce que Y ») en T<n>
   dans `docs/choix-techniques.md`, cité dans « Décisions de la session », et je
   continue ; la revue relit. Un choix accepté ne se redemande pas. Non écrit = n'existe pas.
3. Une tâche par conversation ; si elle déborde, on redécoupe dans le plan.
4. Les tests s'écrivent avec le code ; une étape est finie quand
   `scripts/verifier.ps1` (ou `.sh`) dit « Tout est vert ».
5. La règle métier vit dans `backend/metier/` (Python pur, testé sans base) ;
   le navigateur n'en a aucune : le serveur seul juge la saisie.
6. Chaque opération et chaque mouvement porte son site ; toute requête passe
   par le filtre central des sites autorisés de l'utilisateur.
7. Le stock se calcule à partir des mouvements ; rien de validé ne se modifie ni ne
   s'efface (sauf ADR 0020) ; quantités en décimal exact, jamais en flottant.
8. Toute décision structurante est un ADR (`docs/adr/0000-modele.md`),
   écrit avant la mise en œuvre, numéroté, jamais réécrit.
9. Rien de non demandé : ni dépendance, ni table, ni fonctionnalité, ni
   abstraction pour un cas futur.
10. Un geste du point 4 des règles communes : jamais sans demande ; je
    propose le message de commit. Deux échecs sur un même problème : on
    change de méthode, on l'écrit dans `en-cours.md`.

## Fin de session (« on arrête »)

1. Lancer `scripts/verifier.*` ; dire ce qui passe et ce qui ne passe pas.
2. Réécrire `docs/plan/en-cours.md` : 20 lignes de 200 caractères au plus ; le passé va au journal.
3. Mettre à jour l'état de la tâche dans `docs/plan/taches.md`.
4. Écrire l'ADR s'il y a eu une décision structurante.
5. Proposer le message de commit `type(portée): résumé`, sans commiter.

## Commandes (installer et lancer l'application : `README.md`)

```
racine>   scripts/verifier.ps1                 # ou bash scripts/verifier.sh : « Tout est vert »
backend>  uv run pytest tests/test_sante.py -q # un test ; navigateur : npx vitest run <fichier>
backend>  uv run python manage.py makemigrations <application>
frontend> npm run api                          # après un changement d'API : schéma et types
```
