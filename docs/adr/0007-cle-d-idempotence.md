# ADR 0007 — Clé d'idempotence des gestes

Statut : proposé le 2026-11-22 | accepté le 2026-11-22

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Constat B6 de la [critique de fin de phase 3](../revues/2026-11-22-architecture-phase3.md).
Internet coupe par moments à Bamako ([cadrage](../cadrage.md), contraintes).
Quand la connexion tombe pendant la réponse du serveur, l'écran ne sait pas
si le geste est enregistré ; la personne revalide. Aujourd'hui, seuls le
stock initial (index unique), la réception (une par envoi) et les imports
(empreinte du fichier) refusent un doublon. Une entrée, une correction, un
envoi, une livraison partielle, un retour ou une commande envoyés deux fois
s'enregistrent deux fois, sans erreur.

Exemple : un dépôt valide une entrée de 40 cartons, la connexion coupe, le
gestionnaire revalide : 80 cartons au stock. Rien ne s'efface (ADR 0003) :
il faut une correction du chef pour réparer.

## Options

| | A. Clé créée par l'écran, unique en base | B. Détection par le serveur : même auteur, même contenu, en peu de temps | C. Rien côté serveur : bouton désactivé après le clic |
|---|---|---|---|
| Principe | l'écran crée un UUID à l'ouverture du formulaire et l'envoie à chaque essai ; la base refuse deux fois la même clé ; le serveur rend alors le geste déjà enregistré | le serveur compare chaque saisie aux saisies récentes du même auteur | l'écran empêche le double clic |
| Apprentissage | faible : motif connu des API de paiement | faible | nul |
| Exploitation | une colonne et un index unique | une fenêtre de temps à régler | rien |
| Maturité | motif éprouvé | bricolage courant | insuffisant seul |
| Agent de code | bon : une règle, un test | moyen : seuils et cas particuliers | bon |
| Plus gros risque | un écran qui réutilise une clé pour une autre saisie : la seconde est ignorée | deux entrées identiques et légitimes refusées ; un doublon hors fenêtre accepté | la réponse perdue n'est pas couverte : c'est le cas réel |

## Décision

On retient A : `Operation` et `Commande` portent une colonne `cle`, de type
`uuid`, obligatoire et unique. L'écran la crée et la renvoie telle quelle à
chaque nouvel essai du même geste.

Aucune brique nouvelle : `uuid` est un type de PostgreSQL 18 et de Python
3.14 ; `crypto.randomUUID()` existe dans les navigateurs actuels, en HTTPS
et sur localhost (ADR 0001, versions vérifiées le 2026-11-22).

Le détail :
- La clé voyage dans l'en-tête `Idempotency-Key` de chaque route qui crée
  une opération ou une commande. Sans clé, ou avec une clé qui n'est pas un
  UUID, la route répond 400.
- Même clé, même auteur : le serveur n'écrit rien et rend le geste déjà
  enregistré, avec le même corps de réponse qu'au premier envoi.
- Même clé, autre auteur : 409, rien n'est écrit ni montré.
- Deux envois simultanés de la même clé : l'index unique fait attendre le
  second, qui échoue ; le service relit alors le geste enregistré et le
  rend.
- Le serveur ne compare pas le contenu des deux envois : la clé désigne le
  geste. L'écran crée une clé à l'ouverture du formulaire et en change après
  un succès ; un test d'écran le vérifie.
- Un geste sans écran (import, commande de gestion, validation d'un
  brouillon MCP) crée sa clé dans le service.
- Modifier une commande n'a pas besoin de clé : changer deux fois une
  quantité pour la même valeur ne change rien, et ajouter deux fois la même
  ligne est refusé (H36).

## Justification

1. Elle couvre le cas réel du terrain : la réponse perdue, puis le nouvel
   essai.
2. C'est la base qui refuse le doublon : aucun chemin d'écriture n'y
   échappe.
3. Une colonne et un index, sans réglage ni fenêtre de temps.
4. Deux saisies identiques mais voulues (deux entrées de 40 cartons le même
   jour) restent possibles : elles ont deux clés.
5. Le nouvel essai est sans danger : l'écran peut le proposer franchement
   après une coupure.

## Conséquences

Positives :
- revalider après une coupure n'écrit jamais deux fois ;
- le message d'écran peut dire « réessayez » sans risque.

Négatives :
- chaque écran d'écriture doit gérer sa clé, et chaque route l'exiger ;
- une clé réutilisée par erreur pour une autre saisie fait ignorer la
  seconde, en silence : le test d'écran est la garde ;
- un index unique de plus sur deux grosses tables ;
- la création d'un article ou d'un client n'est pas couverte : un doublon de
  client reste possible après une coupure.

## Contre-argument conservé

B ne demande rien à l'écran : le serveur protège même un client mal écrit.
Elle n'a pas gagné parce qu'elle devine. Deux entrées identiques dans la
même heure sont un cas normal dans un dépôt, et un nouvel essai qui arrive
après la fenêtre passerait quand même.

## Conditions de reconsidération

- Un doublon est constaté en production malgré la clé.
- Une saisie est ignorée parce qu'un écran a réutilisé une clé.
- Le mode hors ligne devient exigé (H21 infirmée) : la clé devient alors la
  base de la synchronisation, par un nouvel ADR.
