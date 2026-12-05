import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { CAUSES } from "@/pages/commandes/livraison";
import { CAUSES_RETOUR } from "@/pages/commandes/retour";
import { jourABamako } from "@/pages/saisie";
import { appelerApi } from "./donnees";
import {
  negatifsDesDocuments,
  type DocumentEcrit,
  type StockNegatif,
} from "./negatif";

/**
 * Aides de « Modifier un document » (E-19, E-35, ADR 0020) : quelles sortes
 * de documents l'écran sait remplacer, la date envoyée, l'appel de la route.
 * Aucune règle : le serveur juge le droit (superutilisateur), le motif, la
 * date et chaque ligne ; l'écran montre ou cache le bouton, et écrit le refus.
 */

export type Operation = components["schemas"]["OperationSortie"];
export type Livraison = components["schemas"]["LivraisonDetail"];
export type Retour = components["schemas"]["RetourSortie"];
export type Annulation = components["schemas"]["AnnulationSortie"];

type CorpsEntree = components["schemas"]["RemplacementEntreeSaisie"];
type CorpsCorrection = components["schemas"]["RemplacementCorrectionSaisie"];
type CorpsLivraison = components["schemas"]["RemplacementLivraisonSaisie"];
type CorpsRetour = components["schemas"]["RemplacementRetourSaisie"];
type CorpsAnnulation = components["schemas"]["RemplacementAnnulationSaisie"];

type Textes = {
  titre: string;
  date: string;
  lignes: string;
  /** Le motif que le document porte lui-même, repris sur le corrigé (T954). */
  motif?: string;
  /** Les causes à choisir, quand le document en a une. */
  causes?: readonly { valeur: string; texte: string }[];
  /** « RET-9 remplacé par RET-12 » : le nom du document est masculin. */
  masculin?: boolean;
};

/**
 * Les sortes de documents que l'écran remplace : celles dont une lecture de
 * l'API donne de quoi appeler la route et pré-remplir la saisie (le retour et
 * l'annulation depuis A-28). Le stock initial ne se corrige pas à l'écran
 * (porteur, 2026-12-03) ; le déplacement validé et l'inventaire n'ont pas de
 * route (A-18).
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
    motif: "Motif de la correction",
  },
  livraison: {
    titre: "Modifier la livraison",
    date: "Date de la livraison",
    lignes: "Articles livrés",
  },
  retour: {
    titre: "Modifier le retour",
    date: "Date du retour",
    lignes: "Articles rendus",
    motif: "Motif du retour",
    causes: CAUSES_RETOUR,
    masculin: true,
  },
  annulation: {
    titre: "Modifier l'annulation",
    date: "Date de l'annulation",
    lignes: "Articles annulés",
    motif: "Motif de l'annulation",
    causes: CAUSES,
  },
} as const satisfies Record<string, Textes>;

export type Sorte = keyof typeof SORTES;

/** Les textes d'une sorte, avec ceux qu'elle n'a pas toujours. */
export function textesDe(sorte: Sorte): Textes {
  return SORTES[sorte];
}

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

/**
 * « ENT-12 remplacée par ENT-15 », « RET-9 remplacé par RET-12 » : les deux
 * numéros, tels que le serveur les rend.
 */
export function annonceDuRemplacement(
  original: string,
  corrige: string,
  masculin = false,
) {
  return `${original} ${masculin ? "remplacé" : "remplacée"} par ${corrige}`;
}

/**
 * Les annulations du non-livré d'une commande, remplacées comprises, avec
 * leurs lignes et leurs liens (A-28, T961). Une seule page de 200, comme les
 * livraisons (`useLivraisons`).
 */
export function useAnnulations(commande: number, actif = true) {
  return useQuery({
    queryKey: ["commandes", commande, "annulations"],
    enabled: actif && Number.isInteger(commande) && commande > 0,
    refetchOnWindowFocus: false,
    queryFn: () =>
      appelerApi(() =>
        api.GET("/api/commandes/{commande_id}/annulations", {
          params: {
            path: { commande_id: commande },
            query: { par_page: 200 },
          },
        }),
      ).then((page) => page.elements),
  });
}

