# En cours — 2026-12-05
Les 4 et 5 : E-34, M-25, A-30, E-37, E-36 dans main, `v0.2.0` poussée ; main vert le 5 (2401 tests du serveur, 1011 du navigateur) ; aucune session enfant ouverte.
En cours : E-38, alléger les écrans (`tache/E-38-alleger-ecrans`, commité, pas fusionné) : textes, lignes serrées, menu repliable, marges, pleine largeur ; suite : « Livrer », A-31 et E-39 proposées.
Ensuite : I-4, répétition générale du démarrage (porteur, `docs/exploitation.md`), puis D-1 à D-9 ; MCP (A-8 à A-10, E-11, D-10) après ; S-6 pas avant 2027-05-15.
Fait, dans main : S-0 à S-5, S-7 à S-13, M-1 à M-25, A-1 à A-7, A-11 à A-30, E-0 à E-10, E-12 à E-37, I-1 à I-3 ; ADR 0023 à 0026 ; ADR 0027 accepté le 4 (A1, B2, C2).
À ouvrir : retirer de l'API les champs d'erreur vides du refus de stock (`disponible`, `manque`, `present_suffit`, `annulation_possible`) ; `docs/interface.md` décrit l'archivage.
E-36, à trancher : avertissement redit au rechargement, au présent (« le stock écrit est de −3 ») ; rien après « Réessayer » (T1063) ; un négatif hors des compteurs du stock.
E-36, à trancher : trait d'union du clavier ailleurs (« -3 sacs » : `LivrerCommande`, `LignesParSite`, `MouvementsArticle`, `BilanPeriode`, `FicheInventaire`) ; site d'un déplacement sans nature.
À décider (porteur) : T852 (magasin à « non », plusieurs entrepôts : choisir l'entrepôt d'un article) ; droit `stock.recevoir_transfert` (ADR 0024) ; signe de la sortie du journal (T891, T915).
À décider (porteur) : natures « envoi » et « réception » d'un déplacement ; gestionnaire d'un seul entrepôt : « Retours », liste vide (T990) ; remplacer un déplacement validé.
À confirmer : T validés par l'orchestrateur dans `choix-techniques.md` (« à confirmer par le porteur ») : vingt-neuf lignes des 2 et 3, plus T930 à T957 (sept lignes, délégation du 3).
À valider : `hypotheses.md` (150 sur 150, plein) : T824 à T828, T840, T841, T850 à T852, T960 à T964, T970 à T972, T975 à T983, T990 à T994, T1010 à T1015.
À valider aussi, dans `choix-techniques.md` faute de place : T1031, T1032 (E-34) ; T1100 à T1102 (E-37) ; T1085 à T1087 (E-36).
Non vérifié : E-36 au clavier hors filtre, correction et entrée ; remplacements seuls, livraison depuis deux sites ; impression du bilan, Excel ouverts ; lecteur d'écran, zoom 200 %.
Non vérifié aussi : compte sans droits sur E-28 à E-35 ; rejet et modification d'un déplacement à l'écran ; E-9, E-10 ; relectures à froid d'E-37 et des retouches d'E-36.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`) ; deux validations simultanées d'un déplacement sur deux connexions.
Laissé : Excel « Remplace » sans test ; lien vers un corrigé d'un autre site (S2) ; `essais.tsx` antidate ; tests retournés de M-25 hors dépôt ; `CHANGELOG.md` jamais créé (`docs/git.md`).
À ouvrir aussi : recherche sans accents, nom d'article unique sans casse ; admin à notre style ; quantité vide à la création d'une commande (T298) ; relecture d'A-16 (concurrence).
À ne pas refaire : deux pytest sur une base ; commit sans `-c user.name` ; enfant qui écrit les fichiers d'état ; brief « accord dans ta session » (le porteur commite dans l'enfant).
Décisions (porteur, 5) : on allège (alertes, explications), cartes gardées ; lignes de commande à 36 px à la souris, 44 au doigt ; menu repliable ; marges d'un cran, pleine largeur ; T1110 à T1118.
