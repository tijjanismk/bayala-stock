import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import { MINIMUM_RECHERCHE } from "@/pages/referentiels/recherche";
import type {
  ArticleTrouve,
  ClientTrouve,
  CommandeTrouvee,
} from "@/coque/palette/gestes";

// Les trois recherches de la palette (E-43), par les routes existantes : le
// serveur cherche, l'écran ne filtre rien. Une sorte que la route refuse en
// 403 n'apparaît pas, sans message : l'écran ne recopie pas la règle.

/** Résultats demandés par sorte ; le total du serveur dit s'il y en a plus. */
export const PAR_SORTE = 5;

/** Une page de résultats, ou null : la route refuse (403), la sorte se tait. */
export type Trouves<T> = { elements: T[]; total: number } | null;

const AUCUN = { elements: [], total: 0 };

function echec(statut: number): never {
  throw new Error(`La recherche a répondu ${statut}`);
}

/** Articles par leur code ou leur nom, dès deux caractères (règle 6). */
export function useArticles(terme: string) {
  return useQuery({
    queryKey: ["palette", "articles", terme],
    enabled: terme.length >= MINIMUM_RECHERCHE,
    queryFn: async (): Promise<Trouves<ArticleTrouve>> => {
      const { data, response } = await api.GET("/api/articles", {
        params: { query: { recherche: terme, par_page: PAR_SORTE } },
      });
      if (data) return data;
      if (response.status === 403) return null;
      return echec(response.status);
    },
  });
}

/** Clients par leur nom, leur téléphone ou leur code, dès deux caractères. */
export function useClients(terme: string) {
  return useQuery({
    queryKey: ["palette", "clients", terme],
    enabled: terme.length >= MINIMUM_RECHERCHE,
    queryFn: async (): Promise<Trouves<ClientTrouve>> => {
      const { data, response } = await api.GET("/api/clients", {
        params: { query: { recherche: terme, par_page: PAR_SORTE } },
      });
      if (data) return data;
      if (response.status === 403) return null;
      return echec(response.status);
    },
  });
}

/**
 * Commande par son numéro, dès qu'un chiffre est tapé (« 7 » trouve CMD-7).
 * Le serveur lit le numéro : un texte qu'il refuse (422) ne désigne aucune
 * commande, sans message.
 */
export function useCommandes(terme: string) {
  return useQuery({
    queryKey: ["palette", "commandes", terme],
    enabled: /[0-9]/.test(terme),
    queryFn: async (): Promise<Trouves<CommandeTrouvee>> => {
      const { data, response } = await api.GET("/api/commandes", {
        params: { query: { numero: terme, par_page: PAR_SORTE } },
      });
      if (data) return data;
      if (response.status === 422) return AUCUN;
      if (response.status === 403) return null;
      return echec(response.status);
    },
  });
}
