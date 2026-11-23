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
