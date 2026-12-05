# En cours — 2026-12-06 (nuit du 5 au 6)
Dans main, pas poussés : A-31, E-39, E-40, puis E-41, E-42, E-43 fusionnées la nuit (`b8bfb35`). Vérification : 2483 serveur verts, navigateur 1099 sur 1104, construction OK.
Rouges laissés (porteur : « on laisse ça ») : `sites.test.tsx` (3, « Paramètres » plié) et `livraison.test.tsx` (2, mots d'avant E-39) : pas de « Tout est vert » tant qu'ils restent.
Ensuite : E-44 (palette : Entrée et Correction préremplies, derniers ouverts, identifiant seul) ; I-4, répétition générale, D-1 à D-9 ; MCP après ; S-6 pas avant 2027-05-15.
Fait, dans main : S-0 à S-5, S-7 à S-13, M-1 à M-25, A-1 à A-7, A-11 à A-31, E-0 à E-10, E-12 à E-43, I-1 à I-3 ; ADR 0023 à 0027.
À ouvrir : champs d'erreur vides du refus de stock dans l'API ; `docs/interface.md` décrit l'archivage ; admin : pages du mot de passe et « Déconnecté » (`registration/`).
E-36, à trancher : avertissement redit au rechargement, au présent (« le stock écrit est de −3 ») ; rien après « Réessayer » (T1063) ; un négatif hors des compteurs du stock.
E-36, à trancher : trait d'union du clavier ailleurs (« -3 sacs » : `LivrerCommande`, `LignesParSite`, `MouvementsArticle`, `BilanPeriode`, `FicheInventaire`) ; site d'un déplacement sans nature.
À décider (porteur) : T852 (magasin à « non », plusieurs entrepôts : choisir l'entrepôt d'un article) ; droit `stock.recevoir_transfert` (ADR 0024) ; signe de la sortie du journal (T891, T915).
À décider (porteur) : natures « envoi » et « réception » d'un déplacement ; gestionnaire d'un seul entrepôt : « Retours », liste vide (T990) ; remplacer un déplacement validé.
À confirmer : T validés par l'orchestrateur dans `choix-techniques.md` (« à confirmer par le porteur ») : vingt-neuf lignes des 2 et 3, plus T930 à T957 (sept lignes, délégation du 3).
À valider : `hypotheses.md` (150 sur 150, plein) : T824 à T828, T840, T841, T850 à T852, T960 à T964, T970 à T972, T975 à T983, T990 à T994, T1010 à T1015.
À valider aussi (`choix-techniques.md`) : T1031, T1032 ; T1085 à T1087 ; T1100 à T1102 ; T1110 à T1123 ; E-41 T1130, E-42 T1140, E-43 T1150, nuit T1160 (délégation).
Non vérifié : E-42 et E-43 avec le vrai serveur (aucun compte d'essai dans le dépôt, vus sur réseau simulé) ; lecteur d'écran, zoom 200 % ; E-36 au clavier hors filtre.
Non vérifié aussi : compte sans droits sur E-28 à E-35 ; rejet et modification d'un déplacement à l'écran ; E-9, E-10 ; relectures à froid d'E-37 et des retouches d'E-36.
Signalé, non reproduit : sous-total « None » d'un groupe tout en transit (`rapports/tri.py`) ; deux validations simultanées d'un déplacement sur deux connexions.
Laissé : Excel « Remplace » sans test ; lien vers un corrigé d'un autre site (S2) ; `essais.tsx` antidate ; tests retournés de M-25 hors dépôt ; `CHANGELOG.md` jamais créé (`docs/git.md`).
À ouvrir aussi : recherche sans accents ; quantité vide à la création (T298) ; « Reste à livrer » compte des lignes ; palette : « Nouvelle commande » pour un archivé ; compte d'essai.
À ne pas refaire : deux pytest sur une base ; commit sans `-c user.name` ; enfant qui écrit les fichiers d'état ; brief « accord dans ta session » (le porteur commite dans l'enfant).
Décisions (porteur, 5) : A-31 puis E-39 ; « on laisse ça » (5 rouges) ; E-41 à E-44, palette sans dépendance, identifiant seul ; nuit : « tu tranches et tu notes », « commite et fusionne ».
