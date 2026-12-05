import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import ts from "typescript";
import { expect, test } from "vitest";

/**
 * E-48 (ADR 0024, porteur le 2026-12-05 : « retire transit de mes différentes
 * tables ») : plus aucun texte de l'écran ne dit « transit ». Le code garde
 * les champs du contrat (`en_transit`, `transit`), qui ne sont pas des textes.
 * Ce test lit les textes du navigateur (chaînes, gabarits, texte JSX), comme
 * `mot-entrepot.test.ts` ; les commentaires ne sont pas lus. Les classes
 * `transition-…` de Tailwind ne sont pas le mot.
 */

const src = path.resolve(import.meta.dirname, "..");

const MOT = /transit(?!ion)/iu;

/** Sources de l'écran, hors tests, données d'essai et `api/` (généré). */
function sources(dossier: string): string[] {
  return readdirSync(dossier, { withFileTypes: true }).flatMap((entree) => {
    const chemin = path.join(dossier, entree.name);
    if (entree.isDirectory()) {
      return chemin === path.join(src, "api") ? [] : sources(chemin);
    }
    if (/\.test\.tsx?$|\.d\.ts$|^essais\.tsx?$/.test(entree.name)) return [];
    return /\.tsx?$/.test(entree.name) ? [chemin] : [];
  });
}

/** Les textes d'un fichier de code : chaînes, morceaux de gabarit, texte JSX. */
function textes(nom: string, code: string): { ligne: number; texte: string }[] {
  const fichier = ts.createSourceFile(
    nom,
    code,
    ts.ScriptTarget.Latest,
    true,
    nom.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  const trouves: { ligne: number; texte: string }[] = [];
  const visiter = (noeud: ts.Node) => {
    if (
      ts.isStringLiteralLike(noeud) ||
      ts.isTemplateHead(noeud) ||
      ts.isTemplateMiddle(noeud) ||
      ts.isTemplateTail(noeud) ||
      ts.isJsxText(noeud)
    ) {
      trouves.push({
        ligne:
          fichier.getLineAndCharacterOfPosition(noeud.getStart(fichier)).line +
          1,
        texte: noeud.text,
      });
    }
    ts.forEachChild(noeud, visiter);
  };
  visiter(fichier);
  return trouves;
}

const FICHIERS = sources(src);

test("aucun écran n'affiche « transit »", () => {
  expect(FICHIERS.length).toBeGreaterThan(100); // la lecture trouve bien les écrans
  const fautes = FICHIERS.flatMap((chemin) => {
    const fichier = path.relative(src, chemin).replaceAll("\\", "/");
    return textes(fichier, readFileSync(chemin, "utf8"))
      .filter(({ texte }) => MOT.test(texte))
      .map(({ ligne, texte }) => `${fichier}:${ligne} : ${texte.trim()}`);
  });
  expect(fautes).toEqual([]);
});

test("le verrou lit bien le mot, et laisse les classes « transition »", () => {
  expect(MOT.test("En transit")).toBe(true);
  expect(MOT.test("transit compris")).toBe(true);
  expect(MOT.test("transition-colors duration-200")).toBe(false);
});
