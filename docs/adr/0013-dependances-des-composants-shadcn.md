# ADR 0013 — Dépendances des composants shadcn/ui

Statut : proposé le 2026-11-26 | accepté le 2026-11-26 (porteur, plan de E-1 : « Oui, tout »)

Complète l'ADR 0001, qui retient shadcn/ui sans nommer ce dont ses
composants dépendent.

## Contexte

E-1 pose la coque et les composants de base : bouton, champ, libellé, carte,
tableau, dialogue, tiroir, message d'état. Leur code, celui de shadcn/ui, vit
dans le dépôt, mais il importe trois paquets : `radix-ui` (dialogue, tiroir,
`Slot` du bouton), `class-variance-authority` (variantes du bouton) et
`lucide-react` (icônes, réglé dans `components.json`). Le niveau
d'accessibilité décidé (`docs/interface.md`) exige, pour le tiroir et les
dialogues : focus enfermé, rendu au déclencheur, Échap qui ferme, fond inerte.
La règle 9 et l'ADR 0001 demandent un ADR pour toute bibliothèque nouvelle.

## Options

1. **Les dépendances de shadcn, sans les icônes** : `radix-ui` et
   `class-variance-authority` ; les icônes dessinées pour les maquettes
   remplacent `lucide-react`. Apprentissage nul (Gescom), composants proches
   de la documentation de shadcn, accessibilité des fenêtres tenue par Radix.
2. **`<dialog>` natif, sans Radix ni cva** : aucune dépendance ; `showModal()`
   donne le fond inerte et Échap. Mais le dialogue et le tiroir de shadcn
   s'écartent de leur source, et le retour du focus, l'enfermement dans le
   tiroir et son animation se codent et se testent ici.
3. **Les trois paquets, `lucide-react` compris** : la configuration de
   shadcn telle quelle. Une dépendance de plus, publiée chaque jour, pour une
   vingtaine d'icônes déjà dessinées (T229).

## Décision

Option 1 : `radix-ui` 1.8 (1.8.0 publiée le 2026-10-12, 1.8.1 retenue) et
`class-variance-authority` 0.7 (0.7.1, publiée le 2024-11-26), vérifiées
sur npm le 2026-11-26 ; pas de `lucide-react`. Aucun calendrier de fin de
support n'est publié pour ces paquets.

## Justification

- Accessibilité : le tiroir et les dialogues tiennent le focus, le rendent et
  ferment à Échap sans code maison ; c'est le point le plus coûteux à refaire.
- Apprentissage : la pile de Gescom, déjà connue du porteur.
- Agent de code : les composants restent ceux de la documentation de shadcn.
- Poids : `radix-ui` est découpé par composant ; seul ce qui est importé part
  dans la construction.
- `lucide-react` n'apporte rien que les tracés des maquettes n'aient déjà.

## Conséquences

Positives : composants écrits d'après la source de shadcn, que la
documentation explique ; tests de Testing Library qui exercent la vraie
fenêtre de Radix. Négatives : deux paquets de plus à suivre ; les composants
ne se mettent pas à jour par `npx shadcn add`, qui importerait `lucide-react`
et des couleurs par défaut (T232) : un composant ajouté s'écrit d'après sa
source, avec `Icone`, et passe le test des contrastes (T231).

## Contre-argument conservé

Le `<dialog>` natif est aujourd'hui bien pris en charge et ne coûte aucune
dépendance. Il n'a pas gagné parce que l'enfermement du focus, son retour et
leurs tests seraient à écrire ici, quand Radix les fournit déjà éprouvés.

## Conditions de reconsidération

Radix abandonné ou incompatible avec la version de React retenue ; shadcn qui
change de fondation ; un écran qui demande beaucoup d'icônes nouvelles
(reconsidérer `lucide-react`).
