# En cours — 2026-12-03 au soir
Passation : lire `docs/plan/note-du-2026-12-03.md`. Session arrêtée par le porteur, main poussé ; le second poste est effacé ensuite : tout est dans le dépôt.
Tâche en cours : E-34 (écran de la liste des retours), non finie, non relue, non vérifiée, sur `claude/e34-liste-retours-ecran-df2c6d` (poussée, pas dans main) : la finir, verifier, relire, fusionner.
Main : dernière vérification complète à `0098848`, « Tout est vert », 2352 tests du serveur, 946 du navigateur ; les commits de documents faits après n'ont pas été revérifiés (demande du porteur).
Fait, dans main : S-0 à S-5, S-7 à S-13, M-1 à M-24, A-1 à A-7, A-11 à A-29, E-0 à E-10, E-12 à E-33, E-35, I-1 à I-3 ; ADR 0023 à 0026 ; ADR 0027 proposé (stock négatif).
Ensuite : I-4 (porteur), D-1 à D-9, S-6 pas avant 2027-05-15. Mis de côté par le porteur : stock négatif (M-25, A-30, E-36), rien à coder avant son accord sur le périmètre de l'ADR 0027.
Vues au vrai serveur à 320 px : E-27 à E-32 ; E-19 (entrée) ; E-33 (liste, ouverture, comptage, clôture) ; E-35 (retour). Pas vues : validation d'un inventaire, annulation, livraison avec retours.
À décider (porteur) : T852, magasin à « non » avec plusieurs entrepôts : aucun moyen à l'écran de choisir l'entrepôt d'un article ajouté ou sans stock (tâche d'écran à ouvrir).
À décider (porteur) : droit `stock.recevoir_transfert` encore déclaré (ADR 0024) ; signe de la sortie du journal (T891, T915) ; natures « envoi » et « réception » du journal pour un déplacement.
À décider (porteur) : périmètre de l'ADR 0027 ; remplacer un déplacement validé (sorti d'A-18) ; branches restées sur origin, fusionnées ou non (`e3-saisie-commande`, `lucid-ellis`).
À confirmer : T validés par l'orchestrateur dans `choix-techniques.md` (« à confirmer par le porteur ») : vingt-neuf lignes des 2 et 3, plus T930 à T957 (sept lignes, délégation du 3).
À valider : `hypotheses.md` (150 lignes sur 150, plein) : T824 à T828, T840, T841, T850 à T852, T960 à T964, T970 à T972, T975 à T983, T990 à T994 (A-29), T1010 à T1015 (E-35).
Non vérifié : impression du bilan, Excel ouverts ; compte sans droits sur E-28 à E-35 ; rejet et modification d'un déplacement à l'écran ; lecteur d'écran, zoom 200 % ; E-9, E-10.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`, `str(somme)`) ; deux validations simultanées d'un déplacement non éprouvées sur deux connexions.
Laissé par A-18, A-21, S-12 : colonne Excel « Remplace » sans test ; lien vers un corrigé d'un autre site (S2) ; la ligne A-25 dit encore « Contre-passations » ; `essais.tsx` antidate encore.
À ouvrir : recherche sans accents, nom d'article unique sans casse (serveur) ; admin à notre style ; quantité vide à la création d'une commande (T298) ; relecture d'A-16 (concurrence, verrous).
Poste neuf : `README.md` ; base de tests sur un port à soi (`BAYALA_DB_PORT`), une base par worktree (`BAYALA_DB_NAME`) ; `serveur-essai` de `.claude/launch.json` à adapter ; comptes à recréer.
À ne pas refaire : deux pytest ensemble sur une même base ; `uv run` de verifier pendant que `runserver` tourne (il tombe) ; croire qu'un worktree neuf part du main local (le vérifier).
À ne pas refaire : commiter sans `-c user.name` (identité du poste prise sans rien dire) ; laisser des sessions enfant écrire `hypotheses.md` ou `taches.md` en parallèle (conflits).
Décisions (porteur, le 3) : date du jour obligatoire ; T923 ; « Gestionnaire d'entrepôt » ; écrans de l'inventaire ; liste des retours ; stock négatif mis de côté ; arrêt et push le soir.
