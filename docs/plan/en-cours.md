# En cours — 2026-12-02
Tâche : A-16 dans main (`c33f896` ; relue, `docs/revues/2026-12-02-api-a16.md`, B1 et B2 corrigés, T665, T666).   Branche : main (rien de poussé)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-21, A-1 à A-7, A-11 à A-17, A-19, A-20, E-0 à E-10, E-12 à E-16, E-18, E-20 à E-26, I-1 à I-3.
Reste (`taches.md`) : E-17 (écran de commande, débloqué par A-16) ; A-18 puis E-19 ; I-4 (porteur) ; D-1 à D-9 ; S-6 pas avant le 2027-05-15.
Laissé par la relecture d'A-16 : test de concurrence du geste (ADR 0008), rejeu à case inversée, ordre des verrous non écrit, doublon `regrouper_par_site`.
Non vérifié : E-9 et E-10 (chronométrage, Excel ouvert, impression, A4) ; lecteur d'écran, zoom 200 % ; import réellement lancé depuis E-22.
À ouvrir : recherche sans accents (« tole » ≠ « Tôle »), nom d'article unique sans casse (tâche serveur) ; admin à notre style, sans celui de Django.
À ouvrir : quantité vide à la création d'une commande, côté serveur (T298, seul commit de `claude/e3-saisie-commande-cee69c`).
À harmoniser : deux exports Excel (E-8, E-9) ; aides en double ; `useGeste`.
À faire, pas commencé : ménage des worktrees (7) et branches (45) fusionnés ; réunir les copies de A-7 dans `rapports/` ; `_a6_mesure` gardée.
Non fusionnée : `claude/lucid-ellis-8f35a8` (E-5 retours, arrêtée, ni relue ; E-5 refaite avec E-12) : à jeter, à confirmer.
Poste : serveurs 8000 et 5173 allumés (aperçu) ; base de développement : données d'essai du 29 (script hors dépôt).
Bloqué : rien. `verifier` vert le 2 (1904 + 766 tests). `test_transferts.py` reste sensible à l'heure de 0 h 00 à 0 h 10.
À ne pas refaire : deux pytest ensemble ; relancer `gen.py` des maquettes (scratchpad, périmé : remettrait les signes et « E-20 »).
À ne pas refaire : `start_session` sur un tour venu d'une session (refusé : carte) ; heredoc long avec apostrophes dans Bash (refusé) : passer par un fichier.
À ne pas refaire : un test à dates fixes qui lit la fiche tous sites sans période (fenêtre de 90 jours, T189) : il tombe avec le temps (T667).
À valider : T665 à T667 ; en attente dans `hypotheses.md` : T470 à T479, T608, T626, T680 à T744.
Décisions à prendre : pousser main ; données personnelles dans le journal d'audit.
Décisions (porteur) : T660 à T664 le 1er (A-16 : clé dérivée, rejeu, tout ou rien si le stock manque) ; le 2 : A-16 relue, fusionnée, commitée.
