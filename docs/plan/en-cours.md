# En cours — 2026-11-29
Tâche : E-21 faite (formulaires : pièces communes et commande), non commitée, sur main   Branche : main (rien de poussé)
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-16, A-1 à A-7, A-11 à A-15, E-0 à E-4, E-1b, E-5 à E-10, E-12 à E-16, I-1 à I-3.
E-21 : `components/formulaire/` (champ, bandeau, barre collée en bas, table de lignes), commande refaite, filet des tables, liens en gras.
Vu au vrai serveur : commande 1280 et 320 px, modification 320 à 1024, articles et sites 1280, stock, envoi, entrée 320 ; maquettes acceptées.
Reste (`taches.md`) : E-22, E-23 (refonte, sur les pièces d'E-21) ; A-16, E-17 ; M-17, A-17, E-18 ; M-18 à M-20, A-18, E-19 ; E-20 ; I-4 ; D-1 à D-9.
À ouvrir (porteur, le 29) : dépôt choisi à la commande, changé par le superutilisateur seul ; contredit l'ADR 0015 : nouvel ADR, A-16 et E-17 à revoir.
À ouvrir aussi : recherche sans accents (« tole » ≠ « Tôle »), nom d'article unique sans casse (tâche serveur) ; admin à notre style, sans celui de Django.
Non vérifié, pour les écrans d'avant E-15 : chronométrages, Excel ouvert, impression ; vrai serveur seulement pour E-13 à E-16 et E-21.
À ouvrir : quantité vide à la création d'une commande, côté serveur (décision du porteur ; T298 jamais commitée, worktree d'E-3).
À harmoniser : `Saisie.tsx` et `referentiels/Formulaire.tsx` gardés jusqu'à E-23 ; deux exports Excel (E-8, E-9) ; aides en double ; `useGeste`.
À faire, pas commencé : ménage des worktrees (14) et branches fusionnés ; réunir les copies de A-7 dans `rapports/` ; `_a6_mesure` gardée.
Poste : serveurs de développement allumés (8000, 5173, maquettes 4173), base de développement : données d'essai du 29 (script hors dépôt).
Bloqué : rien. `test_transferts.py` reste sensible à l'heure de 0 h 00 à 0 h 10. `verifier` vert le 29 avec les serveurs allumés.
À ne pas refaire : deux pytest ensemble ; relancer `gen.py` des maquettes (scratchpad, périmé : remettrait les signes et « E-20 »).
À ne pas refaire : `start_session` sur un tour venu d'une session (refusé : carte) ; garder tout dans un conflit d'`hypotheses.md`.
Écarts à la maquette (E-21) : Quantité et Site empilés sous 640 px, filet horizontal ; barre `fixed` ; fil d'Ariane à 44 px ; nature devant un nom de site.
Hypothèses à valider : E-21, nature devant un nom de site s'il ne la dit pas (`hypotheses.md` plein, 150/150 ; `CONTEXT.md` 120/120) ; T264 à T420.
Décisions à prendre : pousser main ; ordre du journal des mouvements ; données personnelles dans le journal d'audit ; T318 contre T154.
Décisions (porteur, le 29, mots dans `journal.md`) : lots 1 et 2, règles 2, 3, 4 de `interface.md`, découpage E-21 à E-23, ADR 0021 « Oui, option B ».
