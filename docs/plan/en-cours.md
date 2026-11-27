# En cours — 2026-11-27
Tâche : orchestration en sessions enfants (cette conversation est le parent) ; écrans en parallèle ; E-2, E-6, E-8 corrigent leur relecture, A-11 attend l'accord sur son plan   Branche : main
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-7, E-0, E-1 avec ses corrections de relecture. ADR libre suivant : 0014.
Vérifié : verifier vert sur main avec les corrections d'E-1, 1232 tests du serveur, 128 du navigateur (2026-11-27, 11 h 50).
Branches commitées, non fusionnées, relues « fusionnable avec réserves » (`docs/revues/2026-11-27-ecrans-*.md`), corrections envoyées aux sessions :
- E-2 partie 1 : `claude/eager-wilbur-23af21` (fca12ed), T236 à T242 ; les fiches `/articles/:id` et `/clients/:id` attendent les deux GET d'A-11.
- E-6 : `claude/trusting-shannon-0101c1` (597a589), T243 à T249 ; clé après une réponse non reçue : « Figer la saisie » (porteur), en cours.
- E-8 : `claude/nervous-banach-27cf03` (c747f07), T250 à T256 ; export Excel, cartes, unité, ordre récent d'abord attendent A-11 ; les 30 secondes attendent E-1b.
A-11 (API pour les écrans, `claude/hopeful-robinson-3282a5`, T258 à T264) : seule session enfant à lancer pytest, base `bayala_stock_a11` ; la prévenir avant un verifier sur main.
Ordre des fusions proposé : E-6 corrigée ; A-11 ; E-2 (partie 2 sur `main`, reprend les aides communes) ; E-8 (posée dans la fiche d'E-2). E-1b proposée (T265 à T271).
À harmoniser : deux jeux d'aides pour les refus et les formulaires (`pages/saisie.ts` d'E-6, `pages/referentiels/` d'E-2) ; les trois branches changent le bloc des routes d'`App.tsx`.
Les enfants des écrans ne lancent que les contrôles du navigateur ; le parent lance verifier à chaque fusion (T257, à valider : écart à la règle 4).
À faire, pas commencé : réunir les copies de A-7 dans `rapports/` ; ménage des sessions, worktrees, branches et bases d'A-6, des maquettes et d'E-1 ; `_a6_mesure` gardée.
Poste : serveurs 8000, 5173, maquettes 4173 ; `bayala_stock` sans compte (`createsuperuser`, `initialiser_groupes`, par le porteur) : aucun écran vu avec de vraies données.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille.
À ne pas refaire : deux pytest en même temps ; lancer une session avant d'avoir poussé main ; `npm ci` avec le serveur 5173 lancé ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; ninja écrase sans erreur deux schémas de même nom ; `RefusMetier` n'écrit pas `champs` (motif, référence, date arrivent sans champ).
API : `**dater(…)`, `lire_cle(request)` ; dates à la microseconde (T204) : l'écran renvoie la chaîne reçue. Écrans : `docs/interface.md`, `docs/maquettes/`.
Décisions de la session (porteur, 2026-11-27) : E-1 « Fusionner, corriger ensuite » puis « Oui, fusionne » ; écrans « Trois : E-2, E-6, E-8 » ; clé d'E-6 « Figer la saisie ».
À trancher : E-1 (`radix-ui`, T232, fil d'Ariane) ; E-2 (téléphone dans l'adresse, doublon de client après coupure, unité « pièce ») ; E-6 (T248, « 1.000 ») ; E-8 (`@page` A4, carte) ; Excel d'A-6 ; T257.
Relectures : `docs/revues/` ; consignes : `docs/plan/consignes.md` ; historique et hypothèses à confirmer : `docs/plan/journal.md`.
