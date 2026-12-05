# Journal

Historique daté du projet. On y ajoute à la fin, on ne le réécrit pas, et
on ne le recharge pas en entier : l'état courant est dans `en-cours.md`.

## 2026-11-23 — nuit déléguée à l'orchestrateur (vagues 3 à 5, test de bout en bout)

Méthode :
- délégation du porteur : fusion, envoi et ménage sans redemander après
  relecture neuve, corrections et essai de fusion vert ; plans en cinq lignes
  validés par l'orchestrateur s'ils suivent leur ligne, le schéma et les
  ADR ; commits autorisés ; test global en « scénario complet » ;
- l'application refuse de lancer une session enfant sans un message du
  porteur : depuis la vague 3, chaque tâche a été faite par un sous-agent de
  l'orchestrateur, dans son worktree et sa base (`bayala_stock_<id>`) ; plan
  validé avant le code, `verifier` vert, commit par l'orchestrateur,
  relecture neuve par un autre agent, corrections, essai de fusion (arbre
  identique à la vraie fusion), fusion, `verifier` sur `main`, envoi, CI ;
- une seule migration en vol par application : les droits de M-5 et M-10
  ont été déclarés par `stock/0003` de M-4 (T79).

Fusions dans `main` (toutes vertes en CI) :

| Tâche | Fusion | CI |
|---|---|---|
| S-3 sites autorisés et filtre central | cb57749 | actions/runs/45104092988 |
| M-2 opérations, mouvements, soldes | 8316eb0 | actions/runs/45105436168 |
| S-5 connexion, droits par geste, groupes | c4fa3a8 | actions/runs/45108839294 |
| S-4 journal d'audit | 1e8e96f | actions/runs/45109836347 |
| M-3 service unique des opérations | cb3f680 | actions/runs/45110279704 |
| M-4 entrées et corrections | d790291 | actions/runs/45113447179 |
| M-6 commandes | 6d4d598 | actions/runs/45115576677 |
| M-5 stock initial | 8f884cb | actions/runs/45116984419 |
| M-11 requêtes de stock, fiche article | 60cd692 | actions/runs/45117790284 |
| M-10 transferts | a4c335b | actions/runs/45120221266 |
| M-7 livraisons | a65f7bd | actions/runs/45121751494 |
| test de bout en bout (sans M-8, M-9) | 22c827d | actions/runs/45125237754 |
| M-8 annulation du non-livré | e5c71b6 | actions/runs/45128346773 |
| M-9 retours et reprises pour erreur | 0e49c32 | actions/runs/45179597174 |
| test de bout en bout complet | 5a0ea4f | actions/runs/45225364170 |

Liens complets : `https://github.com/tijjanismk/bayala-stock/<CI>`.

Ce que chaque tâche a livré :
- S-3 : `comptes.SiteAutorise` (lien inverse `rattachements`), droits
  `acces_tous_sites` et `voir_stock_tous_sites`, `comptes/perimetre.py`,
  403 « Ce site ne vous est pas autorisé. ».
- M-2 : application `stock` (Operation, Mouvement, Solde) ; la base refuse
  UPDATE et DELETE, tient le solde hors transit (T53), fige l'unité,
  refuse l'archivage avec solde ou transit (T54), verrouille article et site
  à chaque mouvement (T56) ; `verifier_soldes` après chaque test (T55).
- S-5 : `POST /api/connexion`, `POST /api/deconnexion`, `GET /api/moi` ;
  même 401 pour un mauvais identifiant, un mauvais mot de passe ou un compte
  inactif ; toute route exige la session sauf `sante`, `moi` et
  `connexion` (T67) ; `initialiser_groupes` ajoute sans retirer (T65).
- S-4 : `audit.JournalAudit` en insertion seule, rempli par
  `audit_journaliser()` (ADR 0005) ; ni mot de passe ni ligne pour une
  connexion ; middleware de l'auteur, vidé même en erreur.
- M-3 : `stock/services.py`, `enregistrer_operation` ; sites et articles en
  FOR SHARE, soldes créés puis verrouillés, triés ; dates passées par
  `metier/` ; refus ligne par ligne ; rejeu de la clé (ADR 0007) ; droits
  `antidater` et `antidater_long` (`stock/0002`).
- M-4 : `saisir_entree`, `corriger_stock` ; `stock/gestes.py` ; caractère nul
  et texte non encodable refusés par le service.
- M-6 : application `commandes` ; commande figée (ADR 0008) ; création et
  premières lignes hors du journal (T80) ; client avec commande non soldée
  non archivable (T83) ; `verrouiller_commande`.
- M-5 : `importer_stock_initial` ; verrou exclusif du site ; refus si le
  site a déjà une opération à lui (T92) ; fichier vide refusé (H53).
- M-11 : `stock/requetes.py` (stock à une date, stock présent par `Solde`,
  stock total, transit, fiche article) ; `generer_volume` reproductible.
- M-10 : Transfert et Reception (`stock/0004`) ; envoi, réception, retour à
  l'expéditeur (H33), écart avec motif (H37) ; transit réservé à l'envoi et
  à la réception ; l'origine lit sa réception (ADR 0009).
- M-7 : Livraison (`commandes/0002`) ; geste `livrer` ; `soldee_le` = date
  réelle la plus tardive (T101) ; magasin avec commande non soldée non
  archivable (H55).
- M-8 : Annulation (`commandes/0003`), cause tenue par la base ;
  `annuler_non_livre` avec `toute_la_commande=True` explicite ;
  `verifier_soldes` contrôle livraisons et annulations.
- M-9 : Retour (`commandes/0004`), rattaché à une livraison, remis en
  stock du magasin qui a livré (H32) ; cause `client` (le reste ne bouge
  pas) ou `erreur_saisie` (la reprise rouvre le reste et la commande
  soldée, H42) ; reprise refusée pour un client archivé (H57) ;
  `verifier_soldes` contrôle les retours.
