# ADR 0010 — Comptes et administration réservés aux superutilisateurs

Statut : proposé le 2026-11-23 | accepté le 2026-11-23. Précise H38 ; remplace le choix T50 (CASCADE).

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

H38 confie les comptes, groupes, droits, sites autorisés et sites à
« l'administrateur », dans l'admin de Django, sans écran dédié. La
[critique de phase 3](../revues/2026-11-22-architecture-phase3.md) et la
nuit du 2026-11-23 ont relevé ce que le code laisse ouvert :
- l'admin des comptes est celle de Django (`UserAdmin`) : un compte de
  l'équipe qui a `change_utilisateur` peut cocher « superutilisateur » sur
  lui-même ou se donner « tous les sites » ; le journal le montre après
  coup, rien ne l'empêche. Aujourd'hui, seul le fait qu'aucun groupe n'a ce
  droit protège ;
- le groupe Administrateur n'a aucun droit de l'admin (`view_`, `change_`) :
  il n'y ouvre rien ;
- l'admin du stock montre tous les sites, auteur et motif compris, à qui a
  le droit « voir » ;
- un compte qui n'a jamais agi se supprime avec ses sites autorisés
  (CASCADE, T50), un compte qui a agi non (PROTECT, T62), et
  l'auto-suppression provoque une erreur 500 ;
- session de deux semaines sur des portables partagés, aucune limite
  d'essais de mot de passe, identifiant sensible à la casse sur téléphone ;
- un changement de mot de passe n'entre pas au journal (T64), qui garde en
  revanche pour toujours nom, prénom et e-mail des employés.

Terrain : une trentaine de comptes (H19), créés surtout au démarrage.

## Options

| | A. Superutilisateurs seuls | B. Administrateur délégué sans élévation | C. Laisser ouvert |
|---|---|---|---|
| Principe | un ou deux superutilisateurs gèrent comptes, groupes, droits ; l'admin refuse tout autre compte | un groupe gère les comptes ; l'admin lui cache « superutilisateur » et les droits qu'il n'a pas | rien ne change ; le journal montre les abus |
| Apprentissage | nul | moyen : formulaires de l'admin à filtrer | nul |
| Exploitation | deux personnes pour tous les comptes | une personne de plus peut créer des comptes | rien |
| Maturité | comportement de Django par défaut | code maison dans une zone sensible | — |
| Agent de code | bon : un garde `is_superuser`, un test | moyen : chaque champ et chaque droit à filtrer, à tester | — |
| Plus gros risque | les deux superutilisateurs absents le même jour | un champ oublié rouvre l'élévation | un équipier se donne tous les droits |

## Décision

On retient A, décidé par le porteur le 2026-11-23 (`journal.md`) : la
gestion des comptes, des groupes et des droits, et l'admin du stock, sont
réservées à un ou deux superutilisateurs ; un compte ne se supprime
jamais, il se désactive.

Aucune brique nouvelle (ADR 0001) : aucune version à vérifier.

Les règles qui en découlent :
- **Administration.** L'admin des comptes et des groupes, et celle du
  stock, refusent tout compte qui n'est pas superutilisateur, quels que
  soient ses droits Django (S-7, M-12). Le groupe Administrateur est
  retiré : `initialiser_groupes` crée Gestionnaire de magasin,
  Gestionnaire de dépôt et Chef ; l'administrateur de H38 est un
  superutilisateur.
- **Comptes jamais supprimés.** L'admin n'offre plus la suppression d'un
  compte ; on le désactive. `SiteAutorise.utilisateur` passe en PROTECT.
- **Date de saisie.** La base l'impose (`now()`), sauf à un superutilisateur,
  qui peut la passer au service, sans route ni écran (H58, M-12, M-13).
- **Connexion.** L'identifiant se reconnaît sans la casse, et la base
  refuse deux identifiants qui ne diffèrent que par elle (S-7) ; une
  session dure une journée ; après quelques échecs sur un identifiant, la
  connexion est refusée un moment, sans dépendance (S-9). Compte
  désactivé, mauvais identifiant et mauvais mot de passe gardent le même
  message (T67) ; `/api/moi` ne dit pas si le compte est superutilisateur
  (T69).
- **Journal.** Un changement de mot de passe fait dans une requête s'écrit
  au journal, sans le hachage (S-8). Les instantanés gardent pour toujours
  l'identifiant, le nom, le prénom et l'e-mail des employés : c'est accepté
  et dit dans le guide de l'administrateur (D-6).

## Justification

1. Sécurité : l'élévation de droits devient impossible par l'admin, au
   lieu d'être seulement visible après coup.
2. Simplicité : un garde `is_superuser` et un test, au lieu de filtrer les
   formulaires de Django champ par champ (option B).
3. Traçabilité : aucun compte ne disparaît ; le journal et les opérations
   gardent un auteur qui existe toujours.
4. Terrain : trente comptes, gérés surtout au démarrage, ne demandent pas
   un rôle délégué.
5. Rien de non demandé : aucune table, aucun écran, aucune dépendance.

## Conséquences

Positives :
- un seul chemin pour donner un droit, tenu par deux personnes connues ; plus de session de deux semaines sur un portable partagé ;
- la règle « pas de suppression physique » de `CONTEXT.md` vaut aussi pour
  les comptes ; l'erreur 500 de l'auto-suppression disparaît.

Négatives :
- si les deux superutilisateurs sont absents, personne ne crée ni ne
  désactive un compte : il faut nommer le suppléant avant D-7 ;
- un superutilisateur peut tout, y compris dater une saisie (H58) ou couper
  un déclencheur : la confiance repose sur deux personnes ;
- un compte créé par erreur reste à vie, désactivé, et garde son
  identifiant ;
- une demande d'effacement d'un ancien employé ne pourra pas être
  satisfaite dans le journal ;
- le limiteur d'essais peut bloquer un moment un employé qui se trompe.

## Contre-argument conservé

B laisserait un administrateur de tous les jours créer les comptes sans
avoir tous les pouvoirs. Il n'a pas gagné parce que l'admin de Django
donne, avec `change_utilisateur`, la case « superutilisateur » et toute la
liste des droits : les cacher sûrement demande du code et des tests dans
la zone la plus sensible, pour une trentaine de comptes gérés rarement.

## Conditions de reconsidération

- Les comptes à gérer dépassent nettement H19, ou changent chaque semaine.
- Un écran de gestion des comptes est demandé (H38 infirmée).
- Une obligation légale d'effacer les données d'un ancien employé.
- Le limiteur bloque des employés au point de gêner le travail (pilote D-8).
