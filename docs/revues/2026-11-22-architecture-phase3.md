# Critique d'architecture de fin de phase 3 — 2026-11-22

Relecture faite par un relecteur sans l'historique de la phase, sur
`CONTEXT.md`, le cadrage, les hypothèses, les ADR 0001 à 0006, le schéma et
le plan. Chaque constat ci-dessous a été recontrôlé dans les documents par
l'assistant qui a écrit la phase 3. Rien n'est décidé ici : chaque
correction revient au porteur. Les ADR acceptés ne se réécrivent pas ; une
correction qui les touche passe par un nouvel ADR.

Verdict : S-1 peut démarrer tel quel, il ne crée aucune table. Les
corrections bloquantes se traitent chacune avant la migration de sa tâche.

## Corrections bloquantes

| N° | Avant | Constat | Exemple | Correction proposée |
|---|---|---|---|---|
| B1 | S-2 | H14 (une seule unité) n'est pas confirmée, et `Article.unite` reste modifiable | un article vendu au carton et à la pièce : 5 pièces sur 24 ne s'écrivent pas en 3 décimales de carton ; changer « kg » en « sac » change le sens de tout l'historique | question au porteur ; `unite` figée après le premier mouvement ; si le carton existe, ADR « unité de compte et colisage » |
| B2 | S-2 | `Site.nature` peut changer ; le contrôle « le parent d'un dépôt est un magasin » est confié à un service, alors que les sites s'écrivent dans l'admin (H38) | un magasin qui a des commandes repasse en dépôt | `nature` immuable comme `code` ; contrôle dans le modèle (`clean`) ou par déclencheur |
| B3 | S-2 | aucune règle d'archivage | un article archivé pendant qu'il est en transit : la réception est refusée, le transit ne se ferme plus | on n'archive ni article ni site qui a un solde, un transit ou un reste à livrer |
| B4 | S-3 | `sites_autorises` écarte les sites archivés, et il filtre toute lecture (ADR 0002) ; le schéma dit qu'un élément archivé reste dans les rapports | un dépôt archivé disparaît du stock total des années passées, même pour le chef | archivé : exclu de l'écriture, gardé en lecture |
| B5 | S-3 | l'opération d'un envoi porte le site d'origine : le destinataire voit le transfert mais pas son opération ; l'origine ne voit pas la réception ni son écart | B ne peut pas lire le détail de l'envoi qu'il doit recevoir | opération d'envoi et de réception lisibles des deux côtés ; dire jusqu'où va `voir_stock_tous_sites` (auteur et motif des autres sites ?) |
| B6 | M-2 | une écriture envoyée deux fois s'enregistre deux fois ; seuls le stock initial, la réception et les imports refusent un doublon | la connexion coupe pendant la réponse d'une entrée de 40 cartons, le gestionnaire revalide : 80 cartons, sans erreur | ADR « clé d'idempotence » : une clé créée par l'écran, unique en base sur Operation et Commande ; la même clé rend le résultat déjà enregistré |
| B7 | M-2 | rien n'ordonne les dates des gestes liés | une réception datée avant son envoi rend le transit négatif ; une livraison datée avant sa commande | réception ≥ envoi, livraison ≥ commande, retour ≥ livraison, tout geste ≥ stock initial du site |
| B8 | M-2 | un article peut figurer deux fois dans les mouvements d'une opération | un envoi avec X deux fois rend la réception ambiguë | unicité (operation, site, article, en_transit) ; réception refusée pour un article absent de l'envoi |
| B9 | M-6 | H6 dit « tant que rien n'est livré dessus » (par ligne) ; le schéma et M-7 figent toute la commande | ligne 1 livrée, le client ajoute 2 unités sur la ligne 5 : H6 accepte, le schéma refuse | le porteur tranche ; H6 et le schéma s'alignent |
| B10 | M-6 | le verrou de la commande n'est écrit que pour la livraison ; modifier, annuler et retourner n'en prennent pas, et le déclencheur « commande figée » ne voit pas une livraison non encore commitée | une modification de 10 à 4 et une livraison de 10, en même temps : 10 livrés pour 4 commandés | ADR qui complète l'ADR 0004 : tout geste qui lit ou change un reste verrouille d'abord la commande ; colonne `figee_le` à la place du déclencheur qui lit les livraisons |
| B11 | M-8 | le rapport des ruptures compte toute annulation | un client renonce à 20 sacs : compté comme rupture | cause codée sur l'annulation (rupture, client, erreur) |
| B12 | M-9 | un retour « erreur de saisie » ne rouvre pas le reste à livrer | 10 saisis, 8 remis : le retour de 2 corrige le stock, mais les 2 dus ne peuvent plus être livrés | décider : le retour d'erreur rouvre le reste, ou une nouvelle commande porte le dû |

## Décisions que la critique rouvre

- **Antidatage et démarrage (H35, ADR 0004).** Le stock initial vient d'un
  export qui sera faux pour une partie des articles : des livraisons seront
  refusées alors que la marchandise est là, et seul le chef corrige. Après
  une coupure, seul le chef peut antidater ; et des livraisons ressaisies
  avant la réception du matin sont refusées. Options : donner `antidater`
  aux gestionnaires pour la veille et l'avant-veille ; un droit de
  correction élargi la semaine du démarrage ; ou un ADR « stock négatif à
  une date passée : signalé, non refusé », le CHECK du solde restant la
  seule barrière dure.
