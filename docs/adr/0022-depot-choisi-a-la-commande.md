# ADR 0022 — Le dépôt se choisit à la commande, pas à la livraison

Statut : proposé le 2026-11-30 ; accepté le 2026-11-30 (porteur : « Oui, accepté ») ; remplace en partie l'ADR 0015 (sa décision A1) ; « le magasin toujours » remplacé par l'ADR 0023 le 2026-12-02

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

L'ADR 0015 (A1, 2026-11-28) fait porter le site par la livraison : la commande dit
« quoi, combien » ; la personne qui livre choisit les sites (`livrer_depuis_sites`), et
l'écran de commande ne les propose qu'en lecture seule. `LigneCommande` est sans site,
unique par (commande, article) (H36).

Le porteur, le 2026-11-29, en refondant les formulaires (`docs/plan/journal.md`) : « le
choix du depot est fait a la commande seulement pas la livraison qui peut etre changer par
le superutilisateur seulement » ; sur le stock dépassé : « notre commande est la source ».
À la saisie : un choix de dépôt qui prend peu de place, plusieurs dépôts par article, et un
dépôt sans l'article ne s'affiche pas. Cela contredit A1. Restent à trancher : le stock
montré (présent, ou net des autres commandes) ; qui change les dépôts, et quand.

Contraintes du code et des ADR :

- Rien ne réserve du stock (0015) ; le service refuse tout stock négatif à la livraison,
  même passé (0004). Une commande saisie au-delà du stock ne peut donc pas se livrer tant
  que le stock manque.
- Dès la première livraison ou annulation, la commande est figée, lignes comprises, par la
  base (0008). Seules `soldee_le` et `reference` (0019) y changent.
- Un document validé ne se modifie que par « annuler et remplacer », superutilisateur
  seul (0020) : une livraison faite du mauvais dépôt se remplace déjà, sans rien de neuf.
- Une ligne est désignée par son article, unique par commande (H36) : la saisie et la
  modification de la commande, l'annulation du non-livré (T84), le reste à livrer par
  article (M-15) et les rapports comptent là-dessus. Le retour (T120) désigne la ligne
  dans sa livraison, qui n'a qu'un site : l'article y reste unique.
- Reste inchangé de 0015 et 0016 : le site est porté par l'`Operation` de la livraison, un
  geste peut écrire plusieurs `Livraison`, le magasin livre depuis ses dépôts avec son
  droit, jamais depuis un autre magasin ; retour et lecture suivent (0016).

## Options

### A. Où le dépôt est noté sur la commande

| | **A1. Table de répartition sous la ligne** (recommandé) | A2. Une ligne par article et par dépôt | A3. Garder 0015 |
|---|---|---|---|
| Principe | nouvelle table `commandes.RepartitionLigne` (ligne, site, quantité prévue) ; la ligne garde article et quantité totale | `LigneCommande` gagne `site` ; H36 devient unique (commande, article, site) | le choix reste à la livraison ; l'écran de commande propose, sans rien noter |
| Apprentissage | moyen : une table, un déclencheur de figeage | moyen : H36 levée | aucun |
| Agent de code | rien ne bouge côté retours, annulations, rapports ; la livraison lit la répartition | une migration de `LigneCommande` ; la saisie, l'annulation et les rapports désignent la ligne par (article, site) ; le reste à livrer devient celui de la ligne, sans somme par article | rien à écrire |
| Plus gros risque | une table de plus (décision du porteur, règle 1) ; reste par site à définir après une annulation | lever H36 : un même article sur plusieurs lignes dans les rapports | contredit le porteur |

### B. Qui change le dépôt, et quand

Avant la première livraison, la commande se modifie encore (0008) : la personne qui a le
droit de la saisir change aussi les dépôts, comme le reste des lignes. La question porte sur
la commande figée :

| | **B1. Le superutilisateur livre d'un autre dépôt** (recommandé) | B2. Le superutilisateur change la répartition de la commande figée | B3. Personne |
|---|---|---|---|
| Principe | tout le monde livre depuis les dépôts de la répartition ; seul le superutilisateur livre depuis un autre dépôt du magasin, motif obligatoire, la commande restant telle quelle | exception au figeage (comme 0019) pour la répartition du non-livré : le superutilisateur la corrige, motif, journal d'audit ; ensuite chacun livre selon elle | on annule le reste et on ressaisit (0008) |
| Apprentissage | faible : un paramètre du service de livraison | moyen : trigger, service, route, écran | aucun |
| Exploitation | un dépôt vide à répétition : le superutilisateur à chaque livraison | une correction, puis tout redevient ordinaire | une commande de plus par cas |
| Plus gros risque | la livraison réelle s'écarte de la répartition affichée | un geste de plus qui touche une commande figée | numéros en double pour le client |

Une livraison déjà faite du mauvais dépôt se remplace par 0020 (M-19), quelle que soit l'option.

### C. Le stock montré à la saisie

