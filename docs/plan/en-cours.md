# En cours — 2026-11-26
Tâche : S-7, S-8, S-10, S-11 fusionnées dans main (revue vierge non faite : porteur) ; maquettes des écrans en session enfant   Branche : main
Fait : S-0 à S-5, S-7, S-8, S-10, S-11, M-1 à M-11. Détail : `journal.md`. T utilisés jusqu'à T146 ; T149 à T155 réservés aux maquettes.
Vérifié : verifier vert sur l'ensemble fusionné, 863 tests en 59 s (2026-11-26, 12 h 07) ; CI à lancer par l'envoi de main.
Reste, dans l'ordre : S-9 (avant D-7) ; M-12 et M-13 ; A-1 à A-7 ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9. Maquettes : questions posées au porteur.
Bloqué : PostgreSQL saturé (100 connexions) par moments avec `-n auto`, même un seul verifier (11-24, 11-26) ; relancé seul : pic à 12. Inexpliqué.
Bloqué : `test_transferts.py` échoue de 00 h 00 à 00 h 10 à Bamako (41 tests) : ses aides datent à maintenant − 10 et − 5 min, donc la veille.
À ne pas refaire : deux pytest en même temps sur le poste (mêmes bases de test, connexions saturées) ; au besoin, `BAYALA_DB_NAME` à part.
À ne pas refaire : verifier sans `uv sync` après un changement de `uv.lock` ; numéroter un ADR ou un T sans lire le maximum sur `main`.
À ne pas refaire (S-9) : compter les essais sur l'identifiant tel que tapé ; « awa » et « AWA » sont le même compte (index sur `upper`).
Pièges récents : un worktree neuf n'a ni `frontend/node_modules` (`npm ci`) ni sa base `BAYALA_DB_NAME` (à créer et migrer) avant verifier.
Pièges récents : `bloque()` exige `ligne=` ou `insertion=` (S-11) ; `pg_stat_activity` est figé dans une transaction (`pg_stat_clear_snapshot()`).
Pièges récents : `comptes/0003` échoue si deux identifiants ne diffèrent que par la casse ; un groupe Administrateur existant se retire à la main.
Décisions de la session :
- S-10 puis S-7, S-8, S-11 fusionnées sans revue vierge — porteur, 2026-11-26 (« Oui, fusionne S-10 », « renomme les branches… et fusionne ») ;
- plans de S-7, S-8, S-11 et T128 à T146 validés par le parent sur délégation — porteur, 2026-11-26 (« repond a leur question ») ;
- S-6 ignorée, on reste sur Django 6.1 — porteur, 2026-11-25 ; `gerer_sites` dans aucun groupe (T131), à donner au chef s'il le veut.
Décisions à prendre : S-6 abandonnée ou reportée (6.1 non supporté en décembre 2027) ; 3 reportées : `decisions-a-prendre.md`.
Consignes par tâche : `docs/plan/consignes.md` ; historique : `docs/plan/journal.md`.
Hypothèses à confirmer : `docs/hypotheses.md` (H1 à H31 sauf H6, H14 ; T65, T66, T68, T71, T74, T78, T81, T84 à T87, T89, T120).
