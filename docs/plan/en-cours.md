# En cours — 2026-11-23 (fin de la nuit déléguée)
Tâche : nuit menée par l'orchestrateur (vagues 3 à 5 et test de bout en bout), finie et fusionnée.   Branche : main
Fait : S-0 à S-5 et M-1 à M-11 ; S-6 datée (pas avant le 2027-05-15). Détail de la nuit : `docs/plan/journal.md`.
Test de bout en bout : `backend/tests/test_bout_en_bout.py`, scénario complet du porteur, vert, aucun bogue trouvé.
Vérifié : `verifier` vert sur `main`, 824 tests serveur et 3 navigateur ; CI verte : https://github.com/tijjanismk/bayala-stock/actions/runs/45225364170
Reste : A-1 à A-10, E-1 à E-11 (E-1 possible, S-5 est faite), I-1 à I-4, D-1 à D-10, selon `docs/plan/taches.md`.
Bloqué : rien ; mais H34 (stock initial et première opération d'un site) est à trancher avant I-3.
Pièges récents : un `set` de modèles s'ordonne par clé primaire (tirage non reproductible) ; `makemigrations` et `write_text` écrivent du CRLF.
Pièges récents : un essai de fusion se tire de la base de fusion ; une seule migration en vol par application.
Décisions de la session (porteur, 2026-11-23) :
- S-3 : T48 à T52 ; M-2 : T53 à T56, pas d'ADR 0011 ; nuit déléguée à l'orchestrateur (méthode dans `journal.md`) ;
- découpe du contexte en journal, consignes et décisions à prendre (« Oui, applique-le »).
Décisions à prendre : 38, dont 26 déjà en place dans le code (un « non » défait du code), voir `docs/plan/decisions-a-prendre.md`.
Consignes par tâche : `docs/plan/consignes.md` (sections Gestes, Dépôt et par tâche).
Historique : `docs/plan/journal.md`.
Hypothèses à confirmer : voir `docs/hypotheses.md` (H1 à H31 sauf H6 et H14 ; T et H de la nuit marqués « à confirmer »).
Nettoyage pour le porteur : sessions, dossiers de worktrees et bases d'enfants listés à la fin de `journal.md`.
