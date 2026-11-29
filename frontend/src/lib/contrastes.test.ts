import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, test } from "vitest";
import {
  blocRacine,
  couleursEnDur,
  lireCouleursDesClasses,
  lireJetons,
  rapport,
} from "@/lib/contrastes";

// Niveau décidé par le porteur le 2026-11-26 (docs/interface.md) :
// 7:1 pour le texte (1.4.6), 3:1 pour bords, icônes utiles et focus (1.4.11).
const TEXTE = 7;
const TRAIT = 3;

const src = path.resolve(import.meta.dirname, "..");

/**
 * Sources de l'écran : composants, modules et feuilles de style. Exclus : les
 * tests (ils citent des couleurs fautives exprès) et `api/`, généré depuis le
 * schéma du serveur.
 */
function sources(dossier: string): string[] {
  return readdirSync(dossier, { withFileTypes: true }).flatMap((entree) => {
    const chemin = path.join(dossier, entree.name);
    if (entree.isDirectory()) {
      return chemin === path.join(src, "api") ? [] : sources(chemin);
    }
    if (/\.test\.tsx?$|\.d\.ts$/.test(entree.name)) return [];
    return /\.(tsx?|css)$/.test(entree.name) ? [chemin] : [];
  });
}

const SOURCES = Object.fromEntries(
  sources(src).map((chemin) => [
    path.relative(src, chemin).replaceAll("\\", "/"),
    readFileSync(chemin, "utf8"),
  ]),
);
const css = SOURCES["index.css"];
// Couleurs telles que les classes les donnent (`text-muted-foreground`) :
// chaque `--color-x` de `@theme inline` suivi jusqu'à `:root`. Une erreur
// d'alias dans `@theme inline` change donc la couleur mesurée.
const { classes, orphelines, translucides } = lireCouleursDesClasses(css);

// [classe de premier plan, classe de fond, minimum, où cela sert]
const PAIRES: [string, string, number, string][] = [
  ["encre", "fond", TEXTE, "texte courant sur la page"],
  ["encre", "carte", TEXTE, "texte courant sur une carte"],
  ["encre", "bleu-pale", TEXTE, "texte d'un choix survolé ou retenu"],
  ["encre-douce", "fond", TEXTE, "texte secondaire sur la page"],
  ["encre-douce", "carte", TEXTE, "texte secondaire, aide, placeholder"],
  ["encre-douce", "bleu-pale", TEXTE, "texte secondaire d'un bloc retenu"],
  ["bleu", "carte", TEXTE, "lien sur une carte"],
  ["bleu", "fond", TEXTE, "lien sur la page"],
  ["bleu", "bleu-pale", TEXTE, "lien survolé dans une liste"],
  ["blanc", "bleu", TEXTE, "bouton principal, tuile principale, menu courant"],
  ["blanc", "bleu-fonce", TEXTE, "bouton principal survolé, menu survolé"],
  ["blanc", "bleu-nuit", TEXTE, "menu et en-tête du téléphone"],
  ["bleu-ciel", "bleu-nuit", TEXTE, "titres de groupe du menu"],
  ["bleu-fonce", "bleu-pale", TEXTE, "état neutre, message d'information"],
  ["succes", "succes-fond", TEXTE, "message et état de succès"],
  ["succes", "carte", TEXTE, "quantité qui entre, dans un tableau"],
  ["attention", "attention-fond", TEXTE, "message et état d'attention"],
  ["refus", "refus-fond", TEXTE, "message de refus, erreur d'une ligne"],
  ["refus", "carte", TEXTE, "quantité qui sort, erreur sous un champ"],
  ["blanc", "danger", TEXTE, "bouton d'un geste définitif"],
  ["blanc", "refus", TEXTE, "bouton d'un geste définitif, survolé"],
  // Variables de shadcn/ui
  ["foreground", "background", TEXTE, "texte de la page (shadcn)"],
  ["card-foreground", "card", TEXTE, "texte d'une carte (shadcn)"],
  ["popover-foreground", "popover", TEXTE, "texte d'un dialogue (shadcn)"],
  ["primary-foreground", "primary", TEXTE, "bouton principal (shadcn)"],
  ["secondary-foreground", "secondary", TEXTE, "bouton secondaire (shadcn)"],
  ["muted-foreground", "muted", TEXTE, "texte discret sur fond discret"],
  ["muted-foreground", "card", TEXTE, "texte discret sur une carte"],
  ["accent-foreground", "accent", TEXTE, "élément survolé (shadcn)"],
  ["secondary-foreground", "bleu-ciel", TEXTE, "bouton secondaire survolé"],
  ["destructive-foreground", "destructive", TEXTE, "bouton de refus (shadcn)"],
  // Bords et focus
  ["input", "card", TRAIT, "bord d'un champ ou d'un bouton sur une carte"],
  ["input", "background", TRAIT, "bord d'un champ ou d'un bouton sur la page"],
  ["ring", "background", TRAIT, "contour du focus sur la page"],
  ["ring", "card", TRAIT, "contour du focus sur une carte"],
  ["ring", "bleu-pale", TRAIT, "contour du focus sur un élément survolé"],
  [
    "blanc",
    "bleu-nuit",
    TRAIT,
    "contour du focus dans le menu et l'en-tête sombre",
  ],
  ["ocre", "bleu-nuit", TRAIT, "repère de la page courante dans le menu"],
  ["ocre", "bleu", TRAIT, "repère de la page courante, contre le lien"],
  ["bleu-ciel", "bleu-nuit", TRAIT, "bord des boutons de l'en-tête sombre"],
  ["refus", "carte", TRAIT, "bord d'un champ en erreur"],
  // E-21, formulaires refaits
  [
    "foreground",
    "bleu-ciel",
    TEXTE,
    "texte tapé, surligné dans une proposition",
  ],
  ["refus", "fond", TEXTE, "refus d'une ligne posé sur la page"],
  ["input", "bleu-pale", TRAIT, "bord de la pastille du client choisi"],
  ["refus", "refus-fond", TRAIT, "bord du bandeau des points à corriger"],
];

