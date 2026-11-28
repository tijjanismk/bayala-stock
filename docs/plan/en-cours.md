# En cours — 2026-11-28
Tâche : orchestration en sessions enfants (la conversation du parent repart à neuf) ; écrans restants en parallèle   Branche : main (b1582e3, poussé)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-13, A-1 à A-7, A-11, E-0, E-1, E-6, parties 1 d'E-2 et d'E-8. ADR libre : 0014 (demandé par A-12). T libre suivant : T293.
Vérifié le 2026-11-28 à 0 h 45 : serveur 1263 tests verts, 1 rouge par l'heure (ligne « Bloqué ») ; navigateur 266 verts, lint, types, format. Dernier « Tout est vert » : b1582e3, le 27 à 13 h 40.
Commitées, relues le 28 (`docs/revues/2026-11-28-*.md`, non commitées) : « fusionnables avec réserves » ; à fusionner une par une, sur accord (verifier sur l'ensemble) :
- E-2 partie 2 `claude/eager-wilbur-23af21` (e8a2073) ; E-8 partie 2 `claude/nervous-banach-27cf03` (5ad40a2) ; E-3 `claude/e3-saisie-commande-cee69c` (b10e3ee, T275 à T281) ;
- E-1b `claude/e1b-connexion-menu-ba4a10` (4004efe, T265 à T270, base 3ed37b2) ; E-7 `claude/e7-transferts-fcd922` (8cd0233, T282 à T286). Sans bloquant : E-1b, E-8 p2.
À corriger avant fusion, non envoyé aux sessions : E-2 p2 point 1 (la fiche écrase la modification d'un collègue), E-3 point 1 (panne = « Commande inconnue »), E-7 points 1 à 3.
A-12 (session et branche d'A-11 `claude/hopeful-robinson-3282a5`) : ADR 0014 « accepté » (écrit par l'enfant), commitée f7f479b le 28 à 1 h 15, non relue ; E-7 s'y branche après sa fusion.
Pas lancées : E-9 puis E-10 (rapports, l'une après l'autre) ; E-4 et E-5 (après la fusion d'E-3 : « Livrer » se pose dans `FicheCommande.tsx`). E-7 se branche sur A-12 ensuite.
Après E-1b et un compte : essai contre le vrai serveur (CSRF, connexion), chronométrages d'E-3 et d'E-8, 401 en cours d'usage ; brancher les écrans sur le site courant.
Fusion à blanc : conflits dans `hypotheses.md` et `taches.md` seulement ; E-1b monte `application` par `main.tsx`. Retouches d'E-3 aux aides de saisie (T280) : sans effet sur E-6 (relu).
À harmoniser : aides en double d'E-2 (`pages/referentiels/`), d'E-6 (`pages/saisie.ts`) et d'E-8 (`src/stock/`) ; voir `docs/revues/2026-11-27-*.md`.
Les enfants des écrans ne lancent que les contrôles du navigateur, le parent lance verifier à chaque fusion (T257) ; délais des tests élargis (T289). Les deux à valider.
À faire, pas commencé : réunir les copies de A-7 dans `rapports/` ; ménage des sessions, worktrees, branches et bases finies (A-6, maquettes, E-1, E-6) ; `_a6_mesure` gardée.
Poste : serveurs de développement éteints (8000, 5173, 4173) ; `bayala_stock` sans compte : `createsuperuser` et `initialiser_groupes`, par le porteur.
Bloqué : tests sensibles à l'heure de Bamako : `test_transferts.py` de 0 h 00 à 0 h 10 ; `test_stock_service.py::…date_de_saisie_venue_d_un_autre_compte` de 0 h à 1 h au moins.
À ne pas refaire : deux pytest ensemble ; lancer une session avant d'avoir poussé main ; `npm ci` serveur 5173 lancé ; pousser `en-cours.md` sans le mesurer ; relayer un accord de commit.
Pièges : `CONTEXT.md` à 120 lignes sur 120 ; ninja écrase deux schémas de même nom ; `RefusMetier` n'écrit pas `champs` ; cinq sessions ensemble saturent le poste (pytest : 3 min).
À trancher : E-1 (`radix-ui`, T232) ; E-2 (téléphone dans l'adresse, doublon de client) ; E-6 (T248, T249) ; E-8 (`@page`) ; A-11 (`a_zero`, `envois`, T262) ; T257, T289. Voir `journal.md`.
