# Plan de tâches

Une ligne par tâche ; chacune tient en une session (une demi-journée au
plus). Préfixes : S socle, M métier, E écrans, A API, I import des
données existantes, D déploiement et pilote. États : à faire, en cours,
fait. Ordre : socle, métier testé sans interface, API, écrans, import,
déploiement, pilote. Une tâche dont on ne sait pas écrire les critères
d'acceptation est mal découpée : on la redécoupe, on ne la commence pas.

Statut du plan : proposé et **accepté le 2026-11-22**, avec le
[schéma des données](../schema-donnees.md) et les ADR 0002 à 0006. Les
tâches du serveur MCP, prévu après la V1, sont dans une section à part, en
fin de fichier. Les corrections B1 à B12 de la
[critique de fin de phase](../revues/2026-11-22-architecture-phase3.md) sont
reportées dans les lignes et marquées (B n) ; elles sont acceptées le
2026-11-22 avec les ADR 0007 à 0009. La séance de décisions du
2026-11-23 (`journal.md`) ajoute S-7 à S-9, M-12 et M-13, coupe E-1 en E-1
et E-1b, et complète A-2, A-3, A-4, E-8, I-3, I-4 et D-6. Ordre : S-7
d'abord (son message des sites archivés touche les tests du stock et des
commandes), puis M-12 et M-13, possibles en parallèle, avant A-1 ; S-8
quand on veut ; S-9 avant D-7 ; jamais deux tâches des comptes à la fois.

Le 2026-11-28, le porteur infirme H2 (`journal.md`) : une commande se sert dans
le magasin et dans ses dépôts. M-14, M-15, A-13 et E-12 s'ajoutent, dans cet
ordre, avant l'import ; E-5 se fait avec E-12. L'ADR 0015 est accepté le même
jour (M-14) : les critères de M-15 et A-13 le suivent.

Les tâches faites sont dans [taches-archive.md](taches-archive.md) (43 lignes,
sorties le 2026-11-28) : on y cherche, on ne la charge pas. Restent ouvertes
chez elles, faute de vrai serveur et de compte : les chronométrages d'E-3
(10 lignes), d'E-4 (une livraison) et d'E-8 (fiche article), à refaire
contre le vrai serveur avec E-12 et D-8 ; pour E-2, le vrai serveur, Tab sous
la barre de validation, création rapide dans un navigateur.

Règles valables pour toutes les tâches :
- chaque tâche finit par « Tout est vert » de `scripts/verifier.*` ; ce
  critère n'est pas répété dans les lignes ;
- au plus une migration par tâche ; la table créée est celle du schéma
  accepté ;
- un droit nouveau se déclare dans son modèle et s'ajoute à la commande
  `initialiser_groupes` (S-5) ;
- une route nouvelle déclare sa porte et passe le test de balayage (A-1,
  ADR 0002) ; une route qui change régénère les types (`npm run api`) ;
- toute bibliothèque nouvelle (formulaires, tableaux, graphiques,
  Playwright…) passe d'abord par un ADR (ADR 0001) ; les vérifications à
  l'écran se font dans le panneau de prévisualisation, aux largeurs 320 et
  375 px, et sont notées dans `en-cours.md` ;
- toute route qui crée une opération ou une commande exige une clé
  d'idempotence ; tout écran d'écriture crée la sienne à l'ouverture du
  formulaire et la renvoie telle quelle à chaque essai (ADR 0007) ;
- sans date réelle, une route d'écriture prend l'heure du serveur ; un
  écran d'écriture ne montre le champ date qu'avec `stock.antidater`
  (porteur, 2026-11-23) ;
- E-1 peut commencer dès que S-5 est fait ; S-6 se fait à sa date, où qu'en
  soit le reste.

