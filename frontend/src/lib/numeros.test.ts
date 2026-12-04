import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "vitest";

/**
 * E-16 (ADR 0018) : un document se montre par le `numero` que rend le serveur
 * (« Commande CMD-42 »), jamais par « n° » suivi de sa clé (« Commande n° 42 »).
 * Ce test lit le code des écrans et refuse « n° » suivi d'une valeur.
 */

const src = path.resolve(import.meta.dirname, "..");

/** Sources de l'écran, hors tests et hors `api/` (généré). */
function sources(dossier: string): string[] {
  return readdirSync(dossier, { withFileTypes: true }).flatMap((entree) => {
    const chemin = path.join(dossier, entree.name);
    if (entree.isDirectory()) {
      return chemin === path.join(src, "api") ? [] : sources(chemin);
    }
    if (/\.test\.tsx?$|\.d\.ts$/.test(entree.name)) return [];
    return /\.tsx?$/.test(entree.name) ? [chemin] : [];
  });
}

/**
 * « n° » qui ne désignent pas un document, gardés (porteur, E-16) : le journal
 * d'audit (objet et auteur, sans numéro de document), le secours quand un site
 * ou un article n'a pas encore son nom.
 */
const PERMIS: Record<string, string[]> = {
  "rapports/JournalAudit.tsx": [
    "objetId",
    "auteurId",
    "ligne.objet_id",
    "choix.objet",
    "choix.auteur",
  ],
  "rapports/JournalMouvements.tsx": ["auteurId", "choix.auteur"],
  // E-32, E-34 : le même secours, pour un auteur de l'adresse absent de la
  // liste lue ; le champ « Auteur » est partagé par le journal et les retours.
  "rapports/Filtres.tsx": ["valeur"],
  "pages/commandes/ListeRetours.tsx": ["auteurId"],
  "rapports/ChampsMouvements.tsx": ["article.id"],
  "stock/donnees.ts": ["id"],
};

// « n° » puis, après d'éventuels espaces, une valeur : `{x}`, `${x}` ou un chiffre.
const MOTIF = /n°\s*(?:\$?\{\s*([^}]+?)\s*\}|(\d+))/g;

const TROUVES = sources(src).flatMap((chemin) => {
  const fichier = path.relative(src, chemin).replaceAll("\\", "/");
  return [...readFileSync(chemin, "utf8").matchAll(MOTIF)].map((m) => ({
    fichier,
    valeur: m[1] ?? m[2],
  }));
});

test("aucun écran n'affiche « n° » suivi de la clé d'un document", () => {
  const fautes = TROUVES.filter(
    ({ fichier, valeur }) => !PERMIS[fichier]?.includes(valeur),
  ).map(({ fichier, valeur }) => `${fichier} : n° ${valeur}`);
  expect(fautes).toEqual([]);
});

test("chaque « n° » permis est encore dans son fichier", () => {
  // Une exception devenue inutile se retire : la liste ne grossit pas en douce.
  const absents = Object.entries(PERMIS).flatMap(([fichier, valeurs]) =>
    valeurs
      .filter(
        (valeur) =>
          !TROUVES.some((t) => t.fichier === fichier && t.valeur === valeur),
      )
      .map((valeur) => `${fichier} : n° ${valeur}`),
  );
  expect(absents).toEqual([]);
});

test("le motif reconnaît les formes à refuser", () => {
  const formes = [
    "Commande n° {commande.id}",
    "`Envoi n° ${transfert.id}`",
    '"Commande n° 42"',
  ];
  expect(formes.map((f) => [...f.matchAll(MOTIF)].length)).toEqual([1, 1, 1]);
  expect([..."Commande {commande.numero}".matchAll(MOTIF)]).toHaveLength(0);
});
