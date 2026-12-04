# En cours — 2026-12-04
Le 4 : ménage fait (seul `main` en local, aucun worktree) ; E-34 fusionnée ; stock négatif repris en sessions enfants. Note du 3 : `docs/plan/note-du-2026-12-03.md`.
En cours (sessions enfants, un worktree chacune) : M-25 sur `claude/m25-stock-negatif-4c2ecf`, puis A-30 (Opus 5.5), puis E-36 (Fable 5.2), chacune après la fusion de la précédente.
Main : vérification complète avec E-34 fusionnée le 4 : « Tout est vert », 2352 tests du serveur, 981 du navigateur ; main local en avance sur origin, non poussé.
Fait, dans main : S-0 à S-5, S-7 à S-13, M-1 à M-24, A-1 à A-7, A-11 à A-29, E-0 à E-10, E-12 à E-35, I-1 à I-3 ; ADR 0023 à 0026 ; ADR 0027 accepté sur la branche de M-25.
Ensuite : I-4 (porteur), D-1 à D-9, S-6 pas avant 2027-05-15. ADR 0027 accepté le 4 : A1 (négatif permis partout), B2 (avertir sans bloquer), C2 (filtre des négatifs).
Vues au vrai serveur à 320 px : E-27 à E-32 ; E-19 (entrée) ; E-33 (liste, comptage, clôture) ; E-35 (retour) ; E-34. Pas vues : validation d'un inventaire, annulation, livraison avec retours.
À décider (porteur) : T852, magasin à « non » avec plusieurs entrepôts : aucun moyen à l'écran de choisir l'entrepôt d'un article ajouté ou sans stock (tâche d'écran à ouvrir).
À décider (porteur) : droit `stock.recevoir_transfert` encore déclaré (ADR 0024) ; signe de la sortie du journal (T891, T915) ; natures « envoi » et « réception » du journal pour un déplacement.
À décider (porteur) : E-34, filtre « auteur » absent de l'écran ; gestionnaire d'un seul entrepôt : « Retours » au menu, liste vide (T990) ; remplacer un déplacement validé (sorti d'A-18).
À confirmer : T validés par l'orchestrateur dans `choix-techniques.md` (« à confirmer par le porteur ») : vingt-neuf lignes des 2 et 3, plus T930 à T957 (sept lignes, délégation du 3).
À valider : `hypotheses.md` (150 lignes sur 150, plein) : T824 à T828, T840, T841, T850 à T852, T960 à T964, T970 à T972, T975 à T983, T990 à T994 (A-29), T1010 à T1015 (E-35).
Non vérifié : impression du bilan, Excel ouverts ; compte sans droits sur E-28 à E-35 ; rejet et modification d'un déplacement à l'écran ; lecteur d'écran, zoom 200 % ; E-9, E-10.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`, `str(somme)`) ; deux validations simultanées d'un déplacement non éprouvées sur deux connexions.
Laissé par A-18, A-21, S-12 : colonne Excel « Remplace » sans test ; lien vers un corrigé d'un autre site (S2) ; la ligne A-25 dit encore « Contre-passations » ; `essais.tsx` antidate encore.
À ouvrir : recherche sans accents, nom d'article unique sans casse (serveur) ; admin à notre style ; quantité vide à la création d'une commande (T298) ; relecture d'A-16 (concurrence, verrous).
Poste : base de tests à soi par worktree (`BAYALA_DB_NAME`, `README.md`) ; sur origin seulement : `claude/e3-saisie-commande-cee69c`, `claude/lucid-ellis-8f35a8` (effacées en local le 4).
À ne pas refaire : deux pytest ensemble sur une même base ; `uv run` de verifier pendant que `runserver` tourne (il tombe) ; croire qu'un worktree neuf part du main local (le vérifier).
À ne pas refaire : commiter sans `-c user.name` ; laisser des sessions enfant écrire `hypotheses.md`, `taches.md` ou `en-cours.md` : le parent les tient, chaque enfant a sa plage de T.
Décisions (porteur, le 4) : ménage git ; stock négatif repris (ADR 0027 : A1, B2, C2) ; E-34 fusionnée ; enfants : E en Fable 5.2 élevé, M-25 aussi, les autres en Opus 5.5 élevé.
