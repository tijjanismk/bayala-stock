# En cours — 2026-12-05
Le 4 : ménage git ; E-34 (et son filtre « Auteur »), M-25, A-30 dans main. Le 5 : E-37 dans main (archivage caché). Main non poussé. Note du 3 : `docs/plan/note-du-2026-12-03.md`.
En cours : E-36 (écrans du stock négatif) en session enfant Fable 5.2 élevé ; l'API dit `stock_negatif` par ligne et prend `negatifs=true` (T1060 à T1066).
Main : vérification complète avec E-37 le 5 : « Tout est vert », 2401 tests du serveur, 986 du navigateur.
Fait, dans main : S-0 à S-5, S-7 à S-13, M-1 à M-25, A-1 à A-7, A-11 à A-30, E-0 à E-10, E-12 à E-35, E-37, I-1 à I-3 ; ADR 0023 à 0026 ; ADR 0027 accepté le 4 (A1, B2, C2).
Ensuite : E-36, puis I-4 (porteur), D-1 à D-9 ; S-6 pas avant 2027-05-15. Après E-36 : retirer de l'API les champs d'erreur du refus de stock, vides.
Vues au vrai serveur à 320 px : E-27 à E-32 ; E-19 (entrée) ; E-33 (liste, comptage, clôture) ; E-35 (retour) ; E-34 ; E-37. Pas vues : validation d'un inventaire, annulation, livraison avec retours.
À décider (porteur) : T852, magasin à « non » avec plusieurs entrepôts : aucun moyen à l'écran de choisir l'entrepôt d'un article ajouté ou sans stock (tâche d'écran à ouvrir).
À décider (porteur) : droit `stock.recevoir_transfert` encore déclaré (ADR 0024) ; signe de la sortie du journal (T891, T915) ; natures « envoi » et « réception » du journal pour un déplacement.
À décider (porteur) : gestionnaire d'un seul entrepôt : « Retours » au menu, liste vide (T990) ; remplacer un déplacement validé (sorti d'A-18).
À confirmer : T validés par l'orchestrateur dans `choix-techniques.md` (« à confirmer par le porteur ») : vingt-neuf lignes des 2 et 3, plus T930 à T957 (sept lignes, délégation du 3).
À valider : `hypotheses.md` (150 lignes sur 150, plein) : T824 à T828, T840, T841, T850 à T852, T960 à T964, T970 à T972, T975 à T983, T990 à T994 (A-29), T1010 à T1015 (E-35).
À valider aussi, rangés dans `choix-techniques.md` faute de place : T1031, T1032 (E-34, filtre « Auteur ») ; T1100 à T1102 (E-37).
Non vérifié : impression du bilan, Excel ouverts ; compte sans droits sur E-28 à E-35 ; rejet et modification d'un déplacement à l'écran ; lecteur d'écran, zoom 200 % ; E-9, E-10.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`, `str(somme)`) ; deux validations simultanées d'un déplacement non éprouvées sur deux connexions.
Laissé : Excel « Remplace » sans test ; lien vers un corrigé d'un autre site (S2) ; `essais.tsx` antidate ; tests retournés de M-25 hors dépôt ; E-37 : `docs/interface.md`, relecture à froid.
À ouvrir : recherche sans accents, nom d'article unique sans casse (serveur) ; admin à notre style ; quantité vide à la création d'une commande (T298) ; relecture d'A-16 (concurrence, verrous).
Poste : une base de tests par worktree (`BAYALA_DB_NAME`, `README.md`) ; restaurées en local par le porteur : `claude/a18-annuler-remplacer-ee0ae4`, `e3-saisie-commande`, `lucid-ellis`.
À ne pas refaire : deux pytest sur une base ; verifier sous `runserver` ; commit sans `-c user.name` ; enfant qui écrit les fichiers d'état ; brief « accord dans ta session » (relais refusé).
Décisions (porteur, les 4 et 5) : stock négatif (ADR 0027 : A1, B2, C2) ; E-34, M-25, A-30, E-37 fusionnées ; archivage caché à l'écran ; enfants : E en Fable 5.2 élevé, les autres en Opus 5.5.
