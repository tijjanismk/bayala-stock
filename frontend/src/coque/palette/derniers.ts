import { useEffect } from "react";

// Les derniers ouverts de la palette (E-44) : les cinq dernières fiches
// ouvertes sur ce poste, la plus récente d'abord. Le poste ne garde que la
// sorte et l'identifiant de chaque fiche (porteur, 2026-12-05, « identifiant
// seul ») : ni nom, ni code, ni date ; l'ordre suffit. Le nom est relu au
// serveur à chaque ouverture de la palette, avec les droits et les sites
// appliqués. La liste se vide quand la session se ferme. Sans stockage
// (navigation privée), la palette n'a simplement pas de derniers ouverts.

export const CLE_DERNIERS_OUVERTS = "bayala.derniers-ouverts";

/** Combien de fiches la palette garde et montre. */
export const NOMBRE_DERNIERS = 5;

export type Sorte = "article" | "client" | "commande";

export type FicheOuverte = { sorte: Sorte; id: number };

const SORTES: readonly string[] = ["article", "client", "commande"];

/** Vrai pour `{sorte, id}` et rien d'autre : un nom glissé ne passe pas. */
function estFiche(valeur: unknown): valeur is FicheOuverte {
  if (typeof valeur !== "object" || valeur === null) return false;
  const cles = Object.keys(valeur).sort();
  const { sorte, id } = valeur as Record<string, unknown>;
  return (
    cles.length === 2 &&
    cles[0] === "id" &&
    cles[1] === "sorte" &&
    typeof sorte === "string" &&
    SORTES.includes(sorte) &&
    typeof id === "number" &&
    Number.isInteger(id) &&
    id > 0
  );
}

/** Les fiches gardées, la plus récente d'abord ; tout ce qui est mal formé est écarté. */
export function lireDerniersOuverts(): FicheOuverte[] {
  try {
    const texte = window.localStorage.getItem(CLE_DERNIERS_OUVERTS);
    if (!texte) return [];
    const lu: unknown = JSON.parse(texte);
    if (!Array.isArray(lu)) return [];
    const fiches: FicheOuverte[] = [];
    for (const valeur of lu) {
      if (!estFiche(valeur) || fiches.some((fiche) => memeFiche(fiche, valeur)))
        continue;
      fiches.push({ sorte: valeur.sorte, id: valeur.id });
    }
    return fiches.slice(0, NOMBRE_DERNIERS);
  } catch {
    return [];
  }
}

function ecrire(fiches: FicheOuverte[]) {
  try {
    if (fiches.length === 0)
      window.localStorage.removeItem(CLE_DERNIERS_OUVERTS);
    else
      window.localStorage.setItem(
        CLE_DERNIERS_OUVERTS,
        JSON.stringify(fiches.map(({ sorte, id }) => ({ sorte, id }))),
      );
  } catch {
    // Sans stockage, la liste ne se garde pas : rien d'autre ne change.
  }
}

function memeFiche(une: FicheOuverte, autre: FicheOuverte): boolean {
  return une.sorte === autre.sorte && une.id === autre.id;
}

/**
 * Une fiche que le serveur vient de rendre (article, client, commande) passe
 * en tête ; déjà là, elle remonte ; au-delà de cinq, la plus ancienne part.
 */
export function retenirOuverte(sorte: Sorte, id: number) {
  const fiche = { sorte, id };
  ecrire(
    [
      fiche,
      ...lireDerniersOuverts().filter((autre) => !memeFiche(autre, fiche)),
    ].slice(0, NOMBRE_DERNIERS),
  );
}

/** Une fiche que le serveur refuse ou ne trouve plus (403, 404) quitte la liste. */
export function oublierOuverte(sorte: Sorte, id: number) {
  const fiche = { sorte, id };
  const avant = lireDerniersOuverts();
  const apres = avant.filter((autre) => !memeFiche(autre, fiche));
  if (apres.length !== avant.length) ecrire(apres);
}

/** La session se ferme : rien de la personne précédente ne reste sur le poste. */
export function viderDerniersOuverts() {
  ecrire([]);
}

/**
 * Retient la fiche dès que le serveur l'a rendue, d'où qu'on vienne (liste,
 * lien, palette) : un identifiant refusé n'entre jamais dans la liste.
 */
export function useRetenirOuverte(sorte: Sorte, id: number | undefined) {
  useEffect(() => {
    if (id !== undefined) retenirOuverte(sorte, id);
  }, [sorte, id]);
}
