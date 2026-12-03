# En cours — 2026-12-03
Tâches en cours le 3 au soir : A-29 puis E-34 (liste des retours), E-35 (suite d'E-19), sessions enfant. Main : verifier vert sur l'ensemble, 2295 tests du serveur, 922 du navigateur.
Fait, dans main : S-0 à S-5, S-7 à S-13, M-1 à M-24, A-1 à A-7, A-11 à A-28, E-0 à E-10, E-12 à E-33, I-1 à I-3 ; ADR 0023 à 0026 (0026 : écrans de l'inventaire, accepté le 3).
Vues au vrai serveur à 320 px : E-27 à E-32 ; E-19 (entrée : fiche, refus, envoi, annonce) ; E-33 (liste, ouverture, comptage, clôture ; validation non jouée ; focus perdu après la clôture).
Décidé par le porteur le 3 : finir A-29, E-34, E-35, puis pousser main. Ensuite : I-4 (porteur), D-1 à D-9, S-6. Numéros T réservés : A-29 T990 à T999, E-34 T1000 à T1009, E-35 T1010 à T1019.
E-19 ne modifie que l'entrée, la correction et la livraison sans retour ; A-28 a donné les lectures ; E-35 fait le retour, l'annulation, la livraison avec retours ; stock initial : jamais à l'écran.
À décider (porteur) : T852, magasin à « non » avec plusieurs entrepôts : aucun moyen à l'écran de choisir l'entrepôt d'un article ajouté ou sans stock (tâche d'écran à ouvrir).
À décider (porteur) : droit `stock.recevoir_transfert` encore déclaré (ADR 0024) ; signe de la sortie du journal (T891, T915) ; natures « envoi » et « réception » du journal pour un déplacement.
Mis de côté (porteur, le 3) : stock négatif accepté, ADR 0027 proposé, plan écrit (M-25, A-30, E-36), rien à coder avant son accord. À décider : branches d'origin ; remplacer un déplacement validé.
À confirmer : T validés par l'orchestrateur dans `choix-techniques.md` (« à confirmer par le porteur ») : vingt-neuf lignes des 2 et 3, plus T930 à T957 (sept lignes, délégation du 3).
À valider : `hypotheses.md` (148 lignes sur 150) : T824 à T828, T840, T841, T850 à T852, T960 à T964 (A-28), T970 à T972 (S-13), T975 à T983 (E-33 ; T976 confirmation, T978 heure du comptage).
Non vérifié : impression du bilan, Excel ouverts ; compte sans droits sur E-28 à E-32 ; rejet et modification d'un déplacement à l'écran ; lecteur d'écran, zoom 200 % ; E-9, E-10.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`, `str(somme)`) ; deux validations simultanées d'un déplacement non éprouvées sur deux connexions.
Laissé par A-18, A-21, S-12 : colonne Excel « Remplace » sans test ; lien vers un corrigé d'un autre site (S2) ; la ligne A-25 dit encore « Contre-passations » ; `essais.tsx` antidate encore.
À ouvrir : recherche sans accents, nom d'article unique sans casse (serveur) ; admin à notre style ; quantité vide à la création d'une commande (T298) ; relecture d'A-16 (concurrence, verrous).
Second poste : base de tests à part, port 5433 (`BAYALA_DB_PORT`), à relancer après un redémarrage (`pg_ctl … start`) ; une base par worktree ; essai : `serveur-essai`, base `bayala_stock_nuit`.
Ménage fait le 3 au matin ; depuis, quatre worktrees et branches fusionnés à retirer (a18, date-du-jour, a21, e19) ; la branche d'A-18 a été poussée sur origin par sa session, sans PR.
À ne pas refaire : deux pytest ensemble sur une même base ; `start_session` sur un tour venu d'un événement ; `pg_ctl` suivi d'un tube ; `uv run` de verifier pendant que `runserver` tourne (il tombe).
À ne pas refaire : commiter sans `-c user.name` (identité du poste prise sans rien dire) ; laisser les enfants écrire `hypotheses.md` en parallèle ; un test à dates fixes sans période (T667).
Décisions (porteur, le 3) : date du jour obligatoire ; T923 ; « Gestionnaire d'entrepôt » ; écrans de l'inventaire ; « repond tous les evidents questions » : T941 accepté, T953 et T955 gardés.
