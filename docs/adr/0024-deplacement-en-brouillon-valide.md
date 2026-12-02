# ADR 0024 — Un déplacement entre sites : un brouillon, puis une validation, sans transit

Statut : proposé le 2026-12-02 ; accepté le 2026-12-02 (porteur) ; remplace H11 (deux temps, transit, écart) et l'usage de H33 et H37

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

H11 (cadrage, « à confirmer ») : un transfert se fait en deux temps. L'envoi sort la
marchandise du site A, la réception l'entre au site B ; entre les deux elle est « en
transit » et compte dans le stock total ; un écart à la réception est noté (H37), et A peut
reprendre son envoi (H33). C'est en place : `stock.Transfert`, `stock.Reception`, les droits
`stock.envoyer_transfert` et `stock.recevoir_transfert`, les écrans d'envoi et de réception
(E-7), les rapports du transit et des écarts (A-7, E-10), « annuler et remplacer » un envoi
ou une réception (M-20 ; A-18 sur sa branche), quatre contrôles de `verifier_soldes`.

Le porteur, le 2026-12-02, mot pour mot : « ce qui est transit on ne gere pas », puis
« deplacement en brouillon ainsi que la validateur du superutilisateur ou droit ».

Compris ainsi : quelqu'un prépare un déplacement (d'où, vers où, quels articles, combien),
qui n'écrit aucun stock ; une personne habilitée (le superutilisateur, ou qui a un droit)
le valide ; à la validation, la marchandise quitte A et entre en B au même instant. Ni
transit, ni réception, ni écart.

Contraintes : rien de validé ne se modifie (règle 7, ADR 0003) ; le stock n'est jamais
négatif, et rien ne le réserve (ADR 0004, 0015) : le brouillon ne garantit donc pas le
stock ; chaque `Operation` porte un seul site ; « Brouillon » désigne déjà, dans
`CONTEXT.md`, la commande proposée par MCP (ADR 0006, après la V1). Aucune donnée de
production.

## Options

### A. La mécanique

| | **A1. Brouillon hors du stock, validation qui écrit l'envoi et la réception ensemble** (recommandé) | A2. Nouvelles natures, tables du transfert retirées | A3. Garder les deux temps, brouillon avant l'envoi |
|---|---|---|---|
| Principe | table `stock.Deplacement` et ses lignes, modifiables tant que non validées ; la validation écrit, dans une transaction, l'envoi et sa réception entière, par les services d'aujourd'hui ; le transit dure zéro seconde | une opération de sortie et une d'entrée, sans `Transfert` ni `Reception` | le transit reste |
| Apprentissage | faible : le stock garde son écriture, une table de plus | élevé | faible |
| Exploitation | un geste de préparation, un de validation ; plus de réception à faire | pareil | trois gestes |
| Agent de code | services, verrous, `verifier_soldes` et M-20 inchangés ; écrans et rapports à simplifier | migration, M-10, M-20, A-4, A-7, A-18, E-7, E-10 à réécrire | peu |
| Plus gros risque | une table de plus (décision du porteur) ; des mots du transit restent dans le code | large réécriture d'un code vert | contredit le porteur |

### B. Qui valide

| | **B1. Un droit, `stock.valider_deplacement`** (recommandé) | B2. Le superutilisateur seul | B3. Le droit, mais jamais son propre brouillon |
|---|---|---|---|
| Principe | donné au chef ; le superutilisateur l'a d'office ; qui prépare garde `stock.envoyer_transfert` | aucun droit nouveau | deux personnes par déplacement |
| Risque | un chef valide ce qu'il a préparé | une seule personne pour tous les sites | un petit site reste bloqué |

### C. Le stock entre le brouillon et la validation

Aucune option : le stock se contrôle à la validation, sous les verrous du service ; un
manque refuse la validation, ligne par ligne, et le brouillon reste à corriger.

## Décision

Réponses du porteur, le 2026-12-02, mot pour mot : sur la validation sans réception :
« c'est une seule personne qui valider ca cas meme » ; qui valide : « Un droit donné au
chef (Recommandé) ». Compris ainsi : A1, B1 ; une seule validation, par une seule personne,
sans confirmation à l'arrivée ; qui a le droit valide aussi ce qu'il a préparé.

- Un déplacement se prépare en brouillon : site d'origine, site de destination, lignes
  (article, quantité). Il se modifie et se rejette tant qu'il n'est pas validé ; rejeté, il
  est gardé avec son motif, jamais effacé ; ses changements vont au journal d'audit.
- Qui a `stock.envoyer_transfert` sur le site d'origine le prépare ; qui a
  `stock.valider_deplacement` (ou le superutilisateur) le valide.
- La validation écrit l'envoi et la réception entière dans la même transaction, à la même
  date réelle : la marchandise ne reste jamais en transit.
- Ne sont plus proposés : l'écran de réception, la réception avec écart, le retour à
  l'expéditeur, le droit `stock.recevoir_transfert`, les rapports du transit et des écarts.
  Une différence constatée à l'arrivée se répare par une correction (droit et motif, H9).
- Un déplacement validé se remplace par l'ADR 0020, envoi et réception ensemble (M-20).
- Vocabulaire : « Déplacement » pour la demande et son état ; l'entrée « Brouillon » de
  `CONTEXT.md` devient « Brouillon de commande ».

## Justification

1. Le client ne suit pas la marchandise en route : deux gestes de moins par transfert.
2. A1 garde l'écriture du stock telle qu'elle est testée ; seule la porte d'entrée change.
3. Un brouillon n'est pas un document validé : il se modifie sans dérogation à la règle 7.
4. Un droit, plutôt que le seul superutilisateur, suit « un droit par geste » (`CONTEXT.md`).

## Conséquences

Positives : plus de marchandise « en transit » à expliquer ; un contrôle par une personne
habilitée avant tout mouvement entre sites ; la réception disparaît des postes.

Négatives : du code vert est retiré ou caché (réception, écarts, retour à l'expéditeur,
deux rapports, leurs essais) ; une table de plus et un droit de plus ; l'écart à l'arrivée
passe par une correction, plus par la réception ; A-18 (branche non fusionnée) et E-19
portent des routes d'envoi et de réception à relire ; le critère du cadrage « le stock
total compte la marchandise en transit » devient sans objet ; H11, H33, H37, H60 à mettre à
jour. Tâches : M-23, A-23, E-29.

## Contre-argument conservé

Sans transit, une marchandise validée mais pas encore arrivée est comptée à la destination,
qui peut la promettre à une commande ; et une perte en route ne se voit qu'à un inventaire.
Il ne gagne pas parce que les sites sont tous à Bamako (H1) et que le client ne veut pas
de ce suivi ; une correction tracée répare l'écart.

## Conditions de reconsidération

- Des écarts à l'arrivée reviennent souvent : rétablir la réception (le code d'aujourd'hui).
- Des brouillons attendent des jours leur validation : revoir B.
- Un site hors de Bamako ouvre : rouvrir le transit.
