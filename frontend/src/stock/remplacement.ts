import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { jourABamako } from "@/pages/saisie";

/**
 * Aides de « Modifier un document » (E-19, ADR 0020) : quelles sortes de
 * documents l'écran sait remplacer, la date envoyée, l'appel de la route.
 * Aucune règle : le serveur juge le droit (superutilisateur), le motif, la
 * date et chaque ligne ; l'écran montre ou cache le bouton, et écrit le refus.
 */

export type Operation = components["schemas"]["OperationSortie"];
export type Livraison = components["schemas"]["LivraisonDetail"];

type CorpsEntree = components["schemas"]["RemplacementEntreeSaisie"];
type CorpsCorrection = components["schemas"]["RemplacementCorrectionSaisie"];
type CorpsLivraison = components["schemas"]["RemplacementLivraisonSaisie"];

/**
 * Les sortes de documents que l'écran remplace : celles dont une lecture de
 * l'API donne de quoi appeler la route et pré-remplir la saisie. Le retour et
 * l'annulation n'ont pas de lecture qui rende leur identifiant ; le stock
 * initial demande le fichier importé ; le déplacement validé et l'inventaire
 * n'ont pas de route (A-18).
 */
export const SORTES = {
  entree: {
    titre: "Modifier l'entrée",
    date: "Date de l'entrée",
    lignes: "Articles entrés",
  },
  correction: {
    titre: "Modifier la correction",
    date: "Date de la correction",
    lignes: "Articles corrigés",
  },
  livraison: {
    titre: "Modifier la livraison",
    date: "Date de la livraison",
    lignes: "Articles livrés",
  },
} as const;

export type Sorte = keyof typeof SORTES;

/** La sorte du document, si l'écran sait le remplacer. */
export function sorteDe(operation: Pick<Operation, "nature">): Sorte | null {
  return operation.nature in SORTES ? (operation.nature as Sorte) : null;
}

/**
 * Le bouton « Modifier » se montre sur un document vivant d'une sorte que
 * l'écran remplace : ni déjà remplacé, ni contre-passation (qui n'est pas une
 * de ces sortes). Il ne sert qu'à montrer ou cacher : le serveur juge.
 */
export function seModifie(
  operation: Pick<Operation, "nature" | "remplacee_par_id">,
): boolean {
  return operation.remplacee_par_id == null && sorteDe(operation) !== null;
}

export const cheminDeLaFiche = (id: number) => `/operations/${id}`;
export const cheminModifier = (id: number) => `/operations/${id}/modifier`;

/** Le jour, à Bamako, d'un instant rendu par le serveur : « 2026-11-27 ». */
export function jourDe(iso: string): string {
  const instant = new Date(iso);
  return Number.isNaN(instant.getTime()) ? "" : jourABamako(instant);
}

/**
 * La date réelle du corrigé, toujours envoyée (T923) : l'instant de
 * l'original tant que le jour n'a pas changé ; un autre jour part à midi,
 * heure de Bamako, comme à la saisie (`dateReelle`) ; un champ vidé part
 * vide, et le serveur le refuse sous le champ.
 */
export function dateDuCorrige(original: string, jour: string): string {
  if (!jour) return "";
  return jour === jourDe(original) ? original : `${jour}T12:00:00+00:00`;
}

/** « ENT-12 remplacée par ENT-15 » : les deux numéros, tels que le serveur les rend. */
export function annonceDuRemplacement(original: string, corrige: string) {
  return `${original} remplacée par ${corrige}`;
}

/** Ce que l'écran garde d'un remplacement enregistré. */
export type Remplace = {
  original: string;
  corrige: string;
  /** L'opération du corrigé, dont on ouvre la fiche. */
  operation: number;
};

export type Envoi =
  | { sorte: "entree"; corps: CorpsEntree }
  | { sorte: "correction"; corps: CorpsCorrection }
  | { sorte: "livraison"; livraison: number; corps: CorpsLivraison };

/**
 * Appelle la route « annuler et remplacer » de la sorte, avec la clé
 * d'idempotence du geste (ADR 0007). `operation` : l'opération remplacée.
 */
export async function remplacer(
  operation: number,
  envoi: Envoi,
  cle: string,
): Promise<{ data?: Remplace; error?: unknown; response: Response }> {
  const headers = { "Idempotency-Key": cle };
  if (envoi.sorte === "livraison") {
    const { data, error, response } = await api.POST(
      "/api/livraisons/{livraison_id}/remplacement",
      {
        params: { path: { livraison_id: envoi.livraison } },
        headers,
        body: envoi.corps,
      },
    );
    return {
      data: data && {
        original: data.original.numero,
        corrige: data.corrige.numero,
        operation: data.corrige.operation_id,
      },
      error,
      response,
    };
  }
  const params = { path: { operation_id: operation } };
  const { data, error, response } =
    envoi.sorte === "entree"
      ? await api.POST("/api/stock/entrees/{operation_id}/remplacement", {
          params,
          headers,
          body: envoi.corps,
        })
      : await api.POST("/api/stock/corrections/{operation_id}/remplacement", {
          params,
          headers,
          body: envoi.corps,
        });
  return {
    data: data && {
      original: data.original.numero,
      corrige: data.corrige.numero,
      operation: data.corrige.id,
    },
    error,
    response,
  };
}
