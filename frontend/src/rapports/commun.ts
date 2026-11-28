// Aides des écrans des rapports (E-9 ; E-10 les reprend). Aucune règle : le
// serveur choisit la période par défaut, compte et calcule ; l'écran lit
// l'adresse, envoie les filtres et écrit en français.

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/api/client";
import {
  appelerApi,
  entierPositif,
  MESSAGE_RESEAU,
  PAR_PAGE,
  siteDeLAdresse,
  TOUS,
  type Requete,
  type Site,
} from "@/stock/donnees";
import { jourLisible } from "@/stock/formats";

/** Fil d'Ariane des écrans d'un rapport. */
export const FIL_RAPPORTS = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Rapports", chemin: "/rapports" },
];

const JOUR = /^\d{4}-\d{2}-\d{2}$/;

/** Un jour `AAAA-MM-JJ` lu dans l'adresse, sinon vide. */
export function jourDeLAdresse(texte: string | null): string {
  return texte && JOUR.test(texte) ? texte : "";
}

/** Le site de l'adresse : un identifiant, ou « tous » (le défaut : un client commande dans plusieurs magasins, H26). */
export function magasinDeLAdresse(texte: string | null): string {
  return siteDeLAdresse(texte) ?? TOUS;
}

/** Le client de l'adresse (identifiant en chiffres), sinon null. */
export function clientDeLAdresse(texte: string | null): number | null {
  return entierPositif(texte);
}

/** Les magasins seuls : les rapports des commandes et des clients ne portent que sur eux. */
export function magasins(sites: Site[] | undefined): Site[] | undefined {
  return sites?.filter((site) => site.nature === "magasin");
}

/** Le filtre de site tel que l'API le reçoit : absent pour tous les sites. */
export function siteDeLaRequete(site: string): number | undefined {
  return site === TOUS ? undefined : Number(site);
}

/** La période rendue par le serveur, en mots : « du 01/11/2026 au 26/11/2026 ». */
export function periodeLisible(
  depuis: string | null | undefined,
  jusqua: string | null | undefined,
): string {
  if (depuis && jusqua)
    return `du ${jourLisible(depuis)} au ${jourLisible(jusqua)}`;
  if (depuis) return `depuis le ${jourLisible(depuis)}`;
  if (jusqua) return `jusqu'au ${jourLisible(jusqua)}`;
  return "de toute date";
}

/** Choix du formulaire mis dans l'adresse : les valeurs vides n'y vont pas. */
export function choixDeLAdresse(choix: Requete): Record<string, string> {
  const resultat: Record<string, string> = {};
  for (const [nom, valeur] of Object.entries(choix)) {
    if (valeur !== undefined && valeur !== "") resultat[nom] = String(valeur);
  }
  return resultat;
}

/**
 * Un rapport paginé : pages de `PAR_PAGE` lignes, « Afficher les suivants »
 * tant que le serveur en annonce d'autres.
 */
export function useRapport<T extends { total: number; elements: unknown[] }>(
  cle: unknown[],
  lire: (page: number) => Promise<T>,
  actif = true,
) {
  return useInfiniteQuery({
    queryKey: ["rapports", ...cle],
    queryFn: ({ pageParam }) => lire(pageParam),
    initialPageParam: 1,
    getNextPageParam: (derniere, pages) =>
      pages.length * PAR_PAGE < derniere.total ? pages.length + 1 : undefined,
    enabled: actif,
    retry: unSeulEssaiDePlus,
  });
}

/**
 * Un seul nouvel essai, et seulement si le serveur n'a pas répondu : un refus
 * (403, 404, 422) s'affiche tout de suite, au lieu de trois relances du
 * `QueryClient` par défaut (T309).
 */
function unSeulEssaiDePlus(essais: number, erreur: Error): boolean {
  return erreur.message === MESSAGE_RESEAU && essais < 1;
}

/** Le client choisi dans l'adresse, lu par son identifiant (nom, quartier, téléphone). */
export function useClient(id: number | null) {
  return useQuery({
    queryKey: ["clients", id],
    queryFn: () =>
      appelerApi(() =>
        api.GET("/api/clients/{client_id}", {
          params: { path: { client_id: id ?? 0 } },
        }),
      ),
    enabled: id !== null,
    retry: unSeulEssaiDePlus,
  });
}

/**
 * Les choix du formulaire, repris de l'adresse quand elle change (retour
 * arrière du navigateur) sans remonter le formulaire : le focus reste sur
 * « Afficher » (comme l'écran du stock).
 */
export function useChoix<T>(valeurs: T): [T, (choix: Partial<T>) => void] {
  const cle = JSON.stringify(valeurs);
  const [suivi, setSuivi] = useState(cle);
  const [choix, setChoix] = useState(valeurs);
  if (suivi !== cle) {
    setSuivi(cle);
    setChoix(valeurs);
  }
  return [choix, (partiel) => setChoix((avant) => ({ ...avant, ...partiel }))];
}
