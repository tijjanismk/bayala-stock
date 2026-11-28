// Aides communes des écrans d'import (I-1, I-3) : envoi du fichier, lecture
// d'un refus du serveur, pluriel. Aucune règle : le serveur seul juge.
import type { components } from "@/api/schema";

type ErreurImport = components["schemas"]["ErreurImport"];

export type Refus = { detail: string; lignes: ErreurImport[] };

export function pluriel(nombre: number, un: string, plusieurs: string) {
  return `${nombre} ${nombre > 1 ? plusieurs : un}`;
}

/** Le refus du serveur : son message, et ses lignes quand il en donne. */
export function lireRefus(corps: unknown, statut: number): Refus {
  const erreur = corps as { detail?: unknown; lignes?: unknown } | undefined;
  if (typeof erreur?.detail !== "string") {
    return {
      detail: `Le serveur a répondu par une erreur (${statut}). Recommencez ; si cela continue, prévenez l'administrateur.`,
      lignes: [],
    };
  }
  const lignes = Array.isArray(erreur.lignes)
    ? (erreur.lignes as ErreurImport[])
    : [];
  return { detail: erreur.detail, lignes };
}

export function envoiDu(fichier: File) {
  return {
    body: { fichier: "" },
    bodySerializer: () => {
      const donnees = new FormData();
      donnees.append("fichier", fichier);
      return donnees;
    },
  };
}
