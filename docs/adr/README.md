# Index des ADR

Chaque ligne résume une décision et indique les tâches qui doivent la lire.
Un ADR accepté ne se réécrit jamais : un nouvel ADR le complète ou le remplace.
Gabarit : [0000-modele.md](0000-modele.md) ; un nouvel ADR vise 120 lignes au plus.

| ADR | Ce qu'il tranche | Tâches |
|---|---|---|
| [0001](0001-choix-du-stack.md) | Stack : Django 6.1 + django-ninja (API), PostgreSQL 18, React 19 + Vite + TypeScript ; un seul domaine | toutes ; S-6 (Django 6.2) |
| [0002](0002-sites-autorises-et-filtre-central.md) | Rattachement utilisateur–site (`SiteAutorise`) et filtre central `comptes/perimetre.py` | S-3, A-1, M-3, toute route |
| [0003](0003-operations-et-mouvements.md) | Opération et mouvements en insertion seule ; une erreur se répare par une opération inverse | M-2, M-3, M-4 à M-10, M-12, M-13 |
| [0004](0004-calcul-du-stock-et-verrou.md) | `Solde` tenu par déclencheur, jamais négatif (remplacé par 0027), verrouillé par le service ; stock à une date | M-2, M-3, M-11 |
| [0005](0005-journal-d-audit.md) | Journal d'audit par déclencheurs (`audit_journaliser()`), auteur par réglage de session | S-4, S-8, M-6, A-7, A-8 |
| [0006](0006-serveur-mcp.md) | Serveur MCP après la V1, éteint par défaut ; écritures en brouillon validées à l'écran | A-8, A-9, A-10, E-11, D-10 |
| [0007](0007-cle-d-idempotence.md) | Clé d'idempotence `uuid` sur Operation et Commande ; le même geste renvoyé ne s'écrit qu'une fois | M-2, M-3, M-6, écrans d'écriture |
| [0008](0008-verrou-de-la-commande.md) | Verrou de la commande avant les soldes ; commande figée dès la première livraison ou annulation | M-6 à M-9, M-13 |
| [0009](0009-perimetre-en-lecture.md) | Périmètre en lecture et en écriture, sites archivés, transferts vus des deux côtés | S-3, M-10, M-11, A-2 |
| [0010](0010-comptes-et-administration.md) | Comptes, groupes, droits et admin du stock réservés aux superutilisateurs ; comptes désactivés, jamais supprimés ; session, essais, casse | S-7, S-8, S-9, M-12, D-6, D-7 |
| [0011](0011-tests-en-parallele.md) | Suite serveur en parallèle (pytest-xdist, `-n auto --dist loadfile`) dans `verifier` et la CI | toute tâche qui ajoute des tests |
| [0012](0012-compteur-d-echecs-de-connexion.md) | Compteur d'échecs de connexion : table `comptes.EchecConnexion`, empreinte de l'identifiant, 5 échecs en 15 min bloquent 15 min, API et `/admin` ; complète 0010 | S-9, D-7, D-8 |
| [0013](0013-dependances-des-composants-shadcn.md) | Composants shadcn : `radix-ui` et `class-variance-authority`, sans `lucide-react` (icônes des maquettes) ; complète 0001 | E-1 et tout écran |
| [0014](0014-destinations-d-un-envoi.md) | Destinations d'un envoi : qui a `stock.envoyer_transfert` lit les sites non archivés (id, code, nom, nature) par `GET /api/transferts/destinations` ; complète 0009 | A-12, E-7 |
| [0015](0015-commande-magasin-et-depots.md) | Une commande se sert dans le magasin et ses dépôts ; site porté par la `Livraison` (son `Operation`), une par site touché, sans réservation ; le magasin livre depuis ses dépôts avec son propre droit | M-14, M-15, A-13, E-12 ; complété par 0016 ; sa décision A1 remplacée par 0022 |
| [0016](0016-retour-et-lecture-depuis-un-depot.md) | Le magasin enregistre le retour d'une livraison faite depuis un de ses dépôts, remis à ce dépôt, et lit les opérations de livraison et de retour de ses commandes faites depuis ses dépôts ; complète 0015 | A-13, E-12 |
| [0017](0017-codes-generes-unites-et-decimales.md) | Codes générés (`ART-00001`, `MAG-001`, `DEP-001`) sauf le code d'article d'un fichier importé, gardé ; unités dans la table `Unite` gérée dans l'admin ; deux décimales au plus | M-16, E-15, I-1, I-3, I-4 |
| [0018](0018-codes-et-numeros-des-tables.md) | Tout code ou numéro est donné par le serveur, jamais saisi ; numéros des documents = préfixe de trois lettres + clé (`CMD-42`, `LIV-1234`…), rendus dans `numero` ; code client `CLI-00001` ; complète 0017 | M-16, E-15, toute route qui rend un document |
| [0019](0019-reference-externe-de-la-commande.md) | Référence libre et facultative sur la commande (n° de facture ou de commande de l'autre logiciel), non unique ; modifiable après figeage par le seul superutilisateur, au journal d'audit | M-17, A-17, E-18 |
| [0020](0020-modifier-un-document-valide.md) | Dérogation à la règle 7 : le superutilisateur seul modifie un document validé par « annuler et remplacer » (contre-passation + document corrigé, liés), sans rien réécrire ni effacer | M-18 à M-20, A-18, E-19 ; complète 0003 |
| [0021](0021-aucun-emoji-ni-signe-d-alerte.md) | Aucun emoji dans ce que l'application montre ou produit (script dans `verifier`) ; aucun signe dessiné (triangle, croix, coche) dans un message ni sous un champ, l'état se dit en mots ; admin compris ; complète 0013 | E-20, tout écran, toute tâche E |
| [0022](0022-depot-choisi-a-la-commande.md) | Le dépôt se choisit à la commande, pas à la livraison ; remplace la décision A1 de 0015 ; qui peut en changer ; stock montré à la saisie ; le site est une colonne de chaque ligne de commande, le superutilisateur seul livre d'un autre site | M-21, A-19, A-16, E-17, E-24, E-12, M-19 ; « le magasin toujours » remplacé par 0023 |
| [0023](0023-magasin-ses-depots-et-son-stock.md) | Un magasin a toujours un dépôt, créé avec lui, et un réglage `vend_son_stock` : à « non », ni stock ni ligne de commande sur le magasin ; les écrans disent « entrepôt », le code garde `depot` | M-22, A-22, E-28, E-30 ; toute tâche qui écrit sur un site |
| [0024](0024-deplacement-en-brouillon-valide.md) | Un déplacement entre sites se prépare en brouillon et se valide par un droit (`stock.valider_deplacement`) ; la validation écrit l'envoi et la réception ensemble : plus de transit, de réception ni d'écart ; remplace H11 | M-23, A-23, E-29 ; A-18, E-19, A-21 à relire |
| [0025](0025-inventaire-d-un-site.md) | L'inventaire d'un site : comptage par lignes (stock lu et heure gardés), validation par un droit qui écrit les écarts sous la nature `inventaire` ; une ligne dont l'article a bougé se recompte ; partiel permis ; serveur et API, sans écran ; la correction manuelle ne change pas ; remplace H30 | M-24, A-24 ; « aucun écran » complété par 0026 |
| [0026](0026-ecrans-de-l-inventaire.md) | L'inventaire a ses écrans (liste, comptage, validation, clôture), montrés selon les droits de l'ADR 0025, sans changer le serveur ; la correction manuelle ne change pas ; toujours aucun rapport d'inventaire ; complète 0025 | E-33 |
| [0027](0027-stock-negatif-accepte.md) | Le stock peut devenir négatif, partout : aucune écriture refusée faute de stock, contrainte de la base levée (A1) ; avertissement par ligne, sans blocage (B2) ; filtre des négatifs sur le stock et son export (C2) ; remplace le « jamais négatif » de 0004 et H7 | M-25, A-30, E-36 ; M-3, M-7, M-23, M-24, A-3, A-16, écrans de sortie à relire |
| [0028](0028-pdf-produit-par-le-serveur.md) | Les PDF (bons des opérations, fiches, rapports, en A4 ou A5) sont fabriqués par le serveur avec ReportLab 5.0, par la même requête que l'écran ; complète l'ADR 0001 (« sans outil PDF en V1 ») | tâches d'impression et de PDF à venir |
| [0029](0029-fiche-de-la-societe.md) | La société a une fiche (table d'une ligne : nom, adresse, téléphone, NIF, RCCM, logo gardé dans la base), modifiée par le superutilisateur seul ; elle nourrit l'en-tête des PDF | M-26, A-32, E-45, A-33 |
| [0030](0030-deploiement.md) | Production en compose Docker sur le VPS 189.105.37.99 (avec gi-formation), derrière un Caddy de l'hôte qui tient 80 et 443 ; `stock.gi-conseils.cloud` ; sans Docker en développement et en CI ; complète 0001 | D-2 à D-5, D-7, D-10 |
| [0032](0032-magasin-de-travail.md) | Magasins autorisés sur le compte et magasin courant de la session | S-14 |
