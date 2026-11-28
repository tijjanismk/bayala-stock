import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { useSession } from "@/coque/moi";
import {
  lireCommande,
  quantiteComparable,
  type Commande,
  type LigneCommande,
} from "@/pages/commandes/commandes";
import { quantitePourEnvoi } from "@/pages/saisie";

/**
 * Aides de la livraison et de l'annulation du non-livré (E-4). Aucune règle
 * métier : le reste, le manque et le disponible viennent du serveur, qui juge
 * la saisie ; l'écran ne compare que des chaînes.
 */

export type LivraisonSortie = components["schemas"]["LivraisonSortie"];
export type AnnulationSortie = components["schemas"]["AnnulationSortie"];
export type CorpsLivraison = components["schemas"]["LivraisonSaisie"];
export type CorpsAnnulation = components["schemas"]["AnnulationSaisie"];
export type Cause = CorpsAnnulation["cause"];

export const DROIT_LIVRER = "commandes.livrer";
export const DROIT_ANNULER = "commandes.annuler_non_livre";

/** Les causes d'une annulation (B11), dans l'ordre des maquettes. */
export const CAUSES: { valeur: Cause; texte: string }[] = [
  { valeur: "rupture", texte: "Rupture de stock" },
  { valeur: "client", texte: "Demande du client" },
  { valeur: "erreur", texte: "Erreur de saisie" },
];

/**
 * Les droits de la personne connectée, ou `null` hors de la garde de session
 * (tests des écrans, T265).
 */
export function useDroits(): readonly string[] | null {
  return useSession()?.moi.droits ?? null;
}

/**
 * Annuler le non-livré n'est montré qu'à qui en a le droit, le chef (H59,
 * T104) ; sans session connue, jamais (T315). Le serveur reste seul juge.
 */
export function peutAnnuler(droits: readonly string[] | null): boolean {
  return droits?.includes(DROIT_ANNULER) ?? false;
}

/**
 * « Livrer cette commande » se montre à qui a le droit de livrer, et sans
 * session connue, comme le menu de la coque (T315).
 */
export function peutLivrer(droits: readonly string[] | null): boolean {
  return droits === null || droits.includes(DROIT_LIVRER);
}

/**
 * La commande lue pour la livraison, sans relecture au retour sur l'onglet :
 * une saisie figée garde son « Réessayer » (comme T303). L'écran la relit
 * lui-même après un refus et après une annulation.
 */
export function useCommandeALivrer(id: number) {
  return useQuery({
    queryKey: ["commandes", id],
    enabled: Number.isInteger(id) && id > 0,
    queryFn: () => lireCommande(id),
    refetchOnWindowFocus: false,
  });
}

/** Vide ou zéro : la ligne ne part pas, le serveur refuse une quantité nulle (T316). */
export function estVide(texte: string): boolean {
  const comparable = quantiteComparable(texte);
  return comparable === "" || comparable === "0";
}

/** Une ligne qui a encore un reste à livrer, lu du serveur. */
export function aUnReste(ligne: LigneCommande): boolean {
  return !estVide(ligne.reste);
}

/**
 * Les lignes envoyées et, pour chacune, l'article saisi : le rang d'un refus
 * du serveur (à partir de 1) se ramène à son article par `envoyes` (T316).
 */
export function lignesEnvoyees(
  quantites: { article: number; quantite: string }[],
): { lignes: { article: number; quantite: string }[]; envoyes: number[] } {
  const gardees = quantites.filter((ligne) => !estVide(ligne.quantite));
  return {
    lignes: gardees.map((ligne) => ({
      article: ligne.article,
      quantite: quantitePourEnvoi(ligne.quantite),
    })),
    envoyes: gardees.map((ligne) => ligne.article),
  };
}

/** Une ligne refusée par le serveur, telle qu'il l'écrit (T247, M-7). */
export type LigneRefusee = {
  rang: number;
  article: number | null;
  message: string;
  /** Chaîne décimale du serveur, « 12.000 » ; `null` hors manque de stock. */
  manque: string | null;
  disponible: string | null;
  /**
   * Le stock d'aujourd'hui suffit : la date choisie est en cause, pas une
   * rupture ; la ligne n'est pas proposée à l'annulation (H43, T104, T321).
   */
  presentSuffit: boolean;
};

