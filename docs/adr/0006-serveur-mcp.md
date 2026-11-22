# ADR 0006 — Serveur MCP dans le produit, lecture et écriture très restreintes

Statut : proposé le 2026-11-22 | accepté le 2026-11-22, avec les avis de l'assistant sur les points à trancher (marque M1, jetons J, garde-fous, données D2)

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Demande du porteur, le 2026-11-22, transmise par la session parente :
« un serveur mcp dans un adr », « mcp lecture ecriture tres resteindre ».
Le serveur sert le produit : un assistant IA interroge Bayala Stock et peut
proposer des écritures. Ce n'est pas un outil de développement. MCP (Model
Context Protocol) est le protocole par lequel un client IA appelle les
« outils » qu'un serveur expose.

**Décidé par le porteur le 2026-11-22** (ses mots entre guillemets) :
1. « Brouillon validé par un humain » : toute écriture faite par MCP crée un
   brouillon. Ni le stock ni les commandes ne changent tant qu'une personne
   ne l'a pas validé.
2. « Droit dédié pour valider les brouillons ».
3. Une opération saisie à l'écran ne porte aucune mention : seule l'origine
   MCP est marquée.
4. « une fonctionnalité a prevoir on le desactive par defaut meme » : le MCP
   vient après la V1 et reste éteint tant qu'on ne l'active pas
   explicitement.

Contraintes :
- le serveur seul juge (`CONTEXT.md`) : un outil MCP passe par les mêmes
  services et les mêmes requêtes que l'API, jamais par l'ORM en direct, et il
  reste dans les droits et les sites autorisés de l'utilisateur (ADR 0002) ;
- une opération ne change jamais (ADR 0003) : un brouillon ne peut pas être
  une opération « en attente » qu'on validerait ensuite ;
- la session Django par cookie ne sert pas un client MCP : il faut une autre
  authentification ;
- Django tourne en WSGI sous gunicorn (ADR 0001), le SDK MCP officiel en
  ASGI ;
- les noms et téléphones des clients partiraient chez le fournisseur d'IA
  (H27, H39) ;
- le client IA n'est pas choisi (H41) : c'est lui qui imposera le mode
  d'authentification.

Vérifié le 2026-11-22 (PyPI, GitHub) :
- spécification MCP : dernière révision 2026-07-28 ; les précédentes sont
  2025-11-25, 2025-06-18, 2025-03-26 et 2024-11-05 ;
- SDK Python officiel `mcp` : 2.3.0, du 2026-10-02. La ligne 2.x existe
  depuis la 2.0.0 du 2026-07-28 ; d'après ses notes de version, elle parle
  la révision 2026-07-28 et sert encore les clients des révisions de 2025.
  La ligne 1.x est encore maintenue (1.30.0, du 2026-09-07). Python 3.14
  déclaré ; pydantic 2.12 ou plus exigé (verrouillé ici : 2.14.4) ;
- uvicorn : 0.54.0, du 2026-09-25 ;
- django-mcp-server : 0.5.7, du 2025-10-10 ; déclare Django 4 et 5
  seulement, et dépend de Django REST Framework ;
- fastmcp : 4.2.4, du 2026-11-21 ;
- django-oauth-toolkit : 3.4.1, du 2026-08-21 ; déclare Django jusqu'à 6.0,
  pas 6.1.

## Options : comment servir le MCP

| | A. SDK officiel `mcp`, dans un processus ASGI à part | B. django-mcp-server, dans Django | C. Gestionnaire JSON-RPC minimal, écrit dans Django |
|---|---|---|---|
| Principe | un petit programme lance le serveur du SDK sous uvicorn, sur un port local ; il appelle `django.setup()` puis les services ; Caddy lui transmet `/mcp` | une vue Django fournie par le paquet expose les outils | une vue Django répond à `tools/list` et `tools/call` en Streamable HTTP, sans état |
| Apprentissage | moyen : le SDK, l'asynchrone, `sync_to_async` | faible | moyen : lire la spécification |
| Exploitation | un service de plus (uvicorn), une route Caddy | rien de plus | rien de plus |
| Maturité | SDK officiel, stable, qui suit chaque révision | Django 6 non déclaré, dernière version il y a treize mois, tire DRF | à nous de suivre cinq révisions en deux ans |
| Agent de code | bon : API documentée | moyen | bon à écrire, risqué à tenir |
| Plus gros risque | les gardes de Django (middleware, session) n'existent pas dans ce processus : à refaire et à tester | paquet abandonné ; DRF en plus pour rien | un client d'une autre révision échoue, et on ne le voit qu'en production |

Écartées sans tableau :
- fastmcp 4.2.4 : sorti la veille, et le SDK officiel contient déjà un
  serveur de haut niveau ;
- laisser le client IA appeler l'API REST existante : le modèle n'aurait pas
  de description d'outils, et la session par cookie ne s'y prête pas.

## Décision

