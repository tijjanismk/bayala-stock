# En cours — 2026-11-26
Tâche : orchestration de l'API en sessions enfants ; vague 1 dans main ; vague 2 (A-2, A-3) commitée dans ses branches, pas fusionnée   Branche : main (voir git log)
Fait : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1. Détail : `journal.md`. T réservés jusqu'à T197 (libres : T147, T148, T167 à T169, T174 à T176) ; ADR jusqu'à 0012.
Vérifié : verifier vert sur main, 966 tests (2026-11-26) ; CI verte sur 80bb85c. A-2 et A-3 : vertes selon leurs sessions, pas relues par le parent.
À faire d'abord : fusionner A-2 (`claude/a2-stock-473232`, f89d65e) puis A-3 (`claude/a3-commandes-80bb48`, db6b82d) : lire les diffs, renommer en `tache/…`.
À la fusion de A-2 et A-3 : garder `config/idempotence.py` de A-2 ; réunir `config/api.py`, `tests/balayage.py` ; relancer `npm run api` ; verifier sur l'ensemble.
Reste ensuite : ménage (sessions, branches, bases `bayala_stock_*` de M-12, M-13, A-1, A-2, A-3) ; A-4 ; A-5, puis A-6 et A-7 ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9.
Maquettes (E-0) : faites dans `claude/maquettes-ecrans-355f81` (7a4fa6e) ; 4 fichiers de clôture non commités ; fusion à décider (conflits probables : taches, CONTEXT).
Bloqué : PostgreSQL saturé (100 connexions) par moments avec `-n auto`, même un seul verifier (11-24, 11-26) ; relancé seul : pic à 12. Inexpliqué.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille.
À ne pas refaire : deux pytest en même temps sur le poste (mêmes bases de test, connexions saturées) ; au besoin, `BAYALA_DB_NAME` à part.
À ne pas refaire : verifier sans `uv sync` après un changement de `uv.lock` ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges récents : `CONTEXT.md` est à 120 lignes sur 120 : toute ligne ajoutée en fait sortir une autre, sinon verifier échoue.
Pièges récents : une route nouvelle a besoin de sa porte (`comptes/portes.py`) et de son exemple dans `tests/balayage.py` ; aucune route ne transmet `date_saisie`.
Pièges récents : un worktree neuf n'a ni `frontend/node_modules` (`npm ci`) ni sa base `BAYALA_DB_NAME` ; `bloque()` exige `ligne=` ou `insertion=`.
Décisions de la session :
- fusions sans revue vierge (S-7 à S-11, M-12, M-13, A-1) ; A-1 lancée avec M-12 et M-13 malgré l'ordre du plan — porteur, 2026-11-26 ;
- sessions enfants : maquettes sur Fable 5.2, tâches E sur Opus 5.5, le reste sur Opus en effort moyen — porteur, 2026-11-26 ;
- à trancher par le porteur : T195 et T196 (A-3, dont un écart à la lettre de l'ADR 0007) ; S-6 abandonnée ou reportée (6.1 non supporté fin 2027).
Consignes : `docs/plan/consignes.md` ; historique : `journal.md` ; hypothèses à confirmer : `docs/hypotheses.md` (liste des T et H dans le journal du 2026-11-26).
