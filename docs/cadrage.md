# Bayala Stock (nom de travail) — cadrage

Date : 2026-11-22 (phase 0). Ce document est la référence du périmètre :
ce qui n'y est pas n'est pas demandé. Les réponses que le porteur n'a pas
données sont des hypothèses numérotées (H1, H2…) dans
[hypotheses.md](hypotheses.md), à confirmer ou infirmer.

## Le problème

Un grossiste de Bamako livre des revendeurs depuis plusieurs magasins,
chacun avec ses dépôts (H1). Il reçoit plus de 300 commandes par jour. Une
commande peut se livrer en plusieurs fois ; ce qui n'est pas disponible
finit « non livré » et ce reste est annulé. La vente et l'argent sont
gérés par un autre logiciel. Cette application suit **la marchandise** :
ce qui entre, ce qui est commandé, livré, annulé, retourné, transféré,
corrigé, sur chaque site et au total. Elle offre la **traçabilité la plus
complète possible** : pour chaque quantité, qui, quoi, où, quand et
pourquoi. Elle est indépendante de Gescom et de tout autre logiciel.

## Les utilisateurs

| Rôle | Ce qu'il veut | Ce qu'il fait |
|---|---|---|
| Gestionnaire de magasin | servir ses clients sans promettre ce qu'il n'a pas | saisit les commandes, livre depuis le magasin et ses dépôts rattachés, annule le non-livré, reçoit les retours (H2, H5, ADR 0015) |
| Gestionnaire de dépôt | savoir ce qu'il détient et ce qui part | enregistre les entrées, envoie et reçoit les transferts (H2, H11) ; ne livre pas lui-même (ADR 0015) |
| Chef | tout superviser | voit tous les sites, tous les rapports ; corrige le stock (H9) |
| Administrateur | donner à chacun juste ce qu'il faut | crée les comptes, les groupes de droits, rattache aux sites (H17) |

Chaque site a son portable. Tout geste est soumis à un droit, et les
droits se regroupent en groupes (H17). Environ 30 comptes (H19).

## Le type d'application

**Outil interne web**, un seul client (H25). Les sites sont distants et
doivent partager en direct le stock, les transferts et la supervision du
chef. Un serveur central (VPS envisagé, tunnel possible, H20) auquel
chaque portable se connecte par navigateur évite le problème le plus dur
d'une application installée sur chaque poste : synchroniser 15 à 25
bases entre elles. L'interface est une application React qui parle à
une API, au choix du porteur (ADR 0001). Il n'y a pas de second type. Ce qui ne se rattrape pas
après coup et se prend dès la première table : **chaque opération porte
son site**, et les droits s'appliquent site par site.

## Périmètre de la première version

Ce qui doit marcher le premier jour :

1. **Référentiels** : sites (magasins, dépôts rattachés à un magasin),
   articles (code, nom, une unité, H14), clients revendeurs communs à
   tous les magasins (H26) ; création à la main et import Excel (H23).
2. **Comptes et droits** : utilisateurs, groupes, droits par geste, sites
   autorisés (H17, H18).
3. **Initialisation** du stock de chaque site, le même jour, par import
   (export du logiciel de vente ou inventaire) (H10).
4. **Entrées**, sans fournisseur, avec une référence libre (H8).
5. **Commandes** : client, magasin, articles et quantités, **sans prix**
   (H3) ; modifiables tant que rien n'est livré (H6).
6. **Livraisons** : autant que nécessaire par commande, sans bon imprimé ;
   **annulation du non-livré** avec motif quand l'article manque (H5).
7. **Retours** clients, rattachés à une livraison ; l'article repart en
   stock vendable (H13).
8. **Transferts** entre deux sites quelconques, en deux temps : envoi,
   puis réception (H11, H12).
9. **Corrections** de stock, très restreintes (H9).
10. **Mouvements et stock** : par site, total, à n'importe quelle date.
11. **Rapports** (H22), tous imprimables et exportables en Excel :
    stock par site et total ; fiche article (chaque mouvement et le stock
    après) ; journal des mouvements filtrable ; commandes et reste à
    livrer ; rapport client sur une période (commandé, livré, annulé,
    retourné, reste) ; rapport global clients par magasin ; transferts en
    transit et écarts ; corrections ; annulations par article (les
    ruptures) ; journal d'audit.

Conséquences non écrites, mais imposées par ce qui est demandé :