/** Ce que l'écran lit du corps d'un refus, au-delà du message (T317). */
export type DetailRefus = {
  annulationPossible: boolean;
  lignes: LigneRefusee[];
  champs: Record<string, string>;
};

export const SANS_DETAIL: DetailRefus = {
  annulationPossible: false,
  lignes: [],
  champs: {},
};

function estObjet(valeur: unknown): valeur is Record<string, unknown> {
  return typeof valeur === "object" && valeur !== null;
}

function texteOuNull(valeur: unknown): string | null {
  return typeof valeur === "string" || typeof valeur === "number"
    ? String(valeur)
    : null;
}

/**
 * Lit le corps d'une erreur de livraison ou d'annulation. Les lignes ne sont
 * pas typées par le schéma : chaque valeur est vérifiée avant d'être lue.
 */
export function lireDetailRefus(corps: unknown): DetailRefus {
  if (!estObjet(corps)) return SANS_DETAIL;
  const lignes: LigneRefusee[] = [];
  for (const ligne of Array.isArray(corps.lignes) ? corps.lignes : []) {
    if (!estObjet(ligne) || typeof ligne.rang !== "number") continue;
    lignes.push({
      rang: ligne.rang,
      article: typeof ligne.article_id === "number" ? ligne.article_id : null,
      message: typeof ligne.message === "string" ? ligne.message : "",
      manque: texteOuNull(ligne.manque),
      disponible: texteOuNull(ligne.disponible),
      presentSuffit: ligne.present_suffit === true,
    });
  }
  const champs: Record<string, string> = {};
  if (estObjet(corps.champs)) {
    for (const [nom, message] of Object.entries(corps.champs)) {
      if (typeof message === "string") champs[nom] = message;
    }
  }
  return {
    annulationPossible: corps.annulation_possible === true,
    lignes,
    champs,
  };
}

type Reponse<Rendu> = { data?: Rendu; error?: unknown; response: Response };

/**
 * Enveloppe un envoi pour garder le corps brut de son erreur et son statut :
 * `useGeste` ne rend que le message et les messages par ligne (T317). Une
 * coupure (aucune réponse) efface le détail ; son statut est 0.
 */
export function enGardantLeDetail<Corps, Rendu>(
  poster: (corps: Corps, cle: string) => Promise<Reponse<Rendu>>,
  garder: (detail: DetailRefus, statut: number) => void,
) {
  return async (corps: Corps, cle: string): Promise<Reponse<Rendu>> => {
    garder(SANS_DETAIL, 0);
    const reponse = await poster(corps, cle);
    garder(
      reponse.response.ok ? SANS_DETAIL : lireDetailRefus(reponse.error),
      reponse.response.status,
    );
    return reponse;
  };
}

/**
 * Relire la commande après un refus : un autre poste a pu livrer entre-temps
 * (comme T302). Seulement après un 422 ou un 409, que `useGeste` ne fige
 * jamais : après une coupure ou un 5xx, la relecture remplacerait la saisie
 * figée et son « Réessayer » (comme T303).
 */
export function relireApresRefus(statut: number): boolean {
  return statut === 422 || statut === 409;
}

export function posterLivraison(
  commande: number,
  corps: CorpsLivraison,
  cle: string,
) {
  return api.POST("/api/commandes/{commande_id}/livraisons", {
    params: { path: { commande_id: commande } },
    headers: { "Idempotency-Key": cle },
    body: corps,
  });
}

export function posterAnnulation(
  commande: number,
  corps: CorpsAnnulation,
  cle: string,
) {
  return api.POST("/api/commandes/{commande_id}/annulations", {
    params: { path: { commande_id: commande } },
    headers: { "Idempotency-Key": cle },
    body: corps,
  });
}

/** Le chemin de l'écran de livraison d'une commande. */
export function cheminLivraison(commande: Commande | number): string {
  return `/commandes/${typeof commande === "number" ? commande : commande.id}/livraison`;
}
