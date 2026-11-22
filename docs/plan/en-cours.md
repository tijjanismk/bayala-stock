# En cours — 2026-11-22
Tâche : S-0 — Fondations du dépôt (phase 2)        Branche : main (dernier commit : voir git log)
Fait :
- `backend/` : Django 6.1, ninja 1.7, sonde `/api/sante`, `comptes.Utilisateur`, Argon2 ;
- `frontend/` : React 19, Vite 8, Tailwind 4, TS 5.9, shadcn/ui préparé, client d'API typé ;
- `verifier.ps1` et `.sh`, CI, `git init`.
Vérifié : `verifier.ps1` et `verifier.sh` disent « Tout est vert » avec Node 26.13.1 ; `npm ci` passe ; chaîne navigateur → Vite → Django → base vue à 375 px.
Reste : premier passage de la CI (aucun dépôt distant) ; phase 3 (schéma des données, plan de tâches).
Bloqué : rien.
À ne pas refaire : lancer Docker ; éditer à la main `src/api/openapi.json` ou `schema.d.ts` (`npm run api`) ; changer `AUTH_USER_MODEL` ; conclure que le proxy de Vite est cassé quand Django n'a pas fini de démarrer.
Décisions de la session :
- Pas de Docker : PostgreSQL 18 en service local, CI par apt — décision du porteur, 2026-11-22.
- T1 à T17 (`docs/hypotheses.md`) — proposés par l'assistant, acceptés par le porteur le 2026-11-22.
- Interface responsive, utilisable sur téléphone, à l'allure de TailPanel — décision du porteur, 2026-11-22.
Hypothèses de l'assistant, à valider : T18 (migrations hors ruff), T19 (conventions du navigateur), T20 (`.claude/launch.json`).
Décisions à prendre :
- quand faire la coque à l'allure de TailPanel (proposé : première tâche E) et quel niveau d'accessibilité viser (skill `lisibilite`) ;
- « pas de Docker » vaut-il aussi pour la production ? Si oui, l'ADR de déploiement remplace la partie « images » de l'ADR 0001 ;
- dépôt distant GitHub, privé ; passage à Django 6.2 LTS avant septembre 2027 (tâche datée en phase 3).
