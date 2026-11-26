# Consignes par tâche

Une section par tâche à venir, plus trois sections communes. Le rituel de
début de tâche lit « Gestes », « Dépôt » ou « API » si la tâche y touche,
et la section de sa tâche si elle existe. Une consigne dont la tâche est faite
part dans `journal.md`.

## Gestes

Pour tout geste qui écrit du stock ou touche une commande :
- appeler `operation_deja_enregistree(utilisateur, cle, nature)` avant ses
  contrôles ; n'écrire aucun détail si l'opération existe ; une opération
  « déjà enregistrée » se rend en défaisant la transaction (sinon des soldes
  à zéro restent) ;
- lire les quantités par `lire_quantite` ou `lire_quantite_ou_zero`
  (`metier/quantites`) ; juger son droit (`stock/gestes.exiger_droit`) ;
- un seul appel au service par transaction ; ordre des verrous : commande ou
  transfert, puis client pour une reprise, puis sites, articles, soldes ;
- toute ligne en transit exige son `Transfert` ou sa `Reception` ;
- reste à livrer = commandé − livré − annulé + repris pour erreur, à trois
  endroits (déclencheur `referentiels_article_reste_a_livrer()`, `clean()`,
  `restes_a_livrer`), comparés par un test ;
- un droit nouveau va dans `PROPOSITION` de `initialiser_groupes` et dans
  `ATTENDU` de `test_groupes.py`, un droit par ligne ; un droit du stock
  n'existe qu'une fois (test).

## Dépôt

Pour qui mène ou fusionne une tâche :
- une branche par tâche dans son worktree ; jamais de changement de branche
  dans un dossier partagé ;
- réserver des numéros T ou H à partir du maximum lu sur `main` ;
- jamais deux tâches en parallèle qui ajoutent une migration à la même
  application (numéros en collision) ;
- essai de fusion : diff tiré de la base de fusion, jamais de
  `main..<branche>` une fois `main` avancée ;
- l'accord d'un commit ne se relaie pas à une session enfant : la session
  qui a l'accord commite dans le worktree ;
- CI : `gh run list --commit` avec le SHA complet ; `setup-uv` avec une
  version complète, pas une étiquette courte `vX` ;
- tests de l'admin : vérifier qu'un champ de formulaire est présent avant de
  le remplir ;
- fins de ligne : les scripts Windows (`write_text`) et `makemigrations`
  peuvent écrire du CRLF ; revenir en LF avant le commit.

## API

Pour A-1 à A-4 (et les rapports A-5 à A-7) :
- traduire `RefusMetier` (`details["lignes"]` : rang, site, `en_transit`),
  `SiteNonAutorise` (403), `CleDejaUtilisee` (409) ; le refus « sans le
  droit » (`details["droit"]`) rend 403, les erreurs de saisie 422 (T77,
  décision du porteur du 2026-11-23) ;
- date réelle facultative dans toute route d'écriture : absente, le serveur
  prend son heure (minuit, portable mal réglé) ; les écrans ne montrent le
  champ date qu'avec `stock.antidater` (porteur, 2026-11-23) ;
- un objet inconnu et un objet d'un autre site doivent donner la même
  réponse : aujourd'hui « Commande inconnue. » ou « Livraison inconnue. »
  passe avant le contrôle du site (fuite d'existence).

## A-1

Classer `sante`, `moi` et `connexion` comme routes publiques ; toutes les
autres exigent la session (T67), et le balayage le vérifie.

## A-2

- Fiche article : `stock_apres` vaut `None` sur les lignes d'un autre site
  (exception de lecture de l'origine, ADR 0009) ; la fiche tous sites
  dépasse 200 ms sur tout l'historique : sans période, elle porte sur les
  trois derniers mois (porteur, 2026-11-23).
- Date réelle par défaut : l'heure du serveur (consigne API).

## A-3

L'annulation proposée après un refus de livraison (`annulation_possible`)
n'est à montrer qu'à qui a le droit d'annuler (T104) ; tout annuler se
demande par `toute_la_commande=True`, jamais par l'absence de lignes.

## A-4

- Transferts : un drapeau explicite « retour à l'expéditeur », contrôlé
  contre le site (pour qui a les deux sites, seul le site choisi distingue
  une réception d'un retour).
- Retours : une reprise se date au jour de la livraison reprise, sinon une
  relivraison antidatée manque de stock (T117).

## A-6

Le rapport client exclut les retours de cause `erreur_saisie` (H42) ; le
rapport des ruptures ne compte que les annulations de cause `rupture` (H43).

## A-8

Vider soi-même l'auteur si on appelle `poser_auteur` ; dépendre de la
dernière migration de `commandes` et repartir du dernier corps de
`audit_journaliser()`, celui de S-8 s'il est fait (garder les masques
`password` et `last_login`, et le changement de mot de passe sans hachage).

## E-1

Appeler `GET /api/moi` en premier (il pose le cookie CSRF) ; relire
`csrftoken` avant chaque POST (Django le change à la connexion) ;
`autocapitalize="none"` sur l'identifiant ; prévoir des 422 et 500 hors du
format `Erreur`.

## E-5

Proposer la date de la livraison pour une reprise pour erreur (T117).

## E-8

Afficher sans « stock après » les lignes d'un autre site dans la fiche
(`stock_apres` à `None`) ; la fiche tous sites s'ouvre sur les trois
derniers mois (porteur, 2026-11-23).

## I-3

Passer toutes les lignes de données dans l'ordre (zéros et vides compris)
et ajouter le décalage de l'en-tête ; convertir cellules vides et flottants
d'openpyxl ; une case de quantité vide vaut zéro et se compte à part au
rapport de contrôle (H61) ; un site par transaction ; importer le stock
initial d'un site avant toute autre opération du site (H34, T92).

## D-2

`SECURE_PROXY_SSL_HEADER` et `CSRF_TRUSTED_ORIGINS` derrière Caddy, sinon
toute connexion répond 403 ; les `FOR SHARE` et `FOR UPDATE` (sites,
articles, transferts) exigent UPDATE du rôle applicatif ; journal :
propriétaire distinct, SECURITY DEFINER, REVOKE INSERT, TRUNCATE, UPDATE,
DELETE au rôle applicatif ; pas de pgbouncer en mode transaction.

## D-5

`generer_volume` est reproductible pour une graine et atteint le volume
demandé ; régénérer toute base de volume faite avant M-9 ; la fiche tous
sites sur tout l'historique dépassait 200 ms à 200 000 mouvements.

## D-6

- le guide de l'administrateur explique le blocage de connexion (5 échecs en 15 minutes,
  429 pendant 15 minutes, ADR 0012) et le déblocage à la main : effacer la ligne
  `EchecConnexion` ; n'importe qui peut tenir un identifiant bloqué, superutilisateurs compris.
