# ADR 0023 — Un magasin a toujours un dépôt, et vend ou non depuis son propre stock

Statut : proposé le 2026-12-02 ; accepté le 2026-12-02 (porteur : « Oui, mais afficher « Entrepôt » ») ; remplace « le magasin toujours » des ADR 0015 et 0022

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Le 2026-11-29, le journal notait deux questions sans réponse : d'où sortent physiquement
les fers d'une vente, et le sens du mot « magasin » pour le client, qui « répète que le
magasin est différent du dépôt ». Le porteur y répond le 2026-12-02, mot pour mot :

- « le choix des sites doit etre dans la commande on ne vend pas d'un magasin selon mon
  client mais je sais dans des magasins eloigne on n'est oblige de faire ca ou lors de la
  creation du magasin decder sil le fait ou non donc on peut creer un depot lors de la
  creation du magasin » ;
- « un entrepot sert un magasin, magasin a toujours des entrepots lies, un retour revient
  au site au depot au magasin ».

Compris ainsi : le magasin est d'abord le lieu où l'on vend ; la marchandise sort de ses
dépôts (le client dit « entrepôts ») ; un magasin éloigné vend aussi ce qu'il garde sur
place ; cela se décide à la création du magasin ; tout magasin a au moins un dépôt.

Ce qui tient déjà (rien à refaire) : le site de chaque ligne se choisit à la commande, la
livraison part du site de la ligne (ADR 0022) ; le retour revient au site qui a livré,
dépôt ou magasin (ADR 0016) ; un dépôt dépend d'un seul magasin (H1), et une commande ne se
sert jamais chez un autre magasin (ADR 0015).

Ce que le code suppose et qui ne tient plus pour un magasin qui ne vend pas son stock :

- tout magasin détient du stock : il reçoit entrées, stock initial, corrections, transferts ;
- la saisie propose « le magasin toujours », même à zéro (`GET /magasins/{id}/emplacements`,
  ADR 0022) ;
- une ligne envoyée sans site va au magasin (T640), et l'écran de modification y met tout
  article ajouté (T790, E-27, pas encore fusionnée).

Une ligne tomberait ainsi sur un site vide, et sa livraison serait refusée (ADR 0004).
Aucune donnée de production : le pilote (D-8) n'a pas commencé.

## Options

### A. Le stock propre du magasin

| | **A1. Un réglage par magasin** (recommandé) | A2. Aucun magasin ne détient de stock | A3. Ne rien changer au modèle |
|---|---|---|---|
| Principe | `Site.vend_son_stock` (magasins seuls), choisi à la création ; à « non », le magasin ne porte ni stock ni ligne de commande | toute marchandise est dans un dépôt ; un magasin éloigné reçoit un dépôt « sur place » | on laisse vides les magasins concernés |
| Apprentissage | faible : une colonne, un contrôle dans le service unique | moyen : règle unique, mais un lieu devient deux sites | nul |
| Exploitation | un choix à la création ; le magasin éloigné reste un seul site | l'équipe d'un petit magasin tient deux sites, deux périmètres | des lignes tombent sur le magasin vide, livraisons refusées |
| Agent de code | une migration `referentiels`, le service du stock, les lignes de commande, deux écrans | tout ce qui écrit sur un magasin est à reprendre (import, essais, volume) | rien |
| Plus gros risque | un magasin mal réglé à la création | changement large pour le seul cas éloigné | contredit le client |

### B. Le dépôt à la création du magasin

| | **B1. Créé du même geste, obligatoire** (recommandé) | B2. Proposé, facultatif |
|---|---|---|
| Principe | créer un magasin crée son premier dépôt dans la même transaction ; le dernier dépôt non archivé d'un magasin ne s'archive pas | l'écran propose le dépôt, on peut passer |
| Risque | un dépôt de plus pour le magasin éloigné, peut-être inutile | un magasin sans stock propre et sans dépôt ne peut rien vendre |

### C. Changer le réglage plus tard