- Test de bout en bout (`backend/tests/test_bout_en_bout.py`, 18 tests) :
  scénario complet du porteur par les vrais gestes (deux magasins et un
  dépôt ; stocks initiaux, entrée, commande, livraisons partielles,
  annulation du non-livré, retour client, reprise pour erreur et
  relivraison, transferts dont un avec écart, correction) ; stock à quatre
  dates calculé à la main, total avec le transit, fiches (auteurs, motifs,
  périmètre de l'ADR 0009), droits et périmètre, « rien d'écrit » après
  chaque refus ; relu deux fois en conversation neuve ; aucun bogue trouvé.

Mesure de M-11 (portable i5-10210U, 12 Go, SSD, PostgreSQL 18 local,
200 128 mouvements générés) : fiche d'un site, couple le plus chargé, 35 à
52 ms (index `stock_mvt_site_art_date`) ; fiche tous sites sur tout
l'historique, 292 à 386 ms (index de clé étrangère) ; transit 26 ms ; stock à
date de tous les sites 100 ms.

Consignes de la nuit devenues sans objet (tâche faite) :
- M-6 : dépendre de `audit/0001`, garder les masques de
  `audit_journaliser()`, ajouter ses tables au test des déclencheurs ; fait.
- M-5 : verrou exclusif du site, `lire_quantite_ou_zero` ; fait.
- M-7 à M-9 : `verrouiller_commande`, reste aux trois endroits,
  `figer_et_solder`, client verrouillé par la reprise ; fait.
- M-10 : transit jamais négatif, `verifier_soldes` du transit, archivage du
  transit sortant ; fait.
- Pièges rencontrés : ordre d'un `set` de modèles selon les clés primaires
  (tirage non reproductible, M-11) ; diff d'essai de fusion tiré de
  `main..<branche>` après l'avance de `main` ; T92 d'abord trop large
  (transit entrant), ramené à la lettre de H34 ; lignes en CRLF écrites par
  des scripts Windows et par `makemigrations`.

Nettoyage laissé au porteur (rien n'a été archivé ni supprimé sans lui) :
- sessions à archiver : S-3 (`local_a170a971…`) et M-2 (`local_ad037ce8…`),
  lancées par la session parente ; les tâches suivantes ont été faites par
  des sous-agents, sans session ;
- dossiers de worktrees vides, encore verrouillés par leur session, déjà
  retirés de git : `.claude/worktrees/` `m1-metier-base-5f9098`,
  `s2-referentiels-24d83e`, `s3-sites-autorises-dc865f`,
  `m2-operations-8e229f` ;
- bases des tâches, à supprimer : `bayala_stock_s2`, `_m1`, `_s3`, `_m2`,
  `_s4`, `_s5`, `_m3`, `_m4`, `_m5`, `_m6`, `_m7`, `_m8`, `_m9`, `_m10`,
  `_m11` (200 000 mouvements générés), `_global` ; la base d'essai de
  l'orchestrateur, `bayala_stock_essai`, est supprimée par lui.

## 2026-11-23 — séance de décisions du porteur

Séance sur `decisions-a-prendre.md` (38 points, dont 26 en place dans le
code). Pour chaque point : la réponse du porteur entre guillemets, ce qui
change, où c'est écrit, la tâche qui le fera. Aucun code changé en séance.

Décisions de la session précédente, sorties de `en-cours.md` : S-3 (T48 à
T52) ; M-2 (T53 à T56, pas d'ADR 0011) ; nuit déléguée à l'orchestrateur ;
découpe du contexte en journal, consignes et décisions à prendre (« Oui,
applique-le »).

Comptes et droits :
- T50, T62, supprimer un compte : « Désactiver, jamais supprimer ». Aucun
  compte ne se supprime, on le désactive ; l'admin perd le bouton Supprimer
  des comptes ; `SiteAutorise.utilisateur` passe en PROTECT ; l'erreur 500
  d'un compte qui se supprime lui-même disparaît. ADR 0010, tâche S-7.
- Rôle de l'administrateur : « Superutilisateurs seuls ». Comptes, groupes
  et droits se gèrent par un ou deux superutilisateurs ; l'admin refuse
  cette gestion à tout autre compte, même avec `change_utilisateur`.
  ADR 0010, tâche S-7.
- Groupe Administrateur : « Retirer le groupe ». L'administrateur est un
  superutilisateur ; `initialiser_groupes` ne crée plus que Gestionnaire de
  magasin, Gestionnaire de dépôt et Chef. ADR 0010, tâche S-7.
- Admin du stock hors périmètre : « Superutilisateurs seuls ». L'admin du
  stock refuse tout autre compte, même avec le droit « voir ». ADR 0010,
  tâche M-12.
- Durée de session et essais de connexion : « Une journée + limiteur ».
  Session d'une journée ; après quelques échecs sur un identifiant, la
  connexion est bloquée un moment, sans dépendance ; une table de cache, si
  le compteur en demande une, est soumise au porteur. ADR 0010, tâche S-7,
  avant D-7.
- Identifiant sensible à la casse : « Insensible partout ». La connexion
  ignore la casse ; la base refuse deux identifiants qui ne diffèrent que
  par elle (index unique). ADR 0010, tâche S-7.
- T67, compte désactivé : « Garder le même message ». T67 validé.
- T69, forme de `/api/moi` : « Garder sans statut ». T69 validé ; pas de
  lien vers l'admin dans le menu.
- T64, changement de mot de passe : « L'écrire, sans l'empreinte ». Le
  journal note qui a changé le mot de passe de qui, jamais le hachage ; le
  rehachage de la connexion n'écrit rien. T64 refusé, tâche S-8.
- Nom et e-mail des employés gardés pour toujours dans le journal :
  « Accepter et l'écrire ». ADR 0010 ; guide de l'administrateur (D-6).
- Journal, suivre `auth_permission` : « Oui, la suivre ». Un déclencheur
  d'audit de plus. Tâche S-8.
- T79, droits déclarés d'avance par M-4 : « Clore, sans objet ».

Stock :
- Date de saisie forcée (M-2) : « oui sauf pour le superutilisateur »,
  précisé en « Superutilisateur de l'application ». Un déclencheur impose
  `now()` à la date de saisie des opérations et des commandes, sauf si
  l'auteur est superutilisateur ; le service accepte alors une date de
  saisie venue de lui. Usage : « Service seul, sans écran » (reprise,
  réparation par commande) ; aucune route ni écran. H58, tâches M-12, M-13.
- Date réelle d'un mouvement (M-2) : « Oui, refuser en base ». Un
  déclencheur refuse un mouvement dont la date réelle diffère de celle de
  son opération (lettre de l'ADR 0003). Tâche M-12.
- H34, T92, stock initial et première opération d'un site : « Ordre strict,
  liste du jour J ». Toute opération du site bloque son stock initial ; la
  liste de contrôle de I-4 et D-7 impose d'importer chaque site avant son
  ouverture. T92 validé, sans code ; critère ajouté à I-4.
- T72, rejeu avant le contrôle du site : « Garder ». T72 validé.
- Date réelle par défaut autour de minuit : « Heure du serveur par défaut ».
  La date réelle est facultative dans les routes d'écriture ; sans elle, le
  serveur prend son heure ; l'écran ne montre le champ date qu'avec le droit
  antidater. Consigne API ; critères de A-2, A-3, A-4.
- H50, référence d'une entrée : « Facultative ». H50 confirmée.
- T77, refus « sans le droit » : « 403 ». Consigne API ; A-1 à A-4.
- H53, stock initial vide ou tout à zéro : « Refuser ». H53 confirmée.
- M-5, même fichier de stock initial sur deux sites : « Refuser ». H61,
  tâche M-12.
- I-3, case de quantité vide : « Vide = zéro, comptée à part ». H61 ;
  critère de I-3.
- M-11, fiche tous sites au-delà de 200 ms : « Trois mois par défaut ».
  Critères de A-2 et E-8, mesurés en D-5.

Commandes :
- Annulation faite par erreur : « Annuler réservé au chef (avis) ».
  `commandes.annuler_non_livre` sort de la proposition du groupe
  Gestionnaire de magasin ; une annulation reste définitive ; une quantité
  annulée en trop se ressaisit dans une nouvelle commande. H59, tâche S-7.
- H51, commande saisie par erreur : « Garder, le chef annule ». H51
  confirmée ; avec H59, le chef la solde, cause « erreur ».
- DELETE d'une commande non figée : « Refuser en base ». Le déclencheur
  refuse le DELETE de toute commande ; retirer une ligne avant la première
  livraison reste permis. Tâche M-13.
- H55, magasin avec une commande non soldée : « Confirmer ». H55 confirmée.
- T104, livraison quand une ligne manque : « Refus entier, proposé au
  chef ». Le message et `annulation_possible` ne vont qu'à qui a le droit
  d'annuler. T104 validé et complété ; tâche M-13, consigne A-3.
- H56, annulation « rupture » sans manque constaté : « Confirmer ». H56
  confirmée.
- H57, retours et référentiels archivés : « Confirmer ». H57 confirmée.
- Geste sur un site archivé (un retour y recevait un 403 trompeur) :
  « Message lisible partout ». Sur un site archivé que la personne peut
  lire, tout geste dit « Ce site est archivé : il ne reçoit plus
  d'écriture. » ; hors périmètre, le 403 habituel reste. Tâche S-7.
- T117, date du re-solde avant la reprise : « Garder ». T117 confirmé.

Transferts :
- Retour à l'expéditeur avec un écart : « Écart avec corriger_stock ». Sans
  écart, `recevoir_transfert` suffit ; avec un écart, il faut aussi
  `corriger_stock` ; le motif est toujours obligatoire pour un retour à
  l'expéditeur (T95 complété). H60, tâche M-12.
- T95, chaque article de l'envoi saisi à la réception : « Confirmer ». T95
  validé, complété par H60.

API, écrans, déploiement :
- Niveau d'accessibilité : « Au début d'E-1 ». Reporté à E-1, qui commence
  par ce choix (skill `lisibilite`).
- Découpage de E-1 et I-1 : « Couper E-1, I-1 au plan ». E-1 devient E-1
  (coque, thème, accessibilité) et E-1b (connexion, menu) ; I-1 se
  redécoupe à son plan s'il déborde (règle 3).
- Docker en production : « Reporter à D-1 ». D-1 décide avec le serveur.
- Client IA du MCP (H41) : « Reporter après la V1 ». A-9 et D-10.

Tâches nées de la séance (`taches.md`) : S-7 (comptes et administration),
S-8 (journal : mot de passe, liste des droits), S-9 (connexion : casse,
session, essais), M-12 (stock), M-13 (commandes) ; critères ajoutés à A-2,
A-3, A-4, E-8, I-3, I-4 et D-6 ; E-1 coupée en E-1 et E-1b. ADR 0010
(comptes et administration) proposé, puis accepté par le porteur le
2026-11-23 : « J'accepte l'ADR ».

## 2026-11-24 et 2026-11-25 — contexte, tests accélérés, fusion

- Plan de contexte (porteur : « Oui, applique-le ») : `en-cours.md` ramené de 3 710 à
  440 tokens ; `CLAUDE.md` en 59 lignes ; index `docs/adr/README.md` ; choix T validés
  dans `docs/choix-techniques.md` (162 lignes T et H identiques avant et après) ;
  `.contexte-budgets` et `scripts/mesurer_contexte.py`, première étape de `verifier`
  (limite en lignes et en caractères par ligne). Fusion d5e40bc, CI verte.
- Suite de tests accélérée (porteur : « Oui, accepte et applique » pour pytest-xdist) :
  hachage MD5 limité aux tests, scénario de bout en bout construit une fois par module,
  générateur de volume allégé, `-n auto --dist loadfile`. 824 tests en 324 s, puis
  826 en 47 s ; `verifier` 5 min 24 puis 1 min 22 ; CI 3 min 50 puis 1 min 38.
- Collision : la séance de décisions et la suite accélérée avaient toutes deux un ADR
  0010 ; celui des tests est devenu l'ADR 0011 (fichier, titre, index, commentaires).
- Relecture neuve de la suite accélérée : fusionnable après deux corrections, faites.
  Un test repasse par le vrai Argon2 (avant, un Argon2 cassé passait inaperçu) ; tâche
  S-10 au plan (juger un blocage par `pg_stat_activity` au lieu de 0,5 s). Fusion
  9974ea5 avec la séance de décisions, CI verte.
- Passation : sur `main`, en local, `verifier` donne 825 tests sur 826 ; le test de
  concurrence `…ne_s_attendent_pas` échoue sous charge et passe seul (3 sur 3), cas
  annoncé par la relecture : S-10 passe en tête. Une exécution a saturé PostgreSQL
  (100 connexions), non reproduite (pic à 10).
- Ménage : sessions finies archivées (phases 2 et 3, S-1, S-2, M-1, S-3, M-2,
  orchestration de nuit, séance de décisions, tests accélérés) ; bases des tâches
  supprimées ; il ne reste que `main` et la base `bayala_stock`.

## 2026-11-25 — S-10 : un fil est bloqué quand PostgreSQL le dit

- Plan accepté (porteur : « Oui, vas-y ») avec T125 à T127, écrits tout de suite dans
  `choix-techniques.md` comme validés (le plan disait `hypotheses.md`).
- Essai préalable : dans une transaction, `pg_stat_activity` garde la liste des
  connexions et leur état du premier coup d'œil ; d'où `pg_stat_clear_snapshot()`.
- `backend/tests/fils.py` : `Fil`, `EnTransaction` (ex-`EnAttente` de `test_stock.py`,
  `bloquee()` devenu `bloque()`), `connexion()` déplacée ; huit copies retirées (275
  lignes) ; `test_fils.py`, 8 tests (fil lent de 1 s non pris pour bloqué, verrou
  consultatif vu, délai dépassé, contrôle du code des tests).
- Vérifié : suite complète `-n 2` 834 tests en 1 min 55 (pic 5 connexions), `-n auto`
  834 en 1 min 13 (pic 12) ; `verifier` vert, dont une fois sous la charge d'une autre
  suite de concurrence sur une base à part.
- Incident : deux pytest à 8 processus en même temps, d'abord sur les mêmes bases de
  test (4 erreurs de mise en place, texte non gardé), puis sur une base à part
  (« remaining connection slots are reserved… ») ; base `test_bayala_stock_s10_gw4`
  laissée, supprimée.
- Relevé des verrous attendus (greffon pytest jetable, hors dépôt) : 36 des 37 attentes ;
  29 nomment la table de la ligne (commande, client, article, site, transfert), comme
  le disent les commentaires ; 7 n'en nomment aucune. L'outil vérifie « un verrou »,
  pas lequel : tâche S-11 (porteur : « Oui, ajoute-la »).
- Décision du porteur : S-6 ignorée, « on fait avec la version qu'on a » (Django 6.1).
- Dernier `verifier` en 11 min (pytest 81 s) au lieu de 2 à 5 ; étape non identifiée.
- Passation, 2026-11-26 à 00 h 03 : `verifier` rouge, 8 échecs et 33 erreurs, tous dans
  `test_transferts.py` (« Dater un jour précédent demande le droit « antidater » ») : les
  aides `stocker` et `envoyer` datent à maintenant − 10 et − 5 min, la veille avant
  00 h 10 à Bamako. Défaut d'avant S-10 ; le fichier repasse (52 tests) après 00 h 10.
- `verifier` relancé à 00 h 10 : « Tout est vert », 834 tests, 2 min 15 en tout ; les
  11 min de la veille ne se reproduisent pas.

## 2026-11-26 — S-7, S-8, S-11 en sessions enfants, fusionnées

- S-10 fusionnée dans `main` (378f817) et poussée, CI verte, sans revue vierge (porteur).
- Trois sessions enfants parties de cc5ceef, chacune avec son worktree, sa base et sa
  plage de T ; plans validés par le parent sur délégation du porteur (« repond a leur
  question ») : `gerer_sites` dans aucun groupe (T131), `mot_de_passe_modifie` (T135),
  `bloque(ligne=…)` ou `bloque(insertion=…)` (T142).
- S-7 (228bff0) : comptes jamais supprimés, admin des comptes et des groupes aux
  superutilisateurs, identifiant sans la casse, trois groupes, `SiteArchive`. 847 tests.
- S-8 (7ef1e77) : changement de mot de passe et `auth_permission` au journal. 839 tests ;
  la session mesure la suite à 96 s avant, 111 s après (droits réécrits à chaque vidage).
- S-11 (7a609ce) : chaque attente déclare sa table ; 30 attentes sur une ligne, 7 pendant
  une insertion ; « même clé » sur un même site attend la création du solde. 845 tests.
- Relu par le parent : les trois diffs ; `verifier` relancé dans chaque worktree. Celui de
  S-11 a d'abord saturé PostgreSQL alors qu'il tournait seul ; relancé : vert, pic à 12.
- Branches renommées `tache/s7-comptes`, `tache/s8-journal`, `tache/s11-quel-verrou`,
  fusionnées dans cet ordre : S-11, S-8, S-7. Conflits de documents seulement
  (`choix-techniques.md`, lignes S-7 et S-8 de `taches.md`).
- Session « maquettes » lancée (Fable 5.2, effort élevé) : bleu en couleur principale,
  règles d'interface à fixer avec le porteur ; T149 à T155.
- `verifier` sur l'ensemble fusionné : « Tout est vert », 863 tests en 59 s (834 + 13 de
  S-7, 5 de S-8, 11 de S-11).
- S-9 (00dbd26, session enfant, branche renommée `tache/s9-connexion`) : session de 24 h
  non glissantes ; 5 échecs en 15 minutes bloquent 15 minutes (429), API et `/admin` ;
  table `comptes.EchecConnexion` et ADR 0012 décidés par le porteur (« Table + ADR
  0012 ») ; empreinte HMAC de l'identifiant, jamais le texte tapé. 888 tests dans son
  worktree, relu et vérifié par le parent. T156, T161, T162 à valider ; non testé : deux
  échecs simultanés. Consigne D-6 ajoutée (blocage et déblocage à la main).
- Ménage : sessions S-7, S-8, S-11 archivées, leurs worktrees retirés, branches fusionnées
  supprimées (S-10 aussi sur GitHub), bases `bayala_stock_s7`, `_s8`, `_s11` supprimées.
- Maquettes (E-0) : commitées par leur session dans `claude/maquettes-ecrans-355f81`
  (982c4f1), non poussées, non fusionnées ; T153 à T155 attendent le porteur.
- `verifier` sur `main` avec S-9 fusionnée : « Tout est vert », 888 tests en 55 s.
- CI verte sur `main` avec S-9 (4aadba4, 1 min 40). Ménage de S-9 : session archivée,
  worktree retiré, branche `tache/s9-connexion` et base `bayala_stock_s9` supprimées.
- T156, T161 et T162 validés par le porteur (« valide T156, T161 et T162 ») : passés de
  `hypotheses.md` à `choix-techniques.md`.

## 2026-11-26 — partie API, vague 1 : M-12, M-13, A-1

- Le porteur demande d'orchestrer la partie API et choisit de lancer A-1 avec M-12 et
  M-13 (le plan écrit A-1 après) : trois sessions enfants depuis 61a3562, chacune avec
  son worktree, sa base et sa plage de T. Plans validés par le porteur dans chaque session.
- M-12 (b6d5b60) : `stock/0005`, date de saisie posée par la base sauf superutilisateur
  actif, mouvement à la date réelle de son opération, empreinte unique d'un stock
  initial, retour à l'expéditeur avec motif, admin du stock aux superutilisateurs.
  917 tests dans son worktree. Non vérifié : deux imports simultanés du même fichier.
- M-13 (0aa2215) : `commandes/0005`, date de saisie posée par la base, aucune commande
  ne s'efface, annulation proposée à qui a le droit seulement. 905 tests.
- A-1 (54076ce) : portes (`comptes/portes.py`), balayage (`tests/balayage.py`), erreurs
  (`config/erreurs.py`), pagination, routes des articles, clients et sites. 924 tests.
  Signalé pour A-2 : l'ADR 0007 veut 400 pour une clé absente, un `RefusMetier` donne 422.
- Relu par le parent : portes, traduction des erreurs, les deux migrations. Branches
  renommées `tache/a1-referentiels`, `tache/m12-stock`, `tache/m13-commandes`, fusionnées
  dans cet ordre ; conflits de documents seulement.
- À la fusion (ff4e278) : une seule `controler_date_saisie`, celle de `metier/dates`
  (T164 ; T172 le prévoyait) ; les commandes refusent donc aussi une date de saisie
  antérieure à la date réelle. Le déclencheur des commandes exige un superutilisateur
  actif, comme celui du stock (T163) ; `commandes/0005` retouchée avant toute base partagée.
- `verifier` sur l'ensemble : « Tout est vert », 966 tests en 59 s.
- Maquettes (E-0) : la session les dit faites (7a4fa6e), clôture non commitée, non fusionnées.

## 2026-11-26 — passation de l'orchestration (conversation trop longue)

- CI verte sur `main` avec la vague 1 (80bb85c, 1 min 48).
- Vague 2 lancée depuis 80bb85c : A-2 (routes du stock, T184 à T190) et A-3 (routes des
  commandes, T191 à T197), plans validés par le porteur dans chaque session. Contrat fixé
  par le parent : A-2 possède `config/idempotence.py` (`lire_cle(request)`, en-tête
  `Idempotency-Key`, 400 si absente ou mal formée, ADR 0007) ; A-3 en a une copie au même
  contrat, à écarter à la fusion.
- Les deux sont commitées dans leurs branches (A-2 : f89d65e, 9 fichiers ; A-3 : db6b82d,
  13 fichiers), non poussées, non relues par le parent, non fusionnées. Fichiers communs
  aux deux : `config/api.py`, `config/idempotence.py`, `tests/balayage.py`, les types
  générés, `choix-techniques.md`, `taches.md`. A-3 touche aussi `commandes/services.py`,
  `config/erreurs.py` et `tests/test_api_balayage.py`.
- À trancher par le porteur : T195 (A-3 : la même clé rejouée rend 201 et le même corps ;
  une création rend le détail présent de la commande, écart à la lettre de l'ADR 0007) et
  T196 (A-3 : lire les commandes demande la session et le périmètre, sans droit).
- Mesure du contexte : tout dans les limites (~34 000 tokens) ; `CONTEXT.md` 120/120,
  `en-cours.md` 20/20. `schema-donnees.md` (601 lignes) et `taches.md` ne sont pas mesurés.
- Préférence du porteur : maquettes sur Fable 5.2, tâches E sur Opus 5.5.
- Pièges sortis de `en-cours.md` faute de place, toujours vrais : 5 échecs de connexion
  sur un identifiant en 15 minutes donnent 429 pendant 15 minutes, aussi dans un test
  (ADR 0012) ; `comptes/0003` échoue si deux identifiants ne diffèrent que par la casse ;
  un groupe Administrateur existant se retire à la main ; `pg_stat_activity` est figé dans
  une transaction (`pg_stat_clear_snapshot()`) ; un retour à l'expéditeur exige un motif ;
  un fichier de stock initial ne sert qu'à un site.
- Hypothèses à confirmer (`docs/hypotheses.md`) : H1 à H31 sauf H6 et H14 ; T65, T66, T68,
  T71, T74, T78, T81, T84 à T87, T89, T120 ; détails de T166, T177, T182.
- Non fait : ménage de la vague 1 (sessions M-12, M-13, A-1 ; branches `tache/m12-stock`,
  `tache/m13-commandes`, `tache/a1-referentiels` ; bases `bayala_stock_m12`, `_m13`, `_a1`).

## 2026-11-26 — partie API, vague 2 fusionnée : A-2 et A-3

- Le porteur poursuit l'orchestration dans la même conversation (« les restes des taches
  A »). Deux sous-agents relisent A-2 et A-3 en lecture seule avant fusion : « fusionnable
  avec réserves » pour les deux, aucun bloquant. Compte rendu :
  `docs/revues/2026-11-26-api-a2-a3.md`.
- Branches renommées `tache/a2-stock` (f89d65e) et `tache/a3-commandes` (db6b82d),
  fusionnées dans cet ordre. Conflits réglés en gardant les deux côtés ; le
  `config/idempotence.py` de A-2 est gardé ; types régénérés par `npm run api`.
- Corrigé à la fusion (034389b), sur deux défauts que le parent a reproduits ou relus :
  l'horloge lue deux fois par écriture (`config/horloge.dater()`), et une date réelle
  hors du calendrier qui aurait répondu 500 (`metier.dates.jour_a_bamako`).
- `verifier` sur l'ensemble : « Tout est vert », 1017 tests en 48 s.
- Vague 3 lancée depuis ce `main` : A-4 (retours et transferts) et A-5 (export Excel et
  rapports des mouvements).

## 2026-11-26 — partie API, vague 3 fusionnée : A-4 et A-5

- A-4 et A-5 lancées par le porteur depuis 9bb85d7 (cartes), plans validés par lui dans
  chaque session. Le porteur ouvre les fichiers de A-5 dans Excel : pas de réparation,
  « =SOMME(A1:A9) » reste du texte. Il décide « Dates en microsecondes » (T204).
- Deux sous-agents relisent les worktrees avant commit : « fusionnable avec réserves »,
  aucun bloquant. Compte rendu : `docs/revues/2026-11-26-api-a4-a5.md`. Le porteur
  fait corriger les petits défauts d'abord (« Oui, corrige d'abord ») : les deux sessions
  corrigent, `verifier` relancé par le parent dans chaque worktree (1089 et 1083 tests).
- Commités par le parent, branches renommées `tache/a4-retours-transferts` (5005c89) et
  `tache/a5-rapports` (0137657), fusionnées dans cet ordre ; conflits réglés en gardant
  les deux côtés ; `uv sync` (openpyxl 3.1.5) et types régénérés.
- `verifier` sur l'ensemble : « Tout est vert », 1155 tests en 81 s.
- Reste ouvert : rejeu avant le contrôle du site (A-4 répond des deux façons) ; consigne
  des écrans sur les dates à la microseconde ; T198, T199, T201, T209 à valider ;
  `essais-excel-a5/` encore dans le worktree de A-5 (fichier ouvert dans Excel).
- Serveur de développement lancé à la demande du porteur (ports 8000 et 5173).

## 2026-11-26 — partie API, vague 4 : A-7 fusionnée, A-6 en attente de sa mesure

- CI verte sur `main` avec A-4 et A-5 (b71b3cd, 1 min 47).
- A-6 et A-7 lancées depuis b71b3cd ; plans et questions validés par le porteur dans
  chaque session (données personnelles : téléphone des clients, contenu du journal).
- A-7 commitée par sa session (4aa9ea8), relue par un sous-agent : « fusionnable avec
  réserves », aucun bloquant, aucune fuite de mot de passe ni de périmètre. Compte
  rendu : `docs/revues/2026-11-26-api-a7.md`. `verifier` relancé par le parent dans le
  worktree : 1194 tests. Branche renommée `tache/a7-rapports-audit`, fusionnée (c98342d)
  sans conflit ; le contenu fusionné est exactement celui qui a été vérifié.
- À trancher par le porteur : filtrage du journal par liste d'interdits (une seule clé,
  `password`) ; la clé d'idempotence d'une commande sort dans le journal ; T223.
- A-6 : trois rapports écrits, 28 tests verts selon la session ; la mesure du rapport
  client attend une base de volume (environ 2 h de génération). Le défaut U+FFFE du
  mécanisme d'export lui est confié.

## 2026-11-26 — ménage de l'API, maquettes fusionnées

- CI verte sur `main` avec A-7 (bae046b, 1 min 56). T209 validé par le porteur dans la
  session A-5, reporté dans `main`.
- Ménage (porteur : « Ménage des sessions finies ») : sessions M-12, M-13, A-1 à A-5 et
  A-7 archivées, leurs huit worktrees retirés, leurs huit branches `tache/*` supprimées
  (toutes dans `origin/main`), leurs huit bases `bayala_stock_*` supprimées. Restent les
  worktrees et bases de A-6 (`bayala_stock_a6`, `_a6_mesure`) et des maquettes (`_e0`).
- Maquettes (porteur : « Fusionner les maquettes ») : clôture d'E-0 commitée par le parent
  dans le worktree (ff00640), branche renommée `tache/e0-maquettes`, fusionnée. Conflits
  de documents seulement ; `CONTEXT.md` reste à 120 lignes. Pages ouvertes dans le
  navigateur après fusion (sommaire, accueil) : servies, sans erreur de console.
- Un premier `verifier` a échoué : 908 erreurs, toutes « remaining connection slots are
  reserved », pendant que A-6 lançait le sien. Relancé une fois les tests de A-6 finis :
  « Tout est vert », 1194 tests, aucun refus de connexion.
- A-6 : base de volume encore en génération à 23 h ; le porteur lui fait demander où elle
  en est.

## 2026-11-26 — passation avant d'effacer la conversation du parent

- CI verte sur `main` avec les maquettes et le ménage (f36b16d, 1 min 39).
- A-6 : finie selon sa session (1187 tests, mesure sur une base partielle de 122 411
  mouvements : JSON 399 à 743 ms, Excel 1,3 à 1,8 s). `verifier` relancé par le parent
  dans le worktree : vert, 1187 tests. Relue par un sous-agent : « fusionnable avec
  réserves », aucun bloquant, pas de téléphone ni de fuite de périmètre
  (`docs/revues/2026-11-26-api-a6.md`). Le porteur fait corriger d'abord (« Oui, corrige
  d'abord ») : corrections envoyées à la session, non revenues à la passation.
- E-1 lancée par le porteur (carte), sur Opus 5.5. Son worktree est parti de bae046b,
  trois commits avant les maquettes : la carte avait été ouverte avant l'envoi de `main`.
  La session s'en est aperçue et s'est arrêtée ; le parent lui a fait avancer sa branche
  jusqu'à f36b16d. Plan accepté par le porteur (« Oui, tout ») ; ADR 0013 réservé par le
  parent pour radix-ui et class-variance-authority.
- Le porteur demande un login : la base `bayala_stock` n'a ni compte ni groupe. Le parent
  ne choisit pas de mot de passe : `createsuperuser` et `initialiser_groupes` lui sont
  donnés. Pas d'écran de connexion avant E-1b ; l'admin répond sur `/admin/`.
- Récapitulatif donné au porteur : S et M faits (S-6 mise de côté), A-1 à A-5 et A-7
  dans `main`, A-6 en corrections, E-0 fait, E-1 en cours, I et D à faire.
- Hypothèses à confirmer (`docs/hypotheses.md`) : H1 à H31 sauf H6 et H14 ; T65, T66, T68,
  T71, T74, T78, T81, T84 à T87, T89, T120 ; détails de T166, T177, T182 ; T216, T219 à
  T223 selon ce que le porteur a validé dans les sessions.

## 2026-11-27 — A-6 et E-1 dans main, écrans lancés en parallèle

- A-6 fusionnée (6998303) : six conflits avec A-7, résolus en gardant les deux côtés ;
  schéma et types régénérés, comparés à `main` : 6 routes et 13 schémas ajoutés, rien de
  perdu ni de modifié. Corrections de relecture retrouvées dans 26a24e1.
- Le premier `verifier` (lancé à 10 h 34, après une nuit de veille du poste) a rendu 107
  erreurs de mise en place sur 1232 tests ; la cause n'est pas établie. Relancé deux
  fois : vert, 1232 tests.
- E-1 commitée par sa session (022f41f), relue par un sous-agent : « fusionnable avec
  réserves » (`docs/revues/2026-11-27-ecrans-e1.md`). Le porteur : « Fusionner, corriger
  ensuite ». Fusionnée (94df294) ; `verifier` vert sur l'ensemble, 1232 et 99 tests.
- `npm ci` lancé avec le serveur de développement en marche : refus (fichier verrouillé)
  après un effacement partiel de `node_modules`. Serveur arrêté, `npm ci` rejoué, serveur
  relancé.
- PostgreSQL : les connexions d'une autre base vues par A-6 sont celles de `demlog`, un
  autre projet du poste (10 connexions constatées le 2026-11-26).
- Écrans : le porteur demande « tous les écrans », « en parallèle » ; il choisit trois
  sessions à la fois, E-2, E-6 et E-8, sur Opus 5.5.

## 2026-11-27, suite — premières branches d'écrans, relectures, A-11

- Le porteur lance les trois cartes à 10 h 53 ; E-2 (partie 1), E-6 et E-8 sont commitées
  sur leurs branches vers 11 h 15, contrôles du navigateur verts chez elles.
- E-8 et E-2 relèvent des trous dans l'API ; le porteur répond chez elles « Tâche d'API
  d'abord » et « Ajouter les deux GET » (rapporté par les sessions). Le parent numérote
  A-11 et la propose en carte ; lancée par le porteur, elle attend l'accord sur son plan.
- Corrections d'E-1 (8294121) vérifiées par le parent, fusionnées ; `verifier` vert, 1232
  et 128 tests.
- E-2, E-6, E-8 relues chacune par un sous-agent : « fusionnable avec réserves » ; les
  corrections partent vers les sessions. Constat rouvert par le parent : sur la correction,
  « Ajouter » avec « -3 » tapé retire du stock.
- Le porteur tranche la clé d'idempotence d'E-6 après une réponse non reçue : « Figer la
  saisie ».

## 2026-11-27, midi — E-2 (partie 1), E-6 et E-8 dans main

- Les trois sessions corrigent leur relecture et commitent sur l'accord du porteur (« Oui,
  qu'elles commitent ») : E-2 e7f3f70, E-8 59c1d65, E-6 7db9eb5 puis acf307d. Le parent
  relance leurs contrôles : 134, 153 et 139 tests du navigateur, `tsc` vert.
- Relu par le parent dans E-6 : le premier jet de la saisie figée laissait un 502 ou un
  504 du premier envoi sans effet ; corrigé (tout 5xx fige, un 4xx non).
- Fusion des trois (« Oui, les trois ») : 46bc391, edd1692, 4105f52. Les trois branches
  changeaient le bloc des routes d'`App.tsx` chacune à sa façon ; retenue : la liste
  `ECRANS` d'E-8.
- Premier `verifier` rouge : un test de la coque écrit par les corrections d'E-1 ouvrait
  `/stock`, devenu un vrai écran, avec un faux réseau qui rendait `{"etat":"ok"}` à toute
  route ; l'écran du stock plantait. Le faux réseau ne répond plus qu'à la sonde et rend
  un 404 au format de l'API ailleurs. Des morceaux verts séparément, rouges ensemble.
- Le test des dix lignes d'E-6 a dépassé une fois ses 5 s sous charge, puis passé trois
  fois. Au dernier `verifier`, vert (1232 et 265 tests), pytest avertit qu'il n'a pas pu
  supprimer ses bases de test (connexion refusée) : cause non établie.

## 2026-11-27, après-midi — A-11 dans main, deuxième vague des écrans

- A-11 relue par un sous-agent : « fusionnable avec réserves », aucune fuite de périmètre
  (`docs/revues/2026-11-27-api-a11.md`). Le porteur : « Corriger puis fusionner » ; fiche
  inversée : « Dédoublonner dans l'écran ». Corrections ca1150f, fusion vérifiée : 1264
  et 265 tests.
- Le porteur demande les écrans restants. Lancées : E-1b, E-3, E-7 ; E-3 est seule à
  modifier les aides de saisie d'E-6. E-9 et E-10 se suivront ; E-4 et E-5 après E-3.
- E-8 signale trois passages de tests rouges par dépassement de délai, processeur à
  100 % : la charge du poste borne le nombre de sessions qui tournent ensemble.

## 2026-11-27, soir — troisième vague, aide générique, passation avant d'effacer le parent

- Le porteur demande « les E restant » : E-1b, E-3 et E-7 lancées (Opus 5.5, effort
  moyen) ; E-9, E-10, E-4 et E-5 gardées pour après, le poste étant saturé par cinq
  sessions (E-8 a vu ses tests rouges par dépassement de délai).
- E-7 bute sur `useGeste`, typé sur une opération. Le porteur : « Oui, fais-le » ; le
  parent le rend générique sur `main` (61d01f1). Le `verifier` suivant est rouge sur
  quatre tests du navigateur, verts seuls : délais élargis (T289, b1582e3), puis vert,
  1264 et 266 tests.
- E-7 relève deux manques d'API (destinations d'un envoi hors du périmètre en lecture,
  unité des lignes). Le porteur : « Oui, à A-11 » ; la session d'A-11 reçoit A-12 et
  confirme le premier manque : un gestionnaire d'un seul site ne voit aucune destination.