- **Retour à l'expéditeur (H33).** L'origine peut le faire seule, alors que
  la marchandise est peut-être déjà chez le destinataire. Option : un droit
  à part et un motif.
- **Administrateur (H38).** Qui gère les utilisateurs dans l'admin peut se
  donner tous les droits ; le journal le montre après coup, rien ne
  l'empêche. À écrire, et à réserver à une ou deux personnes.

## À ajouter au plan, sans toucher au modèle

- S-5 : durée de session sur un portable partagé (Django : deux semaines
  par défaut ; aucun réglage aujourd'hui) ; limite d'essais à la connexion.
- E-3 : montrer le stock disponible pendant la saisie d'une commande.
- A-6 : dire sur quelle date porte la période du rapport client.
- S-3 : le critère sur `voir_stock_tous_sites` n'est pas vérifiable avant
  M-2 ; il est déjà en M-11.
- I-1, I-2 : garder le nom et l'empreinte du fichier importé, pas le
  fichier (H27) ; sinon l'inclure dans la sauvegarde (D-3).
- D-2, D-4 : deux rôles PostgreSQL (migrations, application), T4 n'en
  prévoit qu'un.
- D-3 : dire combien de données une panne peut perdre, pas seulement la
  durée de restauration.
- D-5 : mesurer sur trois ans simulés, pas un.
- A-8, A-9 : revérifier `is_active` et `utiliser_mcp` à chaque appel MCP.
- Découpage : E-1, M-10, M-11 et I-1 dépassent sans doute une demi-journée ;
  D-8, D-9 et S-6 sont des jalons plus que des tâches.

## Simplifications proposées

- Journal des commandes écrit par le service plutôt que par le déclencheur
  générique (ADR 0005) : les commandes ne passent jamais par l'admin.
- Test de balayage (ADR 0002) : il prouve « porte déclarée » et « droit
  exigé » ; le refus d'un site non autorisé se teste route par route, sur
  une fixture à deux sites.
- Retirer « Brouillon » et « Jeton MCP » du vocabulaire de `CONTEXT.md`
  jusqu'aux tâches MCP.

## Non bloquant

- Index de Django en double sur `Mouvement.site` et `Mouvement.article`.
- Trier aussi la création des soldes manquants (interblocage possible).
- Stock à une date récente : solde moins les mouvements postérieurs.
- Exports : plafond de lignes, mode `write_only` d'openpyxl.
- Date réelle par défaut prise sur le serveur, pas sur le portable.
- Recherche sans accents (`unaccent`).
- `verifier_soldes` : contrôler aussi le transit à zéro après réception.
- Filtre « commandes ouvertes depuis plus de N jours ».
- Clients en double : chercher par téléphone avant de créer.
- Export de la liste des clients sous un droit.
- Correction à plusieurs lignes, importable, pour un stock initial faux.
- Un seul script de vérification au lieu de deux.

## Où l'assistant ne suit pas le relecteur

- « Rôle séparé pour les migrations avant M-2 » : c'est une affaire de
  production, à traiter en D-2 et D-4.
- `CHECK (date_reelle <= date_saisie)` : `now()` vaut le début de la
  transaction ; sans tolérance, une date prise par Python juste après
  échouerait. La règle reste dans le service, avec la date par défaut prise
  sur le serveur.

## Suites, le 2026-11-22

Décidé par le porteur :
- B1 : une seule unité par article (H14 confirmée) ; l'unité est figée dès
  le premier mouvement ;
- B9 : la commande est figée en entier dès la première livraison ou
  annulation (H6 précisée) ;
- B12 : reprise pour erreur, un retour de cause « erreur de saisie » qui
  rouvre le reste à livrer (H42) ;
- antidatage : les gestionnaires, sur leurs sites, pour la veille et
  l'avant-veille ; le chef, sept jours (H35 révisée).

Proposé par l'assistant, accepté par le porteur le 2026-11-22 :

| Constat | Où la correction est écrite |
|---|---|
| B1, B2, B3 | schéma (tables 1 et 2, conventions), H44 ; tâches S-2, M-2, M-6, M-7 |
| B4, B5 | ADR 0009, H46 ; schéma (périmètre) ; tâches S-3, M-11, A-4 |
| B6 | ADR 0007 ; schéma (colonne `cle`) ; tâches M-2, M-3, M-6, A-2, A-3, E-3 |
| B7 | H45 ; schéma (conventions, tables 6 et 10) ; tâches M-1, M-3, M-7, M-9, M-10 |
| B8 | schéma (tables 7 et 10) ; tâches M-2, M-10 |
| B9, B10 | ADR 0008 ; schéma (tables 11, 12, 14, 16, 18) ; tâches M-6 à M-9 |
| B11 | H43 ; schéma (tables 15 et 16) ; tâches M-8, A-5, E-4 |
| B12 | ADR 0008, H42, T33 ; schéma (tables 11, 12, 17) ; tâches M-1, M-9, A-6, E-5 |

Non traité, toujours ouvert : « Décisions que la critique rouvre » (retour
à l'expéditeur, rôle de l'administrateur, corrections la semaine du
démarrage), « À ajouter au plan », « Simplifications proposées » et « Non
bloquant ».
