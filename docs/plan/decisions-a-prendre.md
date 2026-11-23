# Décisions à prendre

Document de la séance de décisions du porteur. Une ligne par décision, son
contexte en quelques mots, l'avis de l'assistant entre parenthèses. Une
décision prise sort d'ici : elle va dans `en-cours.md` (« Décisions de la
session »), puis dans `docs/hypotheses.md` ou un ADR.

## Comptes et droits

- T50 : `SiteAutorise.utilisateur` en CASCADE, contraire à la convention « clés étrangères en PROTECT » (PROTECT : on désactive le compte, comme T62).
- Rôle de l'administrateur : un équipier qui a `change_utilisateur` peut se faire superutilisateur ou se donner `acces_tous_sites` (réserver la gestion des comptes à un ou deux superutilisateurs).
- Groupe Administrateur : sans droits `view_`/`change_`, il n'ouvre rien dans l'admin ; il a `importer_stock_initial` sans « tous les sites » (lui donner les droits de l'admin seulement si le rôle ci-dessus est tranché).
- Admin du stock hors périmètre : tous les sites, auteur et motif compris (le réserver aux superutilisateurs).
- Durée de session et limite d'essais de connexion, prévues « avant S-5 » par la critique (valeurs de Django en attendant ; une journée et un limiteur simple, avant D-7).
- Identifiant sensible à la casse (insensible à l'écran seulement, sans migration).
- T67 : un compte désactivé lit « mot de passe incorrect » (garder, pour ne rien dire de l'existence d'un compte).
- T69 : forme de `/api/moi` avant qu'E-1 la fige ; le statut « équipe » n'y est pas (l'ajouter si l'écran doit mener à l'admin).
- T64 : un changement de mot de passe, même par l'admin, n'entre pas au journal ; seul `django_admin_log`, effaçable, le garde (l'écrire au journal sans l'empreinte).
- Journal : nom et e-mail des employés gardés pour toujours dans les instantanés (à accepter et à écrire).
- Journal : suivre `auth_permission` (oui, cela ne coûte qu'un déclencheur).
- T79 : droits de M-5 et M-10 déclarés d'avance, visibles dans `/api/moi` avant leur geste (sans objet maintenant que les gestes existent).

## Stock

- H34 : toute première opération d'un site (réception, annulation, entrée…) lui interdit ensuite son stock initial ; un transit entrant ne le bloque plus (T92, décision de l'orchestrateur) (permettre le stock initial tant que le site n'a aucun mouvement hors transit, ou imposer l'ordre à l'ouverture).
- M-2 : forcer `date_saisie` à `now()` par déclencheur ; une valeur explicite passe aujourd'hui (oui).
- M-2 : refuser en base un mouvement dont la date réelle diffère de son opération, l'ADR 0003 dit « la copie ne peut pas dériver » (oui).
- T72 : le rejeu passe avant `exiger_site` ; un auteur retiré du site relit encore son opération (garder : c'est la même réponse).
- Minuit : l'API prend-elle l'heure du serveur comme date réelle par défaut (oui, l'écran ne propose une autre date qu'avec le droit d'antidater).
- H50 : référence d'une entrée facultative (la rendre obligatoire si le n° de conteneur est toujours connu).
- T77 : refus « sans le droit » rendu en 403 ou en 422 (403).
- H53 : un fichier de stock initial vide ou tout à zéro est refusé (oui).
- M-5 : le même fichier (même empreinte) est accepté sur deux sites (le refuser, sauf fichier multi-sites).
- I-3 : une cellule vide vaut-elle zéro (oui, et le rapport de contrôle la compte à part).
- M-11 : la fiche tous sites dépasse 200 ms sur tout l'historique (période par défaut de trois mois à l'écran).

## Commandes

- H51 : une commande sans ligne est refusée et sa dernière ligne ne se retire pas ; une commande saisie par erreur se solde par l'annulation (oui).
- Refuser en base le DELETE d'une commande non figée, comme T46 (oui, une migration de plus).
- H55 : un magasin qui a une commande non soldée ne s'archive pas (oui).
- T104 : toute la livraison est refusée dès qu'une ligne manque de stock ; l'annulation est proposée même à qui n'a pas le droit d'annuler (garder le refus entier ; ne proposer l'annulation qu'avec le droit).
- H56 : une annulation de cause « rupture » n'exige pas de manque constaté (oui).
- Annulation faite par erreur (mauvaise cause, quantité en trop) : elle reste à vie, ni geste inverse ni droit réservé, l'ADR 0003 n'en dit rien (un droit réservé au chef pour annuler, et la ressaisie d'une commande pour rouvrir).
- H57 : une reprise pour un client archivé est refusée ; un retour, même client, sur un article archivé est refusé (oui ; désarchiver d'abord).
- Un retour, même client, sur un magasin archivé reçoit un 403 sans message lisible (donner un message lisible).
- T117 : `soldee_le` peut précéder la date de la reprise qui a rouvert la commande (garder ; l'écran propose la date de la livraison pour une reprise).

## Transferts

- Retour à l'expéditeur (point rouvert par la critique) : avec un écart, l'origine seule sort de la marchandise du stock total sans `corriger_stock` (un motif toujours obligatoire, sans droit à part).
- T95 : chaque article de l'envoi est saisi à la réception, zéro compris ; un article omis est refusé (oui).

## API et écrans

- Niveau d'accessibilité (E-1).
- Découpage de E-1, M-10, M-11 et I-1 (critique de phase 3) ; M-10 et M-11 sont faits.

## Déploiement

- Docker en production (D-1).
- Client IA du MCP (H41).
