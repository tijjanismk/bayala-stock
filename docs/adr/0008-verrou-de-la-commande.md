# ADR 0008 — Verrou de la commande et commande figée

Statut : proposé le 2026-11-22 | accepté le 2026-11-22. Complète l'ADR 0004.

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Constats B9, B10 et B12 de la [critique de fin de phase 3](../revues/2026-11-22-architecture-phase3.md).
L'ADR 0004 verrouille les soldes : il protège le stock, pas le reste à
livrer. Le schéma ne nommait un « verrou de la commande » que pour la
livraison. Modifier une commande, annuler le non-livré et recevoir un retour
n'en prenaient pas. Et le déclencheur « commande figée » cherchait une
livraison existante : en `READ COMMITTED`, il ne voit pas une livraison en
cours dans une autre transaction.

Exemple : une personne passe une ligne de 10 à 4 pendant qu'une autre livre
10 sur cette ligne. Les deux transactions ne se bloquent pas et commitent :
10 livrés pour 4 commandés. Même défaut pour deux retours simultanés de la
même ligne livrée.

Décisions du porteur, le 2026-11-22 :
- dès la première livraison ou annulation, la commande est figée en entier
  (H6 précisée) ; un besoin en plus passe par une nouvelle commande ;
- une livraison saisie en trop se répare par un retour marqué « erreur de
  saisie », qui rouvre le reste à livrer (H42).

## Options

| | A. Verrou de la ligne `Commande` pour tout geste, et date `figee_le` | B. Compteurs sur la ligne de commande, tenus par déclencheur, gardés par un CHECK | C. Isolation `SERIALIZABLE` pour les gestes de commande |
|---|---|---|---|
| Principe | modifier, livrer, annuler et retourner commencent par `SELECT … FOR UPDATE` sur la commande ; la première livraison ou annulation pose `figee_le` ; un déclencheur refuse toute modification d'une commande figée | `quantite_livree` et `quantite_annulee` sur chaque ligne, mises à jour par la base ; `CHECK (livree + annulee <= quantite)` | PostgreSQL détecte le conflit et annule une des deux transactions |
| Apprentissage | faible | moyen : encore un déclencheur de calcul | moyen : rejouer les transactions |
| Exploitation | rien de plus | des compteurs à contrôler, comme `Solde` | des échecs à rejouer |
| Maturité | mécanisme ancien | idem | idem |
| Agent de code | bon : une règle d'ordre | moyen | moyen |
| Plus gros risque | un geste qui oublie le verrou : couvert par un test de concurrence par geste | une seconde table de compteurs à tenir d'accord avec ses détails | refus sans explication, à rejouer |

## Décision

On retient A : tout geste qui lit ou change un reste à livrer verrouille
d'abord la ligne `Commande`, puis les soldes ; la commande porte une date
`figee_le`, posée par sa première livraison ou annulation.

Aucune brique nouvelle : PostgreSQL 18 et Django 6.1 (ADR 0001, versions
vérifiées le 2026-11-22).

Le détail :
- **Ordre des verrous**, le même partout : la commande (`SELECT … FOR
  UPDATE`), puis les soldes triés par site et par article (ADR 0004). Un
  retour verrouille la commande de sa livraison. Les gestes sans commande
  (entrée, correction, transfert) ne prennent que les soldes.
- **`figee_le`** : colonne de `Commande`, nulle à la création. Le service la
  pose dans la transaction de la première livraison ou annulation, sous le
  verrou. Une fois posée, elle ne change plus.
- **Le déclencheur « commande figée »** lit `figee_le`, et non plus les
  livraisons. Sur `Commande` : si `figee_le` est posée, seule `soldee_le`
  peut changer. Sur `LigneCommande` : toute insertion, modification ou
  suppression est refusée si la commande est figée ; il lit la commande avec
  `FOR SHARE`, pour que la base tienne la règle même hors du service. Il se
  crée une fois, avec les tables (tâche M-6), et ne se réécrit pas ensuite.
- **Reste à livrer** = commandé − livré + repris pour erreur − annulé. Une
  reprise pour erreur est un retour de cause `erreur_saisie` (H42) : elle
  remet la marchandise en stock, rouvre le reste, et remet `soldee_le` à nul
  si la commande était soldée. Un retour de cause `client` ne change pas le
  reste. Les deux causes confondues ne dépassent pas le livré.
- **Un test de concurrence par geste** : modification contre livraison,
  deux livraisons, deux annulations, deux retours de la même ligne.

## Justification

1. Un seul verrou, pris au même endroit par tous les gestes : la règle
   d'ordre tient en une phrase.
2. Aucun interblocage : l'ordre est le même partout.
3. `figee_le` remplace une lecture qui ne voyait pas les transactions en
   cours, et évite de réécrire le déclencheur à chaque nouveau geste.
4. Le reste se calcule toujours à partir des détails : rien de plus à tenir
   d'accord.
5. La contention est négligeable : deux personnes travaillent rarement la
   même commande au même instant.

## Conséquences

Positives :
- jamais plus livré, annulé ou retourné que permis, même en simultané ;
- la règle « commande figée » est tenue par la base ;
- la réparation d'une livraison saisie en trop ne fausse plus les rapports
  du client.

Négatives :
- la base ne garantit pas le reste à elle seule : un chemin d'écriture qui
  contournerait le service pourrait dépasser un reste ;
- `soldee_le` n'est plus définitive : une reprise pour erreur peut rouvrir
  une commande soldée (T28 révisé par T33) ;
- une colonne de plus sur `Commande`, et une cause sur `Retour` ;
- une commande figée par erreur ne se défige pas : on annule le reste et on
  ressaisit.

## Contre-argument conservé

B, les compteurs gardés par un CHECK, donnerait au reste à livrer la même
garantie que `Solde` donne au stock : la base refuserait tout dépassement,
quel que soit le chemin. Elle n'a pas gagné parce qu'elle ajoute une seconde
table de compteurs à contrôler chaque nuit, et que le seul chemin d'écriture
des commandes est le service.

## Conditions de reconsidération

- Un reste à livrer négatif est constaté en production.
- Les commandes s'écrivent par un autre chemin que le service.
- Le porteur veut modifier les lignes non servies après une livraison (H6
  rouverte).
