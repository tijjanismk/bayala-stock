# Décisions à prendre

Document de la séance de décisions du porteur. Une ligne par décision, son
contexte en quelques mots, l'avis de l'assistant entre parenthèses. Une
décision prise sort d'ici : elle va dans `en-cours.md` (« Décisions de la
session »), puis dans `docs/hypotheses.md` ou un ADR.

**[en place]** : le code fusionné suit déjà ce choix. Pendant la nuit du
2026-11-23, l'orchestrateur n'a mis aucune tâche de côté : il a tranché ces
points pour avancer, en les marquant « à confirmer ». Répondre « non » veut
dire défaire du code fusionné, parfois une migration. **[pas fait]** : rien
n'est écrit, le choix est libre.

## Comptes et droits

- [en place] T50 : `SiteAutorise.utilisateur` en CASCADE, contraire à la convention « clés étrangères en PROTECT » (PROTECT : on désactive le compte, comme T62).
- [en place] Rôle de l'administrateur : un équipier qui a `change_utilisateur` peut se faire superutilisateur ou se donner `acces_tous_sites` (réserver la gestion des comptes à un ou deux superutilisateurs).
- [en place] Groupe Administrateur sans droits `view_`/`change_` : il n'ouvre rien dans l'admin ; il a `importer_stock_initial` sans « tous les sites » (lui donner les droits de l'admin seulement si le rôle ci-dessus est tranché).
- [en place] Admin du stock hors périmètre : tous les sites, auteur et motif compris (le réserver aux superutilisateurs).
- [en place] Durée de session et limite d'essais de connexion : valeurs de Django, prévues « avant S-5 » par la critique (une journée et un limiteur simple, avant D-7).
- [en place] Identifiant sensible à la casse (insensible à l'écran seulement, sans migration).
- [en place] T67 : un compte désactivé lit « mot de passe incorrect » (garder, pour ne rien dire de l'existence d'un compte).
- [en place] T69 : forme de `/api/moi` avant qu'E-1 la fige ; le statut « équipe » n'y est pas (l'ajouter si l'écran doit mener à l'admin).
- [en place] T64 : un changement de mot de passe, même par l'admin, n'entre pas au journal ; seul `django_admin_log`, effaçable, le garde (l'écrire au journal sans l'empreinte).
- [en place] Journal : nom et e-mail des employés gardés pour toujours dans les instantanés (à accepter et à écrire).
- [pas fait] Journal : suivre `auth_permission` (oui, cela ne coûte qu'un déclencheur).
- [en place] T79 : droits de M-5 et M-10 déclarés par la migration de M-4, pour une seule migration du stock à la fois (sans objet maintenant que leurs gestes existent).

## Stock

- [en place] H34, T92 : toute première opération d'un site (entrée, réception, annulation…) lui interdit ensuite son stock initial ; un transit entrant ne le bloque pas (permettre le stock initial tant que le site n'a aucun mouvement hors transit, ou imposer l'ordre à l'ouverture ; à trancher avant I-3).
- [pas fait] M-2 : forcer `date_saisie` à `now()` par déclencheur ; une valeur explicite passe aujourd'hui (oui).
- [pas fait] M-2 : refuser en base un mouvement dont la date réelle diffère de son opération, l'ADR 0003 dit « la copie ne peut pas dériver » (oui).
- [en place] T72 : le rejeu passe avant `exiger_site` ; un auteur retiré du site relit encore son opération (garder : c'est la même réponse).
- [pas fait] Minuit : l'API prend-elle l'heure du serveur comme date réelle par défaut (oui ; l'écran ne propose une autre date qu'avec le droit d'antidater).
- [en place] H50 : référence d'une entrée facultative (la rendre obligatoire si le n° de conteneur est toujours connu).
- [pas fait] T77 : refus « sans le droit » rendu en 403 ou en 422 par l'API ; le service lève déjà un refus lisible (403).
- [en place] H53 : un fichier de stock initial vide ou tout à zéro est refusé (oui).
- [en place] M-5 : le même fichier (même empreinte) est accepté sur deux sites (le refuser, sauf fichier multi-sites).
- [pas fait] I-3 : une cellule vide vaut-elle zéro (oui, et le rapport de contrôle la compte à part).
- [pas fait] M-11 : la fiche tous sites dépasse 200 ms sur tout l'historique (période par défaut de trois mois à l'écran).

## Commandes

- [en place] H51 : une commande sans ligne est refusée et sa dernière ligne ne se retire pas ; une commande saisie par erreur se solde par l'annulation (oui).
- [pas fait] Refuser en base le DELETE d'une commande non figée, comme T46 (oui, une migration de plus).
- [en place] H55 : un magasin qui a une commande non soldée ne s'archive pas, tenu aussi par la base (oui).
- [en place] T104 : toute la livraison est refusée dès qu'une ligne manque de stock ; l'annulation est proposée même à qui n'a pas le droit d'annuler (garder le refus entier ; ne proposer l'annulation qu'avec le droit).
- [en place] H56 : une annulation de cause « rupture » n'exige pas de manque constaté (oui).
- [en place] Annulation faite par erreur (mauvaise cause, quantité en trop) : elle reste à vie, ni geste inverse ni droit réservé ; l'ADR 0003 n'en dit rien (un droit réservé au chef pour annuler, et la ressaisie d'une commande pour rouvrir).
- [en place] H57 : une reprise pour un client archivé est refusée ; un retour, même client, sur un article archivé est refusé (oui ; désarchiver d'abord).
- [en place] Un retour, même client, sur un magasin archivé reçoit un 403 sans message lisible (donner un message lisible).
- [en place] T117 : `soldee_le` peut précéder la date de la reprise qui a rouvert la commande (garder ; l'écran propose la date de la livraison pour une reprise).

## Transferts

- [en place] Retour à l'expéditeur (point rouvert par la critique) : fait selon H33 ; avec un écart, l'origine seule sort de la marchandise du stock total sans `corriger_stock` (un motif toujours obligatoire, sans droit à part).
- [en place] T95 : chaque article de l'envoi est saisi à la réception, zéro compris ; un article omis est refusé (oui).

## API et écrans

- [pas fait] Niveau d'accessibilité (E-1).
- [pas fait] Découpage de E-1 et I-1 (critique de phase 3) ; M-10 et M-11 sont faits.

## Déploiement

- [pas fait] Docker en production (D-1).
- [pas fait] Client IA du MCP (H41).
