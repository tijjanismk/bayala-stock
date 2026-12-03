import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { RefusLu, lireRefus } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";

/**
 * Lectures des écrans de l'inventaire (E-33, ADR 0025) : la liste d'un site
 * par état, un inventaire et ses lignes. Aucune règle : le serveur lit le
 * stock, calcule l'écart, dit l'état de chaque ligne (dont « à recompter ») et
 * refuse seul.
 */

export type InventaireResume = components["schemas"]["InventaireResume"];
export type InventaireDetail = components["schemas"]["InventaireDetail"];
export type InventaireValide = components["schemas"]["InventaireValide"];
export type LigneInventaire = components["schemas"]["LigneInventaireSortie"];
export type Etat = InventaireResume["etat"];
export type EtatDeLigne = LigneInventaire["etat"];
/** Le filtre de la liste, tel que la route le reçoit (`?etat=`). */
export type Filtre = Etat | "tous";

/** Ouvrir un inventaire, compter et recompter une ligne (T840). */
export const DROIT_SAISIR = "stock.saisir_inventaire";
/** Valider les lignes comptées et clore l'inventaire (T840). */
export const DROIT_VALIDER = "stock.valider_inventaire";

/** L'état en mots (règle 7 de docs/interface.md) ; la couleur le redouble. */
export const ETATS: Record<Etat, { mot: string; classe: string }> = {
  ouvert: {
    mot: "Ouvert",
    classe: "border-attention bg-attention-fond text-attention",
  },
  clos: { mot: "Clos", classe: "border-input bg-card text-foreground" },
};

/** L'état d'une ligne en mots, tel que le serveur le rend. */
export const ETATS_DE_LIGNE: Record<
  EtatDeLigne,
  { mot: string; classe: string }
> = {
  a_valider: {
    mot: "À valider",
    classe: "border-attention bg-attention-fond text-attention",
  },
  a_recompter: {
    mot: "À recompter",
    classe: "border-refus bg-refus-fond text-refus",
  },
  validee: {
    mot: "Validée",
    classe: "border-succes bg-succes-fond text-succes",
  },
};

/**
 * « Ouvrir un inventaire », le comptage et « Recompter » se montrent à qui a
 * le droit de saisir, et sans session connue, comme le menu de la coque
 * (T315). L'écran masque, il ne protège rien : le serveur juge.
 */
export function peutCompter(droits: readonly string[] | null): boolean {
  return droits?.includes(DROIT_SAISIR) ?? true;
}

/**
 * « Valider l'inventaire » et « Clore l'inventaire » ne se montrent qu'à qui
 * en a le droit ; sans session connue, jamais (comme le déplacement, T315).
 */
export function peutValider(droits: readonly string[] | null): boolean {
  return droits?.includes(DROIT_VALIDER) ?? false;
}

/** Les inventaires d'un site lu (ou de tous, sans site), récents d'abord (serveur). */
export function useInventaires(site: number | null, etat: Filtre) {
  return useQuery({
    queryKey: ["inventaires", "liste", site, etat],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/inventaires", {
        params: { query: { ...(site === null ? {} : { site }), etat } },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

/** Un inventaire et ses lignes ; 404 s'il est d'un site que je ne lis pas. */
export function useInventaire(id: number | null) {
  return useQuery({
    queryKey: cleDeLInventaire(id ?? 0),
    enabled: id !== null,
    queryFn: async () => {
      const { data, error, response } = await api.GET(
        "/api/inventaires/{inventaire_id}",
        { params: { path: { inventaire_id: id ?? 0 } } },
      );
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

export const cleDeLInventaire = (id: number) =>
  ["inventaires", "detail", id] as const;

/** « 3 lignes », « 1 ligne ». */
export function lignes(nombre: number): string {
  return `${nombre} ${nombre > 1 ? "lignes" : "ligne"}`;
}

/**
 * L'écart rendu par le serveur (compté − stock lu), dit en mots (règle 7) :
 * « 2 de plus », « 8,5 de moins », « aucun ». Le signe vient du serveur ;
 * l'écran ne calcule rien.
 */
export function ecartLisible(ecart: string): string {
  const texte = quantiteLisible(ecart);
  if (texte.startsWith("-")) return `${texte.slice(1)} de moins`;
  return /[1-9]/.test(texte) ? `${texte} de plus` : "aucun";
}

/**
 * Les lignes refusées par une validation, par article. Le serveur les rend
 * dans la forme des refus de ligne (T74), hors du schéma : on n'en lit que
 * l'article (ou, à défaut, le rang de la ligne dans l'inventaire, à partir de
 * 1) et le message, en vérifiant leur type.
 */
export function refusParArticle(
  refusees: readonly unknown[],
  articlesParRang: readonly number[],
): Map<number, string> {
  const parArticle = new Map<number, string>();
  for (const refus of refusees) {
    if (typeof refus !== "object" || refus === null) continue;
    const { article_id, rang, message } = refus as Record<string, unknown>;
    if (typeof message !== "string") continue;
    const article =
      typeof article_id === "number"
        ? article_id
        : typeof rang === "number"
          ? articlesParRang[rang - 1]
          : undefined;
    if (article !== undefined) parArticle.set(article, message);
  }
  return parArticle;
}
