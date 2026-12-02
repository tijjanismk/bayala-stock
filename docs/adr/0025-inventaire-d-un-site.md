# ADR 0025 — L'inventaire d'un site : un comptage, puis une validation, sans écran

Statut : proposé le 2026-12-02 ; accepté le 2026-12-02 (porteur) ; remplace H30 ; complète 0003 et 0004

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

H30 (cadrage, « à confirmer ») : pas de saisie d'inventaire d'un site en V1 ; un écart se
répare par des corrections une à une (H9 : droit `stock.corriger_stock`, motif, rapport des
corrections). C'est en place (`stock/corrections.py`, M-4).

Le porteur, le 2026-12-02, mot pour mot : « etudie l'inventaire complet d'un site mais ca ne
modifie pas le change manuel parce c ca quil se croit a l'aise et protege donc on le suit
mais on peut etudie et implementer les inventaire sans le mettre dans l'interface ».

Compris ainsi : le client garde la correction manuelle, où il se sent à l'aise et protégé ;
elle ne change en rien. L'inventaire s'ajoute à côté, dans le serveur, sans écran.

Contraintes : le stock se calcule, il ne se saisit pas, et rien de validé ne se modifie
(règle 7, ADR 0003) ; il n'est jamais négatif et rien ne le réserve (ADR 0004) ; chaque
opération porte deux dates, celle du geste et celle de la saisie (H21) : un comptage fait sur
papier se saisit plus tard, pendant que le site vend. Aucune donnée de production.

## Options

### A. Ce que la validation écrit

| | **A1. Une nature à part, `inventaire`** (retenu) | A2. Une correction ordinaire, motif « Inventaire n° … » |
|---|---|---|
| Principe | l'écart de chaque article s'écrit dans une opération de nature `inventaire` | l'écart passe par `corriger_stock` |
| Exploitation | le rapport des corrections ne contient que les corrections manuelles | corrections manuelles et écarts d'inventaire mêlés |
| Agent de code | une nature de plus (contrainte, numéro, libellé) | rien de neuf |
| Plus gros risque | une nature à nommer partout où les natures se lisent | la correction manuelle du client change de sens |

### B. Un article qui bouge entre le comptage et la validation

| | **B1. La ligne est à recompter** (retenu) | B2. Site bloqué pendant l'inventaire | B3. Écart calculé à la validation |
|---|---|---|---|
| Principe | la ligne garde l'heure du comptage et le stock lu ; un mouvement de l'article depuis la rend « à recompter » | aucun geste de stock tant qu'un inventaire est ouvert | compté moins stock de l'instant, sans contrôle |
| Exploitation | le site travaille ; quelques lignes à refaire | le site ne vend plus | aucun effort |
| Plus gros risque | un site très actif recompte souvent | vente arrêtée | faux écart écrit dans le stock |

### C. L'étendue

C1. Complet obligatoire (refus tant qu'un article en stock n'est pas compté) ; **C2. Partiel
permis** (retenu) : on valide ce qui est compté, un article non compté n'est jamais touché.

### D. Par où le comptage entre, sans écran

**D1. Modèle, services et API** (retenu) ; D2. modèle et services seuls ; D3. avec un import
Excel d'une feuille de comptage.

## Décision

Réponses du porteur aux quatre questions, le 2026-12-02, mot pour mot : « Nature
« inventaire » (Recommended) » ; « Ligne à recompter (Recommended) » ; « Partiel permis » ;
« Modèle, services et API (Recommended) ». Soit A1, B1, C2, D1.

- Un inventaire porte un site. Il s'ouvre, reçoit des lignes de comptage (article, quantité
  comptée, zéro ou plus), puis se valide. Tant qu'une ligne n'est pas validée, elle se
  recompte ; ses changements vont au journal d'audit (ADR 0005).
- Le serveur seul lit le stock : à l'enregistrement d'une ligne, il garde le stock présent
  de l'article sur le site (`stock_lu`) et l'heure du comptage. L'écart est compté moins lu.
- Une ligne est « à recompter » dès qu'un mouvement de l'article sur ce site est daté ou
  saisi après l'heure de son comptage. Elle ne se valide pas ; la recompter la remet à jour.
- La validation écrit, dans une transaction et sous les verrous du service unique (ADR 0004),
  une opération de nature `inventaire` sur le site : un mouvement par ligne valide dont
  l'écart n'est pas nul. Une ligne sans écart est marquée validée, sans mouvement. Les lignes
  à recompter sont rendues une à une, comme un refus par ligne ; les autres passent.
- Le stock ne devient jamais négatif : après la validation, il vaut la quantité comptée.
- Clé d'idempotence sur la validation (ADR 0007). Périmètre : le filtre central (ADR 0002).
- La correction manuelle ne change pas : son geste, son droit, son motif, son rapport.
- Aucun écran, aucun lien de menu, aucun rapport d'inventaire. Le journal des mouvements et
  la fiche de l'article montrent ces mouvements, sous le nom « inventaire ».
- Un magasin qui ne vend pas son stock (ADR 0023) n'a pas d'inventaire : le service refuse.

Choisi seul, à valider (T840, T841) : deux droits, `stock.saisir_inventaire` (ouvrir, compter)
et `stock.valider_inventaire` (valider, clore), donnés au groupe du chef, le second seul
exigé pour valider ; l'heure du comptage est celle de la saisie par défaut, jamais future, et
peut être donnée plus tôt selon les règles d'antidatage (H35) ; un inventaire se valide en
plusieurs fois et se clôt par un geste ; clos, il est figé par déclencheur, ses lignes non
validées gardées ; l'opération porte la date de la validation et le numéro de l'inventaire.

## Justification

1. Le client garde ce qui le rassure : la correction manuelle reste seule dans son rapport.
2. Le stock ne peut pas être faussé : un écart ne s'écrit que si rien n'a bougé depuis le
   comptage ; sinon la ligne se recompte.
3. Le site n'arrête pas de vendre pour compter.
4. Le détail reste lisible pour toujours : compté, stock lu, écart, qui, quand, par ligne.
5. Le service unique, ses verrous et `verifier_soldes` ne changent pas.

## Conséquences

Positives : inventaire par rayon ou d'un site entier ; les écarts ne se mêlent pas aux
corrections ; l'écran se branchera plus tard sans toucher au serveur.

Négatives : deux tables et une nature de plus (décision du porteur) ; partiel permis, donc
rien ne dit qu'un site a été vu en entier ; sans écran, l'inventaire n'est joignable que par
l'API ; un site très actif recompte des lignes ; une erreur dans un inventaire validé se
répare par une correction manuelle ou un nouvel inventaire, pas par l'ADR 0020.

## Contre-argument conservé

Bloquer le site pendant l'inventaire (B2) est la pratique la plus sûre et la plus simple à
expliquer. Elle n'a pas gagné : le grossiste vend tous les jours, et B1 donne la même sûreté
ligne par ligne, au prix de quelques recomptages.

## Conditions de reconsidération

- Le client veut prouver qu'un site a été compté en entier : revoir C (liste des manquants).
- Les recomptages deviennent trop nombreux sur un site : revoir B (blocage par rayon).
- Le comptage se fait sur une feuille Excel : ouvrir D3.
- Une erreur d'inventaire validé revient souvent : étendre l'ADR 0020 à cette nature.
