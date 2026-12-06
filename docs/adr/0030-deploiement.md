# ADR 0030 — Déploiement : compose Docker sur le VPS de GI-Formation, derrière un Caddy de l'hôte

Statut : proposé le 2026-12-06 | accepté le 2026-12-06

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

D-1 : l'ADR 0001 prévoyait un compose (image en deux étapes, Python, PostgreSQL) et renvoyait
le choix du serveur à un ADR (H20). Le développement et la CI se font sans Docker (porteur).

Réponses du porteur, 2026-12-05 : **Docker permis en production** ; serveur **189.105.37.99**
(VPS Hostinger n° 2209966, déjà en service) ; adresse **`stock.gi-conseils.cloud`**. H20 se
confirme pour sa branche VPS. Le serveur de GardienTV et Sugu (45.9.188.18) n'est pas touché.

Serveur relevé le 2026-12-06 en lecture seule (SSH par clé) :
- Ubuntu 26.04.1 LTS ; 2 vCPU ; 7,7 Gio de mémoire (6,8 disponibles) ; disque 96 Go
  (94 libres) ; aucun swap ; ufw actif (22, 80, 443 ouverts).
- Docker 29.1.3 et Compose 2.40.3 (paquets Ubuntu). Ni Caddy, ni PostgreSQL, ni nginx sur l'hôte.
- Un seul projet : `gi-formation` (`/srv/gi-formation`, Django sur SQLite). Son conteneur
  Caddy 2.10 publie 80 et 443 et sert `formation.gi-conseils.cloud` par son Caddyfile.

Contraintes du dépôt : Node construit, jamais en production ; PostgreSQL 18 avec un rôle
applicatif sans propriété ni TRUNCATE, sans pgbouncer en mode transaction (D-2) ; fichiers
importés sur disque (`BAYALA_DOSSIER_IMPORTS`) ; installation rejouable sur une machine vierge.

Le nœud : 80 et 443 sont pris par le Caddy d'un autre projet. Bayala ne peut s'exposer
sans changer l'entrée de `gi-formation`, quelle que soit l'option.

## Options

| | A. Compose + Caddy de l'hôte | B. Compose derrière le Caddy de gi-formation | C. Services natifs + Caddy de l'hôte |
|---|---|---|---|
| Bayala | compose `bayala` : web (gunicorn), postgres:18, caddy interne (application construite, `/api`, `/admin`) sur `127.0.0.1:8081` | même compose, sans port publié ; son caddy rejoint un réseau Docker partagé | gunicorn par systemd, PostgreSQL 18 par apt (PGDG, comme la CI), fichiers construits copiés |
| Entrée 80/443 | Caddy 2.11 par apt (systemd) : un bloc par domaine | le Caddyfile de gi-formation gagne un bloc `stock.gi-conseils.cloud` | Caddy de l'hôte, comme A |
| Changement à gi-formation | ports sur `127.0.0.1:8080`, `DOMAINE=:80`, `trusted_proxies` (fichier de surcharge), coupure de quelques minutes | un bloc et un réseau dans ses fichiers, à reporter dans son dépôt | comme A |
| Apprentissage | nul : schéma du serveur partagé de Sugu | faible | faible : la CI fait déjà PGDG ; systemd à écrire |
| Exploitation | trois commandes compose ; chaque projet indépendant | Bayala tombe si gi-formation est arrêté ou redéployé sans le bloc | mises à jour apt, Python et uv sur l'hôte ; Node à faire tourner ailleurs |
| Agent de code | bon : tout est dans des fichiers du dépôt | bon | moyen : état de l'hôte hors du dépôt |
| Plus gros risque | Docker publie ses ports sans passer par ufw | un projet qui en tient un autre | dérive de l'hôte, installation difficile à rejouer à l'identique |

Écartés sans tableau : serveur local et tunnel (porteur : VPS) ; VPS à Bayala seul (porteur :
ce serveur) ; base gérée par l'hébergeur (rôles et REVOKE de D-2 non garantis).

## Décision

On retient **A** : Bayala tourne en compose Docker ; un Caddy installé sur l'hôte tient
80 et 443 pour tous les sites et transmet `stock.gi-conseils.cloud` à `127.0.0.1:8081` ;
gi-formation passe derrière lui sur `127.0.0.1:8080` : son code ne change pas, seuls son
entrée (fichier de surcharge) et son Caddyfile changent.

