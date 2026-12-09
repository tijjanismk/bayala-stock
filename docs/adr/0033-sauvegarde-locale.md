# ADR 0033 — Sauvegarde quotidienne sur le poste Windows

Statut proposé le 2026-12-08.

## Contexte

L’installation locale doit pouvoir retrouver sa base PostgreSQL et les classeurs
déjà importés. Une répétition de restauration doit laisser la base et les fichiers
en service intacts.

## Décision

Une tâche quotidienne du Planificateur de tâches Windows appelle une commande
Django. Elle publie une archive datée après avoir regroupé et vérifié le dump
PostgreSQL et les classeurs conservés par Bayala Stock. La restauration exige
une base neuve et un dossier d’imports neuf.

## Justification

Les outils PostgreSQL fournissent une copie cohérente de la base et restaurent
la copie en une transaction. La commande reprend les réglages du serveur et le
Planificateur fournit l’état de la dernière exécution. L’archive se copie sur
un second support avec les outils Windows.

## Conséquences

Le compte Windows choisi doit avoir une session ouverte à l’heure prévue. Le
poste doit être allumé et le support accessible. Les classeurs étant conservés
après la validation en base, la tâche est à programmer en dehors des imports.
La durée de conservation et la copie sur un deuxième support restent à régler
sur le poste client.

## Conditions de reconsidération

Revoir le déclenchement si les postes ferment la session chaque soir ou si les
sauvegardes doivent être supervisées sur plusieurs installations.
