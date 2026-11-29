# En cours — 2026-11-29
Tâche : E-22 faite (formulaires : article, client, site, imports), non commitée   Branche : main (rien de poussé)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-16, A-1 à A-7, A-11 à A-15, E-0 à E-4, E-1b, E-5 à E-10, E-12 à E-16, E-21, I-1 à I-3.
E-22 : fiches sur `Champ` et bandeau, deux colonnes dès 768 px, barre dans le flux sur les fiches ; imports en trois étapes, aperçu dès le choix du fichier.
Vu au vrai serveur : 320 px (créations, fiches, trois imports en aperçu) et 1280 px (colonnes, fenêtre client) ; détail écran par écran dans la ligne E-22 de `taches.md`.
Reste (`taches.md`) : E-23 (opérations à lignes) ; A-16, E-17 ; M-17, A-17, E-18 ; M-18 à M-20, A-18, E-19 ; E-20 ; I-4 ; D-1 à D-9.
À ouvrir (porteur, le 29) : dépôt choisi à la commande, changé par le superutilisateur seul ; contredit l'ADR 0015 : nouvel ADR, A-16 et E-17 à revoir.
À ouvrir aussi : recherche sans accents (« tole » ≠ « Tôle »), nom d'article unique sans casse (tâche serveur) ; admin à notre style, sans celui de Django.
Non vérifié : import réellement lancé depuis E-22 ; lecteur d'écran, zoom 200 % ; chronométrages, Excel ouvert, impression pour les écrans d'avant E-15.
À ouvrir : quantité vide à la création d'une commande, côté serveur (décision du porteur ; T298 jamais commitée, worktree d'E-3).
À harmoniser : `Saisie.tsx` gardé jusqu'à E-23 ; deux exports Excel (E-8, E-9) ; aides en double ; `useGeste` ; triangle des messages (`alert.tsx`) laissé à E-20.
À faire, pas commencé : ménage des worktrees (14) et branches fusionnés ; réunir les copies de A-7 dans `rapports/` ; `_a6_mesure` gardée.
Poste : serveurs de développement allumés (8000, 5173, maquettes 4173), base de développement : données d'essai du 29 (script hors dépôt).
Bloqué : rien. `test_transferts.py` reste sensible à l'heure de 0 h 00 à 0 h 10. `verifier` vert le 29 avec les serveurs allumés.
À ne pas refaire : deux pytest ensemble ; relancer `gen.py` des maquettes (scratchpad, périmé : remettrait les signes et « E-20 »).
À ne pas refaire : `start_session` sur un tour venu d'une session (refusé : carte) ; heredoc long avec apostrophes dans Bash (refusé) : passer par un fichier.
À valider (E-22, `hypotheses.md` plein) : pas de « (facultatif) » sur unité ni magasin ; erreurs d'import gardées dans leur table (écart au plan : table unique).
Hypothèses à valider (E-21) : nature devant un nom de site s'il ne la dit pas ; T264 à T420.
Décisions à prendre : pousser main ; ordre du journal des mouvements ; données personnelles dans le journal d'audit ; T318 contre T154.
Décisions (porteur, le 29) : barre dans le flux sur les fiches (`interface.md`, règle 3) ; message sous un champ sans alerte, le bandeau seul l'est ; nom de site : règle d'E-21.
