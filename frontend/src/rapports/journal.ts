// Aides des rapports des mouvements et de l'audit (E-10, E-32).
// Aucune règle : le serveur filtre, trie, compte et choisit la période par
// défaut ; l'écran lit l'adresse, envoie les filtres et écrit en français.
// Seule exception : les dates des raccourcis de période (E-32).

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "@/api/client";
import type { operations } from "@/api/schema";
import { appelerApi, entierPositif, MESSAGE_RESEAU } from "@/stock/donnees";
import { jourDeLAdresse, magasinDeLAdresse } from "./commun";

/** Le droit qui ouvre le journal d'audit (`audit.voir_journal_audit`, A-7). */
export const DROIT_AUDIT = "audit.voir_journal_audit";

type Nature = NonNullable<
  NonNullable<operations["rapport_mouvements"]["parameters"]["query"]>["nature"]
>;

/** Les gestes que le journal sait filtrer (la liste du schéma de l'API). */
export const NATURES = [
  "entree",
  "livraison",
  "retour",
  "envoi",
  "reception",
  "correction",
  "stock_initial",
  "inventaire", // écarts d'un inventaire validé (ADR 0025)
] as const satisfies readonly Nature[];

export function natureDeLAdresse(texte: string | null): Nature | undefined {
  return NATURES.find((nature) => nature === texte);
}

/**
 * Les tables du journal d'audit et leur nom en français, recopiés de
 * `backend/rapports/audit.py` (`TABLES`) pour la liste du filtre (T325) :
 * l'API ne donne que les codes. Les lignes, elles, portent le nom du serveur.
 */
export const TABLES_AUDIT = {
  referentiels_site: "Sites",
  referentiels_article: "Articles",
  referentiels_client: "Clients",
  referentiels_unite: "Unités",
  comptes_utilisateur: "Comptes",
  comptes_utilisateur_groups: "Groupes d'un compte",
  comptes_utilisateur_user_permissions: "Droits d'un compte",
  auth_group: "Groupes",
  auth_group_permissions: "Droits d'un groupe",
  auth_permission: "Droits",
  comptes_siteautorise: "Sites autorisés",
  commandes_commande: "Commandes",
  commandes_lignecommande: "Lignes de commande",
  stock_deplacement: "Déplacements",
  stock_lignedeplacement: "Lignes de déplacement",
  stock_inventaire: "Inventaires",
  stock_ligneinventaire: "Lignes d'inventaire",
} as const satisfies Record<
  NonNullable<
    NonNullable<operations["rapport_audit"]["parameters"]["query"]>["table"]
  >,
  string
>;

export type TableAudit = keyof typeof TABLES_AUDIT;

export function tableDeLAdresse(texte: string | null): TableAudit | undefined {
  return texte && Object.hasOwn(TABLES_AUDIT, texte)
    ? (texte as TableAudit)
    : undefined;
}

/** Les filtres communs lus dans l'adresse : site, article, période, auteur. */
export function useFiltresDeLAdresse() {
  const [parametres, setParametres] = useSearchParams();
  return {
    parametres,
    setParametres,
    site: magasinDeLAdresse(parametres.get("site")),
    articleId: entierPositif(parametres.get("article")),
    auteurId: entierPositif(parametres.get("auteur")),
    depuis: jourDeLAdresse(parametres.get("depuis")),
    jusqua: jourDeLAdresse(parametres.get("jusqua")),
  };
}

/**
 * Les filtres du journal peaufiné (E-32, A-26, A-27), lus dans l'adresse sous
 * le nom que l'API leur donne : `magasin` (le magasin et ses entrepôts),
 * `commande` (numéro, « CMD-42 » ou « 42 »), `reference` (texte) et
 * `apres_coup=true` (saisis après coup). Le serveur juge leur valeur (422).
 */
export function filtresDuJournalDeLAdresse(parametres: URLSearchParams) {
  return {
    magasinId: entierPositif(parametres.get("magasin")),
    commande: (parametres.get("commande") ?? "").trim(),
    reference: (parametres.get("reference") ?? "").trim(),
    apresCoup: parametres.get("apres_coup") === "true",
  };
}

/** Le plafond d'une page de l'API (`CONTEXT.md`) : toute la liste en une lecture. */
const AUTEURS_PAR_PAGE = 200;

/**
 * Les auteurs que le filtre « Auteur » propose : ceux des mouvements que
 * l'utilisateur lit, servis par le serveur (A-27, T894), identifiant seul.
 */
