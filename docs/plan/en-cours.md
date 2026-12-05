# En cours — 2026-12-05 (soir)
Tâche suivante (porteur : « on clear, on commence le déploiement ») : D-1, décider le déploiement (ADR à numéroter), puis D-2 à D-9. Branche : main (voir git log) ; rien n'est poussé.
Fait le 5, dans main : E-40 à E-44, E-48, pages du mot de passe d'E-41, M-26 (société), A-33 (bons PDF avec l'en-tête de la société) ; ADR 0028 (PDF par le serveur) et 0029 (société) acceptés.
Vérification de main, à la main dans l'ordre de `verifier` : emoji, lint, format, migrations manquantes, contrat OK ; serveur 2634 verts ; navigateur 1151 sur 1156 ; construction OK.
Rouges laissés (porteur : « on laisse ça ») : `sites.test.tsx` (3, « Paramètres » plié) et `livraison.test.tsx` (2, mots d'avant E-39). Non lancé : `migrate` et `check` (pas de base à moi sur main).
En vol : rien. Toutes les sessions enfants ont fini et leurs branches sont dans main (dernière fusion : A-33, voir git log) ; aucune n'est poussée.
Reste au plan : A-32, E-45 (société, imports en onglets ; place de « Sites » à trancher) ; A-34, A-35, E-46, E-47 (PDF) ; A-36 (transit côté serveur, à cadrer) ; S-14 magasin courant : ADR ; I-4.
Pour D-1 : la production gagne `reportlab` et `pillow` (`uv sync` suffit, rien sur le système) ; logo en base ; `DOSSIER_IMPORTS` sur disque, à sauvegarder (D-3) ; « pas de Docker » à confirmer.
Bloqué : rien. Non vérifié : aucun écran d'E-42, E-43, E-44, E-48 vu avec le vrai serveur (aucun compte d'essai, réseau simulé) ; bons PDF jamais imprimés sur papier ; lecteur d'écran, zoom 200 %.
À ne pas refaire : deux pytest sur une même base ; `migrate` sur la base du porteur sans demande ; commit sans `-c user.name=tijjanismk` ; `en-cours.md` au-delà de 20 lignes (arrête `verifier`).
À ne pas refaire aussi : enfant qui écrit `docs/plan/*` ou `choix-techniques.md` (conflits à la fusion) ; fusionner un travail qu'une session n'a pas commité ; plages de numéros T trop serrées.
Décisions du porteur (5) : PDF fabriqué par le serveur, A4 ou A5 au choix, bon mis en forme, bon de livraison (cadrage revu), 5 000 lignes au plus par rapport et par bon, un seul bouton « Imprimer ».
Décisions du porteur (5), suite : société dans « Paramètres », imports en onglets, logo, superutilisateur seul ; « transit » retiré des écrans ; magasin courant (S-14).
Proposées par l'assistant, acceptées par le porteur le 5 : ADR 0028 (ReportLab 5.0.1) ; ADR 0029 (table d'une ligne, logo dans la base) ; corrections de relecture avant la fusion de M-26 et d'A-33.
À valider (`choix-techniques.md`) : E-41 T1130 à T1134 ; E-42 T1140 ; E-43 T1150 ; nuit T1160 ; E-44 T1170 ; M-26 T1180 (à T1189, T1197, T1198) ; A-33 T1190 (à T1196, T1210 à T1213) ; E-48 T1200.
Hypothèses plus anciennes : T1031, T1032, T1085 à T1087, T1100 à T1102, T1110 à T1123 ; `hypotheses.md` (150 sur 150, plein) : T824 à T1015 ; T « à confirmer » des 2 et 3, dont T930 à T957.
Décisions à prendre : EXIF d'une photo prise comme logo ; lignes en transit sur un bon (A-36) ; signatures seules en dernière page A5 ; T852 ; droit `stock.recevoir_transfert` ; T990.
Décisions à prendre (E-36) : avertissement redit au rechargement (T1063) ; trait d'union du clavier (« -3 sacs ») ; signe de la sortie du journal (T891, T915) ; remplacer un déplacement validé.
À ouvrir : compte d'essai dans le dépôt ; page « Déconnecté » de l'admin ; recherche sans accents ; « Reste à livrer » compte des lignes ; palette : « Nouvelle commande » pour un archivé.
À nettoyer sur demande : worktrees et branches `claude/*` fusionnés (E-41 à E-44, E-48, M-26, A-33) ; bases de test `bayala_e44`, `bayala_stock_m26`, `bayala_a33`, `bayala_stock_e48`.
