import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import ts from "typescript";
import { expect, test } from "vitest";

/**
 * E-30 (ADR 0023, D2) : tout ce que l'écran montre dit « entrepôt » ; le code
 * garde `depot` (champs, variables, fichiers, valeur `"depot"`, `DEP-001`).
 * Ce test lit les textes du navigateur (chaînes, gabarits, texte JSX) et refuse
 * le mot écrit avec son accent (« dépôt », « Dépôts », « DÉPÔT »). Les
 * commentaires ne sont pas lus : le code y parle de `depot` à sa guise.
 * Les messages du serveur ont le même verrou : `backend/tests/test_mot_entrepot.py`.
 */

const src = path.resolve(import.meta.dirname, "..");
const racine = path.resolve(src, "..");

const MOT = /dép[oô]t|depôt/iu;

/**
 * Sources de l'écran. Hors lecture : les tests et leurs données d'essai
 * (`*.test.*`, `essais.tsx` : des noms de sites comme « Dépôt Médine 1 », que
 * l'utilisateur a pu saisir et qui ne se renomment pas) ; `api/` (généré, lu
 * à part par son schéma).
 */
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

/**
 * Textes gardés, par fichier, chacun avec sa raison. Vide aujourd'hui : aucun
 * écran n'a besoin du mot. Une exception devenue inutile se retire (test).
 */
const PERMIS: Record<string, string[]> = {};

const FICHIERS = sources(src);

const TROUVES = FICHIERS.flatMap((chemin) => {
  const fichier = path.relative(src, chemin).replaceAll("\\", "/");
  return textes(fichier, readFileSync(chemin, "utf8"))
    .filter(({ texte }) => MOT.test(texte))
    .map(({ ligne, texte }) => ({ fichier, ligne, texte: texte.trim() }));
});

test("aucun écran n'affiche « dépôt » : le mot affiché est « entrepôt »", () => {
  expect(FICHIERS.length).toBeGreaterThan(100); // la lecture trouve bien les écrans
  const fautes = TROUVES.filter(
    ({ fichier, texte }) => !PERMIS[fichier]?.includes(texte),
  ).map(({ fichier, ligne, texte }) => `${fichier}:${ligne} : ${texte}`);
  expect(fautes).toEqual([]);
});

test("chaque « dépôt » permis est encore dans son fichier", () => {
  const absents = Object.entries(PERMIS).flatMap(([fichier, gardes]) =>
    gardes
      .filter(
        (texte) =>
          !TROUVES.some((t) => t.fichier === fichier && t.texte === texte),
      )
      .map((texte) => `${fichier} : ${texte}`),
  );
  expect(absents).toEqual([]);
});

test("la page d'accueil du navigateur et le schéma de l'API ne disent pas « dépôt »", () => {
  // `index.html` (titre de l'onglet) et `openapi.json` (résumés et descriptions
  // des routes, que le serveur produit) : lus en entier, sans exception.
  for (const chemin of [
    path.join(racine, "index.html"),
    path.join(src, "api", "openapi.json"),
  ]) {
    const fautes = readFileSync(chemin, "utf8")
      .split("\n")
      .filter((ligne) => MOT.test(ligne))
      .map((ligne) => `${path.basename(chemin)} : ${ligne.trim()}`);
    expect(fautes).toEqual([]);
  }
});

test("le motif reconnaît le mot affiché et laisse le mot du code", () => {
  for (const texte of [
    "Un dépôt",
    "Dépôts du magasin",
    "DÉPÔT",
    "le dépot",
    "ce depôt",
  ]) {
    expect(MOT.test(texte), texte).toBe(true);
  }
  for (const texte of [
    "depot",
    "nom_depot",
    "depots",
    "accueil-depot",
    "DEP-001",
    "Entrepôt Sogoniko",
  ]) {
    expect(MOT.test(texte), texte).toBe(false);
  }
});

test("la lecture prend les chaînes, les gabarits et le texte JSX, pas les commentaires", () => {
  const code = [
    "// le dépôt du magasin",
    "/** Un dépôt rattaché. */",
    'const a = "Un dépôt";',
    "const b = `Le dépôt ${a} et ses dépôts`;",
    "const c = <p title='Dépôt'>Ses dépôts {a}</p>;",
    'const d = site.nature === "depot";',
  ].join("\n");
  const lus = textes("essai.tsx", code)
    .filter(({ texte }) => MOT.test(texte))
    .map(({ ligne, texte }) => `${ligne} : ${texte.trim()}`);
  expect(lus).toEqual([
    "3 : Un dépôt",
    "4 : Le dépôt",
    "4 : et ses dépôts",
    "5 : Dépôt",
    "5 : Ses dépôts",
  ]);
});
