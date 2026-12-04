# ADR 0004 — Calcul du stock et verrou contre le stock négatif

Statut : proposé le 2026-11-22 | accepté le 2026-11-22 | complété par l'ADR 0008 le 2026-11-22 | « jamais négatif » remplacé par l'ADR 0027 le 2026-12-04

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Le stock d'un site à une date D est la somme des mouvements jusqu'à D
(ADR 0003). Il ne descend jamais sous zéro, même quand deux personnes
livrent le dernier carton au même instant (H7). Chaque page, rapports
compris, s'affiche en moins d'une seconde à 500 commandes par jour, sur le
serveur réel (critère « Tenue de la charge »). Le grand livre reçoit 1 à
2 millions de mouvements par an (H16). Un site sans Internet saisit plus
tard : la date réelle peut précéder la saisie, de sept jours au plus avec le
droit « antidater » (H21, H35).

Deux difficultés :
- PostgreSQL ne verrouille que des lignes qui existent. « Faire la somme,
  puis contrôler » laisse passer deux transactions simultanées qui voient
  chacune le même dernier carton.
- Une sortie antidatée peut laisser le stock présent positif et rendre
  pourtant négatif le stock d'un jour passé. La fiche article montrerait
  alors un « stock après » négatif.

Django ouvre ses transactions en `READ COMMITTED`, le niveau par défaut de
PostgreSQL.

## Options

| | A. Table `Solde` tenue par un déclencheur, gardée par un CHECK, verrouillée par le service | B. Table `Solde` tenue par le service Python, même verrou | C. Pas de solde : verrou consultatif par (site, article), somme à chaque écriture |
|---|---|---|---|
| Principe | à chaque mouvement inséré, la base ajoute la quantité au solde (site, article) ; `CHECK (quantite >= 0)` ; le service verrouille d'abord les soldes touchés, pour contrôler et expliquer | le service met le solde à jour après avoir écrit les mouvements | `pg_advisory_xact_lock` sur (site, article), puis `SUM` des mouvements |
| Apprentissage | moyen : un déclencheur PL/pgSQL | faible | faible |
| Exploitation | un solde se lit en une ligne ; une commande de contrôle | idem | rien à tenir, mais chaque écran de stock agrège le grand livre |
| Maturité | mécanismes PostgreSQL anciens (déclencheur, CHECK, `FOR UPDATE`) | idem | idem |
| Agent de code | bon, si `CONTEXT.md` dit où vit le déclencheur | bon | bon |
| Plus gros risque | une règle en SQL qu'on oublie | un chemin d'écriture qui oublie le solde : le solde ment, en silence | lenteur croissante ; un écrivain qui oublie le verrou passe |

Écartées sans tableau :
- un « stock après » enregistré sur chaque mouvement : une opération
  antidatée obligerait à réécrire les mouvements suivants, ce qu'interdit
  H24 ;
- l'isolation `SERIALIZABLE` : chaque écriture devrait savoir se rejouer, et
  le refus arriverait sans dire quel article manque.

## Décision

On retient A : une table `stock.Solde` (site, article, quantité), tenue par
un déclencheur à l'insertion de chaque mouvement hors transit, gardée par
`CHECK (quantite >= 0)`, et verrouillée par le service qui enregistre les
opérations, avant tout contrôle.

Aucune brique nouvelle : Django 6.1 et PostgreSQL 18 (ADR 0001, versions
vérifiées le 2026-11-22).

Le détail :
- **Ce que vaut le solde** : la somme de tous les mouvements hors transit de
  (site, article), quelles que soient leurs dates réelles. C'est le stock
  présent.
- **Le déclencheur** `AFTER INSERT` sur `Mouvement` exécute
  `INSERT … ON CONFLICT (site, article) DO UPDATE SET quantite =
  solde.quantite + excluded.quantite`. Si le CHECK refuse, toute la
  transaction échoue. En `READ COMMITTED`, la seconde de deux transactions
  simultanées attend la première, relit la ligne à jour, et le CHECK voit
  la vraie quantité.
