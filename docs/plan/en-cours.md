# En cours — 2026-11-23 (séance de décisions du porteur)
Tâche : séance sur les 38 décisions de la nuit ; finie, aucun code changé, rien de commité.   Branche : main
Fait : S-0 à S-5 et M-1 à M-11 ; S-6 datée (pas avant le 2027-05-15). Détail de la nuit et de la séance : `docs/plan/journal.md`.
Vérifié : `verifier` « Tout est vert » en fin de séance (824 tests serveur, 3 navigateur, tailles du contexte dans les limites).
Reste, dans l'ordre : S-7, puis M-12 et M-13 (en parallèle possible), puis A-1 à A-7 ; S-8 libre ; S-9 avant D-7 ; E-1, E-1b ; I-1 à I-4 ; D-1 à D-9.
Bloqué : rien ; ADR 0010 (comptes et administration) accepté par le porteur (« J'accepte l'ADR »), S-7 peut commencer.
Pièges récents : un `set` de modèles s'ordonne par clé primaire ; `makemigrations` et `write_text` écrivent du CRLF.
Pièges récents : un essai de fusion se tire de la base de fusion ; une seule migration en vol par application.
Décisions de la session (porteur, 2026-11-23 ; ses mots dans `journal.md`) :
- comptes désactivés, jamais supprimés ; comptes, groupes, droits et admin du stock aux superutilisateurs ; groupe Administrateur retiré ;
- connexion : identifiant sans casse, session d'une journée, limite d'essais ; T67 et T69 validés ; T64 refusé ; `auth_permission` suivie ; T79 clos ;
- dates : saisie imposée par la base sauf superutilisateur (H58) ; date réelle d'un mouvement = son opération ; heure du serveur par défaut ; T72 validé ;
- stock initial : ordre strict (T92), même fichier refusé, case vide = zéro (H61) ; H50, H53 confirmées ; T77 en 403 ; fiche tous sites sur trois mois ;
- commandes : annuler au chef seul (H59) ; DELETE refusé ; T104 au chef ; H51, H55 à H57 confirmées ; site archivé dit lisiblement ; T117 gardé ;
- transferts : retour à l'expéditeur avec motif, écart avec `corriger_stock` (H60) ; T95 validé ; E-1 coupée en E-1 et E-1b.
Décisions à prendre : 3 reportées avec leur tâche (accessibilité à E-1, Docker à D-1, client IA après la V1), `docs/plan/decisions-a-prendre.md`.
Consignes par tâche : `docs/plan/consignes.md` ; historique : `docs/plan/journal.md`.
Hypothèses à confirmer : `docs/hypotheses.md` (H1 à H31 sauf H6, H14 ; T65, T66, T68, T71, T74, T78, T81, T84 à T87, T89, T120).
Nettoyage pour le porteur : sessions, dossiers de worktrees et bases d'enfants listés dans `journal.md` (fin de la nuit).
