# ADR 0002 — Rattachement des utilisateurs aux sites et filtre central

Statut : proposé le 2026-11-22 | accepté le 2026-11-22 | complété par l'ADR 0009 le 2026-11-22

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Chaque opération et chaque mouvement porte son site ([cadrage](../cadrage.md)).
Un utilisateur agit sur un ou plusieurs sites, et le chef les voit tous
(H17). Voir le stock des autres sites, en lecture seule, est un droit à
part (H18). Les droits se donnent par geste et se regroupent en groupes :
ce sont les permissions et les groupes de Django (ADR 0001).

Il reste trois choses à décider :
- où vit le rattachement d'un utilisateur à ses sites ;
- comment le chef « voit tout » ;
- comment on garantit qu'aucune requête n'échappe au périmètre.

Contraintes :
- environ 30 comptes et 15 à 25 sites (H1, H19) : le volume ne pèse pas ;
- un seul développeur assisté d'une IA : une règle écrite à un seul
  endroit et vérifiée par un test vaut mieux qu'un mécanisme implicite ;
- il suffit d'oublier le filtre sur une seule route pour montrer le stock
  d'un site à un autre : c'est le risque à couvrir ;
- `comptes.Utilisateur` existe sans champ ajouté (T3), et l'administration
  de Django sert à gérer les comptes (H38).

## Options

| | A. Table de rattachement, fonction centrale, test de balayage | B. Sécurité au niveau des lignes de PostgreSQL (RLS) | C. Gestionnaire Django filtré tout seul (variable de contexte) |
|---|---|---|---|
| Principe | `SiteAutorise(utilisateur, site)` ; `perimetre.sites_autorises(u)` et `exiger_site(u, site)` appelées par chaque route et chaque service ; un test parcourt toutes les routes | une politique RLS sur chaque table qui porte un site ; l'utilisateur courant transmis à PostgreSQL à chaque requête | `Model.objects` filtre selon l'utilisateur de la requête courante |
| Apprentissage | nul : du Django ordinaire | élevé : politiques, rôles, effets sur les migrations et les tests | faible à écrire, difficile à raisonner |
| Exploitation | rien de plus | politiques tenues dans des migrations SQL ; l'admin et les commandes doivent transmettre l'utilisateur | rien de plus |
| Maturité | motifs Django éprouvés | RLS existe depuis PostgreSQL 9.5, peu employé avec Django | motif répandu mais fragile (admin, commandes, travail hors requête) |
| Agent de code | excellent : l'appel se lit dans chaque route | moyen : la règle n'est pas dans le code Python | risqué : le filtre ne se voit pas ; sans contexte, on voit tout ou rien |
| Plus gros risque | une route qui oublie l'appel : couvert par le test de balayage | une politique mal écrite bloque ou ouvre tout ; débogage difficile | une requête hors contexte (admin, import) voit tout, sans que personne le sache |

Écartées sans tableau :
- un seul champ `site` sur l'utilisateur : H17 veut plusieurs sites par
  personne ;
- rattacher le chef à chaque site, un par un : un site créé plus tard
  manquerait à son périmètre, sans que rien ne le signale ;
- django-guardian (droits par objet) : une dépendance pour un besoin que
  deux tables couvrent.

## Décision

On retient A : une table `comptes.SiteAutorise` (utilisateur, site), un
droit `comptes.acces_tous_sites` pour le chef, un droit
`comptes.voir_stock_tous_sites` (H18), et un seul module,
`backend/comptes/perimetre.py`, qui dit quels sites un utilisateur voit et
sur lesquels il agit.

Aucune brique nouvelle : Django 6.1 et PostgreSQL 18 (ADR 0001, versions
vérifiées le 2026-11-22).

Le détail :
- `sites_autorises(utilisateur)` rend ses sites rattachés non archivés. Avec
  le droit `acces_tous_sites`, il rend tous les sites non archivés, y compris
  ceux créés plus tard. Un superutilisateur a tous les droits Django, donc
  celui-ci aussi.
- `exiger_site(utilisateur, site)` lève `SiteNonAutorise`, que l'API traduit
  en réponse 403 « Ce site ne vous est pas autorisé. ».
- Pour écrire, le site de l'opération doit être autorisé. Une opération peut
  aussi écrire des mouvements sur un autre site (le transit sur le site
  destinataire, ADR 0003) : ils en découlent et ne demandent rien de plus.
- Pour lire, chaque requête filtre par `sites_autorises`. Le droit
  `voir_stock_tous_sites` élargit à tous les sites la lecture du stock, et
  rien d'autre.
- Le site se lit sur l'opération (`Operation.site`), sur la commande
  (`Commande.magasin`) et sur le transfert, vu des deux côtés (origine ou
  destination). Les tables filles passent par leur parent. Articles, clients
  et le journal d'audit sont globaux (`schema-donnees.md`).
- Chaque route de l'API déclare sa porte : le droit exigé, et d'où vient le
  site, ou « globale ». Un test parcourt toutes les routes enregistrées. Il
  échoue si une route ne déclare rien, si un utilisateur sans le droit passe,
  ou si un utilisateur rattaché à un autre site passe.
- Retirer un rattachement efface la ligne `SiteAutorise` ; le journal
  d'audit en garde l'avant (ADR 0005).

## Justification

1. La règle est à un seul endroit et s'appelle explicitement : elle se lit
   dans chaque route et se teste sans magie.
2. Le vrai risque est l'oubli ; le test de balayage le transforme en échec
   de `verifier`, avant la fusion.
3. Le droit `acces_tous_sites` couvre les sites futurs, ce que le
   rattachement un par un ne fait pas.
4. Les groupes et permissions de Django restent l'outil des droits par geste
   (ADR 0001) ; le périmètre s'y ajoute sans les remplacer.
5. Avec 30 comptes et 25 sites, rien ne justifie RLS pour la performance.
6. B reste possible plus tard sans changer de table, si un audit l'exige.

## Conséquences

Positives :
- un périmètre lisible : une fonction, une table, un test ;
- le chef garde la vue complète sans entretien ;
- l'administration de Django gère les rattachements, en ligne sur la fiche
  de l'utilisateur.

Négatives :
- la base ne protège pas le périmètre : une requête écrite à la main hors de
  l'API (console Django, script) voit tout ;
- chaque route nouvelle doit déclarer sa porte : une petite contrainte
  d'écriture, voulue ;
- retirer un rattachement efface une ligne : l'historique est dans le
  journal d'audit, pas dans la table.

## Contre-argument conservé

La sécurité au niveau des lignes (B) protège même d'une requête oubliée ou
écrite à la main : c'est la base qui refuse. Elle n'a pas gagné parce
qu'elle cache la règle hors du code Python et complique l'admin, les
commandes et les tests. Pour les routes, seul accès des sites, le test de
balayage couvre le même risque.

## Conditions de reconsidération

- Une route laisse passer un site non autorisé en production malgré le
  test : on resserre, et B se rouvre.
- Des accès hors API deviennent courants (scripts, rapports écrits
  directement en SQL).
- Plusieurs entreprises partagent une base (H25 infirmée).
- Un droit doit valoir d'une date à une autre : la table prend des dates.