- **Un service unique** (`stock/services.py`, tâche M-3), dans une
  transaction :
  1. il crée les soldes manquants (`INSERT … ON CONFLICT DO NOTHING`) ;
  2. il les verrouille (`SELECT … FOR UPDATE`), triés par site puis par
     article, pour qu'aucun interblocage ne soit possible ;
  3. il contrôle avec la règle pure de `backend/metier/` : pour chaque
     retrait, le solde suffit ; si la date réelle est passée, le stock à
     cette date, suivi des mouvements postérieurs, ne passe jamais sous zéro
     une fois le retrait ajouté ;
  4. s'il refuse, il dit, ligne par ligne, l'article, le disponible et le
     manque ; sinon il insère l'opération, ses détails et ses mouvements, et
     le déclencheur tient le solde.
- **L'invariant tient à toute date.** Avec le contrôle antidaté, aucun
  « stock après » de la fiche article n'est négatif, et pas seulement le
  stock présent. La base garantit le stock présent ; le service garantit les
  dates passées, sous le même verrou. Ce contrôle lit au plus sept jours de
  mouvements d'un article sur un site (H35).
- **Stock à une date D** (fin de journée à Bamako, T23) : somme des
  mouvements dont la date réelle est au plus D. Index
  `(site, article, date_reelle, id)`.
- **Stock total** : somme de tous les mouvements, transit compris. Le
  transit seul : index partiel `WHERE en_transit`.
- **« Stock après »** dans la fiche article : somme glissante
  (`SUM(…) OVER (ORDER BY date_reelle, id)`), jamais enregistrée. À date
  réelle égale, l'ordre d'enregistrement départage (T23).
- **Contrôle** : la commande `verifier_soldes` compare chaque solde à la
  somme de ses mouvements. Elle tourne dans les tests après chaque scénario,
  et chaque nuit en production (tâche D-4).

## Justification

1. La base garantit H7 pour le stock présent : même un chemin d'écriture
   oublié ne peut pas rendre un solde négatif.
2. Le solde ne peut pas dériver : les mouvements ne font que s'insérer
   (ADR 0003), et chaque insertion le tient.
3. Le verrou explicite donne un refus lisible, ligne par ligne ; le CHECK
   reste la garde finale.
4. Le contrôle antidaté garde la fiche article vraie à toute date, comme la
   traçabilité l'exige.
5. Le stock présent se lit en une ligne : saisies et écran de stock restent
   rapides, quel que soit l'historique.
6. Le passé reste calculé à partir des mouvements : des rapports à date sans
   instantané.

## Conséquences

Positives :
- deux livraisons simultanées du dernier carton : l'une passe, l'autre est
  refusée avec le manque ;
- `Solde` sert directement l'écran « stock par site » du jour ;
- un écart entre solde et mouvements se détecte chaque nuit.

Négatives :
- une partie de la règle vit dans un déclencheur PL/pgSQL, hors de
  `backend/metier/` ; `CONTEXT.md` le dira ;
- `Solde` est la seule table du stock qui se modifie, et Python ne l'écrit
  jamais ;
- la base ne garantit pas seule les dates passées : un chemin d'écriture qui
  contournerait le service pourrait rendre négatif un jour passé, sans que
  le CHECK le voie ;
- une saisie antidatée change le stock d'un jour passé : un rapport imprimé
  hier pour ce jour peut différer aujourd'hui (la date de saisie, affichée,
  l'explique) ;
- une sortie antidatée peut être refusée alors que le stock présent suffit,
  parce que le jour visé manquait de stock : le message doit le dire ;
- le stock à une date passée agrège le grand livre : après plusieurs années,
  il peut dépasser une seconde ;
- les écritures d'un même article sur un même site s'attendent l'une
  l'autre : négligeable à 500 commandes par jour.

## Contre-argument conservé

C, sans table de solde, garde une seule vérité, le grand livre, et rien
d'autre à tenir ni à contrôler. Il n'a pas gagné : la protection dépendrait
de chaque écrivain, qui doit penser à prendre le verrou, la base ne
refuserait rien, et chaque écran de stock agrégerait des millions de lignes
au bout de quelques années.

## Conditions de reconsidération

- `verifier_soldes` trouve un écart en production.
- Le stock à une date passée dépasse une seconde à la mesure (tâche D-5) :
  on ajoute des instantanés mensuels, par un ADR.
- La limite d'antidatage dépasse quelques semaines (H35 infirmée).
- Le mode hors ligne devient exigé (H21 infirmée).
- La contention se mesure : des refus, ou des attentes de plus d'une
  seconde.
