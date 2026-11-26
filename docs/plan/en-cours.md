# En cours — 2026-11-26
Tâche : tout le socle S est fait et fusionné dans main, sauf S-6 (ignorée) ; revues vierges non faites (porteur) ; maquettes en session enfant   Branche : main
Fait : S-0 à S-5, S-7 à S-11, M-1 à M-11. Détail : `journal.md`. T utilisés jusqu'à T162 (T147, T148 libres) ; ADR jusqu'à 0012.
Vérifié : verifier vert sur main avec S-9, 888 tests en 55 s (2026-11-26, 14 h 13) ; CI à lancer par l'envoi de main.
Reste, dans l'ordre : M-12 et M-13 ; A-1 à A-7 ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9. Maquettes (E-0) : commitées dans leur branche, pas fusionnées.
Bloqué : PostgreSQL saturé (100 connexions) par moments avec `-n auto`, même un seul verifier (11-24, 11-26) ; relancé seul : pic à 12. Inexpliqué.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille.
À ne pas refaire : deux pytest en même temps sur le poste (mêmes bases de test, connexions saturées) ; au besoin, `BAYALA_DB_NAME` à part.
À ne pas refaire : verifier sans `uv sync` après un changement de `uv.lock` ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges récents : 5 échecs de connexion sur un identifiant en 15 min donnent 429 pendant 15 min, aussi dans un test (S-9, ADR 0012).
Pièges récents : un worktree neuf n'a ni `frontend/node_modules` (`npm ci`) ni sa base `BAYALA_DB_NAME` (à créer et migrer) avant verifier.
Pièges récents : `bloque()` exige `ligne=` ou `insertion=` (S-11) ; `pg_stat_activity` est figé dans une transaction (`pg_stat_clear_snapshot()`).
Pièges récents : `comptes/0003` échoue si deux identifiants ne diffèrent que par la casse ; un groupe Administrateur existant se retire à la main.
Décisions de la session :
- S-7 à S-11 fusionnées sans revue vierge — porteur, 2026-11-26 (« renomme les branches… et fusionne », « Oui, fusionne S-9 ») ;
- table `comptes.EchecConnexion` et ADR 0012 — porteur, 2026-11-26 (« Table + ADR 0012 ») ; le reste de S-9 validé par le parent sur délégation ;
- plans de S-7, S-8, S-11 et T128 à T146 validés par le parent sur délégation — porteur, 2026-11-26 (« repond a leur question ») ;
- S-6 ignorée, on reste sur Django 6.1 — porteur, 2026-11-25 ; à trancher : abandonnée ou reportée (6.1 non supporté en décembre 2027).
Consignes par tâche : `docs/plan/consignes.md` ; historique : `docs/plan/journal.md` ; décisions reportées : `decisions-a-prendre.md`.
Hypothèses à confirmer : `docs/hypotheses.md` (H1 à H31 sauf H6, H14 ; T65, T66, T68, T71, T74, T78, T81, T84 à T87, T89, T120, T156, T161, T162).
