# En cours — 2026-11-25
Tâche : passation après le contexte, la séance de décisions et la suite de tests accélérée (finis, fusionnés)   Branche : main (voir git log)
Fait : S-0 à S-5, M-1 à M-11 ; décisions (ADR 0010) ; tests en parallèle (ADR 0011) ; contexte mesuré par verifier. Détail : `journal.md`.
Vérifié : CI verte sur 9974ea5 en 1 min 38 s ; verifier local sur main : 825 tests sur 826, un test de concurrence instable (Bloqué).
Reste, dans l'ordre : S-10 d'abord, puis S-7 ; M-12 et M-13 ; A-1 à A-7 ; S-8 ; S-9 avant D-7 ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9.
Bloqué : `test_stock_service.py::…ne_s_attendent_pas` échoue sous charge (0,5 s prise pour un blocage), passe seul 3 fois sur 3 : S-10.
Bloqué : une exécution de verifier a saturé PostgreSQL (100 connexions), non reproduite ensuite (pic à 10) ; à surveiller avec -n auto.
À ne pas refaire : verifier sans `uv sync` après un changement de `uv.lock` ; numéroter un ADR ou un T sans lire le maximum sur `main`.
Pièges récents : un `set` de modèles s'ordonne par clé primaire ; `makemigrations` et `write_text` écrivent du CRLF.
Pièges récents : un essai de fusion se tire de la base de fusion ; une seule migration en vol par application.
Décisions de la session :
- contexte : budgets dans verifier, index des ADR, choix validés à part — porteur, 2026-11-23 (« Oui, applique-le ») ;
- 38 décisions tranchées, ADR 0010 accepté — porteur, 2026-11-23 (ses mots dans `journal.md`) ;
- tests en parallèle, ADR 0011, pytest-xdist — porteur, 2026-11-24 (« Oui, accepte et applique ») ;
- sessions enfants sur Opus, effort moyen — porteur, 2026-11-23.
Décisions à prendre : 3 reportées avec leur tâche (accessibilité à E-1, Docker à D-1, client IA après la V1) : `decisions-a-prendre.md`.
Consignes par tâche : `docs/plan/consignes.md` ; historique : `docs/plan/journal.md`.
Hypothèses à confirmer : `docs/hypotheses.md` (H1 à H31 sauf H6, H14 ; T65, T66, T68, T71, T74, T78, T81, T84 à T87, T89, T120).
