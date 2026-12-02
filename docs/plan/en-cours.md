# En cours — 2026-12-02
Tâche : aucune dans main. ADR 0023 et 0024 acceptés le 2, sur `claude/adr-0023-0024-magasin-deplacement` (pas dans main) : M-22, A-22, M-23, A-23 en cours, deux worktrees.
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-21, A-1 à A-7, A-11 à A-17, A-19, A-20, E-0 à E-10, E-12 à E-18, E-20 à E-27, I-1 à I-3.
Reste (`taches.md`) : A-18 (relue, B1 à corriger) puis E-19 ; A-21 (sur la branche d'A-18) ; I-4 (porteur) ; D-1 à D-9 ; S-6 pas avant 2027-05-15.
A-18 : `claude/a18-annuler-remplacer-ee0ae4` (e76b4a6, ce20287), absente de GitHub, à pousser du premier poste ; relue (`docs/revues/`) ; à trancher : corrections en plus de B1.
Laissé par la relecture d'A-16 : test de concurrence du geste (ADR 0008), rejeu à case inversée, ordre des verrous non écrit, doublon `regrouper_par_site`.
Non vérifié : E-9 et E-10 (chronométrage, Excel ouvert, impression, A4) ; lecteur d'écran, zoom 200 % ; import réellement lancé depuis E-22.
À ouvrir : recherche sans accents (« tole » ≠ « Tôle »), nom d'article unique sans casse (tâche serveur) ; admin à notre style, sans celui de Django.
À ouvrir : quantité vide à la création d'une commande, côté serveur (T298, seul commit de `claude/e3-saisie-commande-cee69c`).
À harmoniser : deux exports Excel (E-8, E-9) ; aides en double ; `useGeste`. Compte d'essai `essai-e17` actif en base de développement.
À faire, pas commencé : ménage des worktrees et branches fusionnés ; `claude/lucid-ellis-8f35a8` (E-5, arrêtée) à jeter, à confirmer.
Second poste (clone du 2) : git, uv, Node 26 posés ; base de tests à part, port 5433 (`BAYALA_DB_PORT`), à relancer après un redémarrage. Premier poste : données d'essai du 29.
Bloqué : rien. `test_transferts.py` reste sensible à l'heure de 0 h 00 à 0 h 10.
À ne pas refaire : deux pytest ensemble sur une même base ; relancer `gen.py` des maquettes (scratchpad, périmé).
À ne pas refaire : `start_session` sur un tour venu d'une session (refusé : carte) ; heredoc long avec apostrophes dans Bash (refusé) : passer par un fichier.
À ne pas refaire : un test à dates fixes qui lit la fiche tous sites sans période (fenêtre de 90 jours, T189) : il tombe avec le temps (T667).
À valider : T665 à T667, T764 à T777 (E-17), T781 à T785 (A-18 ; T783 change M-18), T790 à T793 (E-27) ; en attente : T470 à T479, T608, T626, T680 à T744.
Décisions à prendre : données personnelles dans le journal d'audit.
Décisions (porteur, le 1er et le 2) : T660 à T664 (A-16) ; A-16 et E-17 relues, fusionnées ; main poussé ; E-27 : « Site en lecture seule », fusionnée le 2.
Décisions (porteur, le 2, relecture d'E-17) : « Modifier » masqué si un article a deux lignes, tâche E-27 ; clé neuve après un refus ; remarques corrigées.
