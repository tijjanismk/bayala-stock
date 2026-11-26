# ADR 0012 — Compteur d'échecs de connexion dans une table de `comptes`

Statut : accepté le 2026-11-26 (porteur : « Table + ADR 0012 »). Complète l'ADR 0010
sur un point : sa justification dit « aucune table » ; S-9 en ajoute une, technique.

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

L'ADR 0010 décide qu'après quelques échecs sur un identifiant, la connexion est
refusée un moment, sans dépendance nouvelle (S-9). Il faut garder, entre deux
requêtes, combien d'échecs un identifiant a subis et jusqu'à quand il est bloqué.

Contraintes :
- en production, gunicorn derrière Caddy (ADR 0001) : plusieurs processus sont
  possibles, et un redémarrage ne doit pas effacer un blocage en cours ;
- aucun réglage `CACHES` aujourd'hui : le cache de Django est en mémoire, par
  processus ;
- « awa » et « AWA » sont le même compte depuis S-7 (index sur `upper(username)`) ;
- un employé tape parfois son mot de passe dans le champ identifiant : ce qui est
  tapé ne doit pas rester en clair dans la base (demande du parent, 2026-11-26) ;
- un identifiant inconnu doit être compté et bloqué comme un vrai, sinon le
  blocage dit si le compte existe (T67) ;
- une migration par tâche, jamais modifiée une fois appliquée.

## Options

| | A. Table `comptes.EchecConnexion` | B. Cache de Django en base | C. Cache en mémoire |
|---|---|---|---|
| Principe | un modèle, une migration `comptes/0004` | `DatabaseCache`, table créée par `createcachetable` | `LocMemCache` par défaut, aucune table |
| Apprentissage | nul : un modèle comme les autres | faible : réglage `CACHES`, commande de plus | nul |
| Exploitation | rien de plus : `migrate` crée la table | une commande à ne pas oublier au déploiement, hors migrations | rien |
| Maturité | ORM de Django | cache de Django, stable | stable |
| Agent de code | bon : verrou de ligne, test sans horloge réelle | moyen : incrément non atomique (`get` puis `set`) | bon, mais tests trompeurs (un seul processus) |
| Plus gros risque | table qui grossit sous un balayage d'identifiants | table absente en production : erreur 500 à la connexion | limite multipliée par le nombre de processus, remise à zéro au redémarrage |

## Décision

On retient A, décidé par le porteur le 2026-11-26 : une table
`comptes.EchecConnexion`, créée par la migration `comptes/0004`, une ligne par
identifiant qui a échoué récemment. Aucune brique nouvelle : aucune version à vérifier.

Règles :
- la ligne ne garde jamais le texte tapé : une empreinte de l'identifiant mis en
  majuscules par PostgreSQL, de taille fixe (calcul : T156) ;
- 5 échecs dans n'importe quel intervalle de 15 minutes (fenêtre glissante : la
  ligne garde l'heure des échecs récents) bloquent l'identifiant 15 minutes ; un
  échec de plus de 15 minutes ne compte plus ; les essais pendant le blocage ne le prolongent pas
  (T157) ; un succès efface la ligne ;
- les lignes périmées s'effacent à chaque écriture du compteur ;
- le blocage vaut pour la connexion de l'API et pour celle de `/admin` : il est
  posé dans le module d'authentification et les signaux de Django (T160) ;
- la règle (compter, bloquer, périmer) vit dans `metier/connexion.py`, sans
  horloge : l'heure lui est donnée ;
- ni déclencheur ni journal d'audit sur cette table : ce n'est pas un geste
  validé, c'est un compteur qui se modifie et s'efface.

## Justification

1. Sécurité : un seul compteur pour tous les processus, qui survit à un redémarrage.
2. Données personnelles : une empreinte à clé, jamais l'identifiant ni un mot de
   passe tapé par erreur ; taille fixe quelle que soit la saisie.
3. Simplicité : un modèle et une migration, le chemin de toutes les autres tables ;
   pas de commande de déploiement en plus (B).
4. Exactitude : le verrou de ligne de PostgreSQL rend l'incrément sûr sous
   requêtes simultanées.
5. Rien de non demandé : aucune dépendance, aucun écran de déblocage.

## Conséquences

Positives :
- le blocage tient quel que soit le nombre de processus de gunicorn ;
- la base ne garde rien de lisible de ce qui a été tapé.

Négatives :
- une table de plus, hors du vocabulaire métier, dont les lignes se modifient et
  s'effacent : exception écrite à « rien de validé ne se modifie » (ce n'est pas
  un geste validé) ;
- une à trois requêtes de plus par essai de connexion ;
- un balayage d'identifiants inventés écrit une ligne par identifiant, purgée
  après 15 minutes ;
- changer `SECRET_KEY` remet tous les compteurs à zéro ;
- aucun moyen de débloquer avant le délai, sauf effacer la ligne à la main ;
- qui connaît un identifiant peut le tenir bloqué en tapant cinq faux mots de
  passe tous les quarts d'heure, y compris celui d'un superutilisateur sur
  `/admin` : c'est le prix d'un blocage par identifiant ; le pilote (D-8) le dira.

## Contre-argument conservé

Le cache en mémoire (C) ne demande rien : pour une trentaine de comptes, une
limite multipliée par trois ou quatre processus resterait un frein. Il n'a pas
gagné parce qu'un redémarrage efface le blocage et que les tests, joués dans un
seul processus, prouveraient une limite que la production n'a pas.

## Conditions de reconsidération

- Un cache partagé (Redis ou autre) entre dans le stack pour une autre raison.
- Le blocage gêne le travail des employés (pilote D-8), ou un blocage par adresse
  réseau est demandé.
- La table dépasse quelques milliers de lignes en usage normal.
