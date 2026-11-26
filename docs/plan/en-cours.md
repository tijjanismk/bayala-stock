# En cours — 2026-11-26
Tâche : orchestration en sessions enfants (cette conversation est le parent) ; A-6 corrigée, à vérifier et fusionner ; E-1 en cours   Branche : main (voir git log)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-5, A-7, E-0. T réservés jusqu'à T232 (A-6 : T212 à T218 ; E-1 : T226 à T232) ; ADR 0013 réservé à E-1.
Vérifié : verifier vert sur main, 1194 tests (2026-11-26, 23 h 13) ; CI verte sur f36b16d. Pas relancé à la passation : A-6 et E-1 lancent leurs tests.
A-6 (worktree `.claude/worktrees/a6-rapports-commandes-51e91a`, non commitée) : corrections de relecture faites selon elle (1193 tests) ; à faire : verifier, commit, renommer en `tache/…`.
Fusion de A-6 : conflits avec A-7 dans `config/api.py`, `tests/balayage.py`, `hypotheses.md`, `taches.md` ; `npm run api` ; verifier ; puis réunir les copies de A-7 dans `rapports/`.
E-1 (worktree `.claude/worktrees/musing-darwin-47aeaa`, base `bayala_stock_e1`) : plan accepté par le porteur ; ADR 0013 (radix-ui, class-variance-authority). E-1b après sa fusion.
Ménage restant : session et worktree des maquettes, branche `tache/e0-maquettes` (fusionnée), bases `bayala_stock_e0` et `_a6_mesure` ; `_a6` et `_e1` après leur fusion.
Poste : serveurs de développement lancés (8000, 5173, maquettes 4173) ; la base `bayala_stock` n'a aucun compte : `createsuperuser`, par le porteur.
Bloqué : PostgreSQL saturé (100 connexions) quand deux suites tournent ensemble ; A-6 dit avoir vu des connexions d'une autre base, `demlog_test` (non vérifié).
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille.
À ne pas refaire : deux pytest en même temps sur le poste ; lancer une session avant d'avoir poussé main (E-1 est partie trois commits en retard).
À ne pas refaire : verifier sans `uv sync` après un changement de `uv.lock` ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; une route nouvelle a sa porte et son exemple de balayage ; ninja écrase sans erreur deux schémas de même nom.
API : `**dater(…)`, `lire_cle(request)` ; dates à la microseconde (T204) : l'écran renvoie la chaîne reçue. Écrans : `docs/interface.md`, `docs/maquettes/`.
Décisions de la session :
- fusions après relecture par un sous-agent (depuis A-2), sans revue en conversation vierge ; ménage fait ; maquettes fusionnées — porteur, 2026-11-26 ;
- sessions enfants : maquettes sur Fable 5.2, tâches E sur Opus 5.5, le reste sur Opus en effort moyen — porteur, 2026-11-26 ;
- à trancher : rejeu avant le contrôle du site ; T195, T196, T198, T199, T201, T216, T223 ; journal par liste d'interdits ; seuil d'une seconde pour l'Excel de A-6 ; S-6.
Relectures : `docs/revues/2026-11-26-api-*.md` ; consignes : `docs/plan/consignes.md` ; historique et hypothèses à confirmer : `docs/plan/journal.md`.
