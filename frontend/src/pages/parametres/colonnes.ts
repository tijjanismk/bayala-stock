import { useSyncExternalStore } from "react";
import { useSession } from "@/coque/moi";

// Seules ces colonnes sont personnalisables. Les colonnes qui permettent
// d'identifier et d'ouvrir une ligne restent disponibles.
export const COLONNES_FACULTATIVES = {
  livraisons: {
    numero: "Commande",
    date_reelle: "Date",
    magasin: "Magasin",
    reference: "Référence",
    nombre_lignes: "Lignes au total",
  },
  retours: {
    date_reelle: "Date",
    client_nom: "Client",
    commande_numero: "Commande",
    livraison_numero: "Livraison",
    site_nom: "Site",
    articles: "Articles",
    quantite: "Quantité rendue",
    cause_libelle: "Cause",
    motif: "Motif",
    auteur: "Par",
  },
  mouvements: {
    date_reelle: "Date du geste",
    site_nom: "Site",
    entree: "Entrée",
    sortie: "Sortie",
    stock_apres: "Stock après",
    auteur: "Par",
  },
  audit: {
    auteur_nom: "Par",
    avant: "Avant",
    apres: "Après",
  },
} as const;

export type ListePersonnalisable = keyof typeof COLONNES_FACULTATIVES;

const CHANGEMENT = "bayala:colonnes";
const sansStockage = new Map<string, string>();

function ecouter(notifier: () => void) {
  window.addEventListener(CHANGEMENT, notifier);
  window.addEventListener("storage", notifier);
  return () => {
    window.removeEventListener(CHANGEMENT, notifier);
    window.removeEventListener("storage", notifier);
  };
}

function lire(cle: string) {
  try {
    return sansStockage.get(cle) ?? window.localStorage.getItem(cle) ?? "";
  } catch {
    return sansStockage.get(cle) ?? "";
  }
}

export function useColonnes(tableau: ListePersonnalisable) {
  const identifiant = useSession()?.moi.identifiant ?? "";
  const cle = `bayala.colonnes.${tableau}.${identifiant}`;
  const masque = useSyncExternalStore(ecouter, () => lire(cle));
  const options = Object.entries(COLONNES_FACULTATIVES[tableau]);
  function lireMasquees(valeur: string) {
    const ids = valeur.split(",");
    return options.map(([id]) => id).filter((id) => ids.includes(id));
  }

  function enregistrer(valeur: string) {
    try {
      if (valeur) window.localStorage.setItem(cle, valeur);
      else window.localStorage.removeItem(cle);
      sansStockage.delete(cle);
    } catch {
      sansStockage.set(cle, valeur);
    }
    window.dispatchEvent(new Event(CHANGEMENT));
  }

  const masquees = lireMasquees(masque);
  return {
    options,
    masquees,
    visible: (id: string) => !masquees.includes(id),
    masquer(id: string, cacher: boolean) {
      const prochaines = new Set(lireMasquees(lire(cle)));
      if (cacher) prochaines.add(id);
      else prochaines.delete(id);
      enregistrer([...prochaines].join(","));
    },
    toutesVisibles: masquees.length === 0,
    reinitialiser: () => enregistrer(""),
  };
}
