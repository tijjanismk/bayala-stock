# En cours — 2026-12-03
Tâche : aucune en cours. Dans main le 3 : A-18 (T923, date obligatoire), S-12 (date du jour), A-21, E-19, réunies : verifier vert sur l'ensemble, 2270 tests du serveur, 887 du navigateur.
Fait, dans main : S-0 à S-5, S-7 à S-12, M-1 à M-24, A-1 à A-7, A-11 à A-27, E-0 à E-10, E-12 à E-32, I-1 à I-3 ; ADR 0023 à 0025.
Vues au vrai serveur à 320 px, les 2 et 3 : E-27 à E-32 (base d'essai `bayala_stock_nuit`, port 5433). E-19 : pas encore vue au vrai serveur ni au clavier, à faire par le parent.
Prochaines tâches (porteur, le 3) : S-13 (groupe « Gestionnaire d'entrepôt »), A-28 (lectures pour E-19, date du retour corrigé obligatoire), E-33 (écrans de l'inventaire). Puis I-4, D-1 à D-9, S-6.
E-19 ne modifie que l'entrée, la correction et la livraison sans retour (T951) : retour, annulation et livraison avec retours attendent A-28 puis une suite d'écran ; stock initial : pas à l'écran.
À décider (porteur) : T852, magasin à « non » avec plusieurs entrepôts : aucun moyen à l'écran de choisir l'entrepôt d'un article ajouté ou sans stock (tâche d'écran à ouvrir).
À décider (porteur) : droit `stock.recevoir_transfert` encore déclaré (ADR 0024) ; signe de la sortie du journal (T891, T915) ; natures « envoi » et « réception » du journal pour un déplacement.
À décider (porteur) : pousser main (rien n'est poussé depuis `f547d45`) ; branches d'origin à jeter ou non. À ouvrir : remplacer un déplacement validé, sorti d'A-18 (porteur, le 3).
À confirmer : T validés par l'orchestrateur dans `choix-techniques.md` (« à confirmer par le porteur ») : vingt-neuf lignes des 2 et 3, plus T930 à T957 (sept lignes, délégation du 3).
À valider : les T de `hypotheses.md` (143 lignes sur 150), dont T824 à T828, T840, T841, T850 à T852. T922 à T929 (A-18) validés par le porteur le 3 ; T923 décidé autrement : date obligatoire.
Non vérifié : impression du bilan, Excel ouverts ; compte sans droits sur E-28 à E-32 ; rejet et modification d'un déplacement à l'écran ; lecteur d'écran, zoom 200 % ; E-9, E-10.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`, `str(somme)`) ; deux validations simultanées d'un déplacement non éprouvées sur deux connexions.
Laissé par A-18, A-21, S-12 : colonne Excel « Remplace » sans test ; lien vers un corrigé d'un autre site (S2) ; la ligne A-25 dit encore « Contre-passations » ; `essais.tsx` antidate encore.
À ouvrir : recherche sans accents, nom d'article unique sans casse (serveur) ; admin à notre style ; quantité vide à la création d'une commande (T298) ; relecture d'A-16 (concurrence, verrous).
Second poste : base de tests à part, port 5433 (`BAYALA_DB_PORT`), à relancer après un redémarrage (`pg_ctl … start`) ; une base par worktree ; essai : `serveur-essai`, base `bayala_stock_nuit`.
Ménage fait le 3 au matin ; depuis, quatre worktrees et branches fusionnés à retirer (a18, date-du-jour, a21, e19) ; la branche d'A-18 a été poussée sur origin par sa session, sans PR.
À ne pas refaire : deux pytest ensemble sur une même base ; `start_session` sur un tour venu d'un événement ; `pg_ctl` suivi d'un tube ; `uv run` de verifier pendant que `runserver` tourne (il tombe).
À ne pas refaire : commiter sans `-c user.name` (identité du poste prise sans rien dire) ; laisser les enfants écrire `hypotheses.md` en parallèle ; un test à dates fixes sans période (T667).
Décisions (porteur, le 3) : date du jour obligatoire ; T923 ; « Gestionnaire d'entrepôt » ; écrans de l'inventaire ; « repond tous les evidents questions » : T941 accepté, T953 et T955 gardés.
