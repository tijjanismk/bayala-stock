# Plan de tâches

Une ligne par tâche ; chacune tient en une session (une demi-journée au
plus). Préfixes : S socle, M métier, E écrans, A API, I import des
données existantes, D déploiement et pilote. États : à faire, en cours,
fait. Ordre : socle, métier testé sans interface, écrans, import,
déploiement, pilote. Une tâche dont on ne sait pas écrire les critères
d'acceptation est mal découpée : on la redécoupe, on ne la commence pas.

Le reste du plan s'écrit en phase 3.

| Id | Titre | Description | Critères d'acceptation | État |
|---|---|---|---|---|
| S-0 | Fondations du dépôt | Squelette de la phase 2 : `backend/` (Django sans métier, sonde `/api/sante`, `comptes.Utilisateur`), `frontend/` (React, page de départ, client d'API typé, shadcn/ui préparé), documents de pilotage, scripts de vérification, CI, deux tests de chaque côté. | `scripts/verifier.ps1` et `scripts/verifier.sh` finissent par « Tout est vert » ; la CI exécute le même script et passe au premier envoi ; `README.md` suffit pour installer en dix minutes. | en cours |
