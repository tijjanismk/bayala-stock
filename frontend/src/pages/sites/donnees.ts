import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { CLE_MOI } from "@/coque/moi";
import { exiger } from "@/pages/referentiels/erreurs";

// Données de l'écran des sites (E-13), sur les routes d'A-14.

export type Site = components["schemas"]["SiteDuPerimetre"];
export type SiteEnregistre = components["schemas"]["SiteSortie"];

/** Un magasin et ses dépôts, par code. */
export type Groupe = { magasin: Site | null; depots: Site[] };

export const NATURES = { magasin: "Magasin", depot: "Dépôt" } as const;

/**
 * Tous les sites que lit l'utilisateur, archivés compris (`GET /api/sites`).
 * Sous `["sites", …]` : un enregistrement rafraîchit aussi les listes de
 * sites de la saisie (`useSitesEnEcriture`).
 */
export function useSites() {
  return useQuery({
    queryKey: ["sites", "gestion"],
    queryFn: () => exiger(api.GET("/api/sites")),
  });
}

/**
 * Chaque magasin suivi de ses dépôts (`magasin`, T401), par code. Un dépôt
 * dont le magasin n'est pas lu reste affiché, dans un groupe sans magasin.
 */
export function ranger(sites: readonly Site[]): Groupe[] {
  const parCode = [...sites].sort((a, b) => a.code.localeCompare(b.code));
  const groupes: Groupe[] = parCode
    .filter((site) => site.nature === "magasin")
    .map((magasin) => ({
      magasin,
      depots: parCode.filter(
        (site) => site.nature === "depot" && site.magasin === magasin.id,
      ),
    }));
  const ranges = new Set(groupes.flatMap((g) => g.depots.map((d) => d.id)));
  const orphelins = parCode.filter(
    (site) => site.nature === "depot" && !ranges.has(site.id),
  );
  if (orphelins.length > 0) groupes.push({ magasin: null, depots: orphelins });
  return groupes;
}

/** Après un enregistrement : la liste, les sites de la saisie et `/moi`. */
export function useRafraichirSites() {
  const requetes = useQueryClient();
  return () =>
    Promise.all([
      requetes.invalidateQueries({ queryKey: ["sites"] }),
      requetes.invalidateQueries({ queryKey: CLE_MOI }),
    ]);
}
