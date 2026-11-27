/**
 * Contrastes du thème (E-1, T231) : outils purs, sans accès aux fichiers,
 * utilisés par contrastes.test.ts. Formules du WCAG 2.2 (1.4.3, 1.4.6, 1.4.11).
 */

/** Luminance relative d'une couleur `#rrggbb`. */
export function luminance(hex: string): number {
  const [r, v, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * v + 0.0722 * b;
}

/** Rapport de contraste entre deux couleurs `#rrggbb`, de 1 à 21. */
export function rapport(a: string, b: string): number {
  const [clair, sombre] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (clair + 0.05) / (sombre + 0.05);
}

/** Bloc `:root { … }` d'une feuille de style, ou `null`. */
export function blocRacine(css: string): string | null {
  return css.match(/:root\s*\{([^}]*)\}/)?.[0] ?? null;
}

/**
 * Jetons de couleur de `:root`, alias `var(--x)` résolus : nom → `#rrggbb`.
 * Un jeton qui n'aboutit pas à un hexadécimal à six chiffres est absent.
 */
export function lireJetons(css: string): Record<string, string> {
  const bloc = blocRacine(css) ?? "";
  const brut: Record<string, string> = {};
  for (const [, nom, valeur] of bloc.matchAll(/--([a-z-]+):\s*([^;]+);/g)) {
    brut[nom] = valeur.trim();
  }
  const resoudre = (nom: string, vus: Set<string>): string | undefined => {
    const valeur = brut[nom];
    if (valeur === undefined || vus.has(nom)) return undefined;
    if (/^#[0-9a-fA-F]{6}$/.test(valeur)) return valeur.toLowerCase();
    const alias = valeur.match(/^var\(--([a-z-]+)\)$/);
    return alias ? resoudre(alias[1], new Set([...vus, nom])) : undefined;
  };
  const jetons: Record<string, string> = {};
  for (const nom of Object.keys(brut)) {
    const hex = resoudre(nom, new Set());
    if (hex) jetons[nom] = hex;
  }
  return jetons;
}

/**
 * Couleurs des classes de Tailwind : chaque `--color-x` de `@theme inline`,
 * suivi jusqu'à son hexadécimal de `:root`. `classes` : nom → `#rrggbb` ;
 * `orphelines` : les noms qui n'aboutissent pas (alias cassé, valeur en dur) ;
 * `translucides` : les voiles (`#rrggbbaa`), qui ne portent jamais de texte.
 * `transparent` et `currentColor` ne sont pas des couleurs du thème.
 */
export function lireCouleursDesClasses(css: string): {
  classes: Record<string, string>;
  orphelines: string[];
  translucides: string[];
} {
  const racine = lireJetons(css);
  const theme = css.match(/@theme inline\s*\{([^}]*)\}/)?.[1] ?? "";
  const brutes = blocRacine(css) ?? "";
  const classes: Record<string, string> = {};
  const orphelines: string[] = [];
  const translucides: string[] = [];
  for (const [, nom, brute] of theme.matchAll(
    /--color-([a-z-]+):\s*([^;]+);/g,
  )) {
    const valeur = brute.trim();
    if (valeur === "transparent" || valeur === "currentColor") continue;
    const alias = valeur.match(/^var\(--([a-z-]+)\)$/);
    const hex = alias ? racine[alias[1]] : undefined;
    const voile =
      alias !== null &&
      new RegExp(String.raw`--${alias[1]}:\s*#[0-9a-fA-F]{8}\s*;`).test(brutes);
    if (hex) classes[nom] = hex;
    else if (voile) translucides.push(nom);
    else orphelines.push(nom);
  }
  return { classes, orphelines, translucides };
}

const PALETTE =
  "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
const UTILITAIRES =
  "text|bg|border(?:-[trblxyse])?|ring|ring-offset|outline|fill|stroke|from|via|to|decoration|divide|placeholder|caret|accent|shadow";
// Valeurs qui ne sont pas une couleur du thème écrite en dur.
const PERMISES =
  "var|transparent|currentColor|currentcolor|inherit|initial|unset|none|url";
// Propriétés de couleur, en CSS (`color:`) comme en objet de style (`color:`).
const PROPRIETES =
  "color|background|background-color|backgroundColor|border-color|borderColor|outline-color|outlineColor|fill|stroke|caret-color|caretColor|accent-color|accentColor|text-decoration-color|textDecorationColor";
// Attributs SVG ou HTML qui portent une couleur.
const ATTRIBUTS =
  "fill|stroke|color|stopColor|stop-color|floodColor|lightingColor";

const INTERDITS: [RegExp, string][] = [
  [/(?<![\w&])#[0-9a-fA-F]{3,8}(?![\w-])/g, "hexadécimal"],
  [/\b(?:rgba?|hsla?|oklch|oklab|lab|lch|hwb|color)\(/g, "fonction de couleur"],
  [
    new RegExp(
      String.raw`(?<![\w-])(?:${PROPRIETES})\s*:\s*["'\`]?(?!(?:${PERMISES})\b)[a-zA-Z]+\b`,
      "g",
    ),
    "couleur nommée",
  ],
  [
    new RegExp(
      String.raw`\b(?:${ATTRIBUTS})=\{?\s*["'\`](?!(?:${PERMISES})\b)[a-zA-Z]+["'\`]`,
      "g",
    ),
    "couleur nommée en attribut",
  ],
  // Une valeur entre crochets sur une classe de couleur, sauf une mesure
  // (`stroke-[1.8]`, `text-[1.75rem]`) : `text-[gray]`, `bg-[var(--x)]`.
  [
    new RegExp(
      String.raw`\b(?:${UTILITAIRES})-\[(?![\d.]|calc\(|length:)[^\]]*\]`,
      "g",
    ),
    "valeur entre crochets",
  ],
  [
    new RegExp(
      String.raw`\b(?:${UTILITAIRES})-(?:(?:${PALETTE})-\d{2,3}|white|black)\b`,
      "g",
    ),
    "palette par défaut de Tailwind",
  ],
  [
    new RegExp(
      String.raw`\b(?:${UTILITAIRES})-[a-z-]+\/(?:\d{1,3}\b|\[[^\]]*\])`,
      "g",
    ),
    "opacité sur une couleur",
  ],
  // L'opacité d'un élément baisse le contraste de tout son texte. Seul un
  // contrôle désactivé y échappe (exempté par 1.4.3) : `disabled:opacity-60`.
  [/(?<!disabled:)\bopacity-(?:\d+|\[[^\]]*\])/g, "opacité d'un élément"],
  [/(?<![\w-])opacity\s*:\s*0?\.\d+/g, "opacité d'un élément"],
];

/**
 * Couleurs écrites en dur dans un texte (CSS hors `:root`, ou composant) :
 * chaque trouvaille avec sa raison. Les commentaires sont ignorés : bloc
 * entre barre-étoile et étoile-barre, ligne qui commence par `//`, ou `//`
 * après la fin d'une instruction (`;`, `,`, `{`) ; un `//` dans un texte
 * affiché reste lu.
 */
export function couleursEnDur(texte: string): string[] {
  const sansCommentaires = texte
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .replace(/^\s*\/\/.*$/gm, "")
    .replace(/([;,{])\s*\/\/.*$/gm, "$1");
  const trouvees: string[] = [];
  for (const [motif, raison] of INTERDITS) {
    for (const [extrait] of sansCommentaires.matchAll(motif)) {
      trouvees.push(`${extrait} (${raison})`);
    }
  }
  return trouvees;
}
