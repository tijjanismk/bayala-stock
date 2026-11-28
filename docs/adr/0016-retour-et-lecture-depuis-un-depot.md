# ADR 0016 — Le magasin reprend et lit ce qu'il a livré depuis ses dépôts

Statut : accepté le 2026-11-28 (parent, sur délégation du porteur) ; complète l'ADR 0015

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

L'ADR 0015 (B1) élargit le périmètre du groupe Magasin à ses dépôts pour le seul geste
`commandes.livrer`. Un retour revient au site de sa livraison (H32, T120, critère d'A-13) :
pour une livraison faite depuis un dépôt, le dépôt. Avec l'ADR 0015 à la lettre, le compte
du magasin reçoit 403 sur ce dépôt, et un compte du dépôt reçoit 404 sur la commande, qu'il
ne lit pas : seul le chef pourrait enregistrer le retour. De même, `GET /operations/{id}`
répond 404 au compte du magasin pour sa propre livraison faite depuis un dépôt.

## Options

1. **Élargir au geste inverse et à la lecture de ces opérations** (retenu) : même
   périmètre que la livraison, pour le retour de cette livraison et pour lire les
   opérations de livraison et de retour des commandes du magasin ; aucun nouveau droit.
2. Laisser le retour au chef : rien à écrire, mais un geste courant du magasin (client qui
   rend des sacs) passe par une seule personne ; la lecture reste en 404.
3. Rattacher les vendeurs aux dépôts (`SiteAutorise`) : ouvre aussi entrées, corrections et
   transferts sur le dépôt, ce que l'ADR 0015 a écarté.

## Décision

(a) Le groupe Magasin enregistre le retour d'une livraison faite depuis un de ses dépôts,
remis à ce dépôt (`comptes.perimetre.exiger_site_de_livraison`, passé par
`enregistrer_operation(..., magasin_de_la_commande=...)` pour les natures livraison et
retour seulement) ; (b) il lit les opérations de livraison et de retour des commandes des
magasins qu'il lit, faites depuis leurs dépôts (`stock.api.operation_lisible`).

## Justification

Le retour est le geste inverse de la livraison : la même personne, au même comptoir, sur
la même commande. Le périmètre reste celui que l'ADR 0015 a accepté (le magasin et ses
dépôts non archivés, jamais un autre magasin) ; seule la liste des gestes passe de un à
deux, et la lecture suit l'écriture. Le service unique garde la porte par la nature.

## Conséquences

Positives : le magasin reprend sans le chef ; l'écran (E-12) montre le détail de toutes
les opérations d'une commande. Négatives : deux gestes, non plus un, dérogent à l'ADR 0002 ;
les autres opérations du dépôt (entrées, corrections, transferts) restent invisibles et
interdites au compte du magasin, ce qu'un test garde.

## Contre-argument conservé

Chaque dérogation au périmètre par site en appelle une autre ; il faudra refuser la
suivante (annulation, correction) plutôt que l'ajouter par analogie.

## Conditions de reconsidération

Si un dépôt est tenu par une autre équipe qui veut recevoir elle-même les retours, revoir (a).
