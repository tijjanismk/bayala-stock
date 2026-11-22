# ADR 0003 — Opérations et mouvements

Statut : proposé le 2026-11-22 | accepté le 2026-11-22

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Huit gestes changent le stock ou l'état d'une commande : stock initial,
entrée, correction, livraison, annulation du non-livré, retour, envoi et
réception d'un transfert ([cadrage](../cadrage.md), blocs 3 à 10). On veut
la traçabilité la plus complète possible : pour chaque quantité, qui, quoi,
où, quand et pourquoi. Le cadrage impose :
- le stock n'est jamais saisi : il se calcule à partir des mouvements ;
- rien de validé ne se modifie ni ne s'efface ; une erreur se répare par une
  opération inverse tracée (H24) ;
- chaque opération porte son site, son auteur, une date réelle et une date
  de saisie (H21) ;
- la marchandise en transit compte dans le stock total (H11) ;
- critère « Intégrité » : aucun écran ni appel ne modifie ou ne supprime une
  opération validée, et un test automatisé le prouve.

Volume : 1 à 2 millions de mouvements par an (H16). Certains gestes doivent
garder un lien précis : une livraison sert des lignes de commande, un
retour se rattache à une livraison (H13), une réception à un envoi.

## Options

| | A. En-tête commun, grand livre des mouvements, détail seulement si un lien l'exige | B. Une table par geste avec ses lignes, sans grand livre | C. Une seule table large, une colonne facultative par besoin |
|---|---|---|---|
| Principe | `Operation` (qui, où, quand, pourquoi) ; `Mouvement` (site, article, quantité signée) ; `Livraison`, `Retour`, `Transfert`… pour les liens | `Entree` et `LigneEntree`, `Livraison` et `LigneLivraison`… ; le stock réunit toutes les tables de lignes | `Operation` avec `commande`, `livraison`, `site_destination`… tous facultatifs |
| Apprentissage | faible : le grand livre de la comptabilité | faible | nul |
| Exploitation | le stock se calcule sur une seule table | le stock se calcule sur huit tables, et chaque rapport les réunit | une seule table, mais des contrôles de cohérence partout |
| Maturité | motif éprouvé (stock, comptabilité) | courant dans les petits outils | anti-motif connu (champ fourre-tout) |
| Agent de code | bon : chaque geste écrit les mêmes mouvements | moyen : un geste ajouté oublie souvent un rapport | mauvais : rien ne dit quelles combinaisons sont valides |
| Plus gros risque | lignes de détail et mouvements qui divergent : couvert par un test d'invariant | le verrou contre le stock négatif dispersé sur huit tables | des opérations incohérentes que rien ne refuse |

Écartées sans tableau :
- l'héritage multi-table de Django (`Livraison(Operation)`) : sa jointure
  est implicite ; on préfère une clé primaire `operation` explicite (T25) ;
- une nature générique « contre-passation », qui annulerait une opération
  entière : personne ne l'a demandée, et défaire une livraison obligerait à
  rouvrir une commande soldée ; elle pourra venir par un ADR ;
- un cadre d'« event sourcing » : une dépendance et un vocabulaire pour ce
  qu'une table de mouvements fait déjà.

## Décision

On retient A. Chaque geste validé écrit, dans une seule transaction, une
`Operation`, ses `Mouvement` et, s'il a besoin d'un lien, sa table de
détail. Ces tables ne reçoivent que des insertions : la base refuse toute
modification et toute suppression.

Aucune brique nouvelle : Django 6.1 et PostgreSQL 18 (ADR 0001, versions
vérifiées le 2026-11-22). Les déclencheurs sont écrits en PL/pgSQL, fourni
avec PostgreSQL.

Ce que chaque geste écrit :

| Nature | Site de l'opération | Mouvements | Détail |
|---|---|---|---|
| `stock_initial` | le site qu'on ouvre | +q par article | aucun ; référence : nom et empreinte du fichier (H10, H34) |
| `entree` | le site qui reçoit | +q par article | aucun ; référence libre (H8) |
| `correction` | le site corrigé | ±q, motif obligatoire | aucun (H9) |
| `livraison` | le magasin de la commande | −q par ligne servie | `Livraison`, `LigneLivraison` (H2) |
| `annulation` | le magasin de la commande | aucun | `Annulation`, `LigneAnnulation` (H5) |
| `retour` | le magasin qui a livré | +q | `Retour`, `LigneRetour` (H13, H32) |
| `envoi` | le site d'origine A | (A, −q) et (B, +q, en transit) | `Transfert` (H11, H12) |
| `reception` | B, ou A pour un retour à l'expéditeur | (B, −q envoyé, en transit) et (site qui reçoit, +q reçu) | `Reception` (H33, H37) |

