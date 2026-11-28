# En cours — 2026-11-28
Tâche : orchestration en sessions enfants ; le porteur veut finir les écrans cette nuit (« on doit finir les écrans ce soir »)   Branche : main (fusion d'E-10 et la passation, non poussés)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-7, A-11, A-12, E-0 à E-4, E-1b, E-6 à E-10. ADR libre : 0015. T libres : T295, T296, T299, T313, T314, T323, T324, T329 à T334, puis T340.
Vérifié le 2026-11-28 vers 4 h 50 : « Tout est vert » sur 436de20 (1268 tests du serveur, 553 du navigateur), un verifier par fusion. Rien n'est poussé : le porteur ne l'a pas demandé.
Fusionnées le 28, relues (`docs/revues/2026-11-28-*.md`) : E-1b, E-8 p2, A-12, E-2 p2, E-3, E-7, E-9, E-4 (bcbb0a2, T315 à T322), E-10 (436de20, `claude/cool-edison-dbc97e`, T325 à T328).
À ouvrir après E-10 et E-5 : H2 infirmée (commande servie dans le magasin et ses dépôts, choix proposé à l'article, une ligne sur plusieurs sites), ADR 0015 d'abord ; quantité vide (T298).
`docs/hypotheses.md` : 132 lignes sur 150 après la validation en bloc de T293, T294, T297, T300 à T312 (« Oui, valide-les ») ; à surveiller à chaque fusion. Demandé, sans réponse : pousser main.
Reste un écran : E-5 (retours), carte proposée, pas démarrée (T335 à T339) ; le porteur peut y renoncer cette nuit, les retours étant repris avec les dépôts (H2 infirmée).
Sessions neuves : cartes démarrées par le porteur, depuis le main local, base contrôlée dans le brief (84874ce) ; Opus 5.5, effort moyen ; relecture par sous-agent avant fusion.
Essai contre le vrai serveur : la connexion rendait 403 (relais de Vite, corrigé a589dc9, T293) ; rejouée avec un faux compte : 401, comme attendu. Connexion réelle par le porteur : non confirmée.
Reste après E-1b : chronométrages d'E-3 et d'E-8, session expirée en cours d'usage (401 sans lien), déconnexion sans jeton CSRF, brancher les écrans sur le site courant.
À harmoniser : aides en double (`pages/referentiels/saisie.ts` d'E-2, `pages/saisie.ts` d'E-6, `src/stock/`) ; réglage par défaut du `QueryClient` de `main.tsx` (relecture au focus, 3 relances).
Les enfants des écrans ne lancent que les contrôles du navigateur, le parent lance verifier à chaque fusion (T257) ; délais des tests élargis (T289). Les deux à valider.
À faire, pas commencé : réunir les copies de A-7 dans `rapports/` ; ménage des sessions, worktrees, branches et bases finies (A-6, A-11, maquettes, E-1 à E-3, E-6, E-8) ; `_a6_mesure` gardée.
Poste : serveurs de développement allumés par le parent (8000, 5173) ; compte de `bayala_stock` et `initialiser_groupes` : commandes données au porteur, résultat non confirmé.
Bloqué : rien. Le test sensible à l'heure de `test_stock_service.py` est corrigé par A-12 ; `test_transferts.py` de 0 h 00 à 0 h 10 reste à voir.
À ne pas refaire : deux pytest ensemble ; lancer une session avant d'avoir poussé main ; `npm ci` serveur 5173 lancé ; pousser `en-cours.md` sans le mesurer ; relayer un accord de commit.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; ninja écrase deux schémas de même nom ; `RefusMetier` n'écrit pas `champs` ; trois sessions au plus ; depuis la racine : `uv run --directory backend`.
À trancher : les « À trancher » des six notes du 28 (quantité vide d'E-3, export muet d'E-8, T264) ; T293, T294, T297 ; E-1 (T232) ; E-6 (T248, T249) ; A-11 (T262) ; T257, T289.
Décisions de la session : ADR 0014 validé par le porteur ; « Oui, fusionne » (E-1b, E-8 p2) ; « /orchestrer tous les écrans, les restes » ; T293 choisi par le parent, à valider. Voir `journal.md`.
