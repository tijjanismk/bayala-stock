import { createContext, useContext } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";

// Session de l'écran (E-1b, T265 à T269) : ce que lit la garde de
// `Session.tsx`, et ce qu'en lisent la coque et l'accueil.

export type Moi = components["schemas"]["Moi"];
export type SiteDuPerimetre = components["schemas"]["SiteDuPerimetre"];

/** Clé de `/api/moi` dans le cache des requêtes ; `null` : pas de session. */
export const CLE_MOI = ["moi"] as const;

/**
 * Qui est connecté, ou null sur un 401. `GET /api/moi` pose aussi le cookie
 * CSRF, même sans session (T68) : c'est le premier appel de l'application.
 * Toute autre réponse (500, 404, réseau coupé) est une erreur, jamais une
 * session inventée.
 */
export async function lireMoi(): Promise<Moi | null> {
  const { data, response } = await api.GET("/api/moi");
  if (data) return data;
  if (response.status === 401) return null;
  throw new Error(`/api/moi a répondu ${response.status}`);
}

/**
 * Site courant (T267) : le premier site du périmètre écrivable et non
 * archivé (ordre des codes, celui du serveur), sinon le premier lu.
 */
export function siteCourant(moi: Moi): SiteDuPerimetre | null {
  if (moi.magasin_courant !== undefined) {
    return moi.sites.find((site) => site.id === moi.magasin_courant) ?? null;
  }
  return (
    moi.sites.find((site) => site.ecriture && !site.archive) ??
    moi.sites[0] ??
    null
  );
}

export type SessionOuverte = {
  moi: Moi;
  site: SiteDuPerimetre | null;
  changerMagasin?: (magasin: number) => Promise<string | null>;
  /** Ferme la session ; rend le message d'erreur si le serveur n'a pas fermé. */
  deconnecter: () => Promise<string | null>;
};

export const ContexteSession = createContext<SessionOuverte | null>(null);

/** La session ouverte, ou null hors de la garde (tests des écrans, T265). */
export function useSession(): SessionOuverte | null {
  return useContext(ContexteSession);
}

export function usePeutAntidater(): boolean {
  return useSession()?.moi.superutilisateur ?? true;
}

/** Où revenir après la connexion : l'écran demandé avant le renvoi. */
export type EtatConnexion = { depuis?: string } | null;