describe("contrastes du thème", () => {
  test("chaque couleur des classes aboutit à un jeton hexadécimal de :root", () => {
    expect(orphelines).toEqual([]);
    expect(translucides).toEqual(["voile"]);
    expect(Object.keys(classes).length).toBeGreaterThan(30);
  });

  test.each(PAIRES)("%s sur %s : %d:1 au moins (%s)", (plan, fond, minimum) => {
    expect(classes[plan], `classe ${plan}`).toMatch(/^#[0-9a-f]{6}$/);
    expect(classes[fond], `classe ${fond}`).toMatch(/^#[0-9a-f]{6}$/);
    expect(rapport(classes[plan], classes[fond])).toBeGreaterThanOrEqual(
      minimum,
    );
  });
});

describe("aucune couleur écrite en dur", () => {
  test("les sources sont bien lues", () => {
    expect(Object.keys(SOURCES)).toContain("index.css");
    expect(Object.keys(SOURCES)).toContain("components/ui/button.tsx");
    expect(Object.keys(SOURCES)).toContain("coque/menu.ts");
    expect(Object.keys(SOURCES)).not.toContain("api/client.ts");
  });

  test.each(Object.entries(SOURCES))("%s", (chemin, source) => {
    const texte = chemin.endsWith(".css")
      ? source.replace(blocRacine(source) ?? "", "")
      : source;
    expect(couleursEnDur(texte)).toEqual([]);
  });
});

describe("le détecteur trouve ce qu'il doit refuser", () => {
  test.each([
    ['<p style={{ color: "#777" }}>', "hexadécimal"],
    ["color: rgb(0 0 0);", "fonction de couleur"],
    ["outline: 2px solid oklch(0.7 0 0);", "fonction de couleur"],
    ['<p className="text-[#3f4a63]">', "valeur entre crochets"],
    ['<p className="hover:bg-red-600">', "palette par défaut de Tailwind"],
    ['<p className="text-white">', "palette par défaut de Tailwind"],
    ['<button className="bg-primary/90">', "opacité sur une couleur"],
    ["@apply outline-ring/50;", "opacité sur une couleur"],
    ['<p style={{ color: "gray" }}>', "couleur nommée"],
    ["a { color: red; }", "couleur nommée"],
    ["a { background-color: white; }", "couleur nommée"],
    ['<path fill="white" />', "couleur nommée en attribut"],
    ['<path stroke={"black"} />', "couleur nommée en attribut"],
    ['<p className="text-[gray]">', "valeur entre crochets"],
    ['<p className="text-[var(--encre)]">', "valeur entre crochets"],
    ['<p className="text-foreground/[0.6]">', "opacité sur une couleur"],
    ['<p className="opacity-50">', "opacité d'un élément"],
    ["a { opacity: 0.5; }", "opacité d'un élément"],
    [
      "<p>Voir http://exemple // puis text-white</p>",
      "palette par défaut de Tailwind",
    ],
  ])("%s", (texte, raison) => {
    expect(couleursEnDur(texte).join(" ")).toContain(raison);
  });

  test.each([
    '<a href="#contenu">',
    '<div className="w-1/2 bg-primary text-primary-foreground">',
    "background: var(--blanc);",
    "// rgb(0 0 0) dans un commentaire",
    "const a = 1; // rgb(0 0 0) en fin de ligne",
    "a { color: var(--encre); fill: none; stroke: currentColor; }",
    '<svg className="stroke-[1.8] lg:text-[1.75rem]" fill="none" />',
    '<button className="disabled:opacity-60">',
  ])("laisse passer %s", (texte) => {
    expect(couleursEnDur(texte)).toEqual([]);
  });

  test("une erreur d'alias dans @theme inline change la couleur mesurée", () => {
    const essai = lireCouleursDesClasses(`
      @theme inline { --color-muted-foreground: var(--muted); --color-x: #123456; }
      :root { --muted: #f2f5fb; --encre-douce: #3f4a63; }
    `);
    expect(essai.classes["muted-foreground"]).toBe("#f2f5fb");
    expect(essai.orphelines).toEqual(["x"]);
  });

  test("résout les alias et ignore un jeton qui n'aboutit pas", () => {
    const essai = lireJetons(
      ":root { --a: #ABCDEF; --b: var(--a); --c: var(--z); }",
    );
    expect(essai).toEqual({ a: "#abcdef", b: "#abcdef" });
  });

  test("calcule les repères du WCAG", () => {
    expect(rapport("#000000", "#ffffff")).toBeCloseTo(21, 5);
    expect(rapport("#777777", "#ffffff")).toBeLessThan(4.5);
  });
});
