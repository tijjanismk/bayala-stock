# Bayala Stock — règles d'interface

Décidées avec le porteur le 2026-11-26 (tâche E-0), avant le premier écran.
Les maquettes qui les montrent sont dans [maquettes/](maquettes/index.html) ;
`CONTEXT.md` (section « Interface ») renvoie ici. Une règle qui change se
change ici, avec sa date.

## Niveau de lisibilité

Décision du porteur, 2026-11-26 (« Tes avis me vont »), sur la proposition
de la tâche E-1 :

- WCAG 2.2 niveau AA partout, sans exception ;
- contraste de 7:1 pour le texte (1.4.6), 3:1 pour les bords, les icônes
  utiles et le focus (1.4.11) : les téléphones servent au soleil ;
- cibles tactiles de 44 px pour les actions (2.5.5) ;
  *précisée le 2026-12-05 (E-38, porteur : « 36 px à la souris, 44 px au
  doigt ») : dans la table des lignes d'une commande, champs et boutons font
  36 px sur un poste à souris et restent à 44 px sur un écran tactile ;*
- animations coupées par `prefers-reduced-motion` (2.3.3) ;
- les couleurs passent par des jetons ; aucune couleur écrite en dur.

## Couleurs

Bleu en couleur principale (porteur, 2026-11-26). Les valeurs ci-dessous
sont celles de `maquettes/maquettes.css`, confirmées par le porteur le
même jour (T153) ; E-1 les reprend dans le thème. Police du système,
sans fichier de police :

| Jeton | Valeur | Sert à |
|---|---|---|
| `bleu` | `#1a3fa8` | bouton principal, liens, focus ; blanc dessus : 9,05:1 |
| `bleu-fonce` | `#16378f` | survol du bouton principal, texte sur bleu pâle |
| `bleu-nuit` | `#0e1e4a` | barre latérale, en-tête du téléphone |
| `bleu-pale` | `#e3eafa` | fond d'un choix retenu ou survolé |
| `ocre` | `#f5b301` | repère de la page courante, marque ; jamais du texte sur blanc |
| `encre`, `encre-douce` | `#111a2e`, `#3f4a63` | texte, texte secondaire (8,11:1 au moins) |
| `succes`, `attention`, `refus` | `#0b4f2f`, `#6a3a00`, `#8a1c1c` | états, toujours avec leur mot |

`node docs/maquettes/contrastes.mjs` calcule chaque paire texte/fond et
refuse une couleur écrite hors des jetons. Résultat du 2026-11-26 : toutes
les paires au niveau ; la plus basse pour un texte : 7,35:1.

## Les huit règles

Proposées par l'assistant, acceptées par le porteur le 2026-11-26.

1. **Accueil en tuiles de gestes**, filtrées par les droits. Le menu reste
   (barre latérale sur portable, tiroir sur téléphone) mais n'est pas le
   chemin court.
2. **Un geste = un écran** : les lignes s'ajoutent sur place, dans une
   table à colonnes (N°, article, quantité, puis les colonnes du geste) ;
   l'en-tête du document et la table tiennent lieu de récapitulatif.
   *Changée le 2026-11-29 (E-21, porteur : « Oui, les trois ») : le
   récapitulatif à droite ou sous la saisie est retiré.*
3. **Un seul bouton principal par écran**, bleu, dans la barre de
   validation collée au bas de la fenêtre, nommé par son action
   (« Enregistrer la livraison »). Le message de succès reprend le même mot
   (« Livraison enregistrée »). À 320 px, la barre ne porte que ce bouton,
   sur toute la largeur ; le résumé passe au pied de la table.
   *Précisée le 2026-11-29 (E-21, « Oui, les trois »).*
   *Précisée le 2026-11-29 (E-22, porteur : « Barre dans le flux ») : sur
   une fiche (article, client, site), la barre suit le formulaire au lieu
   d'être collée, parce que l'archivage et les mouvements viennent dessous ;
   les pages de création et d'import la gardent collée.*
4. **Valeurs déjà remplies** : site courant, date du jour, tout le reste à
   livrer, toutes les quantités envoyées. La date est un champ pré-rempli
   dans la ligne d'en-tête du document. Elle est modifiable par les
   superutilisateurs et reste à la date du jour à Bamako pour les autres (H35).
   *Changée le 2026-11-29 (E-21, « Oui, les trois ») : la date n'est plus
   repliée.*
