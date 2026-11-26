# En cours — 2026-11-26
Tâche : orchestration de l'API en sessions enfants ; A-1 à A-3, M-12, M-13 dans main ; vague 3 : A-4 et A-5 en parallèle   Branche : main (voir git log)
Fait : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-3. Détail : `journal.md`. T réservés jusqu'à T211 (A-4 : T198 à T204 ; A-5 : T205 à T211) ; ADR jusqu'à 0012.
Vérifié : verifier vert sur main avec A-2 et A-3 fusionnées, 1017 tests (2026-11-26, 17 h 54) ; CI à lancer par l'envoi de main.
Relecture de A-2 et A-3 : `docs/revues/2026-11-26-api-a2-a3.md` (corrigé, à trancher par le porteur, à reprendre) ; à lire avant A-4, A-6, A-7.
Écriture par l'API : `**dater(saisie.date_reelle)` (`config/horloge.py`) et `lire_cle(request)` (`config/idempotence.py`), jamais `timezone.now()` dans la route.
Reste ensuite : A-6 et A-7 après A-5 ; ménage (sessions, branches `tache/*`, bases `bayala_stock_*` finies) ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9.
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
- à trancher par le porteur : rejeu avant le contrôle du site, T195, T196 (voir la relecture) ; S-6 abandonnée ou reportée (6.1 non supporté fin 2027).
Consignes : `docs/plan/consignes.md` ; historique : `journal.md` ; hypothèses à confirmer : `docs/hypotheses.md` (liste des T et H dans le journal du 2026-11-26).
