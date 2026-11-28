# Relecture d'E-2 partie 2 avant fusion — 2026-11-28

Relecture en lecture seule, par un sous-agent qui n'avait pas écrit le code, du commit
e8a2073 (`claude/eager-wilbur-23af21`) comparé à `main` (6a21a05). Verdict : fusionnable
avec réserves ; un bogue de données (point 1) à corriger avant la fusion, ou à faire
accepter par le porteur. Lancé par le relecteur dans `frontend/` : `fiches.test.tsx` et
`articles.test.tsx` (21 tests verts), `tsc -b`, `eslint` sur les fichiers touchés, verts.
Le parent a rouvert le point 1 dans le code (`FormulaireArticle.tsx:35-41`,
`FicheArticle.tsx:44` et `:96-108`, `main.tsx:11`) : exact à la lecture, non exécuté.

## Tenu, lu dans le code

- Fiche par son adresse, reportée de la partie 1 : article ouvert par un clic dans la
  liste, 404, adresse qui n'est pas un numéro, client archivé, relecture après
  modification, tous testés (`fiches.test.tsx`).
- `FicheArticle.tsx:85` pose `MouvementsArticle` d'E-8 dans la fiche : la route
  `/articles/:id` existe enfin, les liens du stock n'aboutissent plus à « Introuvable ».
- Le serveur protège : GET sans droit, PATCH avec `gerer_articles` ou `gerer_clients`.
- Aucun nouveau contrôle sous 44 px ; alertes en `role="alert"`.

## À reprendre (à envoyer à la session d'E-2)

1. Perte d'une modification d'un collègue. Le formulaire lit l'article une seule fois, mais
   compare sa saisie à l'article relu, et la fiche se relit quand l'onglet reprend le focus
   (`QueryClient` par défaut). Fiche « A » ouverte ; un collègue renomme A en B ; on
   revient sur l'onglet, on change l'unité, on enregistre : le PATCH envoie `nom: "A"` et
   efface B. « Enregistrer » sans rien toucher envoie aussi `nom: "A"`. Même défaut dans
   `FormulaireClient`. Avant ce diff, la fiche venait d'une prop jamais relue.
2. Filtres perdus à l'enregistrement : `naviguer(".")` garde le chemin, pas la recherche ;
   `/articles/7?site=3&depuis=2026-10-01` revient à `/articles/7`.
3. Légende périmée après un renommage : les mouvements sont rangés sous `["fiche", id]`,
   que l'invalidation de `["articles"]` ne touche pas.
4. Adresses lues trop largement : `Number(id)` accepte `/articles/0x10` (16), `1e2` (100),
   `7.0` (7). E-8 avait le même défaut, corrigé en partie 1 (`stock/donnees.ts:67`).
5. Sans test : panne de réseau à la lecture (environ 7 s d'attente, la règle `retry` de la
   fiche passe devant celle des tests), 403 et 500, chargement, archivage par la route,
   fiche client ouverte par un clic ; les tests d'`articles.test.tsx` ne simulent ni
   `/api/stock/articles/7` ni `/api/sites`.

## À trancher par le porteur

- Point 1 : corriger avant la fusion, ou fusionner et corriger ensuite.
- Deux boutons principaux sur la fiche article (« Enregistrer l'article » et « Afficher »
  des mouvements), contre la règle 3 de `docs/interface.md` ; la maquette `article.html` ne
  montre que les mouvements.
- Formulaire et « Archiver » affichés à tous : les masquer sans le droit ici, ou avec E-1b.
- La politique de relecture des fiches (pas de nouvel essai quand le serveur a répondu)
  n'a pas de ligne T ; les listes ne la suivent pas.

## Pour la fusion

Sans conflit avec `main`, E-7 ni E-8 partie 2 ; conflit sur `docs/plan/taches.md` avec E-3
et E-1b (lignes voisines, garder les deux). `App.tsx` se fusionne seul.

## Non vérifié par la relecture

Prettier, `clients.test.tsx`, la suite complète, `verifier` ; un vrai serveur ; 320 px, le
clavier, un lecteur d'écran (le « vérifié » de `taches.md` ne laisse pas de trace dans le
dépôt) ; l'arbre fusionné n'a été ni compilé ni testé.
