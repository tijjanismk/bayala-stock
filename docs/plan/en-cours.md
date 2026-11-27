# En cours — 2026-11-27
Tâche : orchestration en sessions enfants (cette conversation est le parent) ; écrans en parallèle, trois à la fois : E-2, E-6, E-8   Branche : main (voir git log)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-7, E-0, E-1 (fusionnée avec réserves, corrections en cours sur sa branche). ADR libre suivant : 0014.
Vérifié : verifier vert sur main avec A-6 et E-1 (94df294), 1232 tests du serveur, 99 du navigateur (2026-11-27, 10 h 50) ; depuis, des documents seulement.
E-1 (worktree `.claude/worktrees/musing-darwin-47aeaa`) : corrige les neuf points de `docs/revues/2026-11-27-ecrans-e1.md` ; second commit à relire et fusionner ; T233 à T235.
Sessions proposées au porteur (cartes, Opus 5.5, un worktree chacune) : E-2 (T236 à T242), E-6 (T243 à T249), E-8 (T250 à T256) ; chacune présente son plan avant de coder.
Ordre ensuite : E-1b après les corrections d'E-1 (même fichier, `Coque.tsx`) ; puis E-3, E-7, E-9, E-10 ; puis E-4 et E-5, qui s'enchaînent après E-3.
Les enfants des écrans ne lancent que les contrôles du navigateur (lint, format, tsc, vitest, build) ; le parent lance verifier à chaque fusion (T257, à valider : écart à la règle 4).
À faire, pas commencé : réunir les copies de A-7 dans `rapports/` (un commit à part) ; ménage des sessions, worktrees, branches d'A-6 et des maquettes.
Bases : `bayala_stock_e0`, `_a6`, `_e1` à supprimer ; `_a6_mesure` gardée (deux routes non mesurées) ; `bayala_stock` sans compte : `createsuperuser`, `initialiser_groupes`, par le porteur.
Poste : serveurs de développement 8000, 5173, maquettes 4173. Bloqué : pas d'écran de connexion avant E-1b ; un écran ne se voit avec des données qu'après une connexion par `/admin/`.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille.
À ne pas refaire : deux pytest en même temps sur le poste ; lancer une session avant d'avoir poussé main ; `npm ci` avec le serveur 5173 lancé (il verrouille un fichier).
À ne pas refaire : verifier sans `uv sync` ou `npm ci` après un changement de verrou ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; ninja écrase sans erreur deux schémas de même nom ; chaque écran ajoute sa ligne dans `App.tsx`, conflit à prévoir aux fusions.
API : `**dater(…)`, `lire_cle(request)` ; dates à la microseconde (T204) : l'écran renvoie la chaîne reçue. Écrans : `docs/interface.md`, `docs/maquettes/`.
Décisions de la session :
- E-1 : « Fusionner, corriger ensuite » ; écrans : « Trois : E-2, E-6, E-8 » ; A-6 fusionnée (« Oui, fusionne A-6 ») — porteur, 2026-11-27 ;
- à trancher : E-1 (`radix-ui` à 77 paquets, T232, captures, fil d'Ariane) ; seuil de l'Excel de A-6 ; rejeu avant le contrôle du site ; journal par liste d'interdits ; T195 à T201, T223, T257 ; S-6.
Relectures : `docs/revues/` ; consignes : `docs/plan/consignes.md` ; historique et hypothèses à confirmer : `docs/plan/journal.md`.
