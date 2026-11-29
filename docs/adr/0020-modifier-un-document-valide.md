# ADR 0020 — Modifier un document validé, par le superutilisateur

Statut : proposé le 2026-11-29 ; accepté le 2026-11-29 (porteur : « Superutilisateur seul »)

Un ADR s'écrit avant la mise en œuvre, est numéroté dans l'ordre, et ne
se réécrit jamais : pour changer d'avis, on écrit un nouvel ADR qui
remplace celui-ci et on le dit dans les deux statuts.

## Contexte

Règle 7 (`CLAUDE.md`) et H24 : rien de validé ne se modifie ni ne
s'efface ; une erreur se répare par un geste inverse tracé (correction,
retour pour erreur de saisie, annulation du non-livré). La base le tient
par ses déclencheurs : opérations et mouvements en insertion seule
(ADR 0003), soldes tenus par la base (ADR 0004), commande figée à sa
première livraison (ADR 0008).

Le porteur, le 2026-11-29, à propos de la référence d'une commande
(ADR 0019) : « tous les documents sont modifiable par un superutilisateur
et dans le journal », puis « on deroge cette regle pour un
superutilisateur ou un droit je sais pas ». Le cas concret qui motive la
demande n'est pas encore dit (quantité, article, client, date, site ?).

Contraintes :

- Le stock d'une date passée se calcule par les mouvements jusqu'à cette
  date ; le serveur refuse tout stock négatif, même passé (ADR 0004).
  Changer une quantité d'hier change le stock de chaque jour depuis.
- Une livraison touche le reste à livrer de sa commande, un retour sa
  livraison, une réception son envoi : une modification se propage.
- L'ADR 0003 avait écarté une nature « contre-passation » parce que
  « personne ne l'a demandée » et prévu qu'« elle pourra venir par un
  ADR » : c'est ce cas.
- Le journal d'audit (ADR 0005) couvre les référentiels, les droits et
  les commandes, pas les opérations.

## Options

### A. Comment on modifie

| | Modification en place (`UPDATE`), avant et après au journal d'audit | **Annuler et remplacer : le serveur écrit, dans une transaction, la contre-passation de l'original et le document corrigé, liés** (recommandé) |
|---|---|---|
| Coût d'apprentissage | élevé : lever l'insertion seule sur huit tables, recalculer soldes, restes et états en cascade | moyen : une nature « contre-passation » et un lien « remplace » ; tout le reste passe par les services existants |
| Coût d'exploitation | un rapport imprimé hier ne se retrouve plus ; l'audit seul dit ce qui a changé | l'original reste lisible, barré « remplacé par … » ; chaque étape a son numéro (ADR 0018) |
| Maturité, risque | les soldes et le reste à livrer peuvent diverger des mouvements ; `verifier_soldes` le dirait trop tard | patron de la comptabilité (contre-passation) ; les soldes restent la somme des mouvements |
| Facilité pour un agent | migrations délicates sur des déclencheurs en production | un service de plus qui appelle les services existants ; les contrôles (stock, droits, sites) se rejouent seuls |
| Plus gros risque | stock passé réécrit en silence, invariants cassés | une modification refusée parce que le document corrigé rend un stock passé négatif : c'est voulu, le serveur dit pourquoi |

### B. Qui peut modifier

| | **Le superutilisateur seulement** (choix du porteur) | Un droit dédié, `stock.modifier_document`, donné par groupe (recommandé par l'assistant) |
|---|---|---|
| Coût d'exploitation | il faut le compte de l'administrateur technique pour une erreur de saisie | le porteur donne le droit au chef, à qui il veut, et le retire |
| Traçabilité | l'auteur est « admin », souvent partagé | l'auteur est la personne ; le droit donné passe au journal d'audit |
| Risque | un compte à tout faire sert au quotidien | un droit de plus à surveiller ; le superutilisateur l'a de toute façon |

Écarté sans tableau : effacer un document (même par un superutilisateur)
— un document effacé ne s'explique plus ; « annuler et remplacer » sans
document corrigé fait la même chose en gardant la trace.

## Décision

Accepté par le porteur le 2026-11-29 : la règle 7 connaît une
dérogation, « annuler et remplacer », réservée au superutilisateur actif
(`is_superuser`), sans droit dédié ni groupe. Le serveur écrit, dans une seule transaction, la
contre-passation de l'original (mêmes lignes, signes inverses, à la date
réelle de l'original) et le document corrigé, lié à l'original ; motif
obligatoire ; tous les contrôles habituels se rejouent (stock jamais
négatif, même passé ; sites ; restes de la commande). L'original reste
visible, marqué « remplacé par … ». Le document corrigé peut porter une
autre date réelle que l'original : changer la date d'un document validé
est réservé au superutilisateur (précision du porteur, le même jour :
« et le changement de date seul le superutilisateur ») ; la date de
saisie ne change jamais, et la saisie ordinaire garde sa règle de date
(H35). Aucune ligne existante n'est jamais
modifiée ni effacée. Aucune dépendance, aucune version.

## Justification

1. Le porteur veut pouvoir « modifier » ; l'écran le permet, sans que la
   base réécrive le passé.
2. Les soldes restent la somme des mouvements (ADR 0004) : aucun
   recalcul en cascade, aucun invariant levé.
3. Chaque étape a un auteur, une date de saisie, un motif et un numéro :
   la traçabilité, promesse du cadrage, en sort renforcée.
4. Le superutilisateur seul, choix du porteur : un seul compte, connu,
   peut réécrire l'histoire ; personne d'autre ne l'obtient par un groupe.
   L'auteur de chaque contre-passation reste ce compte, avec date et motif.
5. La contre-passation était prévue par l'ADR 0003 comme évolution
   possible : on suit le chemin déjà tracé.

## Conséquences

Positives : un bouton « Modifier » sur les documents pour le
superutilisateur ;
historique complet ; aucun déclencheur d'insertion seule n'est levé ;
les rapports passés s'expliquent par les contre-passations.

Négatives : le superutilisateur, compte de l'administrateur technique, sert
aussi à corriger les saisies ; si plusieurs personnes le partagent,
l'auteur réel d'une modification se perd. Une nature `contre_passation` et un lien `remplace` (une
migration `stock`, une `commandes`) ; un service par sorte de document
(livraison, retour, entrée, correction, envoi, réception, stock initial,
annulation) ; les rapports et le journal des mouvements montrent deux
lignes de plus par modification ; un rapport imprimé avant la
modification diffère du rapport d'après (la contre-passation l'explique) ;
certaines modifications restent refusées (stock passé négatif, envoi déjà
reçu dont on change les quantités sans toucher à la réception).

## Contre-argument conservé

« Une modification en place est plus simple à comprendre : on change le
chiffre et c'est tout. » Pour l'utilisateur, l'écran est le même ; c'est
la base qui diffère. Une modification en place réécrit le stock passé
sans geste visible, oblige à lever les protections de la base sur huit
tables et à recalculer soldes et restes : plus de risque pour le même
geste à l'écran.

## Conditions de reconsidération

- Le cas concret du porteur ne se règle pas par annuler et remplacer
  (exemple : changer l'auteur ou la date de saisie, que rien ne doit
  changer).
- Le pilote (D-8) montre des modifications quotidiennes : la saisie est à
  revoir avant de multiplier les contre-passations.
- Le compte superutilisateur sert à plusieurs personnes, ou au quotidien :
  on ne sait plus qui a modifié ; le droit dédié (option écartée) revient.
- Le volume des contre-passations gêne les rapports : un filtre « sans
  les contre-passations » ou un rapport à part.