| Id | Titre | Description | Critères d'acceptation | État |
|---|---|---|---|---|
| S-6 | Passage à Django 6.2 LTS (tâche datée) | Échéance : entre le 2027-05-15 et le 2027-09-30 ; Django 6.1 n'est plus supporté en décembre 2027 (ADR 0001). On prend une 6.2.x publiée depuis plus d'un mois, et on vérifie le jour même sur PyPI que django-ninja, pytest-django et psycopg déclarent 6.2. Une dépendance à changer passe par un ADR. | `uv.lock` contient Django 6.2.x ; ni `manage.py check` ni les tests ne montrent d'avertissement de dépréciation venant de Django (`python -Wd`) ; `verifier` vert en local et en CI ; production mise à jour par la procédure de D-4, `/api/sante` répond ; `README.md`, `CONTEXT.md` et `CLAUDE.md` disent 6.2 ; date du passage notée. | à faire (pas avant le 2027-05-15) |
| E-5 | Retours | Depuis une livraison : lignes, quantités, motif, et cause : retour du client ou erreur de saisie (B12). | Une quantité au-delà du livré est refusée par le serveur et l'erreur s'affiche sur la ligne (test) ; un motif manquant est signalé (test) ; 320 px et clavier vérifiés. | à faire : arrêtée par le porteur le 2026-11-28 en cours de code (session `e-5-retours`, branche `claude/lucid-ellis-8f35a8` : neuf fichiers non commités, ni relus ni fusionnés) ; se fait avec E-12, le retour devant revenir au site d'où la marchandise est sortie |
| E-9 | Rapports des commandes et des clients | Écrans des rapports de A-6, avec filtres, impression et export. | Le rapport client d'un mois s'imprime ou s'exporte en moins d'une minute (chronométré, noté) ; l'Excel s'ouvre sans retouche (vérifié) ; 320 px vérifié. | écrans dans `main` le 2026-11-28 (relus, `docs/revues/2026-11-28-ecrans-e9.md`, reprises corrigées, T305 à T312) ; deux critères sur trois non vérifiés : chronométrage et Excel ouvert sans retouche (vrai serveur et compte requis). `/rapports` (sections selon les droits, place d'E-10) et trois écrans (`frontend/src/rapports/`) : filtres dans l'adresse, impression, export qui affiche un refus. 42 tests (filtres, export sans pagination, 401, 403, 404, 422, 500, panne, page 2 en échec, vides, adresse et date impossibles, double clic, impression lancée) ; tsc, eslint, prettier, suite du navigateur verts (444). 320 px vérifié sur réseau simulé (aucun défilement horizontal, 44 px mesurés sur le rapport client). Non vérifié aussi : vrai téléchargement, A4 réel, clavier, lecteur d'écran. Cartes de la maquette absentes de l'API (T307) |
| E-10 | Rapports des mouvements, des transferts et de l'audit | Écrans des rapports de A-5 et A-7 : journal des mouvements, corrections, ruptures, transit et écarts, journal d'audit. | Les filtres sont appliqués par le serveur (test) ; le journal d'audit est absent sans le droit (test) ; impression et export vérifiés ; 320 px vérifié. | en partie, dans `main` le 2026-11-28 (436de20 ; relu, `docs/revues/2026-11-28-ecrans-e10.md`, corrections comprises) : six écrans (`/rapports/mouvements`, `corrections`, `ruptures`, `transit`, `ecarts`, `audit`) ; tenus en tests (`rapports-e10.test.tsx`, 64 tests) : filtres appliqués par le serveur, journal d'audit absent sans le droit ; 320 px vérifié sur réseau simulé. **Non vérifiés** : impression (l'outil de la session ne l'émule pas ; elle ne sort que les lignes chargées) et Excel ouvert (pas de vrai serveur ni de compte) ; le critère « impression et export vérifiés » n'est pas tenu. Corrections de la relecture du 28 faites (T328). À trancher : ordre du journal (le serveur rend du plus ancien au plus récent), filtre auteur sans liste (T325), contenu des instantanés de l'audit. T325 à T328. |
| M-15 | Modèle : chaque quantité livrée porte son site | Selon l'ADR 0015 (A1) : une migration `commandes` ; le service de livraison accepte, pour le site de chaque `Operation` de nature `livraison`, le magasin de la commande ou l'un de ses dépôts rattachés (jamais `LigneCommande`, qui reste sans site) ; la règle « le site de la livraison est le magasin de la commande » (T102) et les déclencheurs qui la tiennent sont remplacés par « le site est le magasin ou l'un de ses dépôts » ; un seul geste de livraison peut créer plusieurs `Livraison` (une par site touché) dans la même transaction ; règles pures dans `backend/metier/`, testées sans base. | Une livraison depuis un dépôt du magasin écrit ses mouvements sur ce dépôt (test) ; un dépôt d'un autre magasin est refusé par la base et par le métier (tests) ; une ligne servie par deux sites (deux `Livraison` d'un même geste) garde un reste à livrer juste (test) ; les commandes d'avant la migration restent lisibles (test). | fait (T340, T341) |
| A-13 | Serveur et API : livrer, annuler et reprendre par site | Selon l'ADR 0015 (A1, B1) : le service de livraison contrôle le stock site par site et verrouille dans l'ordre (T70), en créant au besoin plusieurs `Livraison` dans la même transaction ; une route dit où se trouve un article dans le magasin et ses dépôts (lecture seule, pour l'écran de commande, sans rien réserver) ; le retour revient au site d'où la marchandise est sortie ; `commandes.livrer` reste au groupe Magasin, périmètre de `comptes/perimetre.py` élargi au magasin et à ses dépôts pour ce seul geste (ADR 0002, 0009) ; clé d'idempotence inchangée (ADR 0007) ; rapports : le site des lignes livrées. Types régénérés. | Refus de stock dit par site et par ligne (test) ; un compte du magasin livre depuis un de ses dépôts sans y être rattaché par `SiteAutorise` (test) ; un compte hors du magasin et de ses dépôts reçoit 403 ou 404 (balayage) ; livraison d'une ligne depuis deux sites en une transaction, deux `Livraison` créées (test) ; retour remis dans le site d'origine (test) ; la route des emplacements d'un article ne montre que le magasin et ses dépôts (test). | à faire |
| E-12 | Écrans : commande, livraison et retours avec les dépôts | Reprise d'E-3 (au choix d'un article, le stock par site et la répartition de la quantité), d'E-4 (livrer site par site, manque affiché par site) et écriture d'E-5 (retours, site d'origine proposé). L'écran ne calcule rien : stock, reste et manque viennent du serveur. | Saisir une ligne servie par deux dépôts au clavier (test) ; le manque s'affiche par site (test) ; un retour propose le site d'origine (test) ; critères d'E-5 repris (quantité au-delà du livré refusée sur la ligne, motif manquant signalé) ; 320 px et clavier vérifiés ; dix lignes chronométrées contre le vrai serveur, notées. | à faire |
| I-1 | Import Excel commun et import des articles | Le serveur lit un `.xlsx` (openpyxl), contrôle chaque ligne, montre un aperçu sans rien écrire, puis valide le tout en une transaction ; le fichier reste sur le disque, son empreinte est gardée ; gabarit Excel fourni ; écran d'import ; droit `importer_referentiels`. | Fichier avec erreurs : rien n'est écrit, chaque erreur donne la ligne et la colonne (test) ; aperçu puis validation crée les articles, journalisés (test) ; un code déjà connu est signalé et ignoré (test) ; le même fichier relancé n'importe rien une seconde fois (empreinte, test) ; un fichier qui n'est pas un `.xlsx` est refusé avec un message (test). | fait (2026-11-28, `claude/i1-import-articles-c61443` ; T350 à T352) |
| I-2 | Import des clients | Même mécanisme ; nom, téléphone et quartier seulement (H27). | Les colonnes en trop sont signalées et jamais stockées (test) ; un doublon nom + téléphone est signalé, pas créé (T27, test). | à faire |
| I-3 | Import du stock initial d'un site | Même mécanisme ; écrit l'opération de M-5. | Un article inconnu est listé et rien n'est écrit (test) ; une quantité invalide est refusée avec sa ligne (test) ; un site qui a déjà une opération est refusé (test) ; aperçu et rapport de contrôle imprimable : nombre d'articles et total des quantités, comparés au fichier (test). Une case de quantité vide vaut zéro, et le rapport de contrôle compte les cases vides à part (test, H61) ; un fichier déjà importé pour un autre site est refusé (test, H61). | fait (2026-11-28, `claude/objective-boyd-53df2e` ; T375, T376) |
| I-4 | Répétition générale du démarrage | Sur une copie de la base, avec les vrais fichiers : articles, clients, puis stock initial de chaque site. Liste de contrôle du jour J écrite dans `docs/exploitation.md`. | Tous les sites importés sans erreur sur la copie ; totaux par site identiques aux fichiers source (rapport de contrôle) ; durée totale notée ; anomalies des fichiers listées et remises au porteur. La liste du jour J impose le stock initial de chaque site avant toute opération sur lui (H34, T92). | à faire |
| D-1 | Décider le déploiement (ADR à numéroter) | Question du porteur : « pas de Docker » vaut-il aussi en production ? VPS ou tunnel (H20) ? Options : services natifs (systemd, gunicorn, Caddy, PostgreSQL par apt) ; compose Docker, comme le prévoyait l'ADR 0001 ; serveur local exposé par un tunnel. | ADR de déploiement accepté ; s'il retient « sans Docker », il remplace la partie « Déploiement » de l'ADR 0001 et les deux statuts le disent ; serveur choisi, taille et coût mensuel notés ; H20 confirmée ou infirmée. | à faire |
| D-2 | Installer le serveur | Selon l'ADR de déploiement (D-1) : installation écrite et rejouable, HTTPS, service qui redémarre seul ; rôle PostgreSQL de l'application sans TRUNCATE ni propriété des tables (ADR 0003) ; `docs/exploitation.md` (installer). | `manage.py check --deploy` sans avertissement ; `/api/sante` répond en HTTPS depuis un portable de site ; après un redémarrage du serveur, l'application revient seule ; TRUNCATE et UPDATE d'une opération refusés au rôle de l'application en production (vérifié) ; installation rejouée sur une machine vierge en suivant le document. | à faire |
| D-3 | Sauvegarde et restauration (ADR à numéroter) | Sauvegarde quotidienne copiée hors du serveur ; durée de conservation décidée avec le porteur (H28) ; alerte si elle manque ; restauration jouée. | Sauvegarde présente hors du serveur trois jours de suite ; une sauvegarde restaurée sur un serveur vierge avant la mise en service, `verifier_soldes` sans écart sur la base restaurée, durée notée (critère « Restauration ») ; alerte reçue quand on coupe la sauvegarde un jour (essai) ; procédure dans `docs/exploitation.md`. | à faire |
| D-4 | Mise à jour et contrôle de nuit | Procédure de mise à jour (étiquette, migrations, construction de l'interface, redémarrage), avec retour arrière par la sauvegarde d'avant ; `verifier_soldes` chaque nuit, avec alerte ; journal des erreurs consultable. | Une mise à jour jouée de bout en bout, puis un retour arrière, sans perte (vérifié) ; un écart provoqué sur une copie déclenche l'alerte de nuit (essai) ; procédure dans `docs/exploitation.md` ; `CHANGELOG.md` ouvert. | à faire |
| D-5 | Mesure de la charge | Sur le serveur réel, un an simulé à 500 commandes par jour (environ 2 millions de mouvements, `generer_volume`) dans une base de mesure ; script de mesure en Python standard dans `scripts/`. | Chaque écran et chaque rapport répond en moins d'une seconde, mesure notée page par page (critère « Tenue de la charge ») ; 25 sessions simultanées pendant dix minutes sans erreur ; la base de mesure est effacée ensuite, jamais mêlée aux vraies données. | à faire |
| D-6 | Guide utilisateur | Guide court par rôle (magasin, dépôt, chef, administrateur), une page par geste, captures à 375 px, dans `docs/guide/`. La page de l'administrateur dit qu'un compte se désactive et ne se supprime jamais, et que le journal garde pour toujours le nom et l'e-mail des employés (ADR 0010). | Chaque geste de la V1 a sa page ; le guide est relu et accepté par le porteur ; au pilote, un gestionnaire qui ne connaît pas l'outil fait une commande et une livraison avec le seul guide (observé). | à faire |
| D-7 | Démarrage | Comptes créés et rattachés ; imports du jour J selon la liste de I-4 ; contrôle accepté par le porteur avant l'ouverture. | Tous les sites initialisés le même jour (critère « Démarrage ») ; le rapport de contrôle de chaque site est accepté par le porteur avant la première commande ; la sauvegarde du soir est vérifiée. | à faire |
| D-8 | Pilote de deux semaines | Mesures sur les postes, journal des anomalies ; chaque anomalie devient une tâche. | Chronométrés et notés : commande de 10 lignes en moins de 2 minutes, livraison en moins d'une minute, fiche article en moins de 30 secondes, rapport client d'un mois en moins d'une minute, Excel ouvert sans retouche ; aucune anomalie bloquante ouverte à la fin ; `v1.0.0` étiquetée si tout passe (`docs/git.md`). | à faire |
| D-9 | Inventaire de contrôle | Un mois après le démarrage, un site est compté hors de l'outil (H30) et comparé au stock calculé à la date du comptage (export Excel). | Écart sur moins de 2 % des articles (critère « le stock calculé est le stock réel ») ; chaque écart est expliqué et réparé par une correction tracée ; le résultat est noté et remis au porteur. | à faire |

Si H38 est infirmée (droits gérés hors de l'admin de Django), deux tâches
E s'ajoutent après E-2 : « Comptes et sites autorisés », « Groupes et
droits ».

## Critères de succès du cadrage et tâches qui les portent

| Critère de succès | Tâches |
|---|---|
| Saisir une commande de 10 lignes en moins de 2 minutes | E-3, D-8 |
| Livrer une commande, totale ou partielle, en moins d'une minute | E-4, D-8 |
| Savoir qui a sorti un article d'un site, quand et pourquoi, en moins de 30 secondes | M-11, A-2, E-8, D-8 |
| Le stock calculé est le stock réel (écart sur moins de 2 % des articles) | M-2, M-3, D-4, D-9 |
| Rapport client d'un mois en moins d'une minute, Excel ouvrable sans retouche | A-5, A-6, E-9, D-8 |
| Tenue de la charge : 500 commandes par jour, chaque page en moins d'une seconde | M-11, A-6, D-5 |
| Démarrage : tous les sites le même jour, import contrôlé avant ouverture | I-3, I-4, D-7 |
| Restauration sur un serveur vierge avant la mise en service | D-3 |
| Intégrité : aucune opération validée modifiée ou supprimée (test automatisé) | M-2, A-1 |

## Après la V1 : serveur MCP (ADR 0006)

Fonctionnalité prévue, qui ne bloque pas la V1 et reste désactivée par
défaut (décision du porteur, 2026-11-22). Ces tâches commencent après D-8,
sauf avis contraire du porteur, et seulement si l'ADR 0006 est accepté.
Ordre : A-8, A-9, A-10, E-11, D-10. Les règles générales du haut de ce
fichier valent aussi ; le balayage couvre les outils MCP comme les routes.

| Id | Titre | Description | Critères d'acceptation | État |
|---|---|---|---|---|
| A-8 | Jetons MCP et interrupteur | Application `assistant` (T29) ; table JetonMCP, avec son déclencheur d'audit ; droit `utiliser_mcp` ; réglage `BAYALA_MCP`, lu par `lire_booleen`, à 0 par défaut ; création et révocation dans l'admin ; vérification d'un jeton (empreinte, expiration, révocation). | Sur une installation par défaut, aucun jeton ne peut être créé (test) ; le jeton est montré une seule fois et seule son empreinte est en base (test) ; un jeton expiré, révoqué ou inconnu est refusé, avec le même message (test) ; une expiration au-delà de 90 jours est refusée par la base (test) ; création et révocation sont journalisées sans l'empreinte, l'usage seul n'écrit rien au journal (tests) ; un utilisateur sans `utiliser_mcp` ne reçoit pas de jeton (test). | à faire |
| A-9 | Serveur MCP en lecture | Versions du SDK et de la spécification revérifiées le jour même. Processus uvicorn qui ne démarre que si `BAYALA_MCP` vaut 1. Outils de lecture de la liste blanche (ADR 0006), par les requêtes de M-11 et A-6, appelées par `sync_to_async` ; `bayala.auteur_id` posé à chaque appel ; données des clients selon H39. | À `BAYALA_MCP=0`, le processus refuse de démarrer et dit pourquoi (test) ; un client du SDK, en mémoire, liste exactement les outils prévus (test) ; balayage des outils : un outil sans porte déclarée fait échouer le test ; le jeton d'un utilisateur rattaché à un site ne lit pas un autre site (test) ; aucun téléphone dans aucune réponse (test, H39) ; une erreur interne ne renvoie ni trace ni requête SQL (test). | à faire |
| A-10 | Brouillons de commande par MCP | Tables BrouillonCommande et LigneBrouillonCommande, avec leurs déclencheurs ; outil `proposer_commande`, seul outil d'écriture ; contrôles de forme dès la création ; plafond de 20 brouillons en attente par jeton (T32) ; outil `etat_brouillon`. | Un brouillon ne crée ni commande ni mouvement (test) ; un demandeur sans `saisir_commande` sur le magasin est refusé (test) ; un article archivé ou une quantité invalide sont refusés dès la création (test) ; le 21e brouillon en attente d'un jeton est refusé (test) ; le brouillon garde demandeur, jeton et date (test) ; une ligne de brouillon ne se modifie pas, même en SQL (test) ; aucun autre outil d'écriture n'est enregistré (test). | à faire |
| E-11 | Validation des brouillons | Écran des brouillons en attente sur les sites autorisés ; valider (service de M-6, contrôles rejoués, auteur = la personne qui valide, lien du brouillon vers la commande) ou rejeter avec un motif ; droit `valider_brouillon` ; règle de H40. | Sans `valider_brouillon`, l'écran est absent et le serveur refuse la validation (test) ; la validation crée la commande et la relie au brouillon (test) ; client ou article archivé entre-temps : validation refusée avec la raison, brouillon toujours en attente (test) ; un rejet sans motif est refusé (test) ; un brouillon décidé ne se modifie plus, même en SQL (test) ; une commande venue d'un brouillon le montre, une commande saisie à l'écran ne porte aucune mention (test) ; 320 px et clavier vérifiés. | à faire |
| D-10 | Allumer le MCP en production | Seulement après la V1 et sur décision explicite du porteur : service uvicorn, route `/mcp` dans Caddy, `BAYALA_MCP=1`, droits `utiliser_mcp` attribués, essai avec le client IA retenu (H41). | La décision d'allumer et sa date sont notées ; avant l'activation, `/mcp` répond 404 en production (vérifié) ; après, le client retenu liste les outils et crée un brouillon qu'une personne valide (vérifié) ; remettre `BAYALA_MCP=0` coupe le service et `/mcp` revient à 404 (essai) ; `docs/exploitation.md` dit comment allumer, éteindre et révoquer tous les jetons. | à faire |
