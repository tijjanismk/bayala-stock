# Git — branches, commits, vérification, versions

## Branches

- `main` : toujours vert, toujours livrable. On n'y pousse pas
  directement ; on y fusionne.
- Une branche par tâche : `tache/<id>-<mots-cles>` (par exemple
  `tache/s1-organisation`). Elle vit une session, deux au plus.
- Pas de rebase d'un historique partagé ; fusion par `merge`, puis la
  branche est supprimée.

## Commits

- Message : `type(portée): résumé`, en français, au présent. Types :
  `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Portée : le
  domaine ou le dossier.
- Le résumé dit le pourquoi quand le quoi ne suffit pas ; le corps,
  s'il y en a un, dit ce que le diff ne montre pas.
- Un commit par lot cohérent ; l'assistant propose le message, le
  porteur commite ou le demande explicitement. Jamais de commit, de
  push ni de déploiement par l'assistant sans demande.

## Vérification avant fusion

1. `scripts/verifier.*` dit « Tout est vert » sur la branche.
2. La CI est verte : elle exécute le même script.
3. Une revue en conversation vierge (`docs/rituels-ia.md`) a rendu son
   verdict, et ses remarques sont traitées ou consignées.

GitHub Free ne protège pas la branche d'un dépôt privé (refus 403,
constaté le 2026-11-23) : rien n'empêche techniquement un envoi direct
sur `main`. Ces trois conditions tiennent par discipline.

## Versions

- Tags `vX.Y.Z` sur `main` : X change quand une installation existante
  doit faire quelque chose à la main pour suivre ; Y quand une
  fonctionnalité arrive ; Z pour une correction.
- `CHANGELOG.md` : une section par version, écrite pour le porteur et
  les utilisateurs, pas pour les développeurs.
- `v1.0.0` est le livrable final : tout vert, exploitation documentée et
  restauration testée, guide utilisateur, import des données, pilote de
  deux semaines.
