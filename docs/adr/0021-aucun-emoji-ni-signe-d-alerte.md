# ADR 0021 — Aucun emoji ni signe d'alerte dessiné dans l'application

Statut : proposé le 2026-11-29 ; accepté le 2026-11-29 (porteur : « Oui, option B »)

Complète l'ADR 0013 et restreint T229 (icônes dessinées des maquettes) ; ni l'un ni
l'autre n'est réécrit.

## Contexte

Le porteur, le 2026-11-29 : « enlève les emoji à la con », puis, à la lecture de
l'inventaire : « les signes de danger ou d'alertes je parle de ça ».

Inventaire du 2026-11-29 :

- **Aucun emoji Unicode** : ni dans les 420 fichiers suivis de main, ni sur une autre
  branche, ni dans la base de développement ; seul U+2194 (flèche double, propriété
  `Extended_Pictographic`) paraît dans une doc, l'ADR 0019, ligne 84.
- **Les signes d'alerte sont dessinés**, par `components/Icone.tsx` (T229) :
  - `components/ui/alert.tsx:25-30,48` : un triangle sur les 54 messages d'attention
    et de refus, une coche sur les messages de succès, un chevron sur ceux
    d'information (77 messages dans 36 écrans) ;
  - un triangle devant l'erreur de champ de `pages/articles/FormulaireArticle.tsx:198`,
    `pages/referentiels/Formulaire.tsx:45`, `pages/sites/FormulaireSite.tsx:40`.
- **Admin Django** (E-14, superutilisateur seul) : les icônes des messages (triangle,
  croix, coche, « i »), que `static/bayala/admin.css:50-54` choisit ; les colonnes
  oui/non « archive » (`referentiels/admin.py:19,42,60,71`) et « en_transit »
  (`stock/admin.py:58`), que Django dessine en coche verte et croix rouge avec le texte
  de remplacement « True » ou « False », en anglais : l'état n'y est dit par aucun mot.
- **Hors de la demande** : les pictogrammes du menu, des tuiles de l'accueil, de
  l'en-tête, des quatre boutons sans texte (menu, fermer, retirer), le logo.

Contraintes : l'état se dit en mots, la couleur le redouble (règle 7 de
`docs/interface.md`, critère 1.4.1) ; AA partout (`CONTEXT.md`) ; aucune dépendance
(règle 9). Relu le 29 : les messages d'attention et de refus titrés nomment leur
problème en mots (« Import refusé », « La fiche n'a pas pu être lue. », « Les chiffres
écrits diffèrent du fichier ») ; une quinzaine, sans titre, montrent un texte souvent
reçu du serveur (`rapports/ErreurRapport.tsx`, les rapports, la connexion), à relire un
par un. L'erreur de champ est rouge, en gras, sous le
champ, au rôle `alert` ; l'aide voisine est grise, plus petite, maigre. Une session
refait en ce moment les formulaires de `frontend/`.

## Options

Les trois options ajoutent le même verrou contre les emojis (voir Décision).

| | A. Triangle seul retiré | B. Tous les signes des messages retirés | C. B, plus les pictogrammes décoratifs |
|---|---|---|---|
| À l'écran | triangle ôté des messages d'attention, de refus et des erreurs de champ ; coche et chevron gardés | aucun signe dans un message ni sous un champ ; admin : messages sans icône, colonnes en « Oui » / « Non » | B, et menu, tuiles, en-tête sans pictogramme |
| Apprentissage | nul | nul | nul |
| Exploitation | `alert.tsx`, trois formulaires, `admin.css` | idem, et deux `admin.py`, trois tracés de moins | idem, et `Coque.tsx`, `menu.ts`, `Accueil.tsx`, quinze tracés de moins |
| Maturité | CSS, React et Django déjà là | idem | idem |
| Facilité pour un agent | grande | grande : `tsc` refuse un tracé retiré | grande, plus de fichiers et de tests |
| Plus gros risque | un succès garde son signe, un refus n'en a plus : l'écran se contredit | un message qui ne nomme pas l'échec ne se distingue plus que par sa couleur | va au-delà de la demande (règle 9) ; l'accueil se repère moins vite |

## Décision

