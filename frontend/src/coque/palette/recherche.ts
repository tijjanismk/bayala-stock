import { useQueries, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/api/client";
import { MINIMUM_RECHERCHE } from "@/pages/referentiels/recherche";
import {
  lireDerniersOuverts,
  oublierOuverte,
  type FicheOuverte,
} from "@/coque/palette/derniers";
import type {
  ArticleTrouve,
  ClientTrouve,
  CommandeTrouvee,
  FicheLue,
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

/**
 * Relit une fiche des derniers ouverts par la route de sa fiche, avec les
 * droits et les sites de la session. Refusée ou introuvable (403, 404) : null,
 * et elle quitte le poste. Réseau ou 500 : une erreur, la fiche est cachée
 * cette fois et gardée.
 */
async function relire(fiche: FicheOuverte): Promise<FicheLue | null> {
  const refus = (statut: number) => {
    if (statut !== 403 && statut !== 404) return echec(statut);
    oublierOuverte(fiche.sorte, fiche.id);
    return null;
  };
  if (fiche.sorte === "article") {
    const { data, response } = await api.GET("/api/articles/{article_id}", {
      params: { path: { article_id: fiche.id } },
    });
    return data ? { sorte: "article", article: data } : refus(response.status);
  }
  if (fiche.sorte === "client") {
    const { data, response } = await api.GET("/api/clients/{client_id}", {
      params: { path: { client_id: fiche.id } },
    });
    return data ? { sorte: "client", client: data } : refus(response.status);
  }
  const { data, response } = await api.GET("/api/commandes/{commande_id}", {
    params: { path: { commande_id: fiche.id } },
  });
  return data ? { sorte: "commande", commande: data } : refus(response.status);
}

/**
 * Les derniers ouverts (E-44), lus sur le poste à l'ouverture de la palette
 * puis relus au serveur, chacun par sa route, dans l'ordre du poste. Une
 * relecture qui échoue cache sa fiche, même si un nom plus ancien est en
 * mémoire : l'erreur est jugée avant la donnée.
 */
export function useDerniersOuverts() {
  const [fiches] = useState(lireDerniersOuverts);
  const lectures = useQueries({
    queries: fiches.map((fiche) => ({
      queryKey: ["palette", "derniers", fiche.sorte, fiche.id],
      queryFn: () => relire(fiche),
      // Un refus se dit tout de suite ; la palette rouverte relit.
      retry: false,
      staleTime: 0,
    })),
  });
  return {
    lues: lectures.flatMap((lecture) =>
      !lecture.isError && lecture.data ? [lecture.data] : [],
    ),
    enCours: lectures.some((lecture) => lecture.isFetching),
  };
}