5. **Relecture avant un geste définitif** : le récapitulatif suffit pour
   une commande, une entrée, une livraison, une réception sans écart. Une
   confirmation de plus pour l'annulation du non-livré, la correction et
   la réception avec écart.
6. **Recherche plutôt que liste déroulante** pour le client et l'article,
   dès deux caractères.
7. **L'état se dit en mots** (« Livrée en partie », « En transit »,
   « sort 12 ») ; la couleur le redouble. L'erreur s'affiche sous la ligne
   fautive et dit comment corriger.
   *Précisée le 2026-12-05 (E-38, porteur : « on allège », les alertes et
   « des explications de logiques dans l'interface ») : l'écran n'explique
   pas la règle. Un sous-titre donne une information (site, client, date),
   une aide dit quoi saisir ; ni l'un ni l'autre ne raconte ce que fait le
   serveur. Une alerte dit ce qui s'est passé et quoi faire, en une phrase.
   Refus, succès et « Stock négatif » (ADR 0027) ne changent pas.*
   *Précisée le 2026-12-05 (E-48, porteur : « retire transit de mes
   différentes tables », ADR 0024) : « En transit » n'est plus un état ; aucun
   texte écrit par l'écran ne dit le mot (un message du serveur peut encore
   le dire). Une ligne que le serveur rend encore en transit dit « ne change
   pas le stock », avec sa quantité.*
