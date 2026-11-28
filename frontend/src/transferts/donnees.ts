import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { RefusLu, lireRefus } from "@/pages/saisie";

/**
 * Lectures des écrans des transferts (E-7) : la liste des envois ou des
 * arrivées d'un site, le détail d'un envoi. Aucune règle : le serveur dit ce
 * que le site lit (ADR 0009) et ce qui est encore en transit.
 */

export type TransfertResume = components["schemas"]["TransfertResume"];
export type TransfertDetail = components["schemas"]["TransfertDetail"];
export type LigneTransfert = components["schemas"]["LigneTransfert"];
export type Destination = components["schemas"]["Destination"];

/** « envois » : partis du site ; « arrivees » : attendus sur le site. */
export type Sens = "envois" | "arrivees";

/** Envois du site encore en transit, les plus récents d'abord (serveur). */
export function useTransfertsEnCours(sens: Sens, site: number | undefined) {
  return useQuery({
    queryKey: ["transferts", sens, "en_cours", site],
    enabled: site !== undefined,
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/transferts", {
        params: { query: { sens, etat: "en_cours", site } },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

/**
 * Sites vers lesquels envoyer (ADR 0014) : tous les sites ouverts, lus ou
 * non, l'origine comprise ; l'écran retire l'origine.
 */
export function useDestinations() {
  return useQuery({
    queryKey: ["transferts", "destinations"],
    queryFn: async () => {
      const { data, error, response } = await api.GET(
        "/api/transferts/destinations",
      );
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

/** « magasin Sogoniko », « dépôt Médine 1 ». */
export function nomDeDestination(site: Destination): string {
  return `${site.nature === "depot" ? "dépôt" : "magasin"} ${site.nom}`;
}

/** Un envoi, lu par son origine ou sa destination ; 404 sinon (T183). */
export function useTransfert(id: number | null) {
  return useQuery({
    queryKey: ["transferts", "detail", id],
    enabled: id !== null,
    // Pas de relecture au retour sur l'onglet : elle remplacerait une saisie
    // figée par « Envoi déjà reçu », sans « Réessayer » (T303). L'écran relit
    // lui-même après un refus.
    refetchOnWindowFocus: false,
    queryFn: async () => {
      const { data, error, response } = await api.GET(
        "/api/transferts/{transfert_id}",
        { params: { path: { transfert_id: id ?? 0 } } },
      );
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

/** Message d'une lecture qui échoue : celui du serveur, ou la coupure. */
export function messageDeLecture(erreur: unknown): string {
  return erreur instanceof RefusLu
    ? erreur.refus.detail
    : "Le serveur n'a pas répondu. Vérifiez la connexion, puis rechargez la page.";
}

/** « 1 article », « 4 articles ». */
export function articles(nombre: number): string {
  return `${nombre} ${nombre > 1 ? "articles" : "article"}`;
}
