# ADR 0032 — Magasin de travail d’un compte

Statut : proposé le 2026-12-08 (S-14)

## Contexte

La fiche utilisateur mélangeait magasins et dépôts. Une personne peut être
autorisée dans plusieurs magasins. Elle choisit le magasin où elle travaille
avant de saisir ses opérations. Le rattachement et le choix du magasin ont
deux durées différentes.

## Décision

- La fiche utilisateur propose les magasins à côté des rôles. Les anciens
  rattachements directs à des dépôts restent visibles et peuvent être retirés
  explicitement par l’administrateur.
- Le serveur conserve le magasin courant dans la session Django. À la
  connexion, il propose le premier magasin actif autorisé par ordre de code.
  La personne peut passer à un autre magasin autorisé depuis l’en-tête.
- Le serveur contrôle le magasin courant lors d’une écriture. Un rattachement
  à un magasin ouvre aussi ses entrepôts pour la lecture et les opérations
  autorisées par le rôle. Un compte ordinaire consulte le périmètre du magasin
  courant. Le superutilisateur peut lire tous les sites et travaille dans
  un seul magasin à la fois.
- Une commande se traite dans son magasin. Les entrepôts d’une livraison et
  de son retour relèvent du magasin de la commande (ADR 0015 et 0016).
  Un déplacement part du magasin courant ou d’un de ses entrepôts. La
  destination doit être visible et autorisée à la validation (ADR 0024).

## Conséquences

Les rattachements sont toujours journalisés par la base. Changer le magasin
de travail ne modifie pas les droits du compte. Les nouveaux rattachements
depuis l’administration concernent uniquement des magasins. Les droits
historiques de vue globale ne donnent plus accès à d’autres magasins aux
comptes ordinaires. Chaque compte Chef a besoin d’un rattachement explicite.