8. **Même menu, mêmes mots, mêmes places partout**, avec le vocabulaire de
   `CONTEXT.md`.
   *Précisée le 2026-12-05 (E-38, porteur : « un retracte du sidebar ») : à
   partir de 1024 px, la barre latérale se replie sur ses icônes ; chaque
   entrée garde son nom (bulle au survol, lecteur d'écran) et sa place ; le
   choix reste sur le poste. Le contenu occupe toute la largeur de la
   fenêtre, et les marges descendent d'un cran (4 px) sur tous les écrans.*
   *Précisée le 2026-12-05 (E-40, porteur : « on plie paramètres par
   défaut ») : le groupe « Paramètres » est plié au départ, son titre le
   déplie, et il s'ouvre seul sur l'un de ses écrans ; les autres groupes ne
   se plient pas. Le compte se lit en bas du menu : pastille à l'initiale,
   nom, identifiant, puis « Se déconnecter » en bouton à contour.*
   *Précisée le 2026-12-05 (E-43, porteur : « dans le navbar au milieu
   avec le raccourci aussi ») : Ctrl+K (⌘K sur Mac) ou le bouton
   « Rechercher » au milieu de la barre du haut ouvrent la palette : aller à
   un écran du menu permis, ou trouver un article, un client ou une commande
   et choisir son geste.*

Tirées de la vidéo de référence du porteur (une saisie de facture) : un
seul écran, le formulaire et son aperçu, les lignes ajoutées sur place, un
message de fin. Non reprises : le vert, les prix et totaux (H3),
« enregistrer en brouillon », les deux colonnes sur téléphone.

Sur « Livrer », la liste présente d'abord le client, le nombre de lignes
qui restent à livrer et l'état de la commande. Au format étroit, le numéro
et la date passent sur la ligne suivante. Le lien du client ouvre la
livraison et annonce aussi le numéro de commande.

« Paramètres » → « Colonnes des listes » permet de masquer les colonnes
facultatives de « À livrer », « Retours », « Journal des mouvements » et
« Journal d'audit ». Le choix est enregistré par compte et par tableau dans
le navigateur. Les colonnes nécessaires pour identifier et ouvrir les lignes
restent visibles. Les impressions PDF appliquent aussi ces choix. Les exports
Excel gardent les colonnes habituelles du rapport. Filtres et tri s'appliquent
aux deux formats.

## Le compte des clics

« 3 clic c'est pas forcé » (porteur, 2026-11-26) : trois clics sont un
objectif, pas une obligation. On compte depuis l'accueil, après la
connexion. Seuls comptent les clics pour arriver au formulaire et pour
valider, confirmation comprise ; remplir le formulaire (frappe, proposition
de recherche, liste, case à cocher) ne compte pas (T149).

| Geste | Clics | Lesquels | Maquette |
|---|---|---|---|
| Saisir une commande | 2 | tuile « Nouvelle commande », « Enregistrer la commande » | `commande-nouvelle.html` |
| Livrer une commande, toute ou en partie | 3 | tuile « Livrer », la commande, « Enregistrer la livraison » | `livrer.html`, `livraison.html` |
| Livrer la commande qu'on vient de saisir | 2 | « Livrer cette commande », « Enregistrer la livraison » | `commande.html` |
| Annuler le non-livré, en partie ou toute la commande (chef) | 4 | tuile « Livrer », la commande, « Annuler le non-livré », « Confirmer l'annulation » : confirmation voulue | `livraison-chef.html` |
| Annuler le non-livré après un refus pour manque (chef) | 2 de plus | « Annuler le non-livré », « Confirmer l'annulation » | `livraison-refus-chef.html` |
| Recevoir un transfert | 3 | tuile « Recevoir un transfert », l'envoi, « Enregistrer la réception » | `transfert-reception.html` |
| Recevoir un transfert avec un écart | 4 | les trois mêmes, puis « Confirmer la réception avec écart » | `transfert-reception-ecart.html` |
| Voir le stock du site | 1 | tuile « Stock » | `stock.html` |
| Savoir qui a sorti un article, quand et pourquoi | 3 | tuile « Stock », l'article, le mouvement | `article.html`, `operation.html` |
| Enregistrer une entrée | 2 | tuile « Entrée », « Enregistrer l'entrée » | `entree.html` |
| Envoyer un transfert | 2 | tuile « Envoyer un transfert », « Enregistrer l'envoi » | `transfert-envoi.html` |
| Reprendre un envoi (retour à l'expéditeur) | 4 | tuile « Envoyer un transfert », « Mes envois en transit », l'envoi, « Enregistrer le retour à l'expéditeur » ; geste rare, laissé derrière l'envoi | `transfert-retour.html` |
| Enregistrer le retour d'un client | 3 | tuile « Retour », la livraison, « Enregistrer le retour » | `retour.html` |
| Corriger le stock (superutilisateur) | 3 | tuile « Correction », « Enregistrer la correction », « Confirmer la correction » | `correction.html` |
| Créer un article (chef) ou un client | 3, 4 sur téléphone | « Articles » ou « Clients » dans le menu, « Nouvel article » ou « Nouveau client », « Enregistrer » ; le tiroir du téléphone coûte un clic | `article-nouveau.html`, `client.html` |
| Archiver un client | 4, 5 sur téléphone | « Clients », le client, « Archiver ce client », « Archiver le client » : confirmation voulue | `client.html` |
| Afficher un rapport | 3 | tuile « Rapports », le rapport, « Afficher » ; l'export Excel est un clic de plus | `rapport-client.html` |

Cinq gestes dépassent trois clics, chacun pour une raison écrite dans sa
ligne : une confirmation voulue avant un geste définitif (annulation du
non-livré, réception avec écart, archivage), un geste rare rangé derrière
un autre (retour à l'expéditeur), ou le tiroir du menu sur téléphone
(articles, clients).

## État des maquettes

Premier lot accepté par le porteur le 2026-11-26 (« Oui, second lot »).
Second lot dessiné le même jour ; T153 à T155 confirmés (« Oui, je
confirme ») : E-0 est faite. Les rapports
qui n'ont pas leur maquette suivent le modèle des deux rapports dessinés.

## Vérifié sur les deux lots (2026-11-26)

- 320 et 375 px : aucune des 33 pages ne défile à l'horizontale
  (`scrollWidth` = largeur de la fenêtre) ; les tableaux défilent dans
  leur cadre ; rien ne dépasse de sa ligne ni de sa carte ; un `h1` par
  page ; chaque champ a son libellé ; boutons, champs, tuiles et lignes de
  liste font 44 px au moins ; aucun lien cassé entre les pages.
- Clavier, touche Tab sur `commande-nouvelle.html` et `retour.html` à
  320 px : le premier arrêt est le lien « Aller au contenu », visible ; le
  contour bleu du focus se voit sur chaque arrêt ; le champ en cours ne
  passe pas sous la barre de validation ; le dernier arrêt est le bouton
  principal.
- Clavier, sur `livraison-refus-chef.html` : Échap ferme le tiroir et la
  fenêtre de confirmation ; le focus entre dans le tiroir à l'ouverture et
  revient sur le bouton du menu.
- Sur les 33 pages, par programme : 441 arrêts de focus, dans l'ordre de
  lecture, aucun `tabindex` positif ; aucun champ ne se pose sous la barre
  de validation. Ce n'est pas un passage à la touche Tab.
- Zoom à 200 % : les 33 pages à 640 × 400 px (un portable de 1280 × 800
  agrandi deux fois) ne défilent pas à l'horizontale et la barre de
  validation y fait moins de 200 px de haut.
- Impression : stock, fiche article, rapport d'un client et journal des
  mouvements imprimés en PDF par le navigateur. Le menu, le fil d'Ariane
  et les boutons ne s'impriment pas ; le tableau tient en entier dans la
  page (corrigé : il était coupé à droite avec sa barre de défilement).
- Non vérifié : lecteur d'écran.
- `scripts/verifier.sh`, dans ce worktree, sur la base `bayala_stock_e0` :
  « Tout est vert », 834 tests du serveur et 3 du navigateur. Les maquettes
  ne touchent ni au serveur ni à `frontend/`.

## Imprimer les fiches et les rapports

Depuis la liste des commandes, **Rapport des commandes** ouvre le suivi des
quantités et du reste à livrer. Sur une fiche de commande, **Journal des
mouvements** ouvre l'historique filtré par le numéro de la commande.

Sur une opération, une fiche de commande, de déplacement ou d'inventaire,
et sur les rapports, **Imprimer** propose le format A4 ou A5. L'aperçu PDF
s'affiche dans le même onglet. On peut imprimer depuis l'aperçu ou télécharger
le fichier. Le PDF reprend les droits de lecture de l'écran. Les rapports
impriment toutes les lignes de la sélection, dans l'ordre demandé, avec
leurs sous-totaux si un regroupement est appliqué. Au-delà de 5 000 lignes,
le dialogue invite à affiner les filtres ou à exporter en Excel.

Le journal d'audit suit ce parcours PDF, avec ses filtres et son droit
de lecture. Le stock, la fiche des mouvements d'un article et les rapports
d'import utilisent l'impression du navigateur.

## Chargement et confirmations

Au démarrage et au rechargement d'un écran, Bayala affiche son écran de
chargement jusqu'à la réponse de session. L'animation suit la préférence
de mouvement réduit du poste.

Les confirmations courtes d'entrée, de correction, de commande et de
déplacement s'affichent en notification temporaire. Les refus de saisie,
les alertes de stock et les bilans de validation restent visibles dans
l'écran où l'utilisateur peut les examiner ou agir.

Une commande est **terminée** lorsque tout est livré ou que le reste a été
annulé. Ce libellé vaut aussi dans les rapports et les impressions.

## Ce qui n'est pas dessiné

- Modifier une commande tant que rien n'est livré : c'est l'écran de
  saisie, rouvert avec ses lignes.
- Les autres rapports : ils suivent le modèle des deux rapports dessinés.
- Les imports (articles, clients, stock initial : tâches I-1 à I-3).
- Les superutilisateurs qui ont le statut équipe arrivent à l'administration
  (`/admin/`) après connexion.
  Le lien « Administration » est accessible depuis leur compte. L'administration
  reprend la marque, le fond clair et les cartes de Bayala, avec un lien de retour
  à l'application.
- La liste des utilisateurs de l'administration affiche les rôles, les magasins
  autorisés et l'état de chaque compte. La fiche propose les rôles et les
  magasins dans « Accès ». Les droits individuels sont des cases à cocher dans
  « Accès avancé ». « Gérer les rôles » ouvre les droits communs du rôle (H38).
- Un compte autorisé dans plusieurs magasins choisit son magasin de travail
  depuis l'en-tête. Le serveur garde ce choix pour la session et contrôle les
  opérations du magasin courant et de ses entrepôts. Le compte ordinaire lit
  les données de ce périmètre. Le superutilisateur peut consulter tous les sites
  et agit dans le magasin courant (ADR 0032).
- L'inventaire part d'un comptage physique par site. Les écarts sont appliqués
  au stock à la date de validation. La correction ajuste directement la quantité
  des articles saisis et exige un motif. Elle relève des superutilisateurs (H9).
- La validation des brouillons du MCP (E-11, après la V1).

## Ce que les maquettes proposent en plus de la demande

Proposé par l'assistant, confirmé par le porteur le 2026-11-26 (T154) ;
chaque point demande une donnée de plus à l'API, à prévoir dans sa tâche :

- le « disponible » affiché sous chaque article à la saisie d'une commande ;
- les compteurs sur les tuiles (« 37 commandes à livrer ») ;
- une page « commande enregistrée » entre la saisie et la livraison, pour
  qu'un double clic ne livre jamais par accident ;
- la carte « Articles à zéro » du stock ;
- le changement de site courant par une fenêtre de l'en-tête ;
- des valeurs cochées d'avance sur des gestes définitifs : cause « rupture »
  après un refus pour manque, cause « le client rend » pour un retour,
  sens « retirer » pour une correction.
