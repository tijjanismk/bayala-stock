# ADR 0015 — Une commande se sert dans le magasin et ses dépôts

Statut : accepté le 2026-11-28 ; décision A1 remplacée par l'ADR 0022 ; le stock propre du magasin revu par l'ADR 0023 le 2026-12-02

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

H2 (cadrage, 2026-11-22) disait : seul le magasin livre les clients,
depuis son propre stock ; un dépôt reçoit des entrées et fait des
transferts, il ne livre pas.

Le porteur l'infirme le 2026-11-28 (`docs/plan/journal.md`) : « on ne
vend que celui du magasin » voulait dire le stock du magasin **et de
ses dépôts**, pas celui des autres magasins. Ses réponses, mot pour
mot : le magasin garde de la marchandise « magasin et depot parceque
c'est possible dans des magasin (boutique) » ; le choix du site se
propose « si on choisit un article on nous propose le choix » ; une
ligne peut sortir « Oui, plusieurs dépôts » ; à faire « Après E-10 et
E-5 ». Jamais un site d'un autre magasin.

Modèle actuel (`docs/schema-donnees.md`) : chaque `Operation` porte un
seul `site` ; `Livraison` est un-à-un avec une `Operation` de nature
`livraison`, donc un seul site par ligne de `Livraison`, imposé par le
service comme le magasin de la commande (H2 d'origine). Une commande
accepte déjà plusieurs `Livraison` (plusieurs gestes de livraison dans
le temps) ; rien n'empêche qu'un seul geste de l'écran en crée
plusieurs d'un coup, une par site touché, dans la même transaction.
Aucune réservation de stock n'existe nulle part dans le projet : la commande ne contrôle pas
le stock à la saisie (M-6) ; seule la livraison le fait, par le
service unique (M-3, M-7). Les verrous se prennent déjà dans l'ordre
site, article, solde, triés (T70, `CONTEXT.md`) : le mécanisme sait
déjà verrouiller plusieurs sites dans une même transaction.

Marchandise concernée : surtout des pièces (fers à béton, portes,
fenêtres, isoplène, tôles).

Trois décisions à prendre, dans l'ordre où elles se posent.

## Options

### A. Où la quantité d'une ligne porte son site

| | **Portée par la livraison, via son `Operation`** (recommandé) | Portée par la ligne de commande |
|---|---|---|
| Coût d'apprentissage | faible : étend le patron déjà en place (`Operation.site`, service unique, verrous triés) ; un seul geste de l'écran peut créer plusieurs `Livraison` d'un coup, une par site touché | plus élevé : une répartition par site existe dès la saisie, à garder cohérente jusqu'à la livraison |
| Coût d'exploitation | aucune réservation à gérer ; la commande reste « quoi, combien », neutre au stock | exige soit une réservation (absente du projet), soit d'accepter que la répartition choisie à la commande soit révisée à la livraison — ce qui revient à l'option de gauche avec une étape en plus |
| Maturité, risque | aligné sur l'existant (`Operation` porte déjà un site, `Livraison` déjà plusieurs par commande) ; risque faible | aucune réservation n'existe dans le projet ; en créer une pour ce seul cas écarte du principe « le stock se calcule à partir des mouvements » |
| Facilité pour un agent de code | aucune nouvelle colonne : le service assouplit juste la contrainte « site = magasin de la commande » en « site = magasin ou un de ses dépôts », et peut insérer plusieurs `Operation`/`Livraison` dans la même transaction | migration de `LigneCommande` (lever l'unicité commande-article, H36, ou ajouter une table de répartition) et logique de réconciliation à la livraison |
| Plus gros risque | l'écran de commande (E-12) doit lire le stock par site pour le proposer, sans rien stocker : route à écrire (A-13) | le site choisi à la commande peut devenir faux si le stock bouge avant la livraison |

Recommandation : A1, parce que rien dans le projet ne réserve jamais de
stock, et que l'option de droite re-décide de toute façon à la
livraison dès que le stock a bougé, sans éviter d'écrire le mécanisme
de gauche. L'écran de commande propose quand même le site au moment de
saisir l'article, par une lecture seule qui ne réserve rien ; le choix
qui compte et le contrôle du stock se font à la livraison, où un seul
geste peut écrire plusieurs `Livraison` (une par site), chacune avec
ses `LigneLivraison`.

### B. Qui peut livrer depuis un dépôt

| | **`commandes.livrer` reste au groupe Magasin, périmètre élargi à ses dépôts pour ce geste** (recommandé) | `commandes.livrer` s'ajoute au groupe Dépôt, périmètre inchangé |
|---|---|---|
| Coût d'apprentissage | faible : un seul compte sert toute la commande, comme aujourd'hui | plus élevé : plusieurs comptes peuvent se partager une même livraison |
| Coût d'exploitation | aucun rattachement `SiteAutorise` supplémentaire à créer | il faut rattacher chaque employé de dépôt et coordonner plusieurs comptes pour une seule livraison |
| Maturité, risque | écart ciblé et documenté à `comptes/perimetre.py` (ADR 0002, 0009) | respecte l'isolation à la lettre, mais contredit la saisie décrite (une personne, au clavier, E-3 puis E-12) |
| Facilité pour un agent de code | une fonction dédiée (ex. `sites_de_livraison(commande)`), testée seule | complexifie l'écran sans que le porteur l'ait demandé |
| Plus gros risque | élargit l'écriture au-delà du site autorisé pour ce seul geste : à isoler et tester (jamais un dépôt d'un autre magasin) | sur-ingénierie non demandée (règle 9) |

Recommandation : B1, parce que le porteur décrit un seul geste de
saisie, pas un circuit à plusieurs comptes.

### C. Commandes déjà saisies

Aucune option : toutes servies par un seul site, le magasin — un cas
particulier de la règle générale. Aucune migration de données.

## Décision

A1 et B1, confirmés par le porteur le 2026-11-28 : le site d'une
quantité livrée est porté par `Livraison`, via le `site` de son
`Operation` ; un seul geste de livraison peut créer plusieurs
`Livraison` (une par site touché) ; `LigneCommande` reste sans site,
sans réservation de stock à la commande ; `commandes.livrer` reste au
groupe Magasin, avec
un périmètre élargi à ses dépôts pour ce seul geste. Un utilisateur
ordinaire reste confiné à son magasin et aux dépôts qui lui sont
rattachés (règle inchangée) ; un superutilisateur (`acces_tous_sites`)
voit tout, comme aujourd'hui — rien n'y change.

## Justification

Le projet n'a nulle part de mécanisme de réservation ; en créer un pour
ce seul cas contredirait « le stock se calcule à partir des mouvements
» (`CLAUDE.md`, règle 7) sans supprimer le besoin de recontrôler à la
livraison. Les verrous triés (T70) couvrent déjà plusieurs sites dans
une transaction : A1 ne demande qu'une contrainte assouplie dans le
service, pas de nouvelle colonne.
Le porteur décrit une seule saisie, un seul compte, qui choisit le site
au moment de l'article : B1 colle à cette description sans ajouter de
circuit à plusieurs comptes. Les deux options de droite ajoutent de la
mécanique (réservation, comptes multiples) qu'aucune réponse du porteur
ne réclame. Les commandes déjà saisies n'ont rien à migrer.

## Conséquences

Positives : migration minimale (M-15 touche la contrainte de site du
service de livraison, pas de nouvelle table ni colonne ; `LigneCommande`
inchangée) ; aucun nouveau mécanisme de réservation à maintenir ; une
seule personne saisit toute la commande, comme aujourd'hui.

Négatives : le périmètre d'écriture du magasin vers ses dépôts est un
écart ciblé à `comptes/perimetre.py`, à bien isoler des autres gestes
(entrée, transfert) qui restent par site ; l'écran de commande (E-12)
affiche une disponibilité par site qui peut se périmer entre la saisie
et la livraison, sans qu'aucune réservation ne la garantisse — géré par
le contrôle du service à la livraison (refus avec le manque, par site).

## Contre-argument conservé

Ouvrir l'écriture du magasin à ses dépôts, même pour un seul geste,
affaiblit au sens strict ADR 0002 (« un utilisateur agit sur les sites
auxquels il est rattaché ») : c'est voulu ici, documenté, et limité à
`commandes.livrer`.

## Conditions de reconsidération

- Si un magasin ne veut plus que son propre personnel livre depuis un
  dépôt tenu par une autre équipe : revoir B.
- Si le stock bouge assez souvent entre la commande et la livraison
  pour que le site proposé à la saisie induise en erreur plus qu'il
  n'aide : revoir A (envisager alors une réservation).
