# ADR 0019 — Une référence libre et facultative sur la commande

Statut : proposé le 2026-11-29 ; accepté le 2026-11-29 (porteur : « Superutilisateur seul »)

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

La vente et l'argent restent dans un autre logiciel (cadrage, H3, H4) :
toute vente y est saisie, puis donne une commande ici (double saisie
assumée). Rien ne relie aujourd'hui une commande de Bayala Stock à la
pièce de l'autre logiciel ; le rapprochement se ferait de mémoire, par
client et par date.

Le porteur, le 2026-11-29 : « on laisse un champ comme reference
nullable », « parceque on ne sait pas si on va mettre n facture ou n
commande de l'autre ». Ce qu'on ignore encore : quel logiciel fait la
pièce, si elle naît avant ou après la livraison, si une pièce couvre une
commande ou plusieurs.

Contraintes de l'existant :

- `Operation` porte déjà une `reference` libre (entrée, H8) : même nom,
  même sens (« ce que dit l'autre papier »).
- Une commande se fige à sa première livraison ou annulation ; un
  déclencheur refuse alors toute modification sauf `soldee_le`
  (ADR 0008, B10). Une pièce faite après la livraison ne pourrait plus
  s'inscrire.
- Les modifications d'une commande vont au journal d'audit (ADR 0005).
- `CONTEXT.md` : aucun prix (H3) ; cette colonne n'en porte pas.

## Options

### A. Quand la référence se saisit et se change

| | Saisie à la création, modifiable tant que la commande n'est pas figée | **Modifiable à tout moment, même figée (par le superutilisateur, ADR 0020), chaque changement au journal d'audit** (retenu) | Posée une seule fois, même figée, puis jamais changée |
|---|---|---|---|
| Coût d'apprentissage | nul : comme les autres champs | faible : une exception de plus au déclencheur, comme `soldee_le` | faible : exception au déclencheur, plus une règle « vide → rempli seulement » |
| Coût d'exploitation | une pièce faite après la livraison ne s'inscrit jamais | aucun blocage ; une faute de frappe se corrige | une faute de frappe reste pour toujours |
| Maturité, risque | déclencheur inchangé | l'audit garde qui, quand, avant, après (ADR 0005) | traçabilité forte, mais sans correction possible |
| Facilité pour un agent | rien à changer au déclencheur | une migration qui ajoute `reference` à la liste des colonnes permises après figeage | même migration, plus un test de la règle |
| Plus gros risque | champ vide sur la moitié des commandes si la pièce vient après | une référence changée en douce : l'audit le montre | une erreur de saisie qu'il faut expliquer à la main |

### B. Forme de la colonne

`reference` : texte de 50 caractères au plus, `NULL` quand rien n'est
saisi (une chaîne vide devient `NULL`, la base refuse `''`), espaces de
bord retirés par le serveur ; **pas unique** (une pièce peut couvrir
plusieurs commandes, une commande peut être ressaisie) ; un index pour
la recherche. Écarté : deux champs « n° de facture » et « n° de
commande externe » — le porteur ne sait pas encore lequel servira.

## Décision

Accepté par le porteur le 2026-11-29 : `commandes.Commande` gagne `reference`
(texte, 50 caractères, nulle par défaut, non unique, indexée), saisie à
la création et modifiable comme le reste tant que la commande n'est pas
figée ; après le figeage, modifiable par le seul superutilisateur (ADR 0020),
seule
exception au déclencheur de figeage avec `soldee_le` ; chaque changement
inscrit au journal d'audit ; elle s'affiche sur la fiche, les
listes, les rapports et l'export Excel des commandes, et la liste des
commandes se cherche par elle. Aucune dépendance, aucune version.

## Justification

1. Le porteur ne sait pas encore quelle pièce de l'autre logiciel sera
   citée : un seul champ libre, au nom neutre, couvre les deux cas.
2. Une pièce peut naître après la livraison : un champ figé avec la
   commande resterait vide ; l'exception au déclencheur existe déjà pour
   `soldee_le`, c'est le même patron.
3. La référence ne touche ni au stock ni aux quantités : la modifier ne
   contredit pas « rien de validé ne se modifie » (règle 7), qui vise les
   opérations ; l'audit garde avant et après.
4. Non unique, parce qu'on ignore le rapport entre pièces et commandes ;
   une unicité imposée trop tôt bloquerait la saisie.
5. Même nom que `Operation.reference` : un terme, un sens.

## Conséquences

Positives : chaque vente devient traçable dans les deux logiciels
(`CMD-42` ↔ la pièce de l'autre) ; le rapprochement se fait par Excel ;
aucune dépendance ; le déclencheur garde sa forme.

Négatives : une migration `commandes` et une exception de plus au
déclencheur de figeage ; une colonne de plus dans les écrans de saisie,
la fiche, les listes et l'export ; le champ peut rester vide, l'outil ne
force rien ; une référence fausse n'est détectée par personne.

## Contre-argument conservé

« Une commande figée ne doit plus bouger du tout : c'est ce qui rend
l'historique sûr. » Il n'a pas gagné parce que la référence ne porte ni
quantité ni stock, que l'audit garde chaque changement, et qu'une pièce
faite après la livraison doit pouvoir s'inscrire. Si le porteur préfère
la sûreté à la correction, l'option « posée une seule fois » reste
possible sans autre changement de forme.

## Conditions de reconsidération

- Le porteur choisit l'autre logiciel et sa pièce : la référence peut
  devenir obligatoire, ou unique, ou se dédoubler (facture et commande).
- Les commandes se créent par import depuis l'autre logiciel (H4
  infirmée) : la référence vient alors du fichier, et devient la clé du
  rapprochement.
- Une facturation entre dans l'outil (H3 infirmée) : le numéro de
  facture devient un document à part, avec son compteur (ADR 0018).