Les règles qui en découlent :
- **Le transit est fait de mouvements.** À l'envoi, la marchandise quitte A
  et entre « en transit » sur B (`en_transit` vrai). Le stock disponible
  d'un site ignore le transit ; le stock total le compte. Tout reste une
  somme de mouvements, à toute date.
- **L'écart est tracé.** À la réception, le transit sort pour la quantité
  envoyée et le site entre la quantité reçue. La différence quitte le stock
  total par cette opération, avec son auteur, ses dates et son motif (H37).
  La fiche article la montre.
- **Insertion seule.** Un déclencheur `BEFORE UPDATE OR DELETE` lève une
  erreur sur `Operation`, `Mouvement`, `Transfert`, `Reception`,
  `Livraison`, `LigneLivraison`, `Annulation`, `LigneAnnulation`, `Retour`
  et `LigneRetour`. Les permissions Django de ces tables se réduisent à
  « voir » (T26) et l'admin les montre en lecture seule. L'API n'a ni PUT,
  ni PATCH, ni DELETE sur elles, ce que vérifie le test de balayage
  (ADR 0002).
- **TRUNCATE n'est pas bloqué** : la remise à zéro des tests de Django en a
  besoin. En production, le rôle PostgreSQL de l'application n'est pas
  propriétaire des tables et n'a pas le droit TRUNCATE (tâche D-2).
- **La date réelle est recopiée sur chaque mouvement**, pour que les
  requêtes de stock à une date se passent de jointure. L'opération ne
  change jamais : la copie ne peut pas dériver, et un test vérifie
  l'égalité.
- **Une erreur se répare par un geste qui existe déjà :**

| Erreur | Réparation |
|---|---|
| entrée en trop ou en double | correction négative, dont le motif cite l'entrée (droit « corriger ») |
| livraison saisie en trop | retour, motif « erreur de saisie » |
| envoi erroné ou refusé | réception par le site d'origine (H33) |
| correction erronée | correction inverse |
| stock initial faux | corrections, une par article |
| commande erronée | modification tant que rien n'est livré (H6) ; ensuite, annulation du non-livré |

## Justification

1. Un seul grand livre : le stock, la fiche article et le journal des
   mouvements lisent une seule table, avec les mêmes index.
2. Le verrou contre le stock négatif porte sur un seul point d'écriture
   (ADR 0004).
3. Une table de détail n'existe que pour un lien réel (ligne de commande,
   livraison, envoi) : ni table vide, ni colonne fourre-tout.
4. Le transit fait de mouvements garde la règle « tout est une somme de
   mouvements », jusqu'au stock total à une date passée.
5. Le refus vient de la base : il couvre l'API, l'admin, la console et les
   scripts, et le critère « Intégrité » se teste en SQL brut.
6. Réparer par des gestes existants n'ajoute ni nature ni droit.

## Conséquences

Positives :
- « qui a sorti cet article, quand et pourquoi » tient en une ligne de
  mouvement et son opération ;
- un geste nouveau ajoute une nature et, au besoin, une table de détail,
  sans toucher au calcul du stock ;
- aucune donnée validée ne peut disparaître, même par une erreur
  d'administration.

Négatives :
- pour une livraison, la quantité s'écrit deux fois (ligne de livraison et
  mouvement) : un test d'invariant le vérifie à chaque scénario ;
- deux colonnes de l'opération ne servent qu'à certaines natures (`motif`,
  `reference`) ;
- une entrée erronée saisie par un dépôt se répare par le chef, avec une
  correction : un aller-retour humain, voulu ;
- l'immuabilité vit en partie dans des migrations SQL ; `CONTEXT.md` le
  dira.

## Contre-argument conservé

B, une table par geste, est la forme la plus directe pour lire « une entrée
et ses lignes » : aucun grand livre à tenir d'accord avec les détails. Elle
n'a pas gagné parce que le stock, la fiche article et le verrou devraient
réunir huit tables, et que chaque geste ajouté obligerait à revoir chaque
rapport.

## Conditions de reconsidération

- Le test d'invariant entre détails et mouvements échoue en production.
- Plusieurs unités par article (H14 infirmée) : le mouvement prend une unité
  ou une conversion.
- Une valeur (un prix) entre dans le produit (H3 infirmée).
- Le volume dépasse dix fois l'hypothèse (H16) : on partitionne le grand
  livre par année.
- Une nature « contre-passation » devient demandée.
