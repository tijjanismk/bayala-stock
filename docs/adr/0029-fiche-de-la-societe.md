# ADR 0029 — La société a sa fiche : une table d'une ligne, logo gardé dans la base

Statut : proposé le 2026-12-05, accepté le 2026-12-05

## Contexte

L'ADR 0028 (accepté le 2026-12-05) fait fabriquer les bons et les PDF par le serveur. Leur
en-tête doit porter le nom de l'entreprise, son adresse, son téléphone : rien ne les garde
aujourd'hui (un site n'a qu'un code, un nom, une nature).

Décisions du porteur, le 2026-12-05 :

- la société se règle **dans l'application**, par une entrée « Société » du menu « Paramètres »,
  dont la page porte aussi les trois imports en onglets sous la barre du haut ;
- la fiche garde : nom, adresse, téléphone, numéros légaux (NIF, RCCM), **logo** ;
- **le superutilisateur seul** la modifie (comme les sites, ADR 0010).

Contraintes : la sauvegarde (D-3, pas encore décidée) doit tout reprendre sans oubli ; le
serveur garde déjà des fichiers sur disque, ceux des imports (`DOSSIER_IMPORTS`), mais un
import perdu ne casse rien, alors qu'un logo perdu change tous les bons ; Pillow arrive avec
l'ADR 0028 et sait contrôler une image ; aucune donnée personnelle ici (une entreprise).

## Options

| | A. Table d'une ligne, logo dans la base | B. Table d'une ligne, logo sur le disque | C. Réglages du serveur |
|---|---|---|---|
| Principe | `referentiels.Societe`, une seule ligne ; le logo est une colonne binaire | même table ; le logo est un fichier dans un dossier du serveur | nom, adresse, téléphone dans le fichier de réglage ; logo posé à la main |
| Coût d'apprentissage | faible | faible | nul |
| Coût d'exploitation | rien de plus : la sauvegarde de la base suffit | un dossier de plus à sauvegarder et à restaurer | chaque changement passe par le serveur |
| Maturité | modèle Django ordinaire | comme les imports aujourd'hui | — |
| Facilité pour un agent de code | simple, tout se teste avec la base | un cas de plus : fichier absent, droits du dossier | la plus simple |
| Plus gros risque | une image trop lourde dans la base (borné par un plafond) | bons sans logo après une restauration qui oublie le dossier | ne répond pas à la demande : pas d'écran |

## Décision

Une table `referentiels.Societe` d'une seule ligne, modifiée dans l'application par le
superutilisateur seul ; le logo est gardé dans la base (**option A**).

Pas de dépendance neuve : Pillow vient de l'ADR 0028.

- Champs : `nom` (obligatoire), `adresse`, `telephone`, `nif`, `rccm` (textes libres, vides
  permis), `logo` (binaire, vide permis) et son type.
- Logo : PNG ou JPEG seulement, 200 Ko au plus, contrôlé par le serveur (type lu dans le
  fichier, pas dans son nom) ; un SVG est refusé.
- Droit `referentiels.gerer_societe`, hors des groupes proposés, comme `gerer_sites` : le
  porteur pourra le donner dans l'admin.
- Tant que la fiche n'existe pas, l'en-tête des documents se passe du bloc de l'entreprise.

## Justification

1. La demande est un écran : l'option C n'en a pas.
2. Une seule chose à sauvegarder : la base. Le jour d'une restauration, les bons retrouvent
   leur logo sans geste de plus.
3. Un logo de 200 Ko au plus, lu une fois par document : la base le porte sans peine.
4. Même garde que les sites : un droit hors groupes, donc le superutilisateur seul.
5. Le serveur juge l'image (règle 5) : l'écran ne fait que l'envoyer.

## Conséquences

Positives : l'en-tête des bons se règle sans toucher au serveur ; rien de neuf à sauvegarder ;
le menu « Paramètres » gagne « Société », qui range les imports.

Négatives : une table, une migration, un droit et deux routes de plus ; un envoi de fichier
image à contrôler (taille, type, dimensions) ; une ligne unique à garantir (contrainte de la
base) ; les trois imports quittent le menu, donc la palette (E-43) et l'accueil, qui lisent
`coque/menu.ts`, sont à revoir dans la tâche d'écran ; le Chef, qui importe sans gérer la
société, arrive sur une page « Société » dont il ne voit que les onglets d'import.

## Contre-argument conservé

Les fichiers importés sont déjà sur le disque : mettre le logo au même endroit ferait une seule
règle pour tous les fichiers. Il n'a pas gagné parce qu'un import perdu ne change aucun document,
alors qu'un logo perdu les change tous, et que la sauvegarde des dossiers n'est pas encore décidée.

## Conditions de reconsidération

- Le porteur veut plusieurs sociétés, ou un en-tête différent par magasin.
- Le logo doit être servi tel quel au navigateur sur chaque page (un fichier statique vaut mieux).
- La sauvegarde (D-3) couvre les dossiers du serveur avec la même garantie que la base.
