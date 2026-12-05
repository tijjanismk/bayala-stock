// Les filtres de « Livrer » (E-39) : ce que l'écran garde entre deux recherches.
// Aucune règle : le serveur seul filtre et juge chaque choix.

import type { Client } from "@/pages/commandes/commandes";

export type FiltresDeLivraison = {
  client: Client | null;
  /** Vide : toutes ; sinon ce que l'API accepte pour `livraison` (A-31). */
  livraison: "" | "jamais" | "partielle";
  depuis: string;
  jusqua: string;
  numero: string;
  reference: string;
};

export const SANS_FILTRE: FiltresDeLivraison = {
  client: null,
  livraison: "",
  depuis: "",
  jusqua: "",
  numero: "",
  reference: "",
};

/** Vrai dès qu'un filtre est posé : « Tout afficher » se montre. */
export function aUnFiltre(filtres: FiltresDeLivraison): boolean {
  return (
    filtres.client !== null ||
    Object.entries(filtres).some(([nom, valeur]) => nom !== "client" && valeur)
  );
}
