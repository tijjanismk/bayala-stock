# ADR 0011 — Suite serveur jouée en parallèle avec pytest-xdist

Statut : accepté le 2026-11-23

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

L'ADR 0001 justifie le stack entre autres par des tests en moins d'une minute.
La nuit déléguée a porté la suite serveur de 178 tests en 3 s à 824 tests en
340 à 358 s en local (poste Windows 11, 8 processeurs logiques, PostgreSQL 18
en service local, pas de Docker), et 3 min 50 s pour toute la CI.

Mesures du 2026-11-23 (détail : `tests-rapides.md` des notes de session) :
- environ 170 requêtes par test, à 2 ms chacune (moitié SQL, moitié ORM) ;
  connexion PostgreSQL sous Windows ≈ 105 ms ;
- 44 tests à plusieurs connexions (`transaction=True`) : base vidée après
  chacun (0,66 s), attente d'un verrou ; 2 générations de volume ;
- l'étape 1, sans dépendance (T121 à T124 : hachage MD5 en test, scénario du
  bout en bout partagé, plus petit volume pour un refus, marqueur `lent`),
  ramène la suite complète à 186 s et la suite courante (`-m "not lent"`) à
  104 s, 85 s avec `--reuse-db` ;
- le plancher (sans concurrence, sans volume, sans bout en bout) est de 88 s
  en un seul processus. Un seul processus ne passe donc pas sous la minute
  sans perdre de vérification.

Contraintes : rien de ce que `verifier` et la CI vérifient ne se retire ;
`verifier` est la seule définition de « vert », le même script en local et en
CI ; une base de test par worktree (`BAYALA_DB_NAME`).

## Options

| | A. pytest-xdist | B. Partager les données par module | C. Rien de plus (étape 1 et `lent`) |
|---|---|---|---|
| Apprentissage | une option (`-n auto --dist loadfile`) | moyen : transaction par module, copie des objets, ordre des tests | nul |
| Exploitation | une base de test par processus (`test_<base>_gw0`…) ; plus de connexions PostgreSQL | aucune | aucune |
| Maturité, support | projet pytest-dev, 3.8.0 du 2025-07-01, compatible pytest 9.2 et pytest-django 4.14 (testé) | technique de Django (`setUpTestData`) | — |
| Agent de code | rien à apprendre ; un test doit rester indépendant de l'ordre (déjà la règle) | piège : beaucoup de tests comptent des lignes en absolu | rien |
| Gain mesuré | complète 59 à 65 s, courante 34 s | estimé à 25 s au plus : courante ≈ 65 s | complète 186 s, courante 104 s |
| Plus gros risque | test de concurrence qui passerait à tort sous charge (attente fixe de 0,5 s) | test qui voit les données d'un autre, échec selon l'ordre | suite lente qu'on cesse de lancer |

Écartés sans tableau : réglages de PostgreSQL (`fsync`, `synchronous_commit`) :
service partagé avec d'autres projets du porteur, et le gain ne touche que les
validations (vidage mesuré 0,66 → 0,51 s) ; base en mémoire ou SQLite : les
règles vivent dans des déclencheurs PL/pgSQL (ADR 0003, 0004).

## Décision

`pytest-xdist` entre dans le groupe `dev` du serveur ; `verifier` (`.sh` et
`.ps1`), donc la CI, lancent `pytest -q -n auto --dist loadfile`.

| Paquet | Version retenue | Vérifiée | Fin de support |
|---|---|---|---|
| pytest-xdist | `>=3.8,<3.9` (3.8.0, 2025-07-01, Python ≥ 3.9) | PyPI le 2026-11-23 | pas de calendrier publié ; suivi des versions de pytest |
| execnet (tirée par xdist) | 2.1.2 (2025-11-12) | PyPI le 2026-11-23 | idem |

Vérifié : dernière version sur PyPI, dépendances (`execnet>=2.1`, `pytest>=7`),
825 tests verts quatre fois de suite en local (`uv run --with`, `uv.lock`
intact). Non vérifié : le temps en CI (runner à 4 processeurs) ; la mesure
locale `-n 4` donne 67 s.

## Justification

1. Promesse de l'ADR 0001 tenue : suite complète 59 à 65 s, courante 34 s.
2. Rien n'est retiré : même collecte (825 tests), mêmes contrôles de fin de test.
3. Rien n'est réécrit dans les tests : la parallélisation est hors du code.
4. Chaque processus a sa base ; les vidages des tests à plusieurs connexions ne
   se croisent pas ; `loadfile` garde un fichier dans un seul processus, donc
   le scénario partagé du bout en bout n'est construit qu'une fois.
5. Option B : gain moindre, risque plus grand, et elle reste ouverte plus tard.
6. Une dépendance de développement seulement : rien ne part en production.

## Conséquences

Positives : `verifier` sous la minute de pytest (environ 4 min 30 → 2 min 30
en tout, le navigateur compris) ; CI plus courte ; le marqueur `lent` reste
utile pour une boucle de développement plus courte encore.

Négatives : une dépendance de plus à suivre ; 8 bases de test
(`test_bayala_stock_tests_gw0` à `gw7`) et autant de connexions pendant la
suite ; la sortie de pytest change de forme ; `--reuse-db` en développement
garde 8 bases ; un test qui dépendrait de l'ordre d'un autre fichier échouera
(c'est un défaut révélé, pas créé).

## Contre-argument conservé

Sous charge, les tests de concurrence jugent qu'un fil est bloqué s'il vit
encore après 0,5 s : un fil simplement lent à démarrer passe pour bloqué, et
le test réussit à tort. La parallélisation rend ce cas plus probable. Il n'a
pas gagné parce que le défaut existe déjà sans elle et qu'il se corrige à
part : attendre que PostgreSQL montre le fil en attente d'un verrou
(`pg_stat_activity.wait_event_type = 'Lock'`), ce qui est plus rapide et plus
sûr. À faire comme tâche distincte.

## Conditions de reconsidération

- Un test de concurrence échoue ou passe de façon intermittente en parallèle.
- La CI ne gagne pas de temps, ou PostgreSQL du poste refuse des connexions.
- pytest-xdist n'a pas de version compatible avec une nouvelle version de pytest.
- La suite courante repasse au-dessus de la minute avec xdist : revoir l'option B.