export function useAuteurs(actif: boolean) {
  return useQuery({
    queryKey: ["rapports", "mouvements", "auteurs"],
    queryFn: () =>
      appelerApi(() =>
        api.GET("/api/rapports/mouvements/auteurs", {
          params: { query: { par_page: AUTEURS_PAR_PAGE } },
        }),
      ),
    enabled: actif,
    retry: (essais: number, erreur: Error) =>
      erreur.message === MESSAGE_RESEAU && essais < 1,
  });
}

// Raccourcis de période (E-32) : la seule chose que l'écran du journal
// calcule. Les jours sont ceux du calendrier à Bamako, comme la période du
// serveur (T23), quel que soit le fuseau du poste.

const JOUR_A_BAMAKO = new Intl.DateTimeFormat("fr-FR", {
  timeZone: "Africa/Bamako",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Le jour du calendrier à Bamako d'un instant : « 2026-12-02 ». */
export function jourABamako(instant: Date): string {
  const parties: Partial<Record<Intl.DateTimeFormatPartTypes, string>> = {};
  for (const partie of JOUR_A_BAMAKO.formatToParts(instant)) {
    parties[partie.type] = partie.value;
  }
  return `${parties.year}-${parties.month}-${parties.day}`;
}

/** Un jour `AAAA-MM-JJ` décalé de `jours` jours du calendrier. */
function jourDecale(jour: string, jours: number): string {
  const [annee, mois, quantieme] = jour.split("-").map(Number);
  return new Date(Date.UTC(annee, mois - 1, quantieme + jours))
    .toISOString()
    .slice(0, 10);
}

export const RACCOURCIS_DE_PERIODE = [
  { cle: "aujourdhui", libelle: "Aujourd'hui" },
  { cle: "sept_jours", libelle: "Sept jours" },
  { cle: "ce_mois", libelle: "Ce mois" },
] as const;

export type RaccourciDePeriode = (typeof RACCOURCIS_DE_PERIODE)[number]["cle"];

/**
 * La période d'un raccourci, bornes comprises (T916) : aujourd'hui ; les sept
 * derniers jours, aujourd'hui compris ; du premier jour du mois à aujourd'hui.
 */
export function periodeDuRaccourci(
  raccourci: RaccourciDePeriode,
  maintenant: Date,
): { depuis: string; jusqua: string } {
  const jour = jourABamako(maintenant);
  if (raccourci === "sept_jours")
    return { depuis: jourDecale(jour, -6), jusqua: jour };
  if (raccourci === "ce_mois")
    return { depuis: `${jour.slice(0, 8)}01`, jusqua: jour };
  return { depuis: jour, jusqua: jour };
}

/** L'article choisi dans l'adresse, lu par son identifiant (code, nom). */
export function useArticle(id: number | null) {
  return useQuery({
    queryKey: ["articles", id],
    queryFn: () =>
      appelerApi(() =>
        api.GET("/api/articles/{article_id}", {
          params: { path: { article_id: id ?? 0 } },
        }),
      ),
    enabled: id !== null,
    retry: (essais: number, erreur: Error) =>
      erreur.message === MESSAGE_RESEAU && essais < 1,
  });
}

/**
 * Le champ qui a le focus va disparaître (article choisi ou filtre retiré) :
 * le focus passe à « Afficher », le geste suivant, au lieu de tomber sur la page.
 */
export function focaliserAfficher(element: Element | null) {
  element
    ?.closest("form")
    ?.querySelector<HTMLButtonElement>('button[type="submit"]')
    ?.focus();
}

/** L'article retenu par un filtre : son identifiant, et ses mots s'ils sont lus. */
export type ArticleChoisi = { id: number; nom?: string; code?: string };

export const MESSAGE_ARTICLE_NON_CHOISI =
  "Choisissez un article dans la liste, ou videz le champ.";

/**
 * Le texte tapé dans « Article » sans choix dans la liste : « Afficher » le
 * refuse (sinon le rapport partirait sur tous les articles sans le dire).
 */
export function useArticleAttendu() {
  const [texte, setTexte] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  return {
    erreur,
    taper: (valeur: string) => {
      setTexte(valeur);
      setErreur(null);
    },
    verifier: (article: ArticleChoisi | null) => {
      const bloque = !article && texte.trim() !== "";
      setErreur(bloque ? MESSAGE_ARTICLE_NON_CHOISI : null);
      return !bloque;
    },
  };
}

export type ArticleAttendu = ReturnType<typeof useArticleAttendu>;
