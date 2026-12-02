import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { useSession } from "@/coque/moi";
import { RefusLu, lireRefus } from "@/pages/saisie";

/**
 * Lectures des écrans des déplacements (E-29, ADR 0024) : la liste par état,
 * un déplacement et ses lignes, les sites où déplacer. Aucune règle : le
 * serveur dit ce qui se lit (ADR 0009), l'état, et refuse seul.
 */

export type DeplacementResume = components["schemas"]["DeplacementResume"];
export type DeplacementDetail = components["schemas"]["DeplacementDetail"];
export type LigneDeplacement = components["schemas"]["LigneDeplacementSortie"];
export type Destination = components["schemas"]["Destination"];
export type Etat = DeplacementResume["etat"];

/** Préparer et modifier un brouillon (ADR 0024 : le droit de l'ancien envoi). */
export const DROIT_PREPARER = "stock.envoyer_transfert";
/** Valider et rejeter un brouillon. */
export const DROIT_VALIDER = "stock.valider_deplacement";

/** L'état en mots (règle 7 de docs/interface.md) ; la couleur le redouble. */
export const ETATS: Record<Etat, { mot: string; classe: string }> = {
  brouillon: {
    mot: "Brouillon",
    classe: "border-attention bg-attention-fond text-attention",
  },
  valide: { mot: "Validé", classe: "border-succes bg-succes-fond text-succes" },
  rejete: { mot: "Rejeté", classe: "border-refus bg-refus-fond text-refus" },
};

/** Les droits de la session, ou `null` hors de la garde (tests des écrans). */
export function useDroits(): readonly string[] | null {
  return useSession()?.moi.droits ?? null;
}

/**
 * « Modifier » et « Déplacer de la marchandise » se montrent à qui a le droit
 * de préparer, et sans session connue, comme le menu de la coque (T315).
 * L'écran masque, il ne protège rien : le serveur juge.
 */
export function peutPreparer(droits: readonly string[] | null): boolean {
  return droits?.includes(DROIT_PREPARER) ?? true;
}

/**
 * « Valider le déplacement » et « Rejeter » ne se montrent qu'à qui en a le
 * droit ; sans session connue, jamais (comme l'annulation du non-livré, T315).
 */
export function peutValider(droits: readonly string[] | null): boolean {
  return droits?.includes(DROIT_VALIDER) ?? false;
}

/** Les déplacements lus par l'origine ou la destination, récents d'abord (serveur). */
export function useDeplacements(etat: Etat) {
  return useQuery({
    queryKey: ["deplacements", "liste", etat],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/deplacements", {
        params: { query: { etat } },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

/** Un déplacement et ses lignes ; 404 s'il n'est lu ni par l'origine ni par la destination. */
export function useDeplacement(id: number | null) {
  return useQuery({
    queryKey: cleDuDeplacement(id ?? 0),
    enabled: id !== null,
    queryFn: async () => {
      const { data, error, response } = await api.GET(
        "/api/deplacements/{deplacement_id}",
        { params: { path: { deplacement_id: id ?? 0 } } },
      );
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

export const cleDuDeplacement = (id: number) =>
  ["deplacements", "detail", id] as const;

/**
 * Sites où déplacer (ADR 0014) : tous les sites ouverts, lus ou non, l'origine
 * comprise ; l'écran retire l'origine, le serveur refuse le reste.
 */
export function useDestinations() {
  return useQuery({
    queryKey: ["deplacements", "destinations"],
    queryFn: async () => {
      const { data, error, response } = await api.GET(
        "/api/transferts/destinations",
      );
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

/** Sans accent ni majuscule, pour comparer deux mots. */
function simplifie(texte: string): string {
  return texte.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("fr");
}

/**
 * Le nom d'un site précédé de sa nature, avec le mot des écrans (ADR 0023) :
 * « Entrepôt Médine 1 », « Magasin Sogoniko » ; tel quel s'il commence déjà
 * par un mot de nature. La nature vient du serveur.
 */
export function nomDuLieu(nom: string, nature: string): string {
  const debut = simplifie(nom);
  if (
    ["entrepot", "depot", "magasin"].some(
      (mot) => debut === mot || debut.startsWith(`${mot} `),
    )
  ) {
    return nom;
  }
  return `${nature === "depot" ? "Entrepôt" : "Magasin"} ${nom}`;
}

/** L'adresse d'un entier positif (`:deplacementId`), ou `null`. */
export function idDeLAdresse(texte: string | undefined): number | null {
  const id = Number(texte);
  return Number.isInteger(id) && id > 0 ? id : null;
}

/** Message d'une lecture qui échoue : celui du serveur, ou la coupure. */
export function messageDeLecture(erreur: unknown): string {
  return erreur instanceof RefusLu
    ? erreur.refus.detail
    : "Le serveur n'a pas répondu. Vérifiez la connexion, puis rechargez la page.";
}

/** Ce que l'écran qui vient d'enregistrer laisse à la fiche : son annonce. */
export type Annonce = { message?: string } | null;
