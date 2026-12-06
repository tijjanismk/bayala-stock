# En cours — 2026-12-06 (nuit)
Tâche suivante : D-2, installer le serveur selon l'ADR 0030. But (porteur, le 6) : que le client essaie, données d'essai seules. D-1 faite, commitée (cf10834) ; rien n'est poussé.
Fait le 6 : I-5 (jeux d'essai, fusion `ce06a9e`) ; ADR 0030 (compose sur 189.105.37.99, Caddy de l'hôte, `stock.gi-conseils.cloud`) ; H20 confirmée ; CONTEXT, index ADR, taches à jour.
Serveur (lu le 6, SSH root par la clé du poste) : Ubuntu 26.04.1, 2 vCPU, 7,7 Gio, 94 Go libres, sans swap ; Docker 29.1.3 ; seul `gi-formation` (`/srv/gi-formation`), son Caddy tient 80/443.
Pour D-2 : entrée de gi-formation (127.0.0.1:8080, `trusted_proxies`, coupure) avec accord ; gunicorn, `STATIC_ROOT`, swap, DNS A `stock` (porteur) ; `DOSSIER_IMPORTS` en volume (D-3).
Vérification : main à 2644 verts serveur (le 5) ; navigateur 1151 sur 1156. Le 6, `verifier` arrêté après `migrate` : documents seuls changés, tailles et emoji OK.
Rouges laissés (porteur : « on laisse ça ») : `sites.test.tsx` (3, « Paramètres » plié) et `livraison.test.tsx` (2, mots d'avant E-39).
Incident du 6 : `verifier` a appliqué `referentiels 0005_societe` à la base `bayala_stock` du porteur (attendue par main) ; non défaite.
Reste au plan : A-32, E-45 ; A-34, A-35, E-46, E-47 (PDF) ; A-36 (transit serveur, à cadrer) ; S-14 magasin courant : ADR ; I-4 ; D-2 à D-9.
Bloqué : rien. Non vérifié : écrans d'E-42, E-43, E-44, E-48 avec le vrai serveur ; bons PDF sur papier ; lecteur d'écran, zoom 200 % ; prix de l'offre du VPS.
À ne pas refaire : `verifier.ps1` sur main (il lance `migrate` sur la base du porteur) ; deux pytest sur une même base ; commit sans `-c user.name=tijjanismk`.
À ne pas refaire aussi : toucher au serveur 45.9.188.18 (GardienTV, Sugu : « laisse gardientv en paix ») ; enfant qui écrit `docs/plan/*` ; fusionner du non commité.
Décisions de la session (6) : porteur, le 5 : Docker permis en production, serveur 189.105.37.99, adresse `stock.gi-conseils.cloud` ; le 6 : option A de l'ADR 0030 acceptée.
Décisions du porteur (5) : PDF par le serveur, A4 ou A5, bon de livraison, 5 000 lignes au plus, un seul bouton « Imprimer » ; société dans « Paramètres », logo, imports en onglets.
Acceptées par le porteur le 5 : ADR 0028 (ReportLab 5.0.1) ; ADR 0029 (table d'une ligne, logo dans la base) ; corrections de relecture de M-26 et d'A-33.
À valider (`choix-techniques.md`) : E-41 T1130 à T1134 ; E-42 T1140 ; E-43 T1150 ; nuit T1160 ; E-44 T1170 ; M-26 T1180 ; A-33 T1190, T1210 à T1213 ; E-48 T1200.
Hypothèses plus anciennes : T1031, T1032, T1085 à T1087, T1100 à T1123 ; `hypotheses.md` plein (150 sur 150) : T824 à T1015 ; T930 à T957 « à confirmer ».
Décisions à prendre : EXIF du logo ; transit sur un bon ; signatures A5 ; T852 ; `stock.recevoir_transfert` ; T990 ; T1063 ; « -3 sacs » ; T891, T915 ; remplacer un déplacement validé.
À ouvrir : compte d'essai ; page « Déconnecté » de l'admin ; recherche sans accents ; « Reste à livrer » ; « Nouvelle commande » pour un archivé.
À nettoyer sur demande : worktrees et branches `claude/*` fusionnés ; bases de test `bayala_e44`, `bayala_stock_m26`, `bayala_a33`, `bayala_stock_e48`.
