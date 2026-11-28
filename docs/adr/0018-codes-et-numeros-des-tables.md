# ADR 0018 — Codes et numéros de toutes les tables

Statut : accepté le 2026-11-28 (porteur, avec le code client) ; complète l'ADR 0017 (points 1 et 2), sans le remplacer

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Le porteur, le 2026-11-28 : « partout tous ils ont code on autogénère », « fais un
ADR pour les codes autogénérés des différentes tables de la base de données », « je
veux pas qu'il ait un champ code dans mes formulaires ». L'ADR 0017 a déjà décidé les
codes des articles (`ART-00001`, sauf le code d'un fichier importé, gardé) et des
sites (`MAG-001`, `DEP-001`). Il reste à dire, table par table, qui a un code ou un
numéro, sous quelle forme, et que l'utilisateur ne le tape jamais.

État du dépôt : `Site.code` (varchar 10) et `Article.code` (varchar 30) sont saisis,
uniques, immuables par déclencheur (S-2) ; T24 prévoyait pour les commandes et les
opérations un numéro affiché fait d'un préfixe et de la clé (« LI-1234 »), mais les
écrans montrent « Commande n° 42 », « Opération n° 7 » : le préfixe n'a jamais été
mis en œuvre. Les clients n'ont pas de code (H27 : nom, téléphone, quartier). Les
unités (ADR 0017) se désignent par leur nom unique.

## Options

Trois questions, chacune avec l'option retenue en premier.

| Question | Option retenue | Autre option | Pourquoi l'autre n'est pas retenue |
|---|---|---|---|
| Où naît un code | le serveur, à l'insertion (séquence PostgreSQL) ; aucun champ dans un formulaire ni dans un corps d'API | l'écran propose un code modifiable | le porteur ne veut pas de champ ; deux saisies simultanées prendraient le même |
| Numéros des documents (commande, opérations) | préfixe de trois lettres et la clé, calculé par le serveur, rendu dans un champ `numero` des réponses ; aucune colonne | un compteur sans trou par sorte et par an | un compteur se verrouille et ne sert qu'à la facturation, absente (H3, T24) |
| Code des clients | `CLI-00001` (une colonne, une migration ; porteur, 2026-11-28) | pas de code, comme aujourd'hui | deux clients de même nom se confondent au comptoir |

## Décision

1. **Règle commune** : tout code ou numéro est donné par le serveur ; aucun formulaire
   ni aucune route de création ne le reçoit (un `code` envoyé est refusé, 422) ; il est
   unique, jamais réutilisé, immuable ; un trou est possible après une annulation de
   transaction. Seul l'import Excel des articles garde le code du fichier (ADR 0017,
   point 2).
2. **Référentiels** (colonnes, séquences) :

   | Table | Forme | Note |
   |---|---|---|
   | Article | `ART-00001` | code du fichier gardé à l'import |
   | Site, magasin | `MAG-001` | une séquence par nature |
   | Site, dépôt | `DEP-001` | |
   | Client | `CLI-00001` | décidé par le porteur le 2026-11-28 ; H27 complétée |
   | Unité | aucun code | son nom est unique |

3. **Documents** (aucune colonne : préfixe + clé primaire, T24 mis en œuvre) :

   | Document | Préfixe | Exemple |
   |---|---|---|
   | Commande | `CMD` | `CMD-42` |
   | Livraison | `LIV` | `LIV-1234` |
   | Annulation du non-livré | `ANN` | `ANN-17` |
   | Retour | `RET` | `RET-9` |
   | Entrée | `ENT` | `ENT-301` |
   | Correction | `COR` | `COR-5` |
   | Stock initial | `SIN` | `SIN-2` |
   | Envoi d'un transfert | `ENV` | `ENV-88` |
   | Réception d'un transfert | `REC` | `REC-91` : sa propre clé, pas celle de l'envoi ; l'écran montre aussi le numéro de l'envoi |

   Le serveur rend `numero` dans chaque réponse qui porte un document ; les écrans, les
   rapports et les fichiers Excel l'affichent tel quel ; la recherche accepte le numéro
   avec ou sans préfixe.

## Justification

Le porteur ne veut pas taper de codes : seule la base peut les donner sans doublon sous
la concurrence, et un code dicté au comptoir doit dire ce qu'il désigne (`CMD-42` n'est
pas `LIV-42`). Les documents n'ont pas besoin d'une colonne : leur clé est déjà unique et
immuable ; un préfixe calculé par le serveur garde un seul endroit pour la règle (le
navigateur n'en a aucune).

## Conséquences

Positives : aucun champ de code dans les formulaires ; des numéros lisibles partout,
identiques à l'écran, à l'impression et dans Excel. Négatives : un champ `numero` à
ajouter aux réponses de l'API et aux rapports (une tâche d'API et d'écrans) ; les
anciens libellés « n° 42 » disparaissent des écrans et des tests.

## Question ouverte, tranchée par le porteur le 2026-11-28 : oui

Un code client `CLI-00001` aiderait au comptoir quand deux clients portent le même nom
(Traoré, Coulibaly…), et servirait de clé à l'import des clients. Il demande une colonne
et une migration de `referentiels`, et change H27. Sans lui, un client se reconnaît par
son nom et son téléphone, comme aujourd'hui.

## Contre-argument conservé

Un numéro de document fait de la clé montre combien d'opérations ont eu lieu, et saute
d'une sorte à l'autre (`CMD-42`, puis `CMD-57`). Gardé : sans facturation, un numéro
n'a pas à être continu, et un compteur coûterait un verrou à chaque geste.

## Conditions de reconsidération

Si l'application se met à facturer, ou si un numéro continu par magasin et par an est
exigé, revoir le point 3.