Option B, proposée : rien de ce que l'application montre ou produit ne contient
d'emoji, et aucun message ni erreur ne porte de signe dessiné (triangle, croix, coche,
chevron) ; l'état se dit en mots, le cadre coloré et le gras le redoublent. Les autres
pictogrammes restent. Aucune version : aucune dépendance.

Ce que la règle couvre et comment elle se tient :

- **Couvert** : `frontend/src`, `frontend/index.html`, `backend/` (code, gabarits,
  styles, messages, rapports, exports Excel, imports), `scripts/`. **Hors** : `docs/`
  (les ADR ne se réécrivent pas) et les données saisies ou importées par les
  utilisateurs : les refuser serait une règle de saisie du serveur, une autre décision.
- **Verrou des emojis** : `scripts/sans_emoji.py`, en Python standard comme
  `mesurer_contexte.py`, lancé par `verifier.ps1` et `verifier.sh` ; il refuse les
  points de code `Extended_Pictographic` et le sélecteur U+FE0F, écrits en
  hexadécimal (aucun emoji littéral dans le script ni dans cet ADR), et cite fichier et ligne.
- **Verrou des signes** : `alert.tsx` n'affiche plus d'icône, et un test vérifie qu'un
  message ne contient aucun `svg` ; `alerte`, `coche` et `chevron` quittent `TRACES`
  dans `Icone.tsx`, si bien que `tsc` refuse leur retour.
- **Ce qui remplace le signe** : l'erreur de champ reste en gras (le repère non coloré
  du critère 1.4.1) ; un message sans titre dont le texte, reçu du serveur, ne dit pas
  l'échec reçoit un titre qui le dit (« Le rapport n'a pas pu être lu. »).
- **Admin** : les cinq variables `--message-*-icon` d'`admin.css` passent à `none` ; les
  colonnes « archive » et « en_transit » s'affichent en « Oui » / « Non », en texte.
- **`CONTEXT.md`** (120 lignes sur 120) : la règle entre dans la ligne « Lisibilité »
  de la section Interface, sans ligne de plus : « ni emoji ni signe d'alerte dessiné,
  l'état se dit en mots (ADR 0021) ».
- **Ordre** : `components/Saisie.tsx` et les trois formulaires sont dans la refonte en
  cours ; elle applique la règle, ou le nettoyage vient après sa fusion.

## Justification

1. La demande du porteur, précisée : les signes de danger et d'alerte.
2. Critère 1.4.1 et règle 7 : le signe n'a jamais porté le sens seul ; les mots le
   disent, le cadre coloré et le gras le redoublent sans lui.
3. Tous les signes plutôt que le triangle seul : un message a la même allure quel que
   soit son état, et l'écran ne garde pas une coche en face d'un refus sans signe.
4. Admin : la coche et la croix au texte « True » / « False » sont le seul porteur de
   l'état dans les colonnes (critères 1.1.1, 3.1.2) ; en mots, le défaut disparaît.
5. Aucune dépendance ; un verrou, parce qu'un assistant de code ajoute volontiers un
   emoji à un message de succès et qu'une règle que rien ne vérifie finit oubliée.

## Conséquences

Positives : messages plus sobres ; colonnes de l'admin lisibles en français ; trois
tracés de moins ; une règle vérifiée à chaque `verifier`.

Négatives : un refus se repère par ses mots et sa couleur, plus par un signe : un peu
plus lent d'un coup d'œil, surtout pour qui distingue mal le rouge ; l'écran s'écarte
des maquettes de `docs/maquettes/` ; une étape de plus dans `verifier` ; `alert.tsx`,
les trois formulaires, `admin.css`, deux `admin.py` et leurs tests à reprendre ; la
règle ne protège pas d'un emoji tapé dans un nom d'article.

## Contre-argument conservé

Le triangle d'avertissement est le signe de danger le plus répandu : il fait repérer un
refus sans lire, même à qui distingue mal le rouge. Il n'a pas gagné : le porteur le
juge inutile ; chaque refus dit son problème en mots, en gras, dans un cadre coloré ;
le cadrage ne parle pas d'utilisateurs qui ne lisent pas.

## Conditions de reconsidération

- Aux essais de D-8, un utilisateur passe à côté d'un refus ou croit avoir réussi.
- Un message s'affiche sans mot qui dise l'échec.
- Le porteur demande aussi le retrait des pictogrammes du menu et des tuiles (option C).
