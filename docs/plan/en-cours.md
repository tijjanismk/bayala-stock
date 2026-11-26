# En cours — 2026-11-26
Tâche : S-10 fusionnée dans main (CI verte, revue vierge non faite : porteur) ; S-7, S-8, S-11 en sessions enfants, plan à valider   Branche : main
Fait : S-0 à S-5, S-10, M-1 à M-11 ; fils des tests dans `backend/tests/fils.py` (T125 à T127). Détail : `journal.md`.
Vérifié : verifier vert, 834 tests ; suite complète verte en `-n 2` et `-n auto` (pic de 5 et 12 connexions) ; CI pas lancée sur S-10.
Vérifié : verifier final vert le 2026-11-26 à 00 h 10, en 2 min 15 ; un passage de 11 min la veille, non reproduit ; celui de 00 h 03 : voir Bloqué.
Reste, dans l'ordre : S-7, S-8, S-11 (en cours, T128 à T148 réservés) ; S-9 après S-7, avant D-7 ; M-12 et M-13 ; A-1 à A-7 ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9.
Bloqué : deux pytest à 8 processus en même temps ont saturé PostgreSQL (100 connexions) ; un seul : pic à 12. Saturation d'un verifier seul (11-24) inexpliquée.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille, refusée sans « antidater ».
À ne pas refaire : deux pytest en même temps sur le poste (mêmes bases de test, connexions saturées) ; au besoin, `BAYALA_DB_NAME` à part.
À ne pas refaire : verifier sans `uv sync` après un changement de `uv.lock` ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges récents : dans une transaction, `pg_stat_activity` est figé au premier coup d'œil : `pg_stat_clear_snapshot()` avant chaque lecture.
Pièges récents : un `set` de modèles s'ordonne par clé primaire ; `makemigrations` et `write_text` écrivent du CRLF.
Décisions de la session :
- S-10 : plan et T125 à T127 (`fils.py`, lecture de `pg_stat_activity`, délai de 15 s) — porteur, 2026-11-25 (« Oui, vas-y ») ;
- S-11 au plan (vérifier quel verrou fait attendre) — proposée par l'assistant, acceptée par le porteur le 2026-11-25 ;
- S-6 ignorée, on reste sur Django 6.1 — décision du porteur, 2026-11-25 ; ligne S-6 et ADR 0001 inchangés.
Décisions à prendre : S-6 abandonnée ou reportée (6.1 non supporté en décembre 2027) ; place de S-11 ; 3 reportées : `decisions-a-prendre.md`.
Consignes par tâche : `docs/plan/consignes.md` ; historique : `docs/plan/journal.md`.
Hypothèses à confirmer : `docs/hypotheses.md` (H1 à H31 sauf H6, H14 ; T65, T66, T68, T71, T74, T78, T81, T84 à T87, T89, T120).