On retient A : un serveur MCP dans une application Django `assistant` (T29),
servi par le SDK officiel `mcp` 2.x sous uvicorn, dans un processus à part
que Caddy atteint par `/mcp`. Il est éteint par défaut. Il lit par une
liste blanche d'outils et n'écrit que des brouillons, qu'une personne
munie du droit dédié valide à l'écran.

| Brique | Version vérifiée le 2026-11-22 | Fin de support | Remarque |
|---|---|---|---|
| SDK `mcp` | 2.3.0 (2026-10-02) | pas de calendrier publié | à revérifier au début de A-9, qui vient après la V1 |
| uvicorn | 0.54.0 (2026-09-25) | pas de calendrier publié | idem |
| Spécification MCP | révision 2026-07-28 | sans objet | le SDK 2.x sert aussi les clients de 2025 |

Le détail :
- **Éteint par défaut.** Le réglage `BAYALA_MCP` est lu par `lire_booleen`,
  avec `0` par défaut. À `0`, le processus MCP refuse de démarrer et dit
  pourquoi, aucun jeton ne peut être créé, et Caddy n'a pas de route `/mcp`.
  Allumer le MCP est un geste explicite de déploiement (tâche D-10), noté.
- **Le brouillon n'est pas une opération** (choix de modèle, T31). La
  demande portait sur un état « brouillon » des opérations concernées. Or une
  opération ne change jamais (ADR 0003). Le brouillon vit donc dans ses
  propres tables et ne crée ni commande ni mouvement ; sa validation appelle
  le service normal, qui crée la commande comme à l'écran. L'effet voulu est
  le même : rien ne bouge avant la validation.