| | **C1. Le superutilisateur, magasin vidé** (recommandé) | C2. Jamais |
|---|---|---|
| Principe | passer à « non » exige un stock nul au magasin et aucune ligne de commande ouverte sur lui ; passer à « oui » est libre ; journal d'audit | une erreur de création se répare par un nouveau magasin |
| Risque | un contrôle de plus, à tester | codes et commandes à refaire pour une case mal cochée |

### D. Le mot affiché

`CONTEXT.md` interdit « entrepôt » comme synonyme de « dépôt ». Le client dit « entrepôt »,
pour la même chose (« un entrepot sert un magasin »). D1 (recommandé) : garder « dépôt »
partout, écrans compris. D2 : afficher « Entrepôt » sur les écrans, garder `depot` dans le
code ; un seul mot affiché, mais tous les textes, essais et le guide sont à reprendre.

## Décision

Réponse du porteur, le 2026-12-02, à la proposition A1, B1, C1 : « Oui, mais afficher
« Entrepôt » ». Compris ainsi : A1, B1, C1, D2 (D1 recommandé, non retenu).

- Les écrans, les messages du serveur, l'admin, les exports et le guide disent
  « entrepôt » ; le code garde `depot` (modèle, nature, routes), et le code généré reste
  `DEP-001` (ADR 0017) tant que le porteur ne demande pas autre chose.
- Un magasin a `vend_son_stock`, vrai ou faux, choisi à sa création ; un dépôt n'a pas ce réglage.
- À « non » : le service unique refuse toute écriture de stock sur le magasin (entrée, stock
  initial, correction, arrivée d'un transfert), et le dit ; une ligne de commande ne peut
  pas porter le magasin ; la saisie ne le propose pas.
- Une ligne envoyée sans site (T640) : le magasin s'il vend son stock ; sinon son seul dépôt
  s'il n'en a qu'un ; sinon refus, « indiquez le dépôt ».
- Créer un magasin crée son premier dépôt ; un magasin garde toujours un dépôt non archivé.
- Inchangés : le site de la ligne à la commande et la livraison qui le suit (0022), le retour
  remis au site qui a livré (0016), le périmètre du magasin sur ses dépôts (0015).

## Justification

1. Le client décrit deux sortes de magasins ; un réglage les distingue sans doubler les sites.
2. Le refus est écrit une fois, dans le service unique du stock (ADR 0003, 0004).
3. Le dépôt créé avec le magasin rend la règle « toujours un dépôt » vraie dès le premier jour.
4. Rien n'est à migrer : pas de donnée de production.

## Conséquences

Positives : la question ouverte du 2026-11-29 est fermée ; une ligne ne tombe plus sur un
site vide ; l'écran de saisie ne montre que des sites qui peuvent servir.

Négatives : une migration et un contrôle de plus ; « le magasin toujours » (0015, 0022) et
T640 sont à reprendre dans le service, la route des emplacements, la saisie (E-17) et la
modification (E-27, T790) ; l'import du stock initial (I-3) refuse un magasin sans stock
propre, et la liste du jour J (I-4) doit le dire ; les jeux d'essai et `generer_volume`
écrivent aujourd'hui sur les magasins ; « entrepôt » à l'écran et `depot` dans le code font
deux mots pour une chose, et tous les textes affichés et leurs essais sont à reprendre.
Tâches : M-22, A-22, E-28 ; le mot affiché : E-30.

## Contre-argument conservé

Un magasin sans stock propre peut rester vide sans réglage : la saisie ne propose déjà que
les dépôts qui ont l'article. Il ne gagne pas parce que le magasin, lui, est toujours
proposé et reste le site par défaut : sans réglage, l'erreur est à un clic.

## Conditions de reconsidération

- Un entrepôt sert plusieurs magasins : revoir H1 et le périmètre (ADR 0002, 0015).
- Tous les magasins finissent à « oui », ou tous à « non » : retirer le réglage.
- Le dépôt créé d'office reste vide dans les magasins éloignés : passer à B2.
