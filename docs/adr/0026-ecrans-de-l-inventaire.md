# ADR 0026 — Les écrans de l'inventaire

Statut : proposé le 2026-12-03 ; accepté le 2026-12-03 (porteur : « on fait l'ecran des inventaire », puis « Oui, je confirme » sur le périmètre) ; complète 0025

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

L'ADR 0025 a mis l'inventaire d'un site dans le serveur et l'API (M-24, A-24), et décidé :
« Aucun écran, aucun lien de menu, aucun rapport d'inventaire ». Le porteur l'avait voulu
ainsi le 2026-12-02 : le client se sent « à l'aise et protégé » avec la correction manuelle,
et l'on pouvait « implementer les inventaire sans le mettre dans l'interface ». Le même ADR
prévoyait la suite : « l'écran se branchera plus tard sans toucher au serveur ».

Le porteur, le 2026-12-03, mot pour mot : « on fait l'ecran des inventaire ».

Compris ainsi : l'inventaire devient joignable à l'écran. Sa mécanique (ADR 0025 : lignes de
comptage, stock lu, ligne « à recompter », validation par un droit, nature `inventaire`,
partiel permis) ne change pas ; seule la ligne « aucun écran, aucun lien de menu » tombe.

Contraintes : l'écran ne juge rien, le serveur seul valide (`CONTEXT.md`) ; la correction
manuelle garde son geste, son droit, son motif et son rapport (ADR 0025) ; mise en page
depuis 320 px, ni emoji ni signe dessiné (ADR 0021) ; un test du serveur garde aujourd'hui
l'absence d'écran (`test_aucun_ecran_ni_lien_de_menu_pour_l_inventaire`).

## Options

| | **A1. Écrans complets, montrés selon les droits** (retenu) | A2. Lecture seule à l'écran | A3. Rester sans écran |
|---|---|---|---|
| Principe | liste par état, ouverture, comptage et recomptage par ligne, validation, clôture ; lien de menu pour qui a `stock.saisir_inventaire` ou `stock.valider_inventaire` | l'écran montre les inventaires ; compter et valider restent à l'API | l'ADR 0025 tel quel |
| Apprentissage | faible : mêmes composants que les déplacements (E-29) | très faible | nul |
| Exploitation | le chef compte et valide depuis son poste ou son téléphone | il faut un autre outil pour compter | l'inventaire reste inutilisable par le client |
| Agent de code | une tâche d'écran (E-33), aucun changement du serveur | une demi-tâche | rien |
| Plus gros risque | un inventaire validé par erreur écrit des écarts dans le stock | l'inventaire ne sert à personne | contredit le porteur |

## Décision

A1 : l'inventaire a ses écrans (tâche E-33), sur l'API d'A-24, sans changer le serveur.

- Liste des inventaires d'un site, par état ; ouvrir un inventaire ; compter et recompter une
  ligne ; voir stock lu, compté, écart et l'état « à recompter » en mots ; valider ; clore.
- Le lien de menu et les boutons ne se montrent qu'à qui a le droit (`/api/moi`) : les deux
  droits restent ceux de l'ADR 0025 (T840), donnés au seul groupe du chef. Un gestionnaire
  de magasin ou d'entrepôt ne voit donc rien de nouveau.
- La correction manuelle ne change pas. Toujours aucun rapport d'inventaire : le journal des
  mouvements et la fiche de l'article montrent ces mouvements.
- Le test qui gardait l'absence d'écran est retiré avec E-33.

## Justification

1. Le porteur le demande, et l'ADR 0025 l'avait prévu : rien du serveur n'est à refaire.
2. Sans écran, un inventaire n'est joignable que par l'API : le client ne peut pas s'en servir.
3. Ce qui rassurait le client reste : la correction manuelle est intacte, et les écrans de
   l'inventaire ne se montrent qu'au chef.
4. Le serveur juge toujours : une ligne dont l'article a bougé ne se valide pas, à l'écran
   comme par l'API.

## Conséquences

Positives : l'inventaire devient un outil du quotidien ; les écarts restent séparés des
corrections ; aucune table, aucune route, aucun droit de plus.

Négatives : un geste de plus à expliquer au chef (guide D-6) ; un inventaire validé par
erreur ne se défait pas par l'ADR 0020 (ADR 0025) : il se répare par une correction ou un
nouvel inventaire ; depuis la révision de H35 du 2026-12-03 (date du jour obligatoire),
l'heure d'un comptage ne peut plus être donnée la veille sans un droit donné à la main : un
comptage fait sur papier se saisit le jour même ; partiel permis, donc l'écran ne dit pas
qu'un site a été vu en entier.

## Contre-argument conservé

Le client se croit « à l'aise et protégé » avec la correction manuelle : lui montrer un
second chemin vers le stock peut le troubler, ou mener à corriger deux fois le même écart.
Il n'a pas gagné parce que le porteur le décide en connaissance de cause, que la correction
reste telle quelle, et que seul le chef voit les écrans de l'inventaire.

## Conditions de reconsidération

- Le client corrige à la main un écart déjà écrit par un inventaire : revoir qui voit quoi.
- Le chef veut que les gestionnaires comptent : donner `stock.saisir_inventaire` à leurs
  groupes (une ligne dans `initialiser_groupes`), la validation restant au chef.
- Le comptage se fait sur papier la veille : rouvrir l'heure du comptage (H35).
- Le client veut prouver qu'un site a été compté en entier : la condition de l'ADR 0025.
