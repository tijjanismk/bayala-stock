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

/**
 * Un jour `AAAA-MM-JJ` lu dans l'adresse, sinon vide ; un jour qui n'existe
 * pas (« 2026-02-30 ») est ignoré comme un jour mal écrit (relecture, point 3).
 */
export function jourDeLAdresse(texte: string | null): string {
  if (!texte || !JOUR.test(texte)) return "";
  const date = new Date(`${texte}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) &&
    date.toISOString().slice(0, 10) === texte
    ? texte
    : "";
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
 * tant que le serveur en annonce d'autres. `reglage` (tri, sens, regroupement)
 * change la clé sans changer les filtres : les lignes déjà lues restent à
 * l'écran jusqu'à la réponse, le bouton d'en-tête qu'on vient d'activer garde
 * son focus (T742).
 */
export function useRapport<T extends { total: number; elements: unknown[] }>(
  cle: unknown[],
  lire: (page: number) => Promise<T>,
  actif = true,
  reglage: unknown[] = [],
) {
  const filtres = JSON.stringify(cle);
  return useInfiniteQuery({
    queryKey: ["rapports", ...cle, { reglage }],
    queryFn: ({ pageParam }) => lire(pageParam),
    initialPageParam: 1,
    getNextPageParam: (derniere, pages) =>
      pages.length * PAR_PAGE < derniere.total ? pages.length + 1 : undefined,
    placeholderData: (precedent, requete) =>
      requete && JSON.stringify(requete.queryKey.slice(1, -1)) === filtres
        ? precedent
        : undefined,
    enabled: actif,
    retry: unSeulEssaiDePlus,
  });
}

/** Vrai tant qu'on attend la première page, ou la même page sous un autre ordre. */
export function enChargement(rapport: {
  isPending: boolean;
  isPlaceholderData: boolean;
}): boolean {
  return rapport.isPending || rapport.isPlaceholderData;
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
 * Les choix du formulaire. Un champ non touché suit `valeurs` (l'adresse, ou
 * une donnée qui arrive tard, comme le client lu par son numéro) ; un champ
 * touché garde la saisie jusqu'à ce que sa propre valeur change (retour
 * arrière du navigateur). Le formulaire n'est pas remonté : le focus reste sur
 * « Afficher » (relecture du 28, point 4 ; T311).
 */
export function useChoix<T extends object>(
  valeurs: T,
): [T, (choix: Partial<T>) => void] {
  const empreintes = empreintesDe(valeurs);
  const [etat, setEtat] = useState<{
    empreintes: Record<string, string>;
    saisis: Partial<T>;
  }>({ empreintes, saisis: {} });
  const changees = Object.keys(empreintes).filter(
    (nom) => empreintes[nom] !== etat.empreintes[nom],
  );
  if (changees.length > 0) {
    const saisis: Partial<T> = { ...etat.saisis };
    for (const nom of changees) delete saisis[nom as keyof T];
    setEtat({ empreintes, saisis });
  }
  const choix = { ...valeurs, ...etat.saisis };
  return [
    choix,
    (partiel) =>
      setEtat((avant) => ({
        ...avant,
        saisis: { ...avant.saisis, ...partiel },
      })),
  ];
}

function empreintesDe(valeurs: object): Record<string, string> {
  return Object.fromEntries(
    Object.entries(valeurs).map(([nom, valeur]) => [
      nom,
      JSON.stringify(valeur) ?? "",
    ]),
  );
}

/** Vrai quand rien n'a pu être lu : ni tableau ni ligne de compte. */
export function sansLecture(rapport: { isError: boolean; data?: unknown }) {
  return rapport.isError && !rapport.data;
}
