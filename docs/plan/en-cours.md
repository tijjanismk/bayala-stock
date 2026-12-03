# En cours — 2026-12-03
Tâche : A-18 en cours, session enfant sur `claude/a18-annuler-remplacer-dcae1d` (base `bayala_stock_a18`), non commitée. Main : verifier vert au 3, 2142 tests du serveur, 860 du navigateur.
Fait, dans main : S-0 à S-5, S-7 à S-11, M-1 à M-24, A-1 à A-7, A-11 à A-17, A-19, A-20, A-22 à A-27, E-0 à E-10, E-12 à E-18, E-20 à E-32, I-1 à I-3 ; ADR 0023 à 0025.
Vues au vrai serveur à 320 px, les 2 et 3 : E-27 à E-32 (base d'essai `bayala_stock_nuit`, port 5433). Inventaire (M-24, A-24) : serveur et API seulement, aucun écran.
A-18 : six routes (entrée, correction, stock initial, livraison, annulation, retour), porte superutilisateur, T922 à T935 réservés. Ensuite A-21, E-19 ; I-4 (porteur) ; D-1 à D-9 ; S-6 en 2027-05.
A-18 : l'ancienne branche `claude/a18-annuler-remplacer-ee0ae4` (premier poste) n'est pas reprise ; lire sa relecture `docs/revues/2026-12-02-api-a18.md` (B1) avant de recoder.
À décider (porteur) : T852, magasin à « non » avec plusieurs entrepôts : aucun moyen à l'écran de choisir l'entrepôt d'un article ajouté ou sans stock (tâche d'écran à ouvrir).
À décider (porteur) : droit `stock.recevoir_transfert` encore déclaré (ADR 0024) ; groupe « Gestionnaire de dépôt » à renommer ou non (E-30) ; signe de la sortie du journal (T891, T915).
À décider (porteur) : natures « envoi » et « réception » du journal pour un déplacement ; écran de l'inventaire (ADR 0025). À ouvrir : remplacer un déplacement validé, sorti d'A-18 (porteur, le 3).
À confirmer : T validés par l'orchestrateur, passés dans `choix-techniques.md` (état « à confirmer par le porteur ») : vingt-neuf lignes, liste au journal du 2 au 03 et dans les commits.
À valider : les T « à valider » de `hypotheses.md` (143 lignes sur 150), dont T824 à T828, T840, T841, T850 à T852 ; T790, T801 à T804 et T807 validés par le porteur le 3 (`choix-techniques.md`).
Non vérifié : impression du bilan, Excel ouverts ; compte sans droits sur E-28 à E-32 ; rejet et modification d'un déplacement à l'écran ; lecteur d'écran, zoom 200 % ; E-9, E-10.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`, `str(somme)`) ; deux validations simultanées d'un déplacement non éprouvées sur deux connexions.
Laissé par la relecture d'A-16 : test de concurrence du geste (ADR 0008), rejeu à case inversée, ordre des verrous non écrit, doublon `regrouper_par_site`.
À ouvrir : recherche sans accents, nom d'article unique sans casse (serveur) ; admin à notre style ; quantité vide à la création d'une commande (T298).
Second poste : base de tests à part, port 5433 (`BAYALA_DB_PORT`), à relancer après un redémarrage (`pg_ctl … start`) ; une base par worktree ; base d'essai `bayala_stock_nuit`.
Ménage fait le 3 : sessions enfant, dix worktrees, treize branches locales. Restent sur origin trois branches fusionnées, plus `e3-saisie-commande` et `lucid-ellis` (E-5) non fusionnées : à décider.
À ne pas refaire : deux pytest ensemble sur une même base ; `start_session` sur un tour venu d'un événement (refusé : sous-agent) ; `pg_ctl` suivi d'un tube (l'appel reste pendu).
À ne pas refaire : laisser une session enfant commiter (identité du poste, approbation demandée) : la session parente commite ; un test à dates fixes sans période (T667).
Décisions (porteur, les 2 et 3) : ADR 0023 à 0025 acceptés ; intégration fusionnée dans main ; plan d'A-18 accepté le 3, sans le déplacement validé ni l'inventaire, codé en session enfant.
