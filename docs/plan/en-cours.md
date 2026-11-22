# En cours — 2026-11-22
Tâche : phase 3 — modèle de données et plan (close)        Branche : main (dernier commit : voir git log)
Fait : schéma (19 tables pour la V1, 3 pour le MCP après) ; ADR 0002 à 0009 acceptés ; plan de 53 tâches (48 V1, 5 MCP) ; critique d'architecture faite, corrections B1 à B12 acceptées et reportées ; H32 à H46 confirmées, T18 à T34 validés ; `CONTEXT.md` et cadrage à jour ; le tout commité sur `main`, pas poussé (aucun dépôt distant).
Vérifié : `verifier.ps1` dit « Tout est vert » (documents seulement) ; `CONTEXT.md` 120 lignes, à la limite ; chaque critère de succès du cadrage a ses tâches.
Reste : S-1 dans une conversation neuve (skill `tache`).
Bloqué : rien.
À ne pas refaire : créer un modèle ou une migration hors de la tâche prévue ; réécrire un ADR accepté (un nouvel ADR le complète) ; écrire `Solde` depuis Python (ADR 0004) ; bloquer TRUNCATE par déclencheur (ADR 0003) ; faire lire les livraisons au déclencheur « commande figée » (ADR 0008) ; nommer une application `mcp` (T29) ; ajouter une ligne à `CONTEXT.md` sans en retirer une ; lancer Docker ; éditer à la main `openapi.json` ou `schema.d.ts`.
Décisions de la session (porteur, 2026-11-22) :
- phase 3 acceptée : tables, ADR 0002 à 0006, plan, H32 à H41, T18 à T32 ;
- MCP : brouillon validé par un humain, droit dédié, seule l'origine MCP marquée, éteint par défaut et après la V1 ;
- après la critique : une seule unité par article (H14) ; commande figée en entier dès la première livraison (H6) ; reprise pour erreur qui rouvre le reste (H42) ; gestionnaires autorisés à antidater deux jours sur leurs sites, chef sept jours (H35) ;
- corrections acceptées : ADR 0007 (clé d'idempotence), 0008 (verrou de la commande), 0009 (périmètre en lecture), H43 à H46, T33, T34.
Hypothèses à confirmer : H1 à H31 du cadrage, sauf H6 et H14.
Décisions à prendre : points ouverts de la critique (`docs/revues/2026-11-22-architecture-phase3.md` : retour à l'expéditeur, rôle de l'administrateur, durée de session et essais de connexion avant S-5, découpage de E-1, M-10, M-11, I-1) ; niveau d'accessibilité (E-1) ; Docker en production (D-1) ; compte GitHub (S-1) ; client IA du MCP (H41).
