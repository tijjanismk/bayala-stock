import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { CLE_MOI } from "@/coque/moi";
import { exiger } from "@/pages/referentiels/erreurs";

// Données de l'écran des sites (E-13), sur les routes d'A-14.

export type Site = components["schemas"]["SiteDuPerimetre"];
export type SiteEnregistre = components["schemas"]["SiteSortie"];
/** Le site créé ; pour un magasin, son premier entrepôt dans `depot` (A-22). */
export type SiteCree = components["schemas"]["SiteCree"];

/** Un magasin et ses dépôts, par code. */
export type Groupe = { magasin: Site | null; depots: Site[] };

export const NATURES = { magasin: "Magasin", depot: "Entrepôt" } as const;

/**
 * Le réglage d'un magasin (ADR 0023, E-28) : son libellé, ses deux choix, et
 * ce qu'en dit la fiche. Les écrans disent « entrepôt », le code `depot`.
 */
export const REGLAGE = "Ce magasin vend aussi son propre stock";
export const CHOIX_DU_REGLAGE = [
  { valeur: true, texte: "Oui : il vend aussi ce qu'il garde sur place" },
  { valeur: false, texte: "Non : tout sort de ses entrepôts" },
] as const;

/** Le réglage en mots, tel que le serveur le rend ; rien pour un entrepôt. */
export function reglageEnMots(
  site: Pick<Site, "nature" | "vend_son_stock">,
): string | null {
  if (site.nature !== "magasin" || site.vend_son_stock == null) return null;
  return site.vend_son_stock
    ? "Ce magasin vend aussi son propre stock."
    : "Ce magasin ne vend pas son propre stock : tout sort de ses entrepôts.";
}

/**
 * Le nom proposé pour le premier entrepôt d'un magasin : « Entrepôt » suivi
 * du nom du magasin, comme le serveur le propose (T805) ; vide sans nom.
 */
export function nomProposeDuPremierEntrepot(nomDuMagasin: string): string {
  const nom = nomDuMagasin.trim();
  return nom ? `Entrepôt ${nom}` : "";
}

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