- Les cinq sessions finissent leur travail. Le porteur : « Oui, qu'elles commitent ».
  E-2 (e8a2073), E-8 (5ad40a2) et E-3 (b10e3ee) commitent ; E-1b et E-7 voient leur
  `git commit` refusé par leurs permissions, l'accord venant d'une autre session : le
  porteur doit le dire chez elles.
  Il le fait : E-1b 4004efe, E-7 8cd0233. A-12 écrit l'ADR 0014 « proposé » et attend
  son acceptation.
- Clôture à 0 h 45 : un test du serveur rouge par l'heure
  (`test_le_service_refuse_une_date_de_saisie_venue_d_un_autre_compte` : « il y a une
  heure » tombe la veille, le refus d'antidater passe devant) ; le reste est vert.

## 2026-11-28, nuit — relectures, fusions, premier essai contre le vrai serveur

- Le porteur : « continue ». Cinq relectures par sous-agents (E-1b, E-2 p2, E-3, E-7,
  E-8 p2), toutes « fusionnables avec réserves » ; le parent rouvre les constats bloquants
  dans le code. Le porteur : « Oui, fusionne » pour E-1b et E-8 partie 2.
- Le test sensible à l'heure échoue de 0 h à 2 h (date réelle « il y a deux heures »), pas
  jusqu'à 1 h : le `verifier` complet attend 2 h 01 ; les étapes du navigateur sont lancées
  à la main entre-temps. A-12 corrige ce test dans son commit.
- Le porteur fait démarrer les serveurs et crée un compte. La connexion rend « La page a
  expiré » sans fin : le relais de Vite remplaçait le Host, Django refusait l'origine
  (403). Corrigé dans `vite.config.ts` (T293, a589dc9), rejoué avec un faux compte : 401.
  Les commandes données « dans `backend/` » échouaient depuis la racine : donner
  `uv run --directory backend`.
- Le porteur : « /orchestrer tous les écrans, les restes », puis « j'ai validé adr0014, on
  doit finir les écrans ce soir ». Corrections envoyées à E-2 et E-3 (plan accepté et
  « commite » écrits par le porteur chez elles : af1d028, 0ad0c6f), A-12 relue.
- Fusions, un `verifier` vert par fusion : E-1b 56851cd, E-8 p2 8983801, A-12 db1d137,
  E-2 p2 508344b, E-3 6a15ae3 (1268 tests du serveur, 358 du navigateur). Conflits dans
  `hypotheses.md` et `taches.md` seulement, résolus en gardant les deux côtés.
- E-7 reçoit un brief unique : corrections, fusion de `main`, branchement sur A-12, accords
  de `MessageEnvoi`. E-4, E-5, E-9, E-10 attendent le push de `main`, non autorisé encore.

## 2026-11-28, vers 4 h 30 — le porteur infirme H2 : la commande se sert dans les dépôts du magasin

- Pendant les dernières fusions (E-9 puis E-4 dans `main`, un `verifier` vert chacune ;
  E-10 relue, en correction ; E-5 proposée), le porteur écrit : « les articles sont dans
  les depot qui lie a un magasin (boutique) les transfert seront lie a des depots mais si
  on fait une commande on peut choisir les articles des depots du magasin seul on vend
  les fers et si on utiliser les piece comme quantite dans la plupart des cas (fers pour
  la constructions) et les portes et fenetres les isoplene les toles ».
- H2 disait : seul le magasin livre, depuis son propre stock ; un dépôt ne livre pas. Elle
  est infirmée : « on ne vend que celui du magasin » voulait dire le stock du magasin et
  de ses dépôts, pas celui des autres magasins.
- Ses quatre réponses, mot pour mot :
  - le magasin garde-t-il de la marchandise : « magasin et depot parceque c'est possible
    dans des magasin (boutique) » ;
  - quand choisit-on le dépôt : « si on choisit un article on nous propose le choix » ;
  - une ligne peut-elle sortir de plusieurs dépôts : « Oui, plusieurs dépôts » ;
  - quand le faire : « Après E-10 et E-5 ».
- Ce que cela touche, à écrire dans l'ADR 0015 avant tout code : le site d'où sort chaque
  quantité d'une ligne (une ligne, plusieurs sites), le contrôle du stock site par site à
  la livraison, les droits des postes de dépôt, les écrans de commande (E-3) et de
  livraison (E-4, E-5), les rapports. Rien n'est commencé. Marchandise : fers à béton à la
  pièce surtout, portes, fenêtres, isoplène, tôles.

## 2026-11-28, 4 h 45 — E-10 dans main, E-5 arrêtée, quatre tâches ajoutées, passation

- E-10 relue : un bloquant (la légende annonçait « du plus récent au plus ancien », le
  serveur rend l'inverse) ; corrigée chez elle (311202c), fusionnée (436de20), `verifier`
  vert : 1268 tests du serveur, 553 du navigateur.
- Seize choix validés en bloc par le porteur (« Oui, valide-les » : T293, T294, T297, T300
  à T312), passés dans `choix-techniques.md` : `hypotheses.md` dépassait ses 150 lignes.
  En résolvant le conflit suivant « en gardant tout », huit de ces lignes sont revenues :
  retirées avant le `verifier`.
- Le porteur demande ce que H2 infirmée change pour les tâches, puis : « oui ecris dit a5
  d'arrete et apres passation ». M-14, M-15, A-13 et E-12 sont écrites dans `taches.md`.
- E-5, démarrée par le porteur à 4 h 27 (« Oui, lance E-5 »), avait déjà son plan accepté
  et neuf fichiers écrits quand la consigne d'arrêt est partie : le message restait en
  file, son tour a été interrompu par le parent. Rien n'est commité chez elle.
- L'ADR 0015 n'est pas écrit : c'est M-14, à faire en conversation neuve, avec deux choix
  qui reviennent au porteur (réserver ou non la marchandise à la commande ; qui livre
  depuis un dépôt).
- Passation à 4 h 45 : « Tout est vert » sur `main`. Rien n'est poussé.

## 2026-11-29 — E-15, création sans code et choix de l'unité

- Constat en début de session : `en-cours.md` datait de la passation de 4 h 45 ; M-14 à
  A-15, E-12 à E-14 et I-1 à I-3 avaient été fusionnées depuis (dernier commit 88521b1) ;
  `taches.md` les disait encore « à fusionner » : corrigé.
- Plan d'E-15 accepté par le porteur (« Oui, lance E-15 »). Fait : article sans code à la
  création, unité dans la liste de `GET /api/unites` (liste native, l'actuelle gardée si
  archivée), transtypage retiré de l'écran des sites, code facultatif dit dans l'import.
- Premier `verifier` : format de `ImportArticles.tsx` ; deuxième : trois dépassements de
  délai de Vitest, serveurs lancés en plein passage à la demande du porteur ; seuls, les
  fichiers passent. Troisième : « Tout est vert » (1581 et 644 tests).
- Parcours à 320 px et au clavier sur le vrai serveur, compte du porteur : rien écrit en base.

## 2026-11-29 — écran de commande : demande du porteur, réponses de son client

- Demande du porteur : client, magasin et date sur une ligne ; recherche d'article dessous ;
  articles et quantités en bas ; à la saisie d'un article présent dans plusieurs sites, choisir
  le dépôt et la quantité à prendre dans chacun.
- Ses réponses : « on ajoute commande et on peut enchainer la livraison si on veut » ; commande
  sans livraison possible aussi (« Oui, les deux cas »). Avis de l'assistant : un seul geste
  serveur (commande et livraison par site dans une transaction), non encore choisi.
- Le client répète que « le magasin est différent » du dépôt. Questions posées par le porteur,
  réponses mot pour mot : marchandise rangée dans la boutique, là où on vend : « oui » ; boutique
  vide, dépôt servi : on vend quand même : « oui ». Cela confirme H2 infirmée et l'ADR 0015.
  Restent sans réponse : d'où sortent physiquement les fers d'une vente ; sens du mot « magasin ».

## 2026-11-29 — référence de la commande et modification des documents (ADR 0019, 0020)

- Question du porteur : lien entre commandes, stock et facturation. Rappel : vente et argent
  dans un autre logiciel (H3, H4). Sa réponse : « on laisse un champ comme reference
  nullable », « on ne sait pas si on va mettre n facture ou n commande de l'autre ».
- Puis : « tous les documents sont modifiable par un superutilisateur et dans le journal »,
  « on deroge cette regle pour un superutilisateur ou un droit je sais pas ». Proposé :
  « annuler et remplacer » (contre-passation + document corrigé, liés), droit dédié.
  Réponse : « Superutilisateur seul ». ADR 0019 et 0020 acceptés ; M-17 à M-20, A-17, A-18,
  E-18, E-19 écrites ; règle 7 notée « sauf ADR 0020 » dans `CLAUDE.md` et `CONTEXT.md`.
- Non dit : le cas concret qui motive la modification d'un document validé.
- Précision du porteur : « et le changement de date seul le superutilisateur ». Comprise
  ainsi : le document corrigé peut changer de date réelle, par le superutilisateur seul ;
  la saisie ordinaire garde H35. Ajoutée à l'ADR 0020, à M-18 et à E-19.

## 2026-11-29 — refonte des formulaires (E-21 à E-23)

- Demande du porteur : « pour mes formulaires élabore un bon design, celle que j'ai est très
  dégueulasse en termes d'expérience utilisateur ». Relevé fait au vrai serveur, à 320 et 1280 px :
  deux jeux de pièces, erreur générale en bas de page et répétée, barre jusqu'à 25 % de l'écran à
  320 px, rien ne dit l'obligatoire, lignes sans colonnes, « Dépôt Dépôt BAC1 ».
- Ce qui le gêne, mot pour mot : « 3 lignes pour client magasin et date, une table pour le numero
  nom de l'article nombre le choix du depot multi possible mais on faire quelque chose qui n'aucune
  pas grande place et si l'article est dans un seul depot on fait en sorte que l'autre ne s'affiche
  et notre formulaire ne bloque quand on saisit un nombre superieur a nos depots le nom de l'article
  est sensible a la casse c quoi ca » ; « fais des collones pour mes formulaire » ; noms soulignés
  des tables : « Gras, sans soulignement » ; « utiliser une ligne fine pour separer les collonnes ».
- Dépôt : « le choix du depot est fait a la commande seulement pas la livraison qui peut etre
  changer par le superutilisateur seulement » ; stock dépassé : « notre commande est la source ».
  Contredit l'ADR 0015 (A1) : nouvel ADR à écrire, puis modèle et API ; A-16, E-17, E-12 à revoir.
  Restent pour cet ADR : stock présent ou net des autres commandes ; qui change les dépôts.
- Casse : la recherche ignore les majuscules, pas les accents (« tole » ne trouve pas « Tôle ») ;
  deux articles peuvent s'appeler « fer 10 » et « Fer 10 ». Réponse : « Tâche serveur à part ».
- Admin : « l'admin nous suivre aussi on enleve le style django et on fait pour nous » : tâche à
  part, plus large qu'E-14.
- Maquettes (`docs/maquettes/formulaires/`, dessinées par un sous-agent sur Fable 5.2, demande du
  porteur) : lot 1 « Oui, lot 2 », lot 2 « Oui, code E-21 » ; règles 2, 3 et 4 de
  `docs/interface.md` changées : « Oui, les trois » ; découpage : « Oui, ce découpage » ; Entrée
  tapée avant les propositions : « Oui, dans E-21 ». E-20 était pris (ADR 0021) : E-21 à E-23.

## 2026-12-02 — magasin sans stock propre, « entrepôt », déplacement en brouillon (ADR 0023, 0024)

- Second poste (clone du jour). Le porteur rapporte son client, mot pour mot : « le choix des
  sites doit etre dans la commande on ne vend pas d'un magasin selon mon client mais je sais
  dans des magasins eloigne on n'est oblige de faire ca ou lors de la creation du magasin decder
  sil le fait ou non donc on peut creer un depot lors de la creation du magasin lu meme me parle
  de entreprot je sais pas la difference et la livraison suivra la commande ainsi que des retours
  deonc tout partir de la commande etudie ca d'abord ».
- Étude rendue : le site à la commande, la livraison et le retour qui la suivent existent déjà
  (ADR 0022, 0016). Manque : le magasin qui ne vend pas son propre stock. Cela ferme les deux
  questions restées ouvertes le 2026-11-29 (d'où sortent les fers ; sens de « magasin »).
- Réponses du porteur aux cinq questions : « un entrepot sert un magasin, magasin a toujours des
  entrepots lies, un retour revient au site au depot au magasin tu comprend deplacement en
  brouillon ainsi que la validateur du superutilisateur ou droit ». Plus tôt le même jour : « ce
  qui est transit on ne gere pas ».
- Décisions, mot pour mot : ADR 0023 : « Oui, mais afficher « Entrepôt » » (réglage par magasin,
  dépôt créé d'office, superutilisateur pour changer ; le mot affiché change, pas le code) ;
  ADR 0024 : « c'est une seule personne qui valider ca cas meme » (une validation, sans
  réception) ; qui valide : « Un droit donné au chef (Recommandé) ».
- Tâches nées : M-22, A-22, E-28 (ADR 0023) ; M-23, A-23, E-29 (ADR 0024) ; E-30 (le mot
  affiché). À relire à cause de l'ADR 0024 : A-18 (branche non fusionnée), E-19, A-21.
- Méthode demandée par le porteur : « on code avec des sessions enfant pour aller vite en opus
  5.5 eleve et tu verie leur travail et session fable pour les nterface utlisareur ».
- E-27 (modifier une commande, site par ligne) : écrite et poussée ce jour sur
  `claude/e27-modifier-commande-site`, « Site en lecture seule » ; son choix T790 (article ajouté
  au magasin) est repris par E-28.

## 2026-12-02 — inventaire d'un site, dans le serveur, sans écran (ADR 0025)

- Question du porteur : « ou est ce que on a defini comment le rapport c'est a dire le mouvement
  soit detail de telle sorte qu'on aura pas de probleme de stock de non livre ou commande
  d'inventaire », puis « dans la partie stock ». Réponse : ADR 0003 et 0004, fiche de l'article
  (M-11), journal des mouvements (A-5, A-20) ; l'inventaire était hors périmètre (H30).
- Demande, mot pour mot : « etudie l'inventaire complet d'un site mais ca ne modifie pas le
  change manuel parce c ca quil se croit a l'aise et protege donc on le suit mais on peut etudie
  et implementer les inventaire sans le mettre dans l'interface ».
- Réponses aux quatre questions : « Nature « inventaire » (Recommended) » ; « Ligne à recompter
  (Recommended) » ; « Partiel permis » (l'avis donné était « Complet obligatoire ») ; « Modèle,
  services et API (Recommended) ». ADR 0025 accepté ; H30 remplacée.
- Choisi seul, à valider : T840 (deux droits, au chef), T841 (heure du comptage, validation en
  plusieurs fois, clôture).
- Tâches nées : M-24 (après M-23 dans main : même application `stock`), A-24. Aucun écran.

## 2026-12-02 — journal des mouvements à peaufiner (A-25 à A-27, E-31, E-32)

- Demande, mot pour mot : « On doit peaufiner journal de mouvement quel fonctionnalite on peut
  ajouter ». Relevé du journal d'aujourd'hui (A-5, A-20, E-10, E-26), puis neuf ajouts proposés,
  dont trois conseillés : bilan de période par article ; document d'origine sur chaque ligne ;
  entrée, sortie et stock après.
- Réponse du porteur : il renvoie la liste entière, les trois conseillés et les six autres
  (date de saisie et saisie après coup, motif, auteur dans une liste, « magasin et ses
  entrepôts », recherche par commande ou référence, documents remplacés, raccourcis de période).
  Compris ainsi : tout va au plan. À confirmer.
- Découpage choisi : A-25 et E-31 (le bilan, rapport nouveau, sans table) ; A-26 et A-27 (le
  journal côté serveur, en deux temps) ; E-32 (son écran). Tout après A-23.

## 2026-12-02 au 03 — une nuit en sessions enfant, conduite par délégation

- Délégation du porteur, le 2 au soir, mot pour mot : « termines ca et puis orchestre ses taches
  en opus et fable pour les ecrans si des messages commit vient tu commit tu as le pouvoir de
  chef de projets sur la gestion des taches a venir » ; « c'est tes enfants recadrer les » ;
  « et la fin un petit push » ; « pourquoi tes enfnat demander approbatyion de git corrige ca ».
- Méthode tenue : serveur en sessions Opus 5.5 effort élevé, écrans en Fable ; aucune commande
  git qui écrit dans une session enfant ; la session parente relit, rejoue le vérificateur,
  commite sous l'identité de l'historique, fusionne dans `claude/integration-0023-0024`.
- Fait et intégré : M-22, A-22, M-23, A-23 (le 2 au soir) ; refus d'un magasin à « non » dans
  un déplacement (joint des deux) ; M-24, A-24, A-25 à A-27, E-28, E-29 (la nuit) ; E-31, E-32
  (en sous-agents : `start_session` est refusé sur un tour venu d'un événement) ; E-30 (le 3).
- Vérificateur sur l'ensemble, le 3 : 2142 tests du serveur, 860 du navigateur. E-28 à E-32
  vues au vrai serveur à 320 px (base `bayala_stock_nuit`, port 5433).
- Budget de `docs/hypotheses.md` (150 lignes) : vingt-neuf choix purement techniques validés
  par l'orchestrateur et passés dans `docs/choix-techniques.md`, à confirmer par le porteur.
- Laissé au porteur : la fusion dans main ; T852 (magasin à « non » avec plusieurs entrepôts :
  pas de choix d'entrepôt à l'écran) ; le droit `stock.recevoir_transfert` ; le groupe
  « Gestionnaire de dépôt » ; le signe de la sortie dans le journal (T891, T915).
- Bloquées : A-18, A-21, E-19 (branche restée sur le premier poste).

## 2026-12-04 et 05 — stock négatif, archivage caché, v0.2.0

- Décisions (porteur, 4 et 5) : stock négatif (ADR 0027 : A1, B2, C2) ; archivage caché à l'écran ; fusions et `v0.2.0` ; enfants : E en Fable 5.2 élevé, les autres en Opus 5.5.
- Main vérifié le 5 avec E-36 et E-37 : « Tout est vert », 2401 tests du serveur, 1011 du navigateur.


## 2026-12-05 — écrans allégés (E-38), puis « Livrer » (A-31, E-39) et le menu (E-40)

- E-38 dans main le 5 (`d09b035`), poussée, sans relecture à froid : textes, lignes serrées, menu repliable, marges, pleine largeur.
- Décisions (porteur, 5) pour E-38 : on allège (alertes, explications), cartes gardées ; lignes de commande à 36 px à la souris, 44 au doigt ; menu repliable ; marges d'un cran ; T1110 à T1118.
- « Livrer » : méthode, état et suite dans `docs/plan/note-du-2026-12-05.md`.
- Le 5 au soir : A-31 commitée (`267e653`) ; E-39 relue par le parent ; E-40 commitée (`2e677f5`) ; porteur : « on laisse ça » pour les cinq tests rouges (sites, livraison).
- Nuit du 4 au 5, sur délégation du porteur (« Toi, l'orchestrateur », « Tu tranches et tu notes », « Commite et fusionne ») : E-41, E-42, E-43 en sessions enfants (Opus 5.5 élevé, worktrees), relues, commitées et fusionnées par le parent ; T1130 à T1160.
- Vérification complète de main après E-43 : serveur 2483 verts, navigateur 1099 sur 1104 (les cinq rouges laissés), construction OK ; pas de « Tout est vert ». E-44 au plan, pas commencée.
- 2026-12-05, journée : pages du mot de passe d'E-41 commitées (`763f2c4`) et fusionnées (`eb398a6`) sur accord du porteur, serveur 2486 verts ; E-44 lancée en session enfant. Demandes du porteur : impression et PDF (ADR 0028 accepté, ReportLab ; A-33 à A-35, E-46, E-47), fiche de la société dans « Paramètres » (ADR 0029 accepté ; M-26, A-32, E-45), magasin courant (S-14, ADR à écrire).
- 2026-12-05, suite : E-44 commitée dans sa session (`40095a9`), relue par le parent (169 tests relancés, types et lint propres) et fusionnée dans main (`19dc5c7`) sur accord du porteur ; M-26 et A-33 lancées en sessions enfants (Opus 5.5 élevé) ; E-48 proposée (« retire transit de mes différentes tables »).
- 2026-12-05, suite : M-26, A-33 et E-48 relues (deux relecteurs indépendants pour M-26 et A-33) ; corrections envoyées aux sessions ; M-26 corrigée (`05ab836`) et fusionnée dans main (`33a25c8`) sur accord du porteur ; E-48 a montré que chaque déplacement écrit encore deux lignes en transit côté serveur (tâche A à ouvrir) ; `en-cours.md` ramené à 20 lignes (`c455d3c`).
- 2026-12-05, suite : sur « fusionne tout » du porteur, E-48 commitée sur sa branche par le parent (`939381f`) et fusionnée dans main (`3e39c58`) ; A-33 pas fusionnée : ses corrections de relecture ne sont pas encore commitées ; A-36 proposée (transit côté serveur).
- 2026-12-05, soir : A-33 corrigée après relecture (`5666c4f` : plafond de 5 000 lignes décidé par le porteur, nombres jamais coupés, noms des sites par le filtre central) et fusionnée dans main (`b6eb106`) sur accord du porteur ; serveur sur main après M-26 : 2542 verts ; `CONTEXT.md` dit les bons PDF (ADR 0028) ; l'en-tête de la société reste à brancher dans la session A-33.
- 2026-12-05, fin de session : main vérifié à la main après les fusions d'E-48 et d'A-33 (serveur 2634 verts, navigateur 1151 sur 1156 avec les cinq rouges laissés, contrat à jour, construction OK) ; repris de l'ancien `en-cours.md` avant sa réécriture : non vérifiés (compte sans droits sur E-28 à E-35, rejet et modification d'un déplacement à l'écran, E-9, E-10, relectures à froid d'E-37 et d'E-36), signalés non reproduits (sous-total « None » d'un groupe en transit dans `rapports/tri.py`, deux validations simultanées d'un déplacement), laissés (Excel « Remplace » sans test, lien vers un corrigé d'un autre site, `essais.tsx` antidate, tests retournés de M-25 hors dépôt, `CHANGELOG.md` jamais créé). Le porteur : « on clear, on commence le déploiement » : prochaine tâche D-1.
- 2026-12-05, fin de session, suite : dernier commit d'A-33 (`0e3522b`, en-tête des bons tiré de la fiche de la société, logo illisible et textes longs sans 500, « ne change pas le stock » sur le bon) relu, 158 tests relancés, fusionné dans main (`fa8e0dd`).
