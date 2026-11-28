# ADR 0014 — Destinations d'un envoi : les sites non lus montrés à qui peut envoyer

Statut : proposé le 2026-11-28 | accepté le 2026-11-28 (porteur : « Oui, accepté »). Complète l'ADR 0009.

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Relevé par l'écran des transferts (E-7), vérifié dans le code le 2026-11-28 (A-12) :
- `GET /api/sites` ne rend que les sites que l'utilisateur lit (ADR 0002, 0009).
  Un gestionnaire rattaché à un seul site n'y trouve que le sien : l'écran
  d'envoi ne lui propose aucune destination. Le chef (`acces_tous_sites`) les voit tous.
- Le service `envoyer_transfert` accepte déjà toute destination existante, non
  archivée, autre que l'origine, sans condition de périmètre (T73) ; une
  destination inconnue rend « Site inconnu. », une archivée est refusée.
- H12 : un transfert relie deux sites quelconques ; la maquette
  `transfert-envoi.html` propose tous les autres sites, dépôts d'un autre
  magasin compris.
- ADR 0009 : « un troisième site ne voit rien » d'un transfert. Il ne dit
  rien du référentiel des sites lui-même ; ADR 0002 le lit par le périmètre.

Le droit d'envoyer existe donc sans moyen de choisir où ; il faut décider ce
qu'un utilisateur lit d'un site hors de son périmètre.

## Options

| | A. Route des destinations, droit d'envoyer | B. Rattacher les gestionnaires aux autres sites | C. Ouvrir `GET /api/sites` à tous les sites |
|---|---|---|---|
| Principe | `GET /api/transferts/destinations`, porte `stock.envoyer_transfert` : sites non archivés, id, code, nom, nature | l'administrateur ajoute des `SiteAutorise` | la liste rend tous les sites, `ecriture` dit où agir |
| Apprentissage | nul | nul | nul |
| Exploitation | rien | un rattachement par site et par gestionnaire, à tenir à jour | rien |
| Agent de code | bon : une route, une porte, un test | mauvais : la lecture et l'écriture suivent | moyen : chaque écran doit filtrer |
| Plus gros risque | qu'on y ajoute plus tard du stock ou des noms d'employés | le gestionnaire écrit et lit tout sur ces sites | les listes de saisie proposent des sites où l'on ne lit rien |

## Décision

On retient A : qui a `stock.envoyer_transfert` lit, par une route à part, la
liste des sites non archivés avec quatre champs seulement (id, code, nom,
nature) ; rien d'autre d'un site hors de son périmètre (ni stock, ni
opération, ni archivés, ni lecture ou écriture). `sites_en_lecture`,
`GET /api/sites` et l'ADR 0009 sont inchangés.

Aucune brique nouvelle (ADR 0001) : pas de version à vérifier.

## Justification

1. La route montre exactement l'ensemble que le service accepte déjà (T73) :
   elle ne révèle rien qu'un envoi ne puisse déjà essayer.
2. Code, nom et nature d'un site ne sont ni du stock ni une donnée personnelle ;
   la règle de l'ADR 0009 sur les transferts et les opérations tient.
3. Le droit d'envoyer décide, pas le périmètre : sans lui, 403 ; un compte qui
   ne fait que lire n'apprend pas la liste.
4. Une route à part garde `GET /api/sites` pour ce qu'il dit : où je lis, où j'agis.

## Conséquences

Positives :
- un gestionnaire d'un seul site envoie vers tout site, comme H12 le prévoit ;
- aucune table, aucun rattachement de plus à administrer.

Négatives :
- un gestionnaire apprend le code et le nom de tous les sites ouverts ;
- deux listes de sites dans l'API, que l'écran ne doit pas confondre (la saisie
  de l'origine reste celle de `/api/sites`, `ecriture` vrai).

## Contre-argument conservé

T73 avait déjà tranché que la destination n'a pas à être dans le périmètre :
la liste n'en est que la conséquence, et une note dans les hypothèses aurait
suffi. Il n'a pas gagné parce que la règle « on lit un site par son
périmètre » (ADR 0002) reçoit ici une exception, et qu'une exception au
périmètre s'écrit dans un ADR, comme celle des transferts dans l'ADR 0009.

## Conditions de reconsidération

- Le porteur restreint les destinations (même magasin, ou une liste par
  site) : H12 infirmée, la route filtre.
- On veut montrer davantage d'un site non lu (stock, responsable) : nouvel ADR.
- Un site ne doit plus être connu des autres (site confidentiel).
