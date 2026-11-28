# ADR 0017 — Codes générés, unités en table, deux décimales

Statut : accepté le 2026-11-28 (décisions du porteur dans la conversation du 28, rédigé par l'assistant)

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Le porteur, le 2026-11-28 : « on vend généralement en unité avec 2 décimales au
maximum » ; « lors de la création des articles on autogénère le code et un select
de unité pièce et carton et autres ; dans admin on peut en ajouter d'autres » ;
« partout tous ils ont code on autogénère » ; sur les codes, « on a carte blanche,
on veut seulement les doublons avec les différents sites si ça peut venir ». Le
logiciel de vente est un logiciel du marché, et « les deux applications sont
indépendantes » : H4 tient, aucune intégration.

Aujourd'hui (S-2, M-1, I-1) : le code d'un article et celui d'un site sont saisis
(uniques, immuables par déclencheur) ; l'unité d'un article est un texte libre,
figé dès le premier mouvement (B1) ; une quantité accepte trois décimales (H15,
`numeric(12,3)`) ; l'import des articles prend le code du fichier comme clé, et le
stock initial d'un site retrouve ses articles par ce code (I-3).

Contraintes : rien de validé ne se modifie (les codes restent immuables) ; pas de
données en production encore ; chaque site envoie son fichier de stock initial,
exporté du logiciel de vente avec ses codes.

## Options

| | **A. Codes générés à la création, code du fichier gardé à l'import ; unités en table** (retenu) | B. Tout code généré, même à l'import | C. Unités en liste fixe dans le code |
|---|---|---|---|
| Doublons entre sites | le code du logiciel de vente reconnaît le même article dans les fichiers de plusieurs sites | rien ne relie deux fichiers : un article par site, doublons assurés, ou rapprochement par le nom, fragile | sans objet |
| Stock initial (I-3) | inchangé : il retrouve l'article par le code du fichier | il faudrait une table de correspondance ancien code → nouveau | sans objet |
| Coût | une séquence par sorte de code ; une table `Unite` et une migration | idem, plus la correspondance | aucune table, mais une unité nouvelle demande un développeur |
| Plus gros risque | un article créé à la main en double d'un article importé (code différent) : signalé par le nom à la création | doublons à chaque import | le porteur ne peut pas ajouter « rouleau » seul |

## Décision

1. **Codes générés.** Un article créé par l'écran ou l'API reçoit `ART-` et un numéro
   sur cinq chiffres au moins (`ART-00001`), donné par une séquence PostgreSQL : jamais
   réutilisé, un trou possible après une annulation. Un site reçoit `MAG-001` ou
   `DEP-001` selon sa nature, une séquence par nature. Le code n'est plus demandé à la
   saisie ; il reste unique et immuable (déclencheur de S-2). Les clients n'ont pas de
   code (H27, inchangé).
2. **Import des articles** : une colonne « code » non vide est gardée telle quelle et
   sert de clé (un code déjà connu est signalé et ignoré, I-1) ; une case vide reçoit
   un code généré. Un code du fichier qui prend la forme `ART-<chiffres>` est refusé,
   pour ne jamais heurter la séquence.
3. **Unités** : table `referentiels.Unite` (nom unique, archive), gérée dans l'admin par
   les superutilisateurs (ADR 0010), suivie par le journal d'audit ; créée avec
   « pièce » et « carton ». `Article.unite` devient une clé vers `Unite` (PROTECT) ; la
   migration crée une unité par texte déjà employé et y rattache les articles. La règle
   B1 (unité figée dès le premier mouvement) porte sur cette clé. Une unité archivée
   n'est plus proposée à la création d'un article.
4. **Deux décimales** : une quantité saisie, importée ou envoyée à l'API a deux
   décimales au plus (règle de `backend/metier/`, H15 révisée). La colonne reste
   `numeric(12,3)` : aucune migration de quantité. L'arrondi des flottants d'Excel
   (T376) se fait à deux décimales.

## Justification

Le porteur veut des codes générés et pas de doublons entre sites : seul le code du
logiciel de vente relie les fichiers des différents sites et ceux du stock initial,
on le garde donc à l'import et on génère partout ailleurs. Une séquence de la base
est la seule source sûre d'un numéro unique sous la concurrence. Une table d'unités
répond à « dans admin on peut en ajouter d'autres » sans développeur. Garder la
colonne en trois décimales évite une migration de toutes les quantités pour une
règle de saisie.

## Conséquences

Positives : saisie plus courte (ni code ni unité tapés) ; les unités se gèrent seules ;
les imports et le stock initial gardent leur lien. Négatives : une migration de
`referentiels` (table, clé, séquences, déclencheurs adaptés) ; les écrans d'articles,
de sites et d'import changent ; les tests qui saisissent trois décimales ou un code
sont à reprendre ; deux formes de codes d'article coexistent (importés et générés).

## Contre-argument conservé

Deux formes de codes d'article dans la même base (« 12FER » importé, « ART-00042 »
créé) peuvent dérouter. Gardé parce que l'autre voie casse le lien avec les fichiers
des sites ; le rapprochement par le nom, seule alternative, se trompe sur les fers.

## Conditions de reconsidération

Si le logiciel de vente change ses codes, ou si une intégration entre les deux
applications est décidée (H4 infirmée), revoir le point 2.
