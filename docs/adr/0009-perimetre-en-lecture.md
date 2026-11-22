# ADR 0009 — Périmètre en lecture : sites archivés, transferts, stock des autres sites

Statut : proposé le 2026-11-22 | accepté le 2026-11-22. Complète l'ADR 0002.

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Constats B4 et B5 de la [critique de fin de phase 3](../revues/2026-11-22-architecture-phase3.md).
L'ADR 0002 donne une seule fonction, `sites_autorises`, pour lire et pour
écrire, et elle écarte les sites archivés. Trois défauts en sortent :
- un dépôt archivé en 2028 disparaît du stock total et des rapports de
  2027, même pour le chef, alors que le schéma promet qu'un élément archivé
  reste dans l'historique ;
- l'opération d'un envoi porte le site d'origine : le destinataire voit le
  transfert, mais pas le détail de l'opération qu'il doit recevoir, et
  l'origine ne voit ni la réception ni l'écart constaté sur son envoi ;
- le droit `voir_stock_tous_sites` (H18) n'élargit « que la lecture du
  stock », mais la fiche article montre l'auteur et le motif de chaque
  mouvement : jusqu'où va ce droit ?

## Options

| | A. Deux fonctions : lecture et écriture | B. Une fonction, des exceptions requête par requête | C. Ne jamais archiver un site |
|---|---|---|---|
| Principe | `sites_en_ecriture` (rattachés, non archivés) et `sites_en_lecture` (rattachés, archivés compris) | chaque rapport ajoute lui-même les sites archivés | l'archivage de site disparaît |
| Apprentissage | nul | nul | nul |
| Exploitation | rien | rien | les sites fermés encombrent toutes les listes |
| Agent de code | bon : le nom dit l'usage | mauvais : une exception oubliée ne se voit pas | bon |
| Plus gros risque | prendre l'une pour l'autre : couvert par les tests de S-3 | un rapport qui oublie l'exception | écritures sur un site fermé |

## Décision

On retient A. `comptes/perimetre.py` expose `sites_en_ecriture(utilisateur)`
et `sites_en_lecture(utilisateur)`, à la place de `sites_autorises` ;
`exiger_site` vaut pour l'écriture.

Aucune brique nouvelle (ADR 0001, versions vérifiées le 2026-11-22).

Le détail :
- **Écrire** : sites rattachés et non archivés ; tous les sites non archivés
  avec `acces_tous_sites`. Un site archivé ne reçoit plus aucune opération.
- **Lire** : les mêmes, sites archivés compris. Les listes de saisie ne
  proposent que les sites en écriture.
- **Transferts** : le transfert, son opération d'envoi, sa réception et
  leurs mouvements se lisent par l'origine comme par la destination. Un
  troisième site ne voit rien.
- **`voir_stock_tous_sites`** (H46) donne les quantités de tous les sites :
  stock présent, stock à une date, transit. Il ne donne ni la fiche article
  détaillée (auteur, motif, opération) ni les opérations des autres sites.
- Le reste de l'ADR 0002 est inchangé : table `SiteAutorise`, droit
  `acces_tous_sites`, porte déclarée par chaque route, test de balayage.

## Justification

1. Le nom de la fonction dit ce qu'on fait : la confusion se voit à la
   relecture.
2. L'historique reste entier, comme le promet le schéma.
3. Les deux côtés d'un transfert voient la même chose : l'écart se discute
   sur les mêmes chiffres.
4. H18 sert à préparer un transfert : les quantités suffisent, les noms des
   employés des autres sites n'y servent pas.

## Conséquences

Positives :
- le stock total d'une date passée ne change pas quand on archive un site ;
- le destinataire lit le détail de ce qu'il va recevoir.

Négatives :
- deux fonctions au lieu d'une : une de plus à tester ;
- la règle de lecture des transferts est une exception au principe « le
  site de l'opération décide », à écrire dans la requête des opérations.

## Contre-argument conservé

C, ne jamais archiver un site, supprime le problème : avec 15 à 25 sites,
un site fermé de temps en temps ne gêne guère. Il n'a pas gagné parce qu'il
faut bien empêcher les écritures sur un site fermé, et que cet état
« fermé » est justement l'archivage.

## Conditions de reconsidération

- Un utilisateur détaché d'un site doit perdre aussi la lecture de son
  historique à une date donnée : la table prend des dates (ADR 0002).
- `voir_stock_tous_sites` doit montrer le détail des mouvements (H46
  infirmée).