| | **C1. Stock présent** (recommandé) | C2. Stock net | C3. Les deux |
|---|---|---|---|
| Principe | le `Solde` du site, lu au serveur | présent moins le reste à livrer des autres commandes ouvertes réparties sur ce site, calculé à la lecture, rien de stocké | deux chiffres sous l'article |
| Risque | un même stock peut être promis deux fois, sans que l'écran le dise | un chiffre négatif, ou faussé par de vieilles commandes ouvertes, que l'on prend pour le vrai stock | l'écran s'encombre |

C2 ou C3 s'ajoutent plus tard sans migration : chaque ligne porte déjà son site.

## Décision

Réponses du porteur, le 2026-11-30, mot pour mot : où noter le dépôt : « sur la meme
ligne » ; qui change : « seul le superutilisateur peut par defaut on continue sur la
logique » ; stock montré : « Stock présent (Recommandé) ». Compris ainsi : A2, B1, C1
(A1 recommandé, non retenu).

- **A2.** `LigneCommande` gagne `site` (magasin de la commande ou l'un de ses dépôts,
  obligatoire) ; H36 devient « pas deux fois le même article au même site » : unique
  (commande, article, site). Un article sorti de deux dépôts fait deux lignes, chacune avec
  sa quantité, son reste à livrer et ses annulations. Le déclencheur de figeage (0008) tient
  le site comme le reste de la ligne.
- **B1.** La livraison d'une ligne se fait depuis le site de la ligne, pour tous. Seul le
  superutilisateur actif livre une ligne depuis un autre site du magasin ou de ses
  dépôts, avec un motif : la commande ne change pas. Avant la première livraison ou
  annulation, qui a le droit de saisir la commande change les sites de ses lignes
  comme le reste (0008) ; une livraison déjà faite se remplace par 0020.
- **C1.** L'écran montre le stock présent par site, lu au serveur.
- La commande est la source : elle s'enregistre au-delà du stock ; la livraison reste
  refusée par ligne et par site tant que le stock manque (0004), et le refus le dit.
- À la saisie, un article ne propose que les sites qui en ont en stock, le magasin toujours,
  et le magasin seul s'il n'y a rien.
- L'écran de livraison ne demande plus le site : une ligne, son site, le reste proposé.
  A-16 (« livrer maintenant ») livre selon les sites des lignes, en un seul geste.
- Le site d'une ligne n'est pas une réservation : il dit où, pas combien est promis.
- Remplace de 0015 : A1 et « `LigneCommande` reste sans site ». Gardés : B1 (périmètre du
  magasin sur ses dépôts), le site porté par l'`Operation` de la livraison, plusieurs
  `Livraison` par geste, 0016.

## Justification

1. « Sur la même ligne » : le site est là où le porteur le voit, à la saisie, avec
   l'article et la quantité ; aucune table de plus (règle 9).
2. Le reste à livrer d'une ligne est déjà celui d'un site : annulation, retour pour
   erreur et figeage n'ont rien à apprendre de plus ; A1 demandait de définir un reste par
   site après une annulation.
3. La livraison cesse de choisir : elle lit la ligne, un seul site par ligne, une
   `Livraison` par site touché, comme 0015 le permettait déjà.
4. La dérogation est confiée au seul superutilisateur (0020 va dans le même sens) ; la
   base n'y change rien, le service le juge, comme pour la référence (T451).

## Conséquences

Positives : le dépôt est une promesse faite à la commande ; l'écran de livraison perd son
choix de site ; le stock net (C2) restera calculable sans migration (site sur chaque ligne).

Négatives : H36 est levée, et ce qu'elle garantissait est à reprendre : saisie et
modification de la commande, annulation du non-livré (aujourd'hui par article), reste à
livrer par article (M-15), rapports (un article sur plusieurs lignes à sommer) ;
une migration de `LigneCommande` sous le déclencheur de figeage, les lignes d'avant
prenant le magasin (aucune donnée de production : D-8 n'a pas commencé) ; une commande
au-delà du stock se livre mal tant que le stock manque : l'écran le dit, le
superutilisateur peut livrer d'un autre dépôt ; la livraison réelle peut s'écarter
de la commande, et le rapport lit le site de l'`Operation`, pas celui de la ligne.
Textes à reprendre plus tard : H36, T120 et T84 (désignation d'une ligne),
`docs/schema-donnees.md` (tables 11 à 13, 15), `CONTEXT.md` (Magasin, Ligne de commande).

## Contre-argument conservé

L'ADR 0015 : le stock bouge entre la commande et la livraison, un dépôt choisi hier peut
être vide demain ; décider à la livraison, là où le stock est connu, évite une répartition
périmée. Il n'a pas gagné parce que le porteur veut que le dépôt soit une promesse faite
au client à la commande, et que l'exception est confiée à une seule personne.
Contre A2 (A1 recommandé) : lever H36 déplace le risque vers les rapports et l'annulation,
là où A1 ne touchait que la livraison. Le porteur a préféré le site sur la même ligne.

## Conditions de reconsidération

- Une commande sur trois exige le superutilisateur pour un dépôt vide : B2, ou rouvrir 0015.
- Le stock promis deux fois cause des litiges : C2, puis une réservation.
- Un magasin veut qu'un dépôt livre lui-même : revoir 0015 B et 0016.
