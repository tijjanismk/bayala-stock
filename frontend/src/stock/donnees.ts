import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";

export type Site = components["schemas"]["SiteDuPerimetre"];

/** Lignes chargées par page : celles de l'API par défaut. */
export const PAR_PAGE = 50;

/** Valeur du choix « Tous mes sites ». */
export const TOUS = "tous";

/** Classes d'une liste de choix native, alignées sur le champ de shadcn. */
export const CLASSES_CHOIX =
  "flex min-h-11 w-full min-w-0 rounded-md border border-input bg-card px-3 py-2 text-base text-foreground";

export const MESSAGE_RESEAU =
  "Le serveur n'a pas répondu. Vérifiez la connexion, puis réessayez.";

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
  return MESSAGE_RESEAU;
}

/**
 * Appelle l'API et rend ses données, ou lève une erreur au message français :
 * celui du serveur, ou celui d'une panne du réseau (`fetch` qui échoue, que
 * `openapi-fetch` relance tel quel).
 */
export async function appelerApi<T>(
  appel: () => Promise<{ data?: T; error?: unknown }>,
): Promise<T> {
  let reponse: { data?: T; error?: unknown };
  try {
    reponse = await appel();
  } catch {
    throw new Error(MESSAGE_RESEAU);
  }
  if (reponse.data === undefined) throw new Error(messageErreur(reponse.error));
  return reponse.data;
}

/** Les sites que l'utilisateur lit (`/api/sites`, filtré par le serveur). */
export function useSites() {
  return useQuery({
    queryKey: ["sites"],
    queryFn: () => appelerApi(() => api.GET("/api/sites")),
  });
}

/** Le nom d'un site lu ; un site hors de la liste se dit par son numéro. */
export function nomDuSite(sites: Site[] | undefined, id: number): string {
  const site = sites?.find((s) => s.id === id);
  return site ? site.nom : `Site n° ${id}`;
}

/** Un identifiant lu dans l'adresse : entier positif écrit en chiffres, sinon null. */
export function entierPositif(texte: string | null | undefined): number | null {
  return texte && /^[1-9]\d{0,14}$/.test(texte) ? Number(texte) : null;
}

/**
 * Site affiché sans choix valable dans l'adresse : le premier site lu non
 * archivé, sinon tous les sites (T250). E-1b le remplacera par le site courant.
 */
export function siteParDefaut(sites: Site[] | undefined): string {
  const site = sites?.find((s) => !s.archive);
  return site ? String(site.id) : TOUS;
}

/** Le site de l'adresse (`tous` ou un identifiant), sinon null. */
export function siteDeLAdresse(texte: string | null): string | null {
  if (texte === TOUS) return TOUS;
  const id = entierPositif(texte);
  return id === null ? null : String(id);
}
