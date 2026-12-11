# Rituels de travail avec l'assistant

## Démarrer une tâche (conversation neuve ou après /clear)

Coller :

```
Tâche : <ID> — <titre>.
Lis dans l'ordre : CONTEXT.md, docs/plan/en-cours.md, la ligne de cette
tâche dans docs/plan/taches.md et sa section dans docs/plan/consignes.md,
si elle existe, et le dernier ADR s'il la concerne.
Annonce en trois lignes (quoi, quels fichiers, quels tests) et fais ; ne
t'arrête que pour les quatre points de ~/.claude/skills/REGLES.md.
Quand je dirai « on arrête », applique la fin de session de CLAUDE.md.
```

Une tâche, une conversation. Tâche finie ou conversation longue : fin de
session, puis conversation neuve qui relit les fichiers. On ne compte pas
sur la compaction automatique, qui résume avec perte.

## Pendant la tâche

- Annonce en trois lignes, puis code et tests ensemble, puis
  `scripts/verifier.*` jusqu'à « Tout est vert ». Arrêt seulement pour les
  quatre points de `~/.claude/skills/REGLES.md` (métier absent, test
  existant, geste difficile à défaire, commit ou dépense).
- Tout choix technique fait seul se note en une ligne (« je choisis X
  parce que Y ») en T<n> dans `docs/choix-techniques.md`, cité dans
  « Décisions de la session » de `en-cours.md`, et l'assistant continue ;
  la revue relit ces notes. Ce qui n'est écrit nulle part n'existe pas.
- Si la tâche déborde, on le dit et on redécoupe dans `taches.md` ; on
  n'étire jamais une session.
- Deux échecs sur le même problème : on change de méthode, on écrit le
  problème à neuf dans `en-cours.md` sans la liste des tentatives, et on
  le soumet à une conversation vierge.
- Lire seulement ce qui sert ; déléguer les explorations longues à un
  sous-agent dont seule la conclusion revient.
- L'assistant signale lui-même quand il perd le fil et propose la fin de
  session.

## Fin de session (« on arrête »)

1. `scripts/verifier.*` : dire ce qui passe et ce qui ne passe pas.
2. Réécrire en entier `docs/plan/en-cours.md`, vingt lignes au plus :

   ```markdown
   # En cours — <date>
   Tâche : <id> — <titre>        Branche : <nom> (dernier commit : <hash>)
   Fait : …
   Reste : …
   Bloqué : <le problème> — essayé : … ; pas essayé : …
   À ne pas refaire : …
   Décisions de la session : <choix> parce que <raison> — assistant ; <décision> — porteur le <date>
   Hypothèses de l'assistant, à valider : <métier ou test tranché sans porteur (points 1-2 de REGLES.md)>
   Décisions à prendre : …
   ```

   « Bloqué » et « À ne pas refaire » sont les lignes les plus
   importantes : c'est ce qu'une session neuve referait sans elles.
3. Mettre à jour l'état de la tâche dans `docs/plan/taches.md`.
4. Écrire l'ADR s'il y a eu une décision structurante.
5. Proposer le message de commit (`type(portée): résumé`), sans commiter.

## Revue (conversation neuve, sans l'historique)

Avant chaque fusion dans `main`, une conversation vierge reçoit
`CONTEXT.md`, la ligne de la tâche et le diff complet, avec ce rôle :
relecteur senior qui n'a pas écrit le code et n'a aucune raison d'être
aimable. Elle répond dans l'ordre : critères d'acceptation couverts ou
non ; bogues et cas limites avec un exemple d'entrée qui échoue ;
comportements non testés ; écarts aux règles de `CONTEXT.md` ; sécurité
et données personnelles ; les trois endroits les plus durs à comprendre
dans deux ans ; ce qu'elle supprimerait. Verdict en une ligne.

## Critique d'architecture (fin de phase)

Même exercice au niveau de l'architecture : les trois décisions les plus
risquées, ce qui est trop compliqué, ce qui manque, ce qui cassera en
premier en production.

## Quand écrire un ADR

Avant la mise en œuvre, dès qu'un choix : ajoute ou remplace une
dépendance ; crée ou restructure une table ; touche à l'authentification,
aux droits ou aux données personnelles ; change la façon de déployer, de
sauvegarder ou de mettre à jour ; engage le produit pour plus d'une
version. Gabarit : `docs/adr/0000-modele.md`. Un ADR ne se réécrit pas ;
un nouvel ADR le remplace.