/** Ce que l'écran garde d'un remplacement enregistré. */
export type Remplace = {
  original: string;
  corrige: string;
  /** L'opération du corrigé, dont on ouvre la fiche. */
  operation: number;
  /**
   * Les stocks écrits sous zéro par le remplacement, dits par le serveur sur
   * le corrigé, et sur la contre-passation pour ce qu'aucun corrigé ne porte
   * (ADR 0027, T1062).
   */
  negatifs: StockNegatif[];
};

/** `document` : l'id de la livraison, du retour ou de l'annulation (`document_id`, A-28). */
export type Envoi =
  | { sorte: "entree"; corps: CorpsEntree }
  | { sorte: "correction"; corps: CorpsCorrection }
  | { sorte: "livraison"; document: number; corps: CorpsLivraison }
  | { sorte: "retour"; document: number; corps: CorpsRetour }
  | { sorte: "annulation"; document: number; corps: CorpsAnnulation };

type Reponse = { data?: Remplace; error?: unknown; response: Response };

/**
 * Les numéros et la fiche du corrigé, lus d'un document d'une commande.
 * `ecrits` : les documents qui ont écrit du stock, dans l'ordre du serveur
 * (contre-passations, puis corrigés).
 */
function duDocument<
  Sortie extends {
    original: { numero: string };
    corrige: { numero: string; operation_id: number };
  },
>(
  reponse: { data?: Sortie; error?: unknown; response: Response },
  ecrits: (data: Sortie) => DocumentEcrit[],
  natures: Natures,
): Reponse {
  const { data, error, response } = reponse;
  return {
    data: data && {
      original: data.original.numero,
      corrige: data.corrige.numero,
      operation: data.corrige.operation_id,
      negatifs: negatifsDesDocuments(ecrits(data), natures),
    },
    error,
    response,
  };
}

/** La nature de chaque site lu, par son id, pour le nommer dans une phrase. */
export type Natures = ReadonlyMap<number, string>;

/**
 * Appelle la route « annuler et remplacer » de la sorte, avec la clé
 * d'idempotence du geste (ADR 0007). `operation` : l'opération remplacée.
 */
export async function remplacer(
  operation: number,
  envoi: Envoi,
  cle: string,
  natures: Natures = new Map(),
): Promise<Reponse> {
  const headers = { "Idempotency-Key": cle };
  if (envoi.sorte === "livraison") {
    return duDocument(
      await api.POST("/api/livraisons/{livraison_id}/remplacement", {
        params: { path: { livraison_id: envoi.document } },
        headers,
        body: envoi.corps,
      }),
      // Les retours vivants se remplacent avec leur livraison (T620).
      (data) => [
        data.contre_passation,
        ...data.retours.map((retour) => retour.contre_passation),
        data.corrige,
        ...data.retours.map((retour) => retour.corrige),
      ],
      natures,
    );
  }
  if (envoi.sorte === "retour") {
    return duDocument(
      await api.POST("/api/retours/{retour_id}/remplacement", {
        params: { path: { retour_id: envoi.document } },
        headers,
        body: envoi.corps,
      }),
      (data) => [data.contre_passation, data.corrige],
      natures,
    );
  }
  if (envoi.sorte === "annulation") {
    return duDocument(
      await api.POST("/api/annulations/{annulation_id}/remplacement", {
        params: { path: { annulation_id: envoi.document } },
        headers,
        body: envoi.corps,
      }),
      // Une annulation du non-livré n'écrit aucun stock ; sa contre-passation le dirait.
      (data) => [data.contre_passation],
      natures,
    );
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
      negatifs: negatifsDesDocuments(
        [data.contre_passation, data.corrige],
        natures,
      ),
    },
    error,
    response,
  };
}
