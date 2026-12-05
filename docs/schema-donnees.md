# Schéma des données

Statut : proposé le 2026-11-22, **accepté par le porteur le 2026-11-22**.
Chaque table se crée dans la tâche indiquée en fin de document, jamais
avant. Les décisions structurantes ont leur ADR, accepté :
[0002](adr/0002-sites-autorises-et-filtre-central.md) (sites autorisés et filtre central),
[0003](adr/0003-operations-et-mouvements.md) (opérations et mouvements),
[0004](adr/0004-calcul-du-stock-et-verrou.md) (calcul du stock et verrou),
[0005](adr/0005-journal-d-audit.md) (journal d'audit) ; après la V1,
[0006](adr/0006-serveur-mcp.md) (serveur MCP). Les choix de l'assistant
sont T21 à T32, les hypothèses nées du modèle H32 à H41
([hypotheses.md](hypotheses.md)). La V1 compte 19 tables ; le serveur MCP
en ajoute 3 après la V1 (tables 20 à 22).

**Corrections de la critique, acceptées par le porteur le 2026-11-22.** Les
constats B1 à B12 de la
[critique de fin de phase](revues/2026-11-22-architecture-phase3.md) sont
reportés ci-dessous et marqués (B1) à (B12). Trois ADR acceptés les
portent : [0007](adr/0007-cle-d-idempotence.md) (clé d'idempotence),
[0008](adr/0008-verrou-de-la-commande.md) (verrou de la commande, commande
figée), [0009](adr/0009-perimetre-en-lecture.md) (périmètre en lecture).
Ils ajoutent des colonnes, aucune table. Hypothèses H42 à H46, choix T33
et T34.

## Conventions communes

- Clé primaire `id` en `bigint` (BigAutoField). Le numéro affiché est la clé
  précédée d'un préfixe de nature, sans compteur annuel (T24).
- Quantités en `numeric(12,3)` (H15, T22) : `> 0` sur toute ligne, `<> 0` sur
  un mouvement, qui est signé ; deux décimales au plus à la saisie, à l'import et
  dans l'API (règle de `metier/quantites.py`, ADR 0017), la colonne garde trois.
- Dates en `timestamptz`, stockées en UTC et affichées à Bamako. Chaque
  opération et chaque commande porte `date_reelle` (le geste) et
  `date_saisie` (posée par la base, `now()`) (H21, T23).
- Ordre des dates (B7, H45) : une réception n'est pas datée avant son
  envoi, une livraison ou une annulation avant sa commande, un retour avant
  sa livraison, ni aucun geste avant le stock initial de son site (service).
- Clés étrangères en `PROTECT` : rien ne s'efface en cascade. Django indexe
  déjà chaque clé étrangère ; les index listés ci-dessous s'y ajoutent.
- Référentiels archivés, jamais supprimés (`archive`). Un élément archivé ne
  sert plus dans une nouvelle opération, mais reste dans l'historique et les
  rapports.
- Archivage (B3, H44) : on n'archive ni un article ni un site qui a un solde
  non nul, de la marchandise en transit ou un reste à livrer, ni un client
  qui a une commande non soldée. Le contrôle vit dans le modèle, pour valoir
  aussi dans l'admin, et dans la base (déclencheur, T54).
- Codes métier (site, article, client) donnés par le serveur, jamais saisis
  (ADR 0017, 0018) : une séquence PostgreSQL par sorte (`ART-00001`, `MAG-001`,
  `DEP-001`, `CLI-00001`), tirée par une fonction `referentiels_code_*()` juste avant
  l'insertion ; jamais réutilisé, un trou possible. Seul l'import des articles garde le
  code du fichier (jamais de la forme `ART-<chiffres>`). Un déclencheur refuse leur
  modification.
- Clé d'idempotence (B6, ADR 0007) : opérations et commandes portent une
  `cle` unique, créée par l'écran ; la renvoyer n'écrit pas deux fois.
- Noms en français, sans accents ; tables nommées par Django
  (`<application>_<modele>`).
- Applications (T21) : `referentiels`, `comptes`, `stock`, `commandes`,
  `audit`. `commandes` dépend de `stock`, jamais l'inverse.

## Vue d'ensemble

```mermaid
erDiagram
  Site ||--o{ Site : "magasin d'un dépôt"
  Utilisateur ||--o{ SiteAutorise : "est rattaché"
  Site ||--o{ SiteAutorise : "accueille"
  Site ||--o{ Operation : "porte"
  Utilisateur ||--o{ Operation : "auteur"
  Operation ||--o{ Mouvement : "écrit"
  Unite ||--o{ Article : "mesure"
  Article ||--o{ Mouvement : "bouge"
  Site ||--o{ Solde : "détient"
  Article ||--o{ Solde : "compté"
  Client ||--o{ Commande : "passe"
  Site ||--o{ Commande : "magasin"
  Commande ||--o{ LigneCommande : "contient"
  Site ||--o{ LigneCommande : "lieu de la ligne"
  Operation ||--|| Livraison : "détail"
  Commande ||--o{ Livraison : "servie par"
  Livraison ||--o{ LigneLivraison : "contient"
  LigneCommande ||--o{ LigneLivraison : "servie par"
  Operation ||--|| Annulation : "détail"
  Annulation ||--o{ LigneAnnulation : "contient"
  LigneCommande ||--o{ LigneAnnulation : "soldée par"
  Operation ||--|| Retour : "détail"
  Livraison ||--o{ Retour : "rendue par"
  Retour ||--o{ LigneRetour : "contient"
  LigneLivraison ||--o{ LigneRetour : "rendue par"
  Operation ||--|| Transfert : "détail de l'envoi"
  Transfert ||--o| Reception : "clos par"
  Operation ||--|| Reception : "détail"
  Deplacement ||--o{ LigneDeplacement : "contient"
  Deplacement |o--o| Transfert : "validé en"
  Inventaire ||--o{ LigneInventaire : "contient"
  LigneInventaire }o--o| Operation : "écart écrit par"
```

## Du vocabulaire aux tables

Chaque terme de `CONTEXT.md` a sa table, ou une raison écrite de ne pas en
avoir.

| Terme | Où il vit | Pourquoi |
|---|---|---|
| Site | `referentiels.Site` | H1 |
| Magasin, Dépôt | `Site.nature` (et `Site.magasin` pour un dépôt) | même rôle de détenteur de stock ; seule la livraison les distingue (H2) |
| Article, Client | `referentiels.Article`, `referentiels.Client` | H14, H26, H27 |
| Unité (d'un article) | `referentiels.Unite`, choisie par son nom | ADR 0017 ; table de valeurs, pas un terme du métier à part |
| Société (sa fiche) | `referentiels.Societe`, une seule ligne | ADR 0029, M-26 ; en-tête des documents (ADR 0028) |
| Commande, Ligne de commande | `commandes.Commande`, `commandes.LigneCommande` | H3, H6 |
| Livraison | `commandes.Livraison`, `LigneLivraison` + opération `livraison` | ADR 0003 |
| Annulation du non-livré | `commandes.Annulation`, `LigneAnnulation` + opération `annulation` | H5 |
| Retour | `commandes.Retour`, `LigneRetour` + opération `retour` | H13 |
| Transfert | `stock.Transfert` (envoi) et `stock.Reception`, écrits ensemble par la validation d'un déplacement (ADR 0024) | H11 remplacée |
| Déplacement | `stock.Deplacement`, `stock.LigneDeplacement` : brouillon, puis validé ou rejeté | ADR 0024, M-23 |
| Inventaire | `stock.Inventaire`, `stock.LigneInventaire` : comptage hors stock, puis validation par ligne en une opération `inventaire` | ADR 0025, M-24 |
| Entrée, Correction, Stock initial | `Operation.nature` et leurs mouvements, sans table de détail | aucun lien à garder (ADR 0003) |
| Annuler et remplacer | opération `contre_passation` (lien `annule`) et document corrigé (lien `remplace`), liés à l'original ; un envoi reçu et sa réception se remplacent ensemble, la réception corrigée se rattache à l'envoi corrigé (`Reception.transfert` reste unique) | ADR 0020, M-18, M-20 |
| Opération, Mouvement | `stock.Operation`, `stock.Mouvement` | ADR 0003 |
| Stock | calculé ; le stock présent est tenu dans `stock.Solde` | ADR 0004 |
| Utilisateur | `comptes.Utilisateur` (existe) ; identifiant unique sans la casse (`upper(username)`) ; jamais supprimé, désactivé ; `SiteAutorise.utilisateur` en PROTECT | T3, ADR 0010, T129 |
| Groupe, Droit | `auth.Group`, `auth.Permission` | ADR 0001 |
| Site autorisé | `comptes.SiteAutorise` | ADR 0002 |
| Journal d'audit | `audit.JournalAudit` | ADR 0005 |
| Brouillon de commande (après la V1) | `assistant.BrouillonCommande`, `LigneBrouillonCommande` | ADR 0006, T31 ; terme nouveau |
| Jeton MCP (après la V1) | `assistant.JetonMCP` | ADR 0006, T32 ; terme nouveau |

## Périmètre : ce qui porte un site (ADR 0002, complété par l'ADR 0009)

| Table | Le site se lit sur | Filtre |
|---|---|---|
| Operation | `site` | site autorisé ; l'envoi et la réception d'un transfert se lisent aussi par l'autre côté (B5) |
| Mouvement, Solde | `site` | site autorisé ; avec `voir_stock_tous_sites`, les quantités de tous les sites, sans auteur ni motif (H18, H46, B5) |
| Commande | `magasin` | site autorisé |
| Transfert | origine (`operation.site`) ou `site_destination` | l'un des deux autorisé |
| Livraison, Annulation, Retour | leur opération | comme l'opération |
| Reception | son transfert | comme le transfert : origine ou destination (B5) |
| Inventaire, LigneInventaire | `site` de l'inventaire | site autorisé en lecture ; ouvert, compté, validé et clos sur le site en écriture |
| Deplacement, LigneDeplacement | `origine` ou `destination` | lu par l'un des deux ; préparé, modifié, rejeté et validé sur l'origine en écriture ; la validation écrit aussi sur la destination (T824) |
| Lignes de commande, de livraison, d'annulation, de retour | leur parent | comme le parent |
| SiteAutorise | `site` | gérée par les superutilisateurs (H38, ADR 0010) |
| BrouillonCommande (après la V1) | `magasin` | site autorisé, à la création comme à la validation |
| LigneBrouillonCommande (après la V1) | son brouillon | comme le brouillon |

En lecture, « site autorisé » comprend les sites archivés ; en écriture,
non (B4, ADR 0009).

Tables globales, sans site : Site (la liste montrée suit le périmètre),
Article, Client (H26), Utilisateur, JournalAudit (droit
`voir_journal_audit`) et, après la V1, JetonMCP (géré dans l'admin).

## Les tables

### 1. `referentiels.Site` — lieu qui détient du stock

Un magasin ou un dépôt (« entrepôt » à l'écran, ADR 0023) ; un dépôt dépend d'un seul
magasin (H1). Seul un magasin livre (H2). Une vingtaine de lignes, créées par
l'administrateur dans l'admin (H38). Un magasin naît avec son premier dépôt, dans la même
transaction (`referentiels/services.creer_magasin`, l'admin) et garde toujours un dépôt
non archivé (ADR 0023, M-22).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| code | varchar(10) | unique, non vide, immuable (déclencheur) ; donné par le serveur : `MAG-001` pour un magasin, `DEP-001` pour un dépôt, une séquence par nature | identifiant court, imprimé dans les rapports ; ADR 0017 |
| nom | varchar(100) | unique, non vide | H1 |
| nature | varchar(10) | `magasin` ou `depot` (CHECK) ; immuable (déclencheur, B2) | H1, H2 |
| magasin | → Site | nul pour un magasin, obligatoire pour un dépôt (CHECK) ; le parent est un magasin (déclencheur, B2) ; le dernier dépôt non archivé d'un magasin non archivé n'en change pas (déclencheur) | H1, ADR 0023 |
| vend_son_stock | boolean, nul | magasin : vrai ou faux (vrai par défaut, déclencheur, T800) ; dépôt : nul (CHECK) ; à faux, ni mouvement (service unique) ni ligne de commande (service et déclencheur) sur le magasin ; changé par le superutilisateur seul, vers faux avec un stock nul, aucune ligne ouverte et un dépôt (`clean()`) | ADR 0023 |
| archive | boolean | défaut faux ; règle d'archivage (B3) ; le dernier dépôt non archivé d'un magasin non archivé ne s'archive pas (`clean()` et déclencheur) | pas de suppression ; ADR 0023 |

CHECK : `(nature = 'magasin' AND magasin_id IS NULL) OR (nature = 'depot'
AND magasin_id IS NOT NULL)` ; `(nature = 'magasin' AND vend_son_stock IS NOT NULL) OR
(nature = 'depot' AND vend_son_stock IS NULL)` (M-22). Un CHECK ne lit pas une autre ligne : un
déclencheur vérifie que le parent est bien un magasin, parce que les sites
s'écrivent dans l'admin, hors de nos services (B2, H38).

### 2. `referentiels.Article` — marchandise suivie

Moins de 5 000 lignes (H16), une seule unité (H14), créé à la main ou
importé (H23). Pas d'index de recherche : 5 000 lignes se parcourent en
quelques millisecondes. Deux formes de codes coexistent : ceux des fichiers
importés (« 12FER ») et ceux de la séquence (`ART-00001`), ADR 0017.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| code | varchar(30) | unique, non vide, immuable (déclencheur) ; `ART-00001` (séquence, cinq chiffres au moins) à la création, celui du fichier à l'import | clé de l'import (H23) ; ADR 0017 |
| nom | varchar(200) | non vide | |
| unite | → Unite.nom (PROTECT ; la colonne `unite` garde le nom, T415) | défaut « pièce » ; une unité archivée ne se choisit plus ; figée dès le premier mouvement de l'article (déclencheur, B1) | H14, ADR 0017 |
| archive | boolean | défaut faux | pas de suppression (conventions) |

### 2 bis. `referentiels.Unite` — unité d'un article

Gérée dans l'admin par les superutilisateurs (ADR 0010, 0017), suivie par le
journal d'audit. « pièce » et « carton » sont créées par la migration
(`referentiels/0002`), avec chaque texte d'unité déjà employé. Quelques lignes.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| nom | varchar(20) | unique, non vide, immuable (déclencheur) : les articles le portent | ADR 0017 |
| archive | boolean | défaut faux ; archivée, elle n'est plus proposée | pas de suppression |

### 3. `referentiels.Client` — revendeur

Commun à tous les magasins (H26). Données personnelles réduites au nom, au
téléphone et au quartier (H27), sans autre colonne personnelle. Un code
donné par le serveur (ADR 0018).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| code | varchar(20) | unique, non vide, immuable (déclencheur) ; `CLI-00001` (séquence) à la création et à l'import, jamais reçu | ADR 0018 |
| nom | varchar(200) | non vide | H27 |
| telephone | varchar(30) | peut être vide | H27 |
| quartier | varchar(100) | peut être vide | H27 |
| archive | boolean | défaut faux | pas de suppression (conventions) |

Aucun index en plus. À l'import, un doublon (même nom, même téléphone) est
signalé, pas créé (T27).

### 3 bis. `referentiels.Societe` — fiche de la société

Une seule ligne (ADR 0029, M-26) : ce que l'en-tête des documents imprime (ADR 0028). Tant
qu'elle n'existe pas, l'en-tête se passe du bloc de l'entreprise. Modifiée par le
superutilisateur seul (droit `gerer_societe` hors groupes), par les gestes de
`referentiels/services.py` (`enregistrer_societe`, `poser_logo`, `retirer_logo`) ; lue sans
droit par `lire_societe()`. Pas d'admin. Aucune donnée personnelle (une entreprise).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire, toujours 1 (CHECK `id = 1`) : une seconde ligne est refusée | une seule fiche |
| nom | varchar(200) | non vide (CHECK) | ADR 0029 |
| adresse | varchar(300) | peut être vide | |
| telephone | varchar(30) | peut être vide | comme `Client` |
| nif | varchar(30) | peut être vide | numéro d'identification fiscale |
| rccm | varchar(50) | peut être vide | registre du commerce |
| logo | bytea, nul | 200 Ko au plus (204 800 octets), PNG ou JPEG lu dans les octets, chaque côté de 16 à 2 000 pixels (`metier/societe.py`) | gardé dans la base : la sauvegarde de la base suffit (ADR 0029) |
| logo_type | varchar(20) | `image/png`, `image/jpeg`, ou vide ; posé avec le logo, vide sans lui (CHECK) | type lu dans le fichier, jamais dans son nom |

Ne se supprime pas (déclencheur). Journal d'audit par une fonction à elle
(`referentiels_societe_journaliser()`) : le logo y est remplacé par `{"octets", "sha256"}`,
pour qu'un changement de logo se voie sans recopier l'image à chaque changement de la fiche.

### 4. `comptes.Utilisateur` — existe déjà, inchangé

Hérite d'`AbstractUser`, sans champ ajouté (T3). Ses groupes et ses droits
individuels passent au journal d'audit (ADR 0005). La phase 3 n'y ajoute
rien.

### 5. `comptes.SiteAutorise` — site sur lequel un utilisateur agit

Le rattachement (H17, ADR 0002), géré dans l'admin, en ligne sur la fiche de
l'utilisateur (H38). Le chef n'y figure pas : il a le droit
`acces_tous_sites`.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| utilisateur | → Utilisateur | | H17 |
| site | → Site | | H17 |

Unique (utilisateur, site). Retirer un rattachement efface la ligne ; le
journal garde l'avant.

### 5 bis. `comptes.EchecConnexion` — échecs récents de connexion (S-9, ADR 0012)

Compteur technique, hors vocabulaire métier : une ligne par identifiant,
existant ou non, qui a échoué depuis moins de 15 minutes ou qui est bloqué.
Elle se modifie, et s'efface au succès ou une fois périmée ; ni déclencheur ni
journal d'audit. Règle : `metier/connexion.py` (T157).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| empreinte | varchar(64) | unique | HMAC de l'identifiant sans la casse, jamais le texte tapé (T156) |
| echecs | jsonb | liste de 5 heures au plus | heures ISO 8601 des échecs récents : fenêtre glissante de 15 minutes, seuil de 5 (T157) |
| dernier_echec | timestamptz | | purge des lignes périmées |
| bloque_jusqu_a | timestamptz | nul hors blocage | durée de 15 minutes |

### 6. `stock.Operation` — geste validé et tracé

L'en-tête commun à tous les gestes (ADR 0003) : qui, où, quand (deux dates),
pourquoi. Insertion seule. De l'ordre de 1 000 à 1 500 lignes par jour.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire ; numéro affiché avec le préfixe de la nature | T24 |
| nature | varchar(20) | `stock_initial`, `entree`, `correction`, `livraison`, `annulation`, `retour`, `envoi`, `reception`, `contre_passation`, `inventaire` (CHECK) | ADR 0003, 0020, 0025 |
| site | → Site | | chaque opération porte son site |
| auteur | → Utilisateur | | traçabilité |
| date_reelle | timestamptz | pas dans le futur ; plus tôt le même jour : libre ; veille et avant-veille : droit `antidater` ; jusqu'à sept jours : droit `antidater_long` (deux droits d'aucun groupe proposé, donnés à une personne par le superutilisateur) ; ordre des dates des gestes liés (B7) ; contrôlé par le service | H21, H35 révisée le 2026-12-03, H45 |
| date_saisie | timestamptz | posée par la base (heure de l'insertion), sauf pour un auteur superutilisateur, dont le service la borne (déclencheur, T163, T164) | H21, H58 |
| motif | text | défaut vide ; non vide pour `correction`, `annulation`, `retour`, `contre_passation` (CHECK) ; exigé par le service pour une réception avec écart et pour tout retour à l'expéditeur (H60) | H5, H9, H13, H37 |
| reference | varchar(200) | défaut vide ; référence libre d'une entrée ; nom et empreinte SHA-256 du fichier d'un stock initial | H8, H10 |
| cle | uuid | unique, obligatoire ; créée par l'écran (B6) | ADR 0007 |
| remplace | → Operation | facultatif, unique ; sur le document corrigé, l'original qu'il remplace ; jamais sur une contre-passation (CHECK) ; lu à l'envers : `remplacee_par` | ADR 0020, M-18 |
| annule | → Operation | unique ; renseigné si et seulement si la nature est `contre_passation` (CHECK) : l'original qu'elle défait ; lu à l'envers : `contre_passee_par` | ADR 0020, M-18 |

Index : `(site, date_reelle)`, `(nature, date_reelle)`, `(auteur,
date_saisie)` ; unique partiel `(site) WHERE nature = 'stock_initial' AND
remplace IS NULL` (H34 ; un stock initial corrigé est exclu, T470) ; unique partiel sur l'empreinte lue à la fin de `reference`, `WHERE
nature = 'stock_initial' AND remplace_id IS NULL` (H61, T165). Déclencheurs : refus de UPDATE et de
DELETE ; `BEFORE INSERT` qui pose `date_saisie` (H58).

### 7. `stock.Mouvement` — variation de stock

Le grand livre (ADR 0003) : une ligne par article et par site touché, 1 à
2 millions par an (H16). Insertion seule. Chaque insertion hors transit met
`Solde` à jour (ADR 0004).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire ; départage l'ordre à date réelle égale | T23 |
| operation | → Operation | | qui, quand, pourquoi |
| site | → Site | peut différer du site de l'opération (transit, réception) | ADR 0003 |
| article | → Article | | |
| quantite | numeric(12,3) | `<> 0` (CHECK) ; positive : entre ; négative : sort | H15 |
| en_transit | boolean | défaut faux | H11 : compte dans le total, pas dans le disponible |
| date_reelle | timestamptz | copie de celle de l'opération (la base refuse une autre date, M-12) | requêtes de stock sans jointure |

Index : `(site, article, date_reelle, id)` (stock à une date, fiche article
d'un site) ; `(article, date_reelle, id)` (fiche article, tous sites) ;
`(date_reelle)` (journal des mouvements) ; partiel `(site, article) WHERE
en_transit` (transit). Unique `(operation, site, article, en_transit)` : un
article ne figure qu'une fois par opération, site et état (B8).
Déclencheurs : refus de UPDATE et de DELETE ; `AFTER INSERT` vers `Solde` ;
`BEFORE INSERT` qui refuse une date réelle autre que celle de l'opération.

### 8. `stock.Solde` — stock présent d'un article sur un site

La somme de tous les mouvements hors transit de (site, article), tenue par
la base (ADR 0004). Python ne l'écrit jamais ; le service verrouille la
ligne avant tout retrait. Au plus 25 sites × 5 000 articles, soit 125 000
lignes.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| site | → Site | | |
| article | → Article | | |
| quantite | numeric(12,3) | peut être négative : le CHECK `>= 0` de H7 est levé par `stock/0010` (M-25) | ADR 0027 |

Unique (site, article). Contrôle : `verifier_soldes` (tests, et chaque nuit
en production).

### 9. `stock.Transfert` — détail d'un envoi

Un envoi du site A (le site de l'opération) vers le site B (H11, H12). Les
quantités envoyées sont les mouvements de l'opération. L'état se lit : « en
transit » tant qu'aucune réception n'existe, « reçu » ensuite. Insertion
seule.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| operation | → Operation (nature `envoi`) | clé primaire, un-à-un | T25 |
| site_destination | → Site | différent du site d'origine (service) | H12 |

### 10. `stock.Reception` — détail d'une réception

Clôt un envoi, une seule fois. Faite par B, ou par A pour un retour à
l'expéditeur (H33). L'écart par article (envoyé − reçu) quitte le stock
total ici, avec un motif (H37). Elle n'est pas datée avant l'envoi (B7) et
ne porte que des articles de l'envoi (B8). Insertion seule.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| operation | → Operation (nature `reception`) | clé primaire, un-à-un | T25 |
| transfert | → Transfert | unique : une seule réception par envoi | H11 |

### 10 bis. `stock.Deplacement` — déplacement entre sites, en brouillon puis décidé (ADR 0024)

Préparé par qui a `envoyer_transfert` sur l'origine ; n'écrit aucun stock tant qu'il est
brouillon. Validé par qui a `valider_deplacement` : la validation écrit l'envoi et sa
réception entière, à la même date réelle, et pose `envoi`. Rejeté avec un motif. Brouillon :
modifiable ; validé ou rejeté : figé ; jamais effacé (déclencheurs). Journal d'audit.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| origine, destination | → Site | différentes ; destination ouverte à la préparation | H12, ADR 0014 |
| etat | texte | `brouillon`, `valide` ou `rejete` | ADR 0024 |
| auteur | → Utilisateur | obligatoire | qui prépare |
| validateur | → Utilisateur | posé à la validation ou au rejet | qui décide |
| motif_rejet | texte | non vide si rejeté, vide sinon | ADR 0024 |
| cree_le, modifie_le, decide_le | horodatage | `decide_le` posé à la décision | traçabilité |
| cle | uuid | unique : clé de la préparation | ADR 0007, T821 |
| envoi | → Transfert | un-à-un ; posé si validé, vide sinon | ADR 0024 |

### 10 ter. `stock.LigneDeplacement` — article et quantité d'un déplacement

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| deplacement | → Deplacement | | |
| article | → Article | une fois par déplacement | B8 |
| quantite | numeric(12,3) | > 0, deux décimales au plus | H15 |

### 10 quater. `stock.Inventaire` — inventaire d'un site (ADR 0025)

Ouvert par qui a `saisir_inventaire` sur le site, jamais sur un magasin qui ne vend pas son
stock (ADR 0023). N'écrit aucun stock : ses lignes se valident, en une ou plusieurs fois, par
qui a `valider_inventaire`. Ouvert : modifiable ; clos : figé, lignes non validées gardées ;
jamais effacé (déclencheurs). Journal d'audit. Numéro affiché `CPT-<id>` (T871).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| site | → Site | | ADR 0025 |
| etat | texte | `ouvert` ou `clos` ; `clos_par` et `clos_le` posés si et seulement si clos (CHECK) | T841 |
| auteur | → Utilisateur | obligatoire | qui ouvre |
| ouvert_le, clos_le | horodatage | `ouvert_le` posé par la base | traçabilité |
| clos_par | → Utilisateur | posé à la clôture | qui clôt |
| cle | uuid | unique : clé de l'ouverture | ADR 0007, T872 |

### 10 quinquies. `stock.LigneInventaire` — un article compté

Comptée ou recomptée tant qu'elle n'est pas validée et que l'inventaire est ouvert. « À
recompter » (calculé, jamais stocké) dès qu'un mouvement de l'article sur le site est daté
après `compte_le` ou saisi après `saisi_le`, ou que le solde n'est plus `stock_lu` (T870).
Validée : l'écart (compté − lu) non nul est un mouvement de l'opération `inventaire` ; figée.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| inventaire | → Inventaire | | |
| article | → Article | une fois par inventaire | B8 |
| quantite_comptee | numeric(12,3) | ≥ 0, deux décimales au plus | ADR 0025, H15 |
| stock_lu | numeric(12,3) | le solde lu par le serveur (`FOR SHARE`) ; peut être négatif (`stock/0010`) | ADR 0025, 0027 |
| compte_le | horodatage | heure du comptage ; `saisi_le` par défaut, jamais future, antidatée selon H35 | T841 |
| saisi_le | horodatage | instant du relevé du stock lu, horloge de la base | T870 |
| auteur | → Utilisateur | qui a compté en dernier | |
| valide_par, valide_le, cle_validation | | posés ensemble à la validation (CHECK) ; la clé, celle de l'opération s'il y a un écart | ADR 0007, T872 |
| operation | → Operation (nature `inventaire`) | posée si et seulement si validée avec un écart (CHECK) | ADR 0025 |

### 11. `commandes.Commande` — demande d'un client à un magasin

Sans prix (H3). Modifiable tant que rien n'est livré ni annulé, puis figée
en entier (H6 précisée, B9) ; ses
modifications vont au journal d'audit, pas sa création (ADR 0005). Ce n'est
pas une opération : elle ne bouge aucun stock. 300 à 500 par jour.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire ; numéro affiché avec un préfixe | T24 |
| client | → Client | non archivé à la création (service) | H26 |
| magasin | → Site | de nature `magasin` (service) | H2 |
| auteur | → Utilisateur | | |
| date_reelle | timestamptz | mêmes règles que pour une opération | H21, H35 |
| date_saisie | timestamptz | posée par la base (`statement_timestamp()`), sauf auteur superutilisateur (déclencheur, M-13) | H21, H58, T170 |
| soldee_le | timestamptz | nul tant qu'une ligne a un reste à livrer ; redevient nul si une reprise pour erreur rouvre un reste (B12) | T28, T33 |
| figee_le | timestamptz | nul à la création ; posée par la première livraison ou annulation ; ne change plus ensuite (B10) | ADR 0008 |
| reference | varchar(50) | nulle par défaut ; texte libre (pièce de l'autre logiciel), bords retirés par le serveur ; non unique ; la base refuse `''` ; seule colonne, avec `soldee_le`, modifiable après le figeage : le service la réserve au superutilisateur actif (M-17) | ADR 0019, 0020 |
| cle | uuid | unique, obligatoire ; créée par l'écran (B6) | ADR 0007 |

Index : `(magasin, date_reelle)` ; `(client, date_reelle)` (rapport
client) ; `(reference)` ; partiel `(magasin, date_reelle) WHERE soldee_le IS NULL`
(commandes et reste à livrer). Déclencheur : dès que `figee_le` est posée,
la base refuse toute modification de la commande (sauf `soldee_le` et `reference`) et de
ses lignes (B10, ADR 0008). La base refuse d'effacer une commande, figée ou
non, et impose l'heure de l'insertion à sa date de saisie sauf pour un
superutilisateur (M-13, H58). Tout geste qui lit ou change un reste
verrouille d'abord la commande, puis les soldes.

### 12. `commandes.LigneCommande` — un article, son site et sa quantité

Reste à livrer = commandé − livré + repris pour erreur − annulé (B12,
H42), calculé par la règle pure de `backend/metier/`, jamais stocké ; celui
d'une ligne, donc d'un site (ADR 0022).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| commande | → Commande | | |
| article | → Article | non archivé à l'ajout (service) | |
| site | → Site | le magasin de la commande ou l'un de ses dépôts (service et déclencheur `commandes/0008`), jamais un magasin à `vend_son_stock` faux (service et déclencheur `commandes/0010`) ; obligatoire ; non archivé à l'ajout (service) ; omis à la saisie : le magasin s'il vend son stock, sinon son seul dépôt non archivé, sinon refus | ADR 0022, 0023, M-21, M-22 |
| quantite | numeric(12,3) | `> 0` | H15 |

Unique (commande, article, site) (H36, ADR 0022) : un article sorti de deux sites
fait deux lignes. Le site dit où la ligne se livre, pas combien est promis (rien
n'est réservé). Même déclencheur de figeage que la commande : le site ne change plus
après la première livraison ou annulation.

### 13. `commandes.Livraison` — détail d'une livraison

Marchandise remise au client ; plusieurs par commande, et un seul geste
de l'écran peut en créer plusieurs d'un coup (une par site touché), dans
la même transaction (ADR 0015). L'opération porte le site, l'auteur
(H29) et les dates. Une ligne se livre depuis son site ; un autre site est réservé au
superutilisateur, avec un motif porté par l'opération (ADR 0022). Insertion seule.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| operation | → Operation (nature `livraison`) | clé primaire, un-à-un | T25 |
| commande | → Commande | le site de l'opération est le magasin de la commande ou l'un de ses dépôts rattachés (service et déclencheur, M-15) | H2, ADR 0015 |

### 14. `commandes.LigneLivraison` — quantité livrée d'une ligne

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| livraison | → Livraison | | |
| ligne_commande | → LigneCommande | de la même commande (service) | |
| quantite | numeric(12,3) | `> 0` ; au plus le reste à livrer (service, sous verrou de la commande) | H5 |

Unique (livraison, ligne_commande). Le mouvement correspondant porte
−quantite (test d'invariant). Insertion seule.

### 15. `commandes.Annulation` — annulation du non-livré

Geste explicite, jamais automatique, avec un motif porté par l'opération ;
sur une ligne (article, site) ou sur toute la commande. N'écrit aucun mouvement (H5).
Insertion seule.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| operation | → Operation (nature `annulation`) | clé primaire, un-à-un | T25 |
| commande | → Commande | | H5 |
| cause | varchar(10) | `rupture`, `client` ou `erreur` (CHECK) (B11) | H43 : le rapport des ruptures ne compte que `rupture` |

### 16. `commandes.LigneAnnulation` — quantité annulée d'une ligne

Source du rapport des ruptures : les annulations de cause `rupture`, par
article (B11).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| annulation | → Annulation | | |
| ligne_commande | → LigneCommande | de la même commande (service) | |
| quantite | numeric(12,3) | `> 0` ; au plus le reste à livrer (service, sous verrou de la commande, B10) | H5 |

Unique (annulation, ligne_commande). Insertion seule.

### 17. `commandes.Retour` — marchandise rendue

Rattaché à une livraison (H13), remis en stock du magasin qui a livré
(H32), motif obligatoire porté par l'opération. De cause `client`, il ne
change pas le reste à livrer ; de cause `erreur_saisie`, il le rouvre
(B12, H42). Insertion seule.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| operation | → Operation (nature `retour`) | clé primaire, un-à-un | T25 |
| livraison | → Livraison | | H13 |
| cause | varchar(15) | `client` ou `erreur_saisie` (CHECK) (B12) | H42 |

### 18. `commandes.LigneRetour` — quantité rendue d'une ligne livrée

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| retour | → Retour | | |
| ligne_livraison | → LigneLivraison | de la même livraison (service) | |
| quantite | numeric(12,3) | `> 0` ; au plus livré − déjà retourné, toutes causes confondues (service, sous verrou de la commande, B10) | H13 |

Unique (retour, ligne_livraison). Insertion seule.

### 19. `audit.JournalAudit` — changements de référentiels, de droits et de commandes

Qui, quand, avant, après (ADR 0005). Rempli par la base, insertion seule.
Les instantanés sont en JSONB : c'est voulu, pour suivre n'importe quelle
table sans colonne par champ (ADR 0005).

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| quand | timestamptz | posé par la base | |
| auteur | → Utilisateur | peut être nul (« hors application ») | |
| table_suivie | varchar(100) | non vide | |
| objet_id | bigint | | |
| action | varchar(12) | `creation`, `modification`, `suppression` (CHECK) | |
| avant | jsonb | nul pour une création ; jamais de mot de passe | |
| apres | jsonb | nul pour une suppression ; jamais de mot de passe ; `mot_de_passe_modifie` si le hachage a changé | T135 |

Index : `(table_suivie, objet_id, quand)`, `(auteur, quand)`, `(quand)`.

## Après la V1 : serveur MCP (ADR 0006)

Ces trois tables se créent seulement après la V1 (ADR 0006, accepté). Désactivé (`BAYALA_MCP` à 0, le défaut), le produit ne s'en
sert pas. Application `assistant` (T29). Aucune colonne n'est ajoutée aux
tables de la V1 : l'origine MCP se lit par le brouillon (T30).

### 20. `assistant.JetonMCP` — clé d'un client MCP

Un jeton par utilisateur et par client IA (T32). Le jeton lui-même est
montré une seule fois ; la base n'en garde que l'empreinte. Géré dans
l'admin (H38) et suivi par le journal d'audit, sans l'empreinte ni la date
de dernière utilisation.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| utilisateur | → Utilisateur | doit avoir `utiliser_mcp` (service) | le client agit en son nom, dans ses droits |
| nom | varchar(100) | non vide | libellé (« Claude du chef ») |
| empreinte | char(64) | unique ; SHA-256 du jeton | le jeton ne se relit jamais |
| cree_le | timestamptz | posée par la base | |
| expire_le | timestamptz | au plus 90 jours après `cree_le` (CHECK) | T32 |
| revoque_le | timestamptz | nul tant que le jeton est actif | révocation |
| dernier_usage_le | timestamptz | nul au départ | repérer un jeton dormant ou détourné |

### 21. `assistant.BrouillonCommande` — commande proposée par MCP

Toute écriture par MCP est un brouillon (décision du porteur). Il ne crée ni
commande ni mouvement. À la validation, le service normal de M-6 crée la
commande, dont l'auteur est la personne qui valide ; si un contrôle échoue,
le brouillon reste en attente. Un brouillon décidé ne change plus.

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| demandeur | → Utilisateur | a `saisir_commande` sur le magasin (service) | au nom de qui le client MCP agit |
| jeton | → JetonMCP | | trace du client |
| magasin | → Site | de nature `magasin` (service) | H2 |
| client | → Client | non archivé (service) | |
| cree_le | timestamptz | posée par la base | |
| etat | varchar(10) | `en_attente`, `valide` ou `rejete` (CHECK) | décision du porteur |
| decide_par | → Utilisateur | nul en attente, obligatoire ensuite (CHECK) ; droit `valider_brouillon` (service) | décision du porteur |
| decide_le | timestamptz | même règle que `decide_par` (CHECK) | |
| motif_rejet | text | défaut vide ; non vide si rejeté (CHECK) | |
| commande | → Commande | unique ; renseignée si et seulement si l'état est `valide` (CHECK) | marque de l'origine MCP (T30) |

Index : partiel `(magasin, cree_le) WHERE etat = 'en_attente'` (écran de
validation) ; partiel `(jeton) WHERE etat = 'en_attente'` (plafond de
20 brouillons en attente, T32). Déclencheurs : DELETE refusé ; UPDATE
refusé dès que l'état n'est plus `en_attente`.

### 22. `assistant.LigneBrouillonCommande` — article et quantité proposés

| Colonne | Type | Contraintes | Pourquoi |
|---|---|---|---|
| id | bigint | clé primaire | conventions |
| brouillon | → BrouillonCommande | | |
| article | → Article | non archivé à la création (service) | |
| quantite | numeric(12,3) | `> 0` | H15 |

Unique (brouillon, article), comme pour une commande (H36). Insertion seule.

## Déclencheurs, en un coup d'œil

Un test liste, table par table, les déclencheurs attendus et les compare à
ceux de la base.

| Déclencheur | Tables | Source |
|---|---|---|
| refus de UPDATE et de DELETE | Operation, Mouvement, Transfert, Reception, Livraison, LigneLivraison, Annulation, LigneAnnulation, Retour, LigneRetour, JournalAudit | ADR 0003, 0005 |
| solde tenu à chaque insertion | Mouvement → Solde | ADR 0004 |
| date de saisie = heure de l'insertion, sauf auteur superutilisateur | Operation | H58, T163 ; `stock/0005` (M-12) |
| date réelle d'un mouvement = celle de son opération | Mouvement | ADR 0003 ; `stock/0005` (M-12) |
| journal d'audit | Site, Article, Unite (M-16), Client, Utilisateur (et ses groupes et droits ; mot de passe changé noté sans hachage, T135, T136), Group (et ses droits), Permission (S-8, T138), SiteAutorise, Commande, LigneCommande (sans la création ni ses premières lignes, T80) | ADR 0005, S-8 |
| code immuable ; nature d'un site immuable ; parent d'un dépôt de nature magasin (B2) | Site, Article | conventions ; message « entrepôt » : `referentiels/0004` (E-30) |
| code immuable | Client | ADR 0018 ; `referentiels/0002` (M-16) |
| nom immuable | Unite | ADR 0017 ; `referentiels/0002` (M-16) |
| refus de DELETE et du changement d'identifiant (TRUNCATE permis) | Site, Article, Client, Unite | T46, décision du porteur du 2026-11-23 ; Unite par M-16 |
| unité figée dès le premier mouvement (B1) | Article | H14 ; posé par la migration de `stock` (T54) |
| archivage refusé tant qu'il reste un solde ou du transit entrant (B3) | Site, Article | H44 ; posé par la migration de `stock` (T54) ; transit sortant (envoi non reçu, hors envoi remplacé) par `stock/0004` (T97) et `stock/0007` (T606), reste à livrer en M-7 |
| archivage refusé tant qu'il reste un reste à livrer (article) ou une commande non soldée (magasin) (B3) | Article, Site | H44, H55 ; posé par la migration de `commandes` (M-7, T104) ; reste étendu à l'annulé par M-8 (T107), au repris par M-9 |
| archivage refusé tant qu'il reste une commande non soldée (B3) | Client | H44 ; posé par la migration de `commandes` (T83) |
| verrou partagé de l'article et du site, refus d'un mouvement sur un archivé | Mouvement | T56 |
| site de la livraison : magasin de la commande ou l'un de ses dépôts, à l'insertion | Livraison | ADR 0015 ; `commandes/0006` (M-15) ; message « entrepôts » : `commandes/0011` (E-30) |
| commande figée dès que `figee_le` est posée (B10) | Commande, LigneCommande | H6, ADR 0008 |
| site d'une ligne : magasin de la commande ou l'un de ses dépôts, à l'insertion et au changement ; jamais un magasin qui ne vend pas son stock | LigneCommande | ADR 0022 ; `commandes/0008` (M-21) ; ADR 0023, `commandes/0010` (M-22) ; message « entrepôts » : `commandes/0011` (E-30) |
| magasin inséré sans `vend_son_stock` : vrai ; dernier dépôt non archivé d'un magasin non archivé : ni archivé, ni rattaché ailleurs | Site | ADR 0023 ; `referentiels/0003` (M-22) |
| date de saisie imposée (heure de l'insertion), sauf auteur superutilisateur | Commande | H58, T170 ; M-13 (M-12 pour Operation) |
| refus de DELETE, figée ou non | Commande | M-13, H51 |
| référence non vide (`''` refusée, nulle permise) | Commande | ADR 0019 ; `commandes/0007` (M-17) |
| refus de DELETE ; refus de UPDATE une fois validé ou rejeté ; lignes figées avec lui | Deplacement, LigneDeplacement | ADR 0024 ; `stock/0008` (M-23) |
| journal d'audit | Deplacement, LigneDeplacement | ADR 0005, 0024 ; `stock/0008` (M-23) |
| refus de DELETE ; inventaire clos figé ; ligne figée une fois validée ou l'inventaire clos | Inventaire, LigneInventaire | ADR 0025 ; `stock/0009` (M-24) |
| journal d'audit | Inventaire, LigneInventaire | ADR 0005, 0025 ; `stock/0009` (M-24) |
| refus de DELETE (TRUNCATE permis) | Societe | ADR 0029 ; `referentiels/0005` (M-26) |
| journal d'audit, le logo remplacé par sa taille et son empreinte (`referentiels_societe_journaliser()`) | Societe | ADR 0005, 0029 ; `referentiels/0005` (M-26) |
| après la V1 : refus de DELETE, et de UPDATE une fois décidé | BrouillonCommande | ADR 0006 |
| après la V1 : refus de UPDATE et de DELETE | LigneBrouillonCommande | ADR 0006 |
| après la V1 : journal d'audit | JetonMCP | ADR 0005, 0006 |

## Droits par geste

Chaque droit se déclare dans le modèle de son application. La répartition
par groupe est une proposition : un superutilisateur l'ajuste dans l'admin.
Les rapports suivent le périmètre des sites, sans droit à part, sauf le
journal d'audit. Trois groupes : « Gestionnaire de magasin »,
« Gestionnaire d'entrepôt » (nommé « Gestionnaire de dépôt » avant S-13 ;
`initialiser_groupes` renomme le groupe déjà créé, membres et droits gardés)
et « Chef ». L'administrateur de H38 est un superutilisateur, sans groupe
(ADR 0010) ; l'admin des comptes et des groupes n'est ouverte qu'aux
superutilisateurs (T128).

| Droit | Geste | Magasin | Entrepôt | Chef |
|---|---|---|---|---|
| `referentiels.gerer_sites` | créer, modifier, archiver un site | | | superutilisateurs seuls (T131) |
| `referentiels.gerer_societe` | modifier la fiche de la société et son logo (ADR 0029) | | | superutilisateurs seuls |
| `referentiels.gerer_articles` | créer, modifier, archiver un article | | | oui |
| `referentiels.gerer_clients` | créer, modifier, archiver un client | oui | | oui |
| `referentiels.importer_referentiels` | importer articles et clients (H23) | | | oui |
| `comptes.acces_tous_sites` | agir sur tous les sites, présents et futurs (ADR 0002) | | | oui |
| `commandes.saisir_commande` | créer et modifier une commande (H6) | oui | | oui |
| `commandes.livrer` | livrer (H2) | oui | | oui |
| `commandes.annuler_non_livre` | annuler le non-livré (H5), au chef seul (H59) | | | oui |
| `commandes.recevoir_retour` | enregistrer un retour (H13) | oui | | oui |
| `stock.saisir_entree` | enregistrer une entrée (H8) | oui | oui | oui |
| `stock.envoyer_transfert` | préparer et modifier un déplacement depuis ses sites (ADR 0024) | oui | oui | oui |
| `stock.valider_deplacement` | valider ou rejeter un déplacement, le sien compris (ADR 0024) | | | oui |
| `stock.recevoir_transfert` | recevoir (H11) | oui | oui | oui |
| `stock.saisir_inventaire` | ouvrir un inventaire, compter et recompter ses lignes (ADR 0025, T840) | | | oui |
| `stock.valider_inventaire` | valider les lignes comptées, clore un inventaire (ADR 0025, T840) | | | oui |
| `stock.corriger_stock` | corriger le stock (H9) | | | oui |
| `stock.importer_stock_initial` | importer le stock initial (H10) | | | oui |
| `stock.antidater` | saisir à la date de la veille ou de l'avant-veille, sur ses sites (H35 révisée le 2026-12-03) | | | superutilisateurs seuls, qui le donnent à une personne |
| `stock.antidater_long` | saisir jusqu'à sept jours en arrière (H35 révisée le 2026-12-03, T34) | | | superutilisateurs seuls, qui le donnent à une personne |
| `comptes.voir_stock_tous_sites` | lire le stock de tous les sites (H18) | | | compris dans « tous les sites » |
| `audit.voir_journal_audit` | lire le journal d'audit | | | oui |
| `assistant.utiliser_mcp` (après la V1) | avoir un jeton et passer par le MCP (ADR 0006) | | | |
| `assistant.valider_brouillon` (après la V1) | valider ou rejeter un brouillon à l'écran (décision du porteur) | | | oui |

`utiliser_mcp` n'est donné à personne par défaut ; un superutilisateur
l'attribue quand le MCP est allumé.

Décidé par le porteur le 2026-12-03 (H35 révisée) : la saisie prend la date du
jour, plus tôt le même jour compris ; aucun groupe proposé ne reçoit `antidater`
ni `antidater_long`, et `initialiser_groupes` les retire des trois groupes
proposés. Le superutilisateur peut les donner à une personne, ou à un groupe
hors des trois, dans l'admin ; il change une date par « annuler et remplacer »
(ADR 0020). Avant, depuis le 2026-11-22 : les gestionnaires antidataient sur
leurs sites, pour la veille et l'avant-veille ; le chef gardait sept jours.

## Ce qui n'est pas une table

- Stock à une date, stock total, transit, reste à livrer, écart d'un
  transfert, état d'un transfert : calculés (ADR 0004, règles de
  `backend/metier/`).
- Groupes et droits : `auth.Group` et `auth.Permission` (ADR 0001).
- Rapports : des requêtes ; l'export Excel vient de la même requête que
  l'écran.
- Fichiers importés : ils restent sur le disque du serveur ; l'opération
  garde leur nom et leur empreinte.
- Fournisseurs, prix, livreurs, véhicules, inventaire complet : hors
  périmètre (cadrage).

## Volumes et ordre de création

| Table | Volume attendu (H16) |
|---|---|
| Mouvement | 1 à 2 millions de lignes par an |
| LigneCommande | 1,1 à 1,8 million par an |
| Operation | 300 000 à 500 000 par an |
| Commande | 110 000 à 180 000 par an |
| JournalAudit | quelques dizaines de milliers par an |
| Site, Article, Client, SiteAutorise, Solde | moins de 130 000 lignes en tout |
| EchecConnexion | quelques lignes ; purgée à chaque échec noté |

Une migration par tâche (`docs/plan/taches.md`) : S-2 Site, Article,
Client ; S-3 SiteAutorise ; S-4 JournalAudit et ses déclencheurs ; M-2
Operation, Mouvement, Solde ; M-6 Commande, LigneCommande ; M-7 Livraison,
LigneLivraison ; M-8 Annulation, LigneAnnulation ; M-9 Retour, LigneRetour ;
M-10 Transfert, Reception ; M-23 Deplacement, LigneDeplacement (`stock/0008`) ; M-24 Inventaire, LigneInventaire (`stock/0009`) ; S-9 EchecConnexion (`comptes/0004`) ; M-26 Societe (`referentiels/0005`). Les déclencheurs d'audit des tables qui
existent avant S-4 sont posés par la migration de S-4 ; Commande et
LigneCommande posent le leur en M-6. Après la V1 : A-8 JetonMCP ; A-10
BrouillonCommande et LigneBrouillonCommande.
