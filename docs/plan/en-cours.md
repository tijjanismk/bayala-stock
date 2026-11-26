# En cours — 2026-11-26
Tâche : partie API en sessions enfants ; vague 1 (M-12, M-13, A-1) fusionnée dans main ; vague 2 : A-2 et A-3 en parallèle   Branche : main
Fait : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1. Détail : `journal.md`. T utilisés jusqu'à T183 (libres : T147, T148, T167 à T169, T174 à T176).
Vérifié : verifier vert sur main avec la vague 1, 966 tests en 59 s (2026-11-26, 16 h 22) ; CI à lancer par l'envoi de main.
Reste, dans l'ordre : A-2 et A-3 ; A-4 ; A-5, puis A-6 et A-7 ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9. Maquettes (E-0) : faites, pas fusionnées.
Bloqué : PostgreSQL saturé (100 connexions) par moments avec `-n auto`, même un seul verifier (11-24, 11-26) ; relancé seul : pic à 12. Inexpliqué.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille.
À ne pas refaire : deux pytest en même temps sur le poste (mêmes bases de test, connexions saturées) ; au besoin, `BAYALA_DB_NAME` à part.
À ne pas refaire : verifier sans `uv sync` après un changement de `uv.lock` ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges récents : une route nouvelle a besoin de sa porte (`comptes/portes.py`) et de son exemple dans `tests/balayage.py`, sinon le balayage échoue.
Pièges récents : aucune route ne transmet `date_saisie` (H58) ; un retour à l'expéditeur exige un motif ; un fichier de stock initial ne sert qu'à un site.
Pièges récents : 5 échecs de connexion sur un identifiant en 15 min donnent 429 pendant 15 min, aussi dans un test (S-9, ADR 0012).
Pièges récents : un worktree neuf n'a ni `frontend/node_modules` (`npm ci`) ni sa base `BAYALA_DB_NAME` (à créer et migrer) avant verifier.
Pièges récents : `bloque()` exige `ligne=` ou `insertion=` (S-11) ; `pg_stat_activity` est figé dans une transaction (`pg_stat_clear_snapshot()`).
Décisions de la session :
- S-7 à S-11, puis M-12, M-13, A-1 fusionnées sans revue vierge — porteur, 2026-11-26 (« renomme les branches… et fusionne », « on continue ») ;
- A-1 lancée avec M-12 et M-13, malgré l'ordre du plan — porteur, 2026-11-26 ; plans validés par lui dans chaque session (T163 à T183) ;
- S-6 ignorée, on reste sur Django 6.1 — porteur, 2026-11-25 ; à trancher : abandonnée ou reportée (6.1 non supporté en décembre 2027).
Consignes par tâche : `docs/plan/consignes.md` ; historique : `docs/plan/journal.md` ; décisions reportées : `decisions-a-prendre.md`.
Hypothèses à confirmer : `docs/hypotheses.md` (H1 à H31 sauf H6, H14 ; T65, T66, T68, T71, T74, T78, T81, T84 à T87, T89, T120 ; détails de T166, T177, T182).
