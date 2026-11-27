# En cours — 2026-11-27
Tâche : orchestration en sessions enfants (cette conversation est le parent) ; écrans restants en parallèle, trois sessions neuves à la fois   Branche : main
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-7, A-11, E-0, E-1, E-6, et les parties 1 d'E-2 et d'E-8. ADR libre suivant : 0014. T libre suivant : T289.
Vérifié : verifier vert sur main avec A-11, 1264 tests du serveur, 265 du navigateur (2026-11-27, 13 h 10).
En cours, Opus 5.5, un worktree chacune : E-1b (connexion, menu, CSRF ; T265 à T271), E-3 (saisie de commande ; T275 à T281), E-7 (transferts ; T282 à T288).
E-2 partie 2 (`claude/eager-wilbur-23af21`) : routes et chargement de `/articles/:id` et `/clients/:id` avec les GET d'A-11 ; pose `MouvementsArticle` d'E-8 dans sa fiche.
E-8 partie 2 (`claude/nervous-banach-27cf03`, T272 à T274) : export Excel, cartes, unité, « pour ou depuis », ordre récent d'abord ; dédoublonner la fiche dans l'écran (porteur).
Ensuite : E-9 puis E-10 (rapports, même façon de faire, l'une après l'autre) ; E-4 et E-5 après E-3 ; les 30 secondes d'E-8 et les chronométrages après E-1b.
Qui écrit quoi : E-3 seule modifie les aides de saisie d'E-6 (`pages/saisie.ts`, `useLignes`, `useGeste`, `components/Saisie.tsx`) ; E-1b seule `coque/` et `api/client.ts`.
Routes : une ligne par écran dans la liste `ECRANS` d'`App.tsx`, conflit certain à chaque fusion ; une entrée du menu sans ligne mène à « À venir ».
À harmoniser : aides des refus et des formulaires en double (`pages/saisie.ts` d'E-6, `pages/referentiels/` d'E-2) et celles de `src/stock/` ; voir `docs/revues/2026-11-27-*.md`.
Les enfants des écrans ne lancent que les contrôles du navigateur ; le parent lance verifier à chaque fusion (T257, à valider : écart à la règle 4).
À faire, pas commencé : réunir les copies de A-7 dans `rapports/` ; ménage des sessions, worktrees, branches et bases d'A-6, A-11, des maquettes, d'E-1 et d'E-6 ; `_a6_mesure` gardée.
Poste : serveurs 8000, 5173, maquettes 4173 ; `bayala_stock` sans compte (`createsuperuser`, `initialiser_groupes`, par le porteur) : aucun écran vu avec de vraies données.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako. Fragile : des tests du navigateur dépassent leur délai quand le poste est chargé (dix lignes d'E-6, suite d'E-8).
À ne pas refaire : deux pytest en même temps ; lancer une session avant d'avoir poussé main ; `npm ci` avec le serveur 5173 lancé ; pousser `en-cours.md` sans mesurer sa taille.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; ninja écrase deux schémas de même nom ; `RefusMetier` n'écrit pas `champs` ; le faux réseau de la coque rend 404 hors de la sonde.
API : `**dater(…)`, `lire_cle(request)` ; dates à la microseconde (T204) : l'écran renvoie la chaîne reçue. Écrans : `docs/interface.md`, `docs/maquettes/`.
Décisions du porteur, 2026-11-27 : clé d'E-6 « Figer la saisie » ; A-11 « Corriger puis fusionner » ; fiche « Dédoublonner dans l'écran » ; écrans restants par vagues de trois.
À trancher : E-1 (`radix-ui`, T232) ; E-2 (téléphone dans l'adresse, doublon de client) ; E-6 (T248, T249) ; E-8 (`@page` A4) ; A-11 (`a_zero`, `envois`, T262) ; Excel d'A-6 ; T257. Voir `journal.md`.