| Brique | Version | Fin de support | Relais |
|---|---|---|---|
| Système | Ubuntu 26.04 LTS (en place) | 2031-05-29 | 28.04 LTS |
| Docker, Compose | paquets Ubuntu 29.1.3, 2.40.3 (en place) | correctifs par Ubuntu (à vérifier en D-2) | — |
| Caddy (hôte, apt du dépôt officiel) ; image interne | 2.11 (2.11.9) | pas de calendrier | 2.12 |
| Image serveur | `python:3.14-slim` (3.14.10), gunicorn 26.2 | 2030-10-31 | 3.15 ; gunicorn 27 (27.0.1 du 2026-11-12, trop récente) |
| Base | `postgres:18` (18.7), sans port publié | 2030-11-14 | 19 |
| Construction de l'interface | étape `node:26-slim` de l'image, absente de l'image finale | 2029-04-30 | 28 LTS |

Ports publiés sur `127.0.0.1` seulement ; la base n'est joignable que du réseau Docker.
L'image se construit sur le serveur : Node n'y tourne que le temps de l'étape de construction ;
D-4 garde l'image précédente pour revenir en arrière. Le Caddy interne de Bayala fait confiance
au Caddy de l'hôte (`trusted_proxies`) et Django lit `X-Forwarded-Proto` (consignes D-2), sinon 403.
Taille : celle du serveur, 2 vCPU, 8 Go, 100 Go ; D-5 la confirme. Coût mensuel : aucun loyer
de plus, le serveur est déjà payé pour gi-formation (prix de l'offre non relevé). Sauvegarde : ADR de D-3.

## Justification

1. Le porteur permet Docker en production et a choisi ce serveur, où Docker tourne déjà.
2. Le porteur exploite déjà ce schéma (serveur partagé de Sugu) : rien de neuf à apprendre.
3. Chaque projet garde ses fichiers ; un site de plus est un bloc dans le Caddy de l'hôte.
4. Rejouable : un serveur vierge = Docker, Caddy, `git clone`, `.env`, `compose up` (D-2).
5. L'image en deux étapes tient « Node construit, jamais en production » (ADR 0001).
6. PostgreSQL 18 officiel, rôles de D-2 identiques en conteneur ou sur l'hôte.
7. B est moins de travail ce soir mais rend Bayala dépendant d'un autre projet.
8. C colle à la CI mais met l'état de la production hors du dépôt.

## Conséquences

Positives : Bayala et gi-formation s'arrêtent et se mettent à jour séparément ; certificats
tenus par un seul Caddy ; l'ADR 0001 (compose) est suivi, pas remplacé.

Négatives :
- gi-formation change d'entrée une fois : fichier de surcharge, `trusted_proxies` dans son
  Caddyfile (sans quoi il croirait servir en HTTP : effet à vérifier en D-2 dans ses réglages),
  coupure de quelques minutes ; ses fichiers et son dépôt sont au porteur, rien sans son accord.
- `verifier` et la CI ne construisent pas l'image : elle n'est essayée qu'au déploiement ;
  D-2 et D-4 disent comment l'essayer avant (répétition sur le poste ou sur le serveur).
- Docker contourne ufw : tout port publié doit l'être sur `127.0.0.1`, vérifié en D-2.
- Pas de swap : D-2 décide d'un fichier d'échange ou non.
- D-5 se joue sur ce serveur : la charge touche aussi gi-formation, à faire hors des heures.
- L'adresse est sous le domaine de GI-Conseils, pas du grossiste ; le changer = un bloc et un DNS.
- `gunicorn` n'est pas encore une dépendance et `STATIC_ROOT` n'est pas réglé : D-2.
- CONTEXT.md (« Pas de Docker ») dira à l'acceptation : sans Docker en développement et en
  CI, compose en production (ADR 0030).

## Contre-argument conservé

C : la production installée comme la CI (PGDG, Python, systemd), sans couche Docker ni
image jamais essayée par `verifier`. Il n'a pas gagné parce que Docker est déjà là, que le
porteur exploite ce schéma, et qu'une installation native se rejoue moins sûrement.

## Conditions de reconsidération

- D-5 échoue sur ce serveur (page au-delà d'une seconde ou mémoire saturée) : VPS plus grand ou à part.
- gi-formation ou un autre site gêne Bayala (charge, coupures, mises à jour).
- Le grossiste veut son propre domaine ou son propre serveur.
- Docker devient un frein à la mise à jour (image cassée, paquets Ubuntu trop vieux).

## Sources vérifiées le 2026-12-06

Serveur par SSH (lecture seule) ; endoflife.date : Ubuntu, PostgreSQL, Python, Node, Caddy,
Docker Engine ; Docker Hub : `postgres`, `python`, `caddy`, `node` ; PyPI : gunicorn ; GitHub :
Caddy 2.11.9, Compose 5.8.1 ; dépôt apt de Caddy joignable. Non vérifié : prix de l'offre.
