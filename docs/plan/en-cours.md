# En cours — 2026-11-27
Tâche : orchestration en sessions enfants (cette conversation est le parent) ; écrans en parallèle ; A-11 attend l'accord du porteur sur son plan, E-1b son lancement   Branche : main
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-7, E-0, E-1, E-6, et les parties 1 d'E-2 et d'E-8. ADR libre suivant : 0014.
Vérifié : verifier vert sur main avec E-2, E-6 et E-8 réunies, 1232 tests du serveur, 265 du navigateur (2026-11-27, 12 h 20).
E-2 (`claude/eager-wilbur-23af21`, T236 à T242) : reste les routes et le chargement de `/articles/:id` et `/clients/:id`, après les deux GET d'A-11 ; d'ici là ces liens mènent à « Introuvable ».
E-8 (`claude/nervous-banach-27cf03`, T250 à T256) : reste l'export Excel, les cartes, l'unité, l'ordre récent d'abord (A-11) ; poser `MouvementsArticle` dans la fiche d'E-2 ; les 30 secondes (E-1b).
A-11 (API pour les écrans, `claude/hopeful-robinson-3282a5`, T258 à T264) : seule session enfant à lancer pytest, base `bayala_stock_a11` ; la prévenir avant un verifier sur main.
E-1b (connexion, menu selon les droits, T265 à T271) : carte proposée ; elle reprend le critère du menu d'E-6 (T244) et ajoute le jeton CSRF au client.
Suite : A-11 ; parties 2 d'E-2 et d'E-8 (elles fusionnent `main` dans leur branche d'abord) ; puis E-3, E-7, E-9, E-10 ; puis E-4 et E-5.
Routes : une ligne par écran dans la liste `ECRANS` d'`App.tsx` ; une entrée du menu sans ligne mène à « À venir ».
À harmoniser : deux jeux d'aides pour les refus et les formulaires (`pages/saisie.ts` d'E-6, `pages/referentiels/` d'E-2), et celles de `src/stock/` ; voir `docs/revues/2026-11-27-ecrans-*.md`.
Les enfants des écrans ne lancent que les contrôles du navigateur ; le parent lance verifier à chaque fusion (T257, à valider : écart à la règle 4).
À faire, pas commencé : réunir les copies de A-7 dans `rapports/` ; ménage des sessions, worktrees, branches et bases d'A-6, des maquettes, d'E-1 et d'E-6 ; `_a6_mesure` gardée.
Poste : serveurs 8000, 5173, maquettes 4173 ; `bayala_stock` sans compte (`createsuperuser`, `initialiser_groupes`, par le porteur) : aucun écran vu avec de vraies données.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako. Fragile : le test des dix lignes d'`Entree.test.tsx` a dépassé une fois ses 5 s sous charge.
À ne pas refaire : deux pytest en même temps ; lancer une session avant d'avoir poussé main ; `npm ci` avec le serveur 5173 lancé ; pousser `en-cours.md` sans mesurer sa taille.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; ninja écrase deux schémas de même nom ; `RefusMetier` n'écrit pas `champs` ; un test de la coque qui ouvre un écran reçoit un 404 hors de la sonde.
API : `**dater(…)`, `lire_cle(request)` ; dates à la microseconde (T204) : l'écran renvoie la chaîne reçue. Écrans : `docs/interface.md`, `docs/maquettes/`.
Décisions du porteur, 2026-11-27 : E-1 « Fusionner, corriger ensuite » ; clé d'E-6 « Figer la saisie » ; corrections « Oui, qu'elles commitent » ; fusion « Oui, les trois ».
À trancher : E-1 (`radix-ui`, T232) ; E-2 (téléphone dans l'adresse, doublon de client après coupure) ; E-6 (T248, T249, « 1.000 ») ; E-8 (`@page` A4) ; Excel d'A-6 ; T257. Suite : `journal.md`.
