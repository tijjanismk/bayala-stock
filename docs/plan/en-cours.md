# En cours — 2026-11-28
Tâche : passation après la nuit des écrans ; prochaine : M-14 (ADR 0015, commande servie dans le magasin et ses dépôts)   Branche : main (voir git log ; rien de la nuit n'est poussé)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-7, A-11, A-12, E-0 à E-4, E-1b, E-6 à E-10. ADR libre : 0015 (M-14). T libres : T295, T296, T299, T313, T314, T323, T324, T329 à T334.
Vérifié le 2026-11-28 à 4 h 45 : « Tout est vert » sur main (1268 tests du serveur, 553 du navigateur). Fusions relues (`docs/revues/2026-11-28-*.md`), un verifier chacune ; E-1b : vert avec E-8 p2.
Non vérifié, pour tous les écrans : vrai serveur avec un compte (seule la connexion a été rejouée, par un faux compte), chronométrages, Excel ouvert, impression, 320 px, clavier.
E-5 (retours) : arrêtée sur demande du porteur. `e-5-retours`, `claude/lucid-ellis-8f35a8`, base d40aa03 : écrans écrits, neuf fichiers non commités, verts selon elle, non relus ; T335 à T339.
Reste, dans l'ordre (`taches.md`) : M-14 (ADR 0015 et cadrage), M-15 (modèle), A-13 (serveur, API), E-12 (reprise d'E-3, d'E-4, et E-5) ; puis I-1 à I-4, D-1 à D-9. Rien avant l'ADR accepté.
H2 infirmée (porteur, le 28) : boutique et dépôts ont du stock ; au choix d'un article la saisie propose le site ; une ligne peut sortir de plusieurs sites, jamais d'un autre magasin.
À ouvrir aussi : quantité vide à la création d'une commande, côté serveur (décision du porteur ; T298 écrite mais non commitée dans le worktree d'E-3 : `hypotheses.md`, `taches.md`).
Essai contre le vrai serveur : la connexion rendait 403 par le relais de Vite, corrigé (a589dc9, T293). Connexion réelle et `initialiser_groupes` par le porteur : non confirmés.
À harmoniser : deux exports Excel (lien d'E-8, requête d'E-9) ; aides en double (`pages/referentiels/saisie.ts`, `pages/saisie.ts`, `src/stock/`) ; `QueryClient` de `main.tsx` ; `useGeste`.
Méthode de la nuit : cartes démarrées par le porteur depuis le main local, base contrôlée dans le brief ; plan et « commite » donnés par lui chez l'enfant ; relecture, puis un verifier par fusion.
À faire, pas commencé : ménage des worktrees, branches, sessions et bases (tout est fusionné sauf E-5 et les notes d'E-3) ; réunir les copies de A-7 dans `rapports/` ; `_a6_mesure` gardée.
Poste : serveurs de développement allumés par le parent (8000, 5173). Rien n'est poussé : tout le travail de la nuit n'existe que sur ce poste ; pousser attend la demande du porteur.
Bloqué : rien. `test_transferts.py` reste sensible à l'heure de 0 h 00 à 0 h 10 (non vu cette nuit) ; celui de `test_stock_service.py` est corrigé par A-12.
À ne pas refaire : deux pytest ensemble ; `start_session` sur un tour venu d'une session (refusé : carte) ; garder tout dans un conflit d'`hypotheses.md` (les lignes validées reviennent).
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; `hypotheses.md` à 144 sur 150 ; `cd` dans un worktree déplace le dossier de travail ; depuis la racine : `uv run --directory backend`.
Hypothèses à valider : T264 (A-12), T315 à T322 (E-4), T326 à T328 (E-10) et les plus anciennes ; T325, validée chez E-10, n'est pas encore passée dans `choix-techniques.md`.
Décisions à prendre : pousser main ; ordre du journal des mouvements ; données personnelles dans le journal d'audit ; impression des seules lignes chargées ; T318 contre T154 ; réservation (ADR 0015).
Décisions de la session (porteur, le 28) : « Oui, fusionne » ; ADR 0014 validé ; « Oui, valide-les » (seize choix) ; H2 infirmée ; M-14, M-15, A-13, E-12 ajoutées ; E-5 arrêtée. Voir `journal.md`.
