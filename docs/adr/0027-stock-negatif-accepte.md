# ADR 0027 — Le stock peut devenir négatif

Statut : proposé le 2026-12-03 ; décision de principe du porteur le 2026-12-03 (« on accepte les stocks negatifs ecrits ca ») ; périmètre à confirmer par lui avant toute mise en œuvre ; remplacera le « jamais négatif » de l'ADR 0004 et H7 ; accepté le 2026-12-04 (porteur : A1, B2, C2) ; remplace le « jamais négatif » de l'ADR 0004 et H7

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Depuis le cadrage (H7) et l'ADR 0004, le stock d'un site ne descend jamais sous zéro : le
service unique refuse toute écriture qui rendrait un stock négatif, « même à une date
passée », ligne par ligne ; la base le tient aussi (contrainte
`stock_solde_quantite_positive` sur `stock.Solde`). Tout le reste s'appuie dessus : la
livraison refusée faute de stock, « livrer maintenant » tout ou rien (T662), le déplacement
validé seulement si l'origine a le stock (ADR 0024), le remplacement refusé s'il rend un
stock passé négatif (ADR 0020), l'inventaire (« le stock ne devient jamais négatif »,
ADR 0025), `verifier_soldes`, les messages « il manque … » des écrans.

Le porteur, le 2026-12-03, mot pour mot : « mets on accepte les stocks negatifs », puis
« on accepte les stocks negatifs ecrits ca ».

Compris ainsi : une sortie n'est plus refusée parce que le stock écrit ne suffit pas. Le
cas du terrain, supposé : la marchandise est là, mais son entrée n'est pas encore saisie ;
aujourd'hui le magasin ne peut pas livrer tant que l'entrée manque.

Contraintes : le stock reste la somme des mouvements (ADR 0003, 0004) ; rien de validé ne se
modifie (règle 7) ; la base porte une contrainte à lever par une migration ; une trentaine
de fichiers de tests du serveur et une vingtaine de fichiers d'écran parlent du stock
manquant. Aucune donnée de production.

## Options

### A. Où le négatif est permis

| | **A1. Partout** | A2. À la livraison seulement | A3. Avec un droit |
|---|---|---|---|
| Principe | aucune écriture n'est refusée faute de stock : livraison, déplacement, correction, remplacement, date passée | la livraison au client passe ; déplacement, correction et remplacement refusent encore | un droit (`stock.depasser_le_stock`) donné au chef ; sans lui, le refus d'aujourd'hui |
| Apprentissage | faible pour l'utilisateur : plus de blocage | moyen : deux règles à retenir | moyen : « demandez au chef » |
| Exploitation | le stock écrit peut mentir longtemps ; il faut regarder les négatifs | le négatif ne naît que d'une vente | le chef valide chaque dépassement |
| Agent de code | le refus sort du service ; contrainte levée ; beaucoup de tests à retourner | le refus reste, avec une exception par geste | le refus reste, un droit de plus |
| Plus gros risque | une erreur de saisie (mauvais article, mauvais site) ne se voit plus | un déplacement refusé là où la livraison passe : incompris | un compte partagé qui a le droit |

### B. Ce que l'écran dit

B1. Rien : le geste passe. **B2. Un avertissement en mots, qui ne bloque pas** (« le stock
écrit sera de −3 sacs ») (recommandé). B3. Une confirmation à chaque dépassement.

### C. Comment on retrouve les négatifs

C1. Rien de plus : l'écran du stock les montre. C2. Un filtre « stocks négatifs » sur
l'écran du stock et son export (recommandé). C3. Un rapport à part.

## Décision

Principe acquis (porteur, le 2026-12-03) : le stock négatif est accepté. Le périmètre
(A, B, C) n'est pas tranché : rien ne se code avant sa réponse. Avis de l'assistant : A1,
B2, C2, parce que le porteur dit « on accepte » sans réserve, qu'un avertissement garde la
vigilance sans bloquer la vente, et qu'un négatif qu'on ne sait pas retrouver ne se corrige
jamais.

Périmètre tranché par le porteur le 2026-12-04, réponses mot pour mot : « A1 Partout
(Recommandé) » ; « B2 Avertir (Recommandé) » ; « C2 Filtre (Recommandé) ». Soit :

- A1 : aucune écriture n'est refusée faute de stock, ni la livraison, ni le déplacement, ni
  la correction, ni l'inventaire, ni le remplacement, ni une date passée ; le service unique
  ne refuse plus, la contrainte `stock_solde_quantite_positive` est levée par une migration
  `stock` ; les verrous ne changent pas (M-25).
- B2 : le serveur rend, par ligne, le stock écrit après le geste quand il est négatif ;
  l'écran le dit en mots, sans bloquer (A-30, E-36).
- C2 : un filtre « stocks négatifs seulement » sur le stock et son export (A-30, E-36).

## Justification

1. Le terrain passe avant l'écriture : la marchandise présente doit pouvoir sortir.
2. Le stock reste la somme des mouvements ; un négatif dit « une entrée manque », ce qui
   est vrai.
3. Le refus protégeait surtout contre les erreurs de saisie : l'avertissement et le filtre
   reprennent ce rôle, sans bloquer.

## Conséquences

Positives : plus de livraison bloquée par une entrée en retard ; moins de corrections
faites pour « débloquer » ; le remplacement d'un document (ADR 0020) n'est plus refusé pour
un stock passé négatif.

Négatives : la promesse du cadrage « le stock ne descend jamais sous zéro » (H7) tombe ;
une erreur d'article ou de site ne se voit plus au moment du geste ; deux livraisons
simultanées peuvent sortir deux fois le même stock (le verrou reste, le refus non) ; une
migration `stock` lève la contrainte ; les refus par ligne de stock, « livrer maintenant »
tout ou rien (T662), la validation d'un déplacement (ADR 0024) et `verifier_soldes` sont à
revoir ; beaucoup de tests changent de sens ; les rapports et l'inventaire doivent lire un
stock négatif sans se tromper. À faire en une tâche à part (M-25, puis API et écrans).

## Contre-argument conservé

Un stock qui peut être négatif n'est plus une preuve : le porteur voulait un outil qui
« suit la marchandise », et un grossiste qui lit −40 sacs ne sait plus si c'est une entrée
en retard ou un vol. Il n'a pas gagné, sur décision du porteur ; l'avertissement et le
filtre des négatifs sont là pour que le doute se lève vite.

## Conditions de reconsidération

- Des négatifs restent des semaines sans entrée qui les explique : revenir à A3 (un droit).
- Les inventaires montrent des écarts que les négatifs cachaient : rétablir le refus.
- Le client veut bloquer certains articles seulement : un réglage par article.