- **Le stock n'est jamais saisi, il se calcule.** Chaque geste écrit des
  lignes de mouvement ; le stock d'un site à une date D est la somme des
  mouvements jusqu'à D. Sans ça, ni la traçabilité ni les rapports à une
  date passée ne tiennent.
- **Rien de validé ne se modifie ni ne s'efface** ; une erreur se répare
  par une opération inverse, tracée (H24).
- **Chaque opération porte deux dates** : celle du geste réel et celle de
  la saisie. Un site sans Internet saisit plus tard (H21).
- **Le stock d'un site ne descend jamais sous zéro**, même quand deux
  personnes livrent le dernier carton au même instant : le contrôle se
  fait dans la même transaction que l'écriture (H7).
- **Par ligne de commande** : reste à livrer = commandé − livré + repris pour
  erreur − annulé (H42).
- **Le stock total compte la marchandise en transit** entre deux sites.
- **Les changements de référentiel et de droits gardent qui, quand,
  avant et après** : le journal d'audit.
- **Quantités décimales exactes** (0,5 pièce), jamais en nombre flottant
  (H15).

## Hors périmètre de la première version

- Prix, valeur du stock, facturation, encaissement (H3).
- Liaison avec le logiciel de vente, Gescom ou tout autre (H4).
- Fournisseurs, commandes et retours fournisseurs (H8, H13).
- Plusieurs unités par article, conversion carton/pièce (H14).
- Mode hors ligne (H21).
- Suivi des livreurs et des véhicules (H29).
- Saisie d'inventaire complète d'un site (H30).
- Bon de livraison imprimé (demandé ainsi).
  Revu le 2026-12-05 : le porteur demande un bon de livraison en PDF (ADR 0028, tâche A-33).
- Plusieurs entreprises dans une même base, application mobile (H25).
- Serveur MCP pour un assistant IA : prévu après la V1 (section suivante).

## Prévu après la première version

Demandé par le porteur le 2026-11-22, en dehors de la première mise en
service :

- **Serveur MCP** : un assistant IA interroge Bayala Stock par le protocole
  MCP (ADR 0006, accepté). Il lit par une courte liste d'outils. Toute
  écriture crée un brouillon, qu'une personne munie du droit « valider les
  brouillons » valide ou rejette à l'écran ; seule l'origine MCP est
  marquée. Il est désactivé par défaut, même installé, et ne s'allume que par
  un réglage explicite. Ce qui part chez le fournisseur d'IA est fixé par
  H39.

## Contraintes

- Indépendance : aucun lien avec un autre logiciel (H4).
- Hébergement : serveur central, VPS de préférence, tunnel possible
  (H20). Sauvegarde quotidienne hors du serveur, aucune purge (H28).
- Langue française ; fuseau Africa/Bamako (UTC, pas d'heure d'été).
- Unités : quantités décimales exactes ; identifiants attribués une
  fois ; pas de suppression physique.
- Données personnelles : clients réduits au nom, téléphone, quartier
  (H27).
- Terrain : un portable par site, Internet et courant coupés par moments
  à Bamako ; l'application se charge une fois, puis seules les données
  circulent.
- Écrans : l'interface web est responsive et utilisable sur téléphone
  comme sur portable. Son allure suit TailPanel. Il n'y a pas
  d'application mobile installée (décision du porteur, 2026-11-22).
- Pas de Docker en développement ni en CI : PostgreSQL 18 tourne en
  service local (décision du porteur, 2026-11-22).
- Équipe : un développeur assisté d'une IA, maintenance sur des années.

## Critères de succès

| Critère | Mesure |
|---|---|
| Saisir une commande de 10 lignes | moins de 2 minutes, chronométré au pilote |
| Livrer une commande, totale ou partielle | moins de 1 minute |
| Savoir qui a sorti un article d'un site, quand et pourquoi | moins de 30 secondes depuis la fiche article |
| Le stock calculé est le stock réel | inventaire de contrôle d'un site un mois après le démarrage : écart sur moins de 2 % des articles |
| Rapport client d'un mois | imprimé ou exporté en moins de 1 minute ; Excel ouvrable sans retouche |
| Tenue de la charge | 500 commandes par jour, chaque page en moins de 1 seconde, mesuré sur le serveur réel |
| Démarrage | tous les sites initialisés le même jour, import contrôlé avant ouverture |
| Restauration | une sauvegarde restaurée sur un serveur vierge avant la mise en service, durée notée |
| Intégrité | aucun écran ni appel ne modifie ou supprime une opération validée (test automatisé) |
