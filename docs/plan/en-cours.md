# En cours — 2026-11-29
Tâche : E-15 faite et commitée (a9707a7) ; A-16 et E-17 écrites   Branche : main (38 commits non poussés depuis origin/main)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-16, A-1 à A-7, A-11 à A-15, E-0 à E-4, E-1b, E-5 à E-10, E-12 à E-14, I-1 à I-3.
Vérifié le 2026-11-29 : « Tout est vert » avec E-15 (1581 tests du serveur, 644 du navigateur). E-15 vue à 320 px, clavier, vrai serveur, compte du porteur.
E-15 non vue : article réellement créé (rien n'a été écrit dans la base de développement), modification d'un article à 320 px.
Reste, dans l'ordre (`taches.md`) : E-16, A-16 puis E-17 (commande livrée dans le même geste), I-4 (porteur), D-1 (déploiement, décision du porteur) à D-9.
Non vérifié, pour les écrans d'avant E-15 : chronométrages, Excel ouvert, impression ; vrai serveur seulement pour E-13, E-14, E-15.
À ouvrir : quantité vide à la création d'une commande, côté serveur (décision du porteur ; T298 jamais commitée, worktree d'E-3).
À harmoniser : deux exports Excel (lien d'E-8, requête d'E-9) ; aides en double (`pages/referentiels/saisie.ts`, `pages/saisie.ts`, `src/stock/`) ; `useGeste`.
À faire, pas commencé : ménage des worktrees (13) et branches fusionnés ; réunir les copies de A-7 dans `rapports/` ; `_a6_mesure` gardée.
Poste : serveurs de développement allumés (8000, 5173), base de développement : données d'essai du 29 (3 sites, 12 articles, 4 commandes ; script hors dépôt).
Bloqué : rien. `test_transferts.py` reste sensible à l'heure de 0 h 00 à 0 h 10.
À ne pas refaire : deux pytest ensemble ; lancer serveurs ou Vite pendant `verifier` (Vitest dépasse ses délais : trois faux échecs le 29).
À ne pas refaire : `start_session` sur un tour venu d'une session (refusé : carte) ; garder tout dans un conflit d'`hypotheses.md`.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; `hypotheses.md` à 150 sur 150 ; depuis la racine : `uv run --directory backend`.
Hypothèses à valider : T264, T315 à T322, T326 à T328, T401, T405, T410, T415, T420 et les plus anciennes.
Décisions à prendre : pousser main ; ordre du journal des mouvements ; données personnelles dans le journal d'audit ; T318 contre T154.
Décisions de la session (porteur, le 29) : plan d'E-15 accepté ; « Oui, un seul geste » (A-16, E-17) ; client : la boutique a du stock et vend depuis ses dépôts.
E-15 : `FormulaireArticle.tsx`, `FormulaireSite.tsx`, `ImportArticles.tsx` et leurs tests ; `taches.md` dit aussi E-12 à A-15 dans main.