- **Créer un brouillon** (outil d'écriture) : le jeton appartient à un
  utilisateur qui a le droit `assistant.utiliser_mcp` et, en plus, le droit
  du geste (`saisir_commande`) sur le site du brouillon (filtre central).
  Sans cette seconde condition, le MCP permettrait de saisir par
  procuration. Les contrôles de forme (quantités, article et client actifs)
  s'appliquent dès la création. Le brouillon garde le demandeur, le jeton et
  la date.
- **Valider ou rejeter**, à l'écran et jamais par MCP : il faut le droit
  `assistant.valider_brouillon`, le droit du geste et le site autorisé. La
  validation rejoue tous les contrôles à son heure par le service normal
  (archivage du client et des articles, droits, sites ; le stock aussi pour
  une écriture qui en bouge) ; la commande créée a pour auteur la
  personne qui valide. Si un contrôle échoue, la validation est refusée avec
  la raison, et le brouillon reste en attente : on peut alors le rejeter,
  avec un motif. Un brouillon décidé ne change plus (déclencheur). Le
  demandeur peut-il valider son propre brouillon ? Voir H40.
- **L'auteur du journal d'audit** : ce processus n'a pas le middleware de
  Django ; chaque appel d'outil pose `bayala.auteur_id` à l'utilisateur du
  jeton (ADR 0005), dans sa transaction.
- **L'asynchrone** : l'ORM refuse d'être appelé depuis une boucle
  asynchrone (`SynchronousOnlyOperation`). Chaque outil appelle le service
  par `sync_to_async` (asgiref, déjà verrouillé en 3.13.0).
- **Le balayage des outils** : comme les routes (ADR 0002), chaque outil
  déclare son droit et d'où vient son site. Un test énumère les outils
  enregistrés et échoue si l'un n'a pas de porte, ou s'il répond sans le
  droit ou hors des sites autorisés.

### La marque de l'origine MCP (à trancher)

| | M1. Le lien vit dans le brouillon | M2. Colonne `brouillon` facultative sur Commande | M3. Booléen `origine_mcp` sur Commande |
|---|---|---|---|
| Ce qui change dans les tables de la V1 | rien | une colonne, nulle pour tout ce qui vient de l'écran | une colonne |
| Trace complète (demandeur, jeton, date, qui a validé) | oui, par le brouillon | oui | non : il faut retrouver le brouillon autrement |
| « Cette commande vient-elle du MCP ? » | lien inverse, un-à-un | lecture directe | lecture directe |

Avis : M1 (T30). Le MCP vient après la V1 : rien n'est ajouté aux tables de
la V1, et une commande saisie à l'écran ne porte rien, comme l'a demandé le
porteur.

### L'authentification (à trancher)

| | J. Jetons personnels | O. OAuth 2.1, comme le prévoit la spécification MCP |
|---|---|---|
| Principe | un jeton par utilisateur et par client, montré une seule fois, gardé haché (SHA-256), valable 90 jours au plus, révocable ; envoyé dans l'en-tête `Authorization: Bearer` | Bayala Stock devient serveur d'autorisation, ou en délègue un : enregistrement des clients, consentement, jetons d'accès courts |
| Dépendance | aucune | django-oauth-toolkit 3.4.1, qui ne déclare pas encore Django 6.1 |
| Ce qu'il faut | une table `JetonMCP`, gérée dans l'admin (H38) | un serveur d'autorisation complet, des écrans de consentement |
| Plus gros risque | un jeton copié reste valable jusqu'à son expiration ou sa révocation | complexité ; une dépendance en retard sur Django |

Avis : J (T32). Pour 30 comptes, un jeton haché, court et révocable suffit.
Si le client IA retenu n'accepte que OAuth (H41), un nouvel ADR ajoute O.

### Garde-fous complémentaires (à trancher)

| Garde-fou | Option | Avis |
|---|---|---|
| Liste blanche des écritures | « proposer une commande », et rien d'autre : ni livraison, ni annulation, ni correction, ni transfert | oui : une commande ne bouge aucun stock, même validée ; chaque écriture de plus demande sa table de brouillon et un ADR |
| Liste blanche des lectures | chercher un article ; stock d'un article sur les sites autorisés ; chercher un client ; commandes ouvertes et reste à livrer ; état d'un brouillon | oui ; ni journal d'audit, ni fiche article avec les noms des employés |
| Droit d'accès au MCP | `assistant.utiliser_mcp`, donné à personne par défaut | oui |
| Un droit par outil | un droit Django pour chaque outil | non pour commencer : `utiliser_mcp` et le droit du geste suffisent ; à revoir si un outil sensible arrive |
| Plafond | au plus 20 brouillons en attente par jeton ; au-delà, refus | oui : il se compte dans la table, sans outil de plus |
| Limite de débit | dans Caddy ou dans l'application | non pour commencer : Caddy n'en a pas sans module, et le plafond couvre l'abus d'écriture |

### Les données personnelles (à trancher, H39)

| | D1. Tout : nom, téléphone, quartier | D2. Nom et quartier, jamais le téléphone | D3. Aucun nom : l'identifiant seul |
|---|---|---|---|
| Ce que reçoit le fournisseur d'IA | toutes les données du client | de quoi reconnaître le client | rien de personnel |
| Usage | complet | suffit pour proposer une commande | le modèle ne reconnaît plus « Moussa de Badalabougou » |

Avis : D2. Le modèle doit reconnaître le client pour proposer une commande ;
le téléphone n'y sert pas. C'est au porteur de décider.

## Justification

1. Les quatre décisions du porteur sont tenues : le brouillon garde une
   personne maîtresse de toute écriture, et l'interrupteur garde la V1
   intacte.
2. Le SDK officiel suit la spécification, qui a connu cinq révisions en deux
   ans ; on ne la réécrit pas.
3. Le processus à part n'ajoute ni asynchrone ni route au Django en WSGI.
4. Mêmes services, même filtre central : aucune règle nouvelle, aucune porte
   dérobée.
5. Le brouillon dans ses propres tables respecte l'ADR 0003 sans exception.
6. Des jetons hachés, courts et révocables suffisent pour 30 comptes, sans
   dépendance.

## Conséquences

Positives :
- l'assistant lit le stock et prépare des commandes, qu'une personne relit
  et valide ;
- rien ne s'écrit sans validation humaine ;
- éteint, le produit est exactement la V1.

Négatives :
- un processus et une route de plus à exploiter quand le MCP est allumé ;
- les dépendances que tire le SDK : mcp-types, starlette, sse-starlette,
  httpx2, pyjwt[crypto], opentelemetry-api, jsonschema, python-multipart, et
  pywin32 sous Windows ; plus uvicorn ;
- les gardes de Django (middleware d'auteur, session) sont à refaire dans ce
  processus, et à tester ;
- trois tables de plus après la V1 (`schema-donnees.md`, tables 20 à 22) ;
- ce que lisent les outils part chez le fournisseur d'IA du client ; la
  liste blanche et H39 fixent quoi ;
- la spécification change souvent : chaque mise à jour du SDK se vérifie ;
- un brouillon peut devenir invalide avant sa validation (client ou article
  archivé entre-temps, droit retiré) : la validation est refusée, et il faut
  le rejeter.

## Contre-argument conservé

C, le gestionnaire minimal dans Django, n'ajoute ni processus ni
dépendance : tout reste dans le WSGI, avec le middleware, les transactions
et les tests habituels, et un serveur limité aux outils et sans état tient
en peu de code. Il n'a pas gagné parce que la spécification a connu cinq
révisions en deux ans, dont celle du 2026-07-28 qui change la mise en
relation. Le SDK sert toutes ces révisions depuis un seul serveur ; à la
main, il faudrait suivre chacune seul.

## Conditions de reconsidération

- Le client IA retenu n'accepte que OAuth (H41) : un nouvel ADR.
- Le porteur veut d'autres écritures que la commande : un ADR par écriture,
  avec sa table de brouillon.
- Le SDK 2.x n'est plus maintenu, ou une révision de la spécification casse
  les clients.
- Django passe en ASGI pour une autre raison : le serveur MCP peut rentrer
  dans le même processus.
- Un jeton fuit, ou le MCP sert à un abus.
- H39 change (données personnelles).
