import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";

export type Site = components["schemas"]["SiteDuPerimetre"];

/** Lignes chargées par page : celles de l'API par défaut. */
export const PAR_PAGE = 50;

/** Le message d'une réponse d'erreur de l'API (T177), ou un message général. */
export function messageErreur(erreur: unknown): string {
  if (
    erreur &&
    typeof erreur === "object" &&
    "detail" in erreur &&
    typeof erreur.detail === "string"
  ) {
    return erreur.detail;
  }
  return "Le serveur n'a pas répondu. Vérifiez la connexion, puis réessayez.";
}

/** Les sites que l'utilisateur lit (`/api/sites`, filtré par le serveur). */
export function useSites() {
  return useQuery({
    queryKey: ["sites"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/sites");
      if (!data) throw new Error(messageErreur(error));
      return data;
    },
  });
}

/** Le nom d'un site lu ; un site hors du périmètre se dit par son numéro. */
export function nomDuSite(sites: Site[] | undefined, id: number): string {
  const site = sites?.find((s) => s.id === id);
  return site ? site.nom : `Site n° ${id}`;
}

export const TOUS = "tous";

/** Classes d'une liste de choix native, alignées sur le champ de shadcn. */
export const CLASSES_CHOIX =
  "flex min-h-11 w-full min-w-0 rounded-md border border-input bg-card px-3 py-2 text-base text-foreground";

/**
 * Site affiché sans choix dans l'adresse : le premier site lu non archivé,
 * sinon tous les sites (T250). E-1b le remplacera par le site courant.
 */
export function siteParDefaut(sites: Site[] | undefined): string {
  const site = sites?.find((s) => !s.archive);
  return site ? String(site.id) : TOUS;
}
