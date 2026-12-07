import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { dateReelle, jourABamako, lireRefus, RefusLu } from "@/pages/saisie";
import { nomAvecNature } from "@/lib/sites";

/**
 * Aides du retour (E-5 ; H13, H42). Aucune règle métier : le livré, le déjà
 * rendu et le retournable de chaque ligne viennent du serveur, qui juge la
 * saisie (quantité au-delà du livré, motif, date) et dit pourquoi il refuse.
 */

export type Livraison = components["schemas"]["LivraisonDetail"];
export type LigneLivree = components["schemas"]["LigneLivree"];
export type CorpsRetour = components["schemas"]["RetourSaisie"];
export type RetourSortie = components["schemas"]["RetourSortie"];
export type CauseRetour = CorpsRetour["cause"];

export const DROIT_RETOUR = "commandes.recevoir_retour";

/** Les deux causes (H13, H42), dans l'ordre de la maquette `retour.html`. */
export const CAUSES_RETOUR: { valeur: CauseRetour; texte: string }[] = [
  { valeur: "client", texte: "Le client rend la marchandise" },
  { valeur: "erreur_saisie", texte: "Erreur de saisie de la livraison" },
];

/**
 * Le geste se montre à qui a le droit de recevoir un retour, et sans session
 * connue, comme le menu de la coque (T315). Le serveur reste seul juge.
 */
export function peutRetourner(droits: readonly string[] | null): boolean {
  return droits === null || droits.includes(DROIT_RETOUR);
}

/**
 * Les livraisons d'une commande, avec le livré, le retourné et le
 * retournable de chaque ligne (T200). Une seule page de 200 : au-delà, les
 * plus récentes manquent (T336). Pas de relecture au retour sur l'onglet :
 * une saisie figée garde son « Réessayer » (comme T303).
 */
export function useLivraisons(commande: number) {
  return useQuery({
    queryKey: ["commandes", commande, "livraisons"],
    enabled: Number.isInteger(commande) && commande > 0,
    refetchOnWindowFocus: false,
    queryFn: async () => {
      const { data, error, response } = await api.GET(
        "/api/commandes/{commande_id}/livraisons",
        {
          params: {
            path: { commande_id: commande },
            query: { par_page: 200 },
          },
        },
      );
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data.elements;
    },
  });
}

export function posterRetour(
  livraison: number,
  corps: CorpsRetour,
  cle: string,
) {
  return api.POST("/api/livraisons/{livraison_id}/retours", {
    params: { path: { livraison_id: livraison } },
    headers: { "Idempotency-Key": cle },
    body: corps,
  });
}

/** Le chemin des livraisons d'une commande, d'où part un retour. */
export function cheminRetours(commande: number): string {
  return `/commandes/${commande}/retours`;
}

/** Le chemin du retour sur une livraison. */
export function cheminRetour(commande: number, livraison: number): string {
  return `/commandes/${commande}/livraisons/${livraison}/retour`;
}

/**
 * Le jour proposé et la date envoyée (consigne E-5, T117, T335).
 *
 * - Jour non touché : aujourd'hui pour un retour du client ; pour une reprise
 *   pour erreur, le jour de la livraison, qu'elle répare.
 * - Le jour de la livraison part avec sa date exacte, relue du serveur à la
 *   microseconde (T204) : midi tomberait avant une livraison de l'après-midi,
 *   et le serveur refuse un retour daté avant sa livraison (B7, égalité permise).
 *   Une reprise datée de sa livraison part ainsi même si c'est aujourd'hui.
 * - Aujourd'hui, sinon : `null`, le serveur prend son heure (T246).
 * - Un autre jour : midi à Bamako (`dateReelle`). Le serveur juge si ce jour
 *   est permis (antidatage, B7).
 */
export function dateDuRetour({
  cause,
  jourChoisi,
  aujourdhui,
  livraison,
  antidatagePermis = true,
}: {
  cause: CauseRetour;
  /** `undefined` : jour non touché ; `null` : aujourd'hui, choisi. */
  jourChoisi: string | null | undefined;
  aujourdhui: string;
  livraison: Pick<Livraison, "date_reelle">;
  antidatagePermis?: boolean;
}): { jour: string; envoyee: string | null } {
  if (!antidatagePermis) return { jour: aujourdhui, envoyee: null };
  const jourLivraison = jourABamako(new Date(livraison.date_reelle));
  const jour =
    jourChoisi === undefined
      ? cause === "erreur_saisie"
        ? jourLivraison
        : aujourdhui
      : (jourChoisi ?? aujourdhui);
  if (
    jour === jourLivraison &&
    (cause === "erreur_saisie" || jour !== aujourdhui)
  ) {
    return { jour, envoyee: livraison.date_reelle };
  }
  return { jour, envoyee: jour === aujourdhui ? null : dateReelle(jour) };
}

/**
 * « Entrepôt Kalaban » : le site d'où la livraison est sortie, où le retour
 * rentre (H32, ADR 0015, 0016). La livraison ne dit pas la nature de son site ;
 * il ne peut être que le magasin de la commande ou l'un de ses entrepôts (T380).
 */
export function siteDeLaLivraison(
  livraison: Pick<Livraison, "site_id" | "site_nom">,
  magasin: number,
): string {
  return nomAvecNature(
    livraison.site_nom,
    livraison.site_id === magasin ? "magasin" : "depot",
  );
}
