import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";

/**
 * Aides des écrans de saisie d'une opération (E-6) : site où écrire, date du
 * geste, quantités envoyées, lecture des refus du serveur. Aucune règle
 * métier : le serveur juge la saisie et dit pourquoi il refuse.
 */

export type Article = components["schemas"]["ArticleSortie"];
export type Site = components["schemas"]["SiteDuPerimetre"];
export type Operation = components["schemas"]["OperationSortie"];

export const FUSEAU = "Africa/Bamako";

/** Le jour présent à Bamako, « 2026-11-27 ». */
export function jourABamako(maintenant: Date = new Date()): string {
  // Le format canadien écrit la date en ISO (année-mois-jour).
  return new Intl.DateTimeFormat("en-CA", { timeZone: FUSEAU }).format(
    maintenant,
  );
}

/** « 27 novembre 2026 », pour un jour écrit « 2026-11-27 ». */
export function jourEnMots(jour: string): string {
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "long",
    timeZone: "UTC",
  }).format(new Date(`${jour}T00:00:00Z`));
}

/**
 * Date réelle envoyée (T246) : rien pour aujourd'hui (le serveur prend son
 * heure) ; un jour passé part à midi, heure de Bamako (UTC+0, sans heure
 * d'été). Le serveur juge si ce jour est permis.
 */
export function dateReelle(jour: string, aujourdhui: string): string | null {
  return jour === aujourdhui ? null : `${jour}T12:00:00+00:00`;
}

/** Quantité envoyée (T245) : sans espaces, la virgule devient un point. */
export function quantitePourEnvoi(texte: string): string {
  return texte.replace(/\s/g, "").replace(",", ".");
}

/** Nom d'un site dans une phrase : « magasin Médine », « dépôt Sogoniko ». */
export function nomDuSite(site: Site): string {
  return `${site.nature === "depot" ? "dépôt" : "magasin"} ${site.nom}`;
}

/** Sites où l'utilisateur peut saisir (`ecriture`), lus par `/api/sites`. */
export function useSitesEnEcriture() {
  return useQuery({
    queryKey: ["sites"],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/sites");
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
    select: (sites) => sites.filter((site) => site.ecriture),
  });
}

/** Articles trouvés dès deux caractères (règle 6 de docs/interface.md). */
export function useArticlesTrouves(recherche: string) {
  const texte = recherche.trim();
  return useQuery({
    queryKey: ["articles", "recherche", texte],
    enabled: texte.length >= 2,
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/articles", {
        params: { query: { recherche: texte, par_page: 10 } },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data.elements;
    },
  });
}

/**
 * Un refus du serveur, lu pour l'écran : le message général, les messages
 * par champ, les messages par ligne (rang de la ligne envoyée, à partir de 1).
 */
export type Refus = {
  detail: string;
  champs: Record<string, string>;
  lignes: Map<number, string>;
};

/**
 * Forme d'une ligne refusée (T247) : `Erreur.lignes` n'est pas typé par le
 * schéma (`additionalProperties`) ; on n'en lit que le rang et le message.
 */
type LigneRefusee = { rang?: unknown; message?: unknown };

export class RefusLu extends Error {
  readonly refus: Refus;
  constructor(refus: Refus) {
    super(refus.detail);
    this.refus = refus;
  }
}

/** Lit le corps d'une erreur ; un corps hors du format `Erreur` (500) aussi. */
export function lireRefus(statut: number, corps: unknown): Refus {
  const erreur =
    corps && typeof corps === "object"
      ? (corps as Partial<components["schemas"]["Erreur"]>)
      : {};
  const lignes = new Map<number, string>();
  for (const ligne of (erreur.lignes ?? []) as LigneRefusee[]) {
    if (typeof ligne.rang === "number" && typeof ligne.message === "string") {
      lignes.set(ligne.rang, ligne.message);
    }
  }
  return {
    detail:
      typeof erreur.detail === "string" && erreur.detail
        ? erreur.detail
        : statut === 401
          ? "Vous n'êtes pas connecté. Connectez-vous, puis réessayez."
          : `Le serveur a répondu par une erreur (${statut}). Réessayez ; si elle revient, prévenez le chef.`,
    champs: erreur.champs ?? {},
    lignes,
  };
}

/** Message d'une coupure : le geste a peut-être été enregistré (ADR 0007). */
export const COUPURE: Refus = {
  detail:
    "La connexion a coupé avant la réponse du serveur. Réessayez : le même geste ne s'enregistre qu'une fois.",
  champs: {},
  lignes: new Map(),
};

/**
 * Envoie un geste avec sa clé d'idempotence (ADR 0007) et rend l'opération
 * enregistrée, ou un refus lisible. Ne lève jamais.
 */
export async function envoyerGeste(
  envoi: () => Promise<{
    data?: Operation;
    error?: unknown;
    response: Response;
  }>,
): Promise<{ operation: Operation } | { refus: Refus }> {
  try {
    const { data, error, response } = await envoi();
    if (data && response.ok) return { operation: data };
    return { refus: lireRefus(response.status, error) };
  } catch {
    return { refus: COUPURE };
  }
}

/** Nouvelle clé d'un geste : à l'ouverture, puis après chaque succès. */
export function nouvelleCle(): string {
  return crypto.randomUUID();
}
