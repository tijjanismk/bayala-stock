# En cours — 2026-11-23
Tâche : S-1 — dépôt distant et premier passage de la CI (finie ; S-0 aussi)        Branche : main (dernier commit : voir git log)
Fait : dépôt privé `tijjanismk/bayala-stock` (`gh repo view` : PRIVATE) ; `main` poussé ; CI « verifier » verte sur `main` (7596160) en 88 s : https://github.com/tijjanismk/bayala-stock/actions/runs/45088188921 ; essai rouge (test pytest qui échoue exprès) refusé par la CI à « serveur : tests », branche d'essai supprimée ; T35 noté.
Écart à S-0 : la CI n'est pas passée au premier envoi. `setup-uv@v10` était introuvable, puis l'image ubuntu-24.04 n'avait aucune grappe PostgreSQL 18 ; deux correctifs de `ci.yml` (ca029f2, 7596160).
Protection de `main` : refusée par GitHub (403 : forfait Free, dépôt privé) ; la règle reste écrite dans `docs/git.md`, tenue par discipline.
Vérifié : `verifier.ps1` « Tout est vert » en local avant chaque envoi de `main` et de `tache/s1-depot-distant` ; CI verte sur la branche (64 s), puis sur `main` (88 s).
Reste : S-2 dans une conversation neuve (skill `tache`).
Bloqué : rien.
À ne pas refaire : créer un modèle ou une migration hors de la tâche prévue ; réécrire un ADR accepté (un nouvel ADR le complète) ; écrire `Solde` depuis Python (ADR 0004) ; bloquer TRUNCATE par déclencheur (ADR 0003) ; faire lire les livraisons au déclencheur « commande figée » (ADR 0008) ; nommer une application `mcp` (T29) ; ajouter une ligne à `CONTEXT.md` sans en retirer une ; lancer Docker ; éditer à la main `openapi.json` ou `schema.d.ts` ; écrire une étiquette courte `vX` pour `astral-sh/setup-uv` (seules les versions complètes existent) ; supposer que l'image du runner crée la grappe PostgreSQL ; passer à `gh run list --commit` un SHA abrégé (il veut le SHA complet) ; changer de branche dans le dossier partagé (worktree voisin).
Décisions de la session (porteur, 2026-11-23) :
- dépôt `tijjanismk/bayala-stock`, privé, créé par l'assistant avec `gh` ;
- `astral-sh/setup-uv` épinglé sur v10.4.0 ; la CI crée la grappe PostgreSQL 18 si elle manque ;
- correctifs de CI et passation de S-1 fusionnés sans revue en conversation vierge (diffs courts, prouvés par la CI) ;
- T35 validé.
Hypothèses à confirmer : H1 à H31 du cadrage, sauf H6 et H14.
Décisions à prendre : points ouverts de la critique (`docs/revues/2026-11-22-architecture-phase3.md` : retour à l'expéditeur, rôle de l'administrateur, durée de session et essais de connexion avant S-5, découpage de E-1, M-10, M-11, I-1) ; niveau d'accessibilité (E-1) ; Docker en production (D-1) ; client IA du MCP (H41).
