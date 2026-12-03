import { useQuery } from "@tanstack/react-query";
import type { KeyboardEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { nomAvecNature } from "@/lib/sites";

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
 * Date réelle envoyée (T246) : `null` tant qu'on n'a pas changé la date, et
 * le serveur prend son heure, même si l'écran est resté ouvert après minuit
 * (T248) ; un jour choisi part à midi, heure de Bamako (UTC+0, sans heure
 * d'été). Le serveur juge si ce jour est permis.
 */
export function dateReelle(jour: string | null): string | null {
  return jour === null ? null : `${jour}T12:00:00+00:00`;
}

/** Quantité envoyée (T245) : sans espaces, la virgule devient un point. */
export function quantitePourEnvoi(texte: string): string {
  return texte.replace(/\s/g, "").replace(",", ".");
}

/**
 * Quantité d'une ligne de correction (T248) : le sens choisi donne le signe,
 * le champ n'en porte jamais ; un « - » ou un « + » tapé y est retiré, à
 * l'écran, avant d'être envoyé.
 */
export function sansSigne(texte: string): string {
  return texte.replace(/[-+−]/g, "");
}

/**
 * Quantité et unité dans une phrase : « 150 sacs », « 1 sac », « 3 kg »
 * (T248). Un nom d'unité d'un seul mot de trois lettres ou plus prend un
 * « s » à partir de 2 ; une abréviation ou une unité de plusieurs mots reste
 * telle quelle.
 */
export function avecUnite(quantite: string, unite: string): string {
  const texte = quantite.trim() || "?";
  const valeur = Math.abs(Number(quantitePourEnvoi(texte)));
  const pluriel =
    valeur >= 2 && /^\p{L}{3,}$/u.test(unite) && !/[sxz]$/i.test(unite);
  return `${texte} ${unite}${pluriel ? "s" : ""}`;
}

/**
 * Entrée dans un champ (date, bouton radio, référence) ne valide jamais le
 * formulaire (T243) : seuls le bouton principal et, dans la recherche et les
 * quantités, leur propre geste répondent à Entrée.
 */
export function retenirEntree(evenement: KeyboardEvent<HTMLFormElement>) {
  // Une fenêtre ouverte depuis le formulaire (création rapide d'un client,
  // E-3) lui renvoie ses touches à travers le portail : elle garde son Entrée.
  if (
    evenement.key === "Enter" &&
    evenement.target instanceof HTMLInputElement &&
    evenement.currentTarget.contains(evenement.target)
  ) {
    evenement.preventDefault();
  }
}

/**
 * Nom d'un site dans une phrase : « magasin Médine », « entrepôt Sogoniko » ;
 * tel quel s'il dit déjà sa nature (`nomAvecNature`, E-21, E-30).
 */
export function nomDuSite(site: Site): string {
  return nomAvecNature(site.nom, site.nature, false);
}

/** Le site d'une opération enregistrée, dans une phrase : « magasin Médine ». */
export function phraseDuSite(
  sites: Site[] | undefined,
  operation: Operation,
): string {
  const site = sites?.find((choix) => choix.id === operation.site_id);
  return site ? nomDuSite(site) : operation.site_nom;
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
  return useQuery(rechercheArticles(recherche));
}

/**
 * La requête des articles qui répondent à un texte, partagée par le champ de
 * recherche et par l'Entrée tapée avant les propositions (E-21), qui attend
 * la même réponse sans la redemander.
 */
export function rechercheArticles(recherche: string) {
  const texte = recherche.trim();
  return {
    queryKey: ["articles", "recherche", texte],
    enabled: texte.length >= 2,
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/articles", {
        params: { query: { recherche: texte, par_page: 10 } },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data.elements;
    },
  };
}

/**
 * Un refus du serveur, lu pour l'écran : le message général et les messages
 * par ligne (rang de la ligne envoyée, à partir de 1). Les refus de ces
 * gestes (`RefusMetier`) n'écrivent que `detail` et `lignes` ; motif,
 * référence et date se refusent par `detail` seul.
 */
export type Refus = {
  detail: string;
  lignes: Map<number, string>;
  /** Messages par champ, quand le serveur nomme le champ en défaut (E-18). */
  champs?: Record<string, string>;
  /** Le site de chaque ligne refusée, par rang, quand le serveur le dit (E-17, T772). */
  sites?: Map<number, number>;
  /** Les rangs refusés pour un manque de stock (`manque` du refus, T771). */
  manques?: Set<number>;
  /**
   * Les lignes refusées d'un retour corrigé avec sa livraison (`retour`, l'id
   * du retour remplacé, T925) : par retour, puis par rang dans les lignes de
   * ce retour. Elles ne sont pas dans `lignes`, qui sont celles du document.
   */
  retours?: Map<number, Map<number, string>>;
};

export class RefusLu extends Error {
  readonly refus: Refus;
  constructor(refus: Refus) {
    super(refus.detail);
    this.refus = refus;
  }
}

function estObjet(valeur: unknown): valeur is Record<string, unknown> {
  return typeof valeur === "object" && valeur !== null;
}

/**
 * Lit le corps d'une erreur, même hors du format `Erreur` (500). Les lignes
 * refusées (T247) ne sont pas typées par le schéma (`additionalProperties`) :
 * on n'en lit que le rang et le message, en vérifiant leur type.
 */
export function lireRefus(statut: number, corps: unknown): Refus {
  const erreur = estObjet(corps) ? corps : {};
  const lignes = new Map<number, string>();
  const sites = new Map<number, number>();
  const manques = new Set<number>();
  const retours = new Map<number, Map<number, string>>();
  for (const ligne of Array.isArray(erreur.lignes) ? erreur.lignes : []) {
    if (
      estObjet(ligne) &&
      typeof ligne.rang === "number" &&
      typeof ligne.message === "string"
    ) {
      if (typeof ligne.retour === "number") {
        // Son rang est celui des lignes de ce retour, pas du document (T925).
        const duRetour = retours.get(ligne.retour) ?? new Map<number, string>();
        retours.set(ligne.retour, duRetour.set(ligne.rang, ligne.message));
        continue;
      }
      lignes.set(ligne.rang, ligne.message);
      if (typeof ligne.site_id === "number")
        sites.set(ligne.rang, ligne.site_id);
      if (
        typeof ligne.manque === "string" ||
        typeof ligne.manque === "number"
      ) {
        manques.add(ligne.rang);
      }
    }
  }
  const champs: Record<string, string> = {};
  if (estObjet(erreur.champs)) {
    for (const [nom, message] of Object.entries(erreur.champs)) {
      if (typeof message === "string") champs[nom] = message;
    }
  }
  return {
    champs,
    detail:
      typeof erreur.detail === "string" && erreur.detail
        ? erreur.detail
        : statut === 401
          ? "Vous n'êtes pas connecté. Connectez-vous, puis réessayez."
          : `Le serveur a répondu par une erreur (${statut}). Réessayez ; si elle revient, prévenez le chef.`,
    lignes,
    sites,
    manques,
    retours,
  };
}

/** Message d'une coupure : le geste a peut-être été enregistré (ADR 0007). */
export const COUPURE: Refus = {
  detail:
    "La connexion a coupé avant la réponse du serveur. Réessayez : le même geste ne s'enregistre qu'une fois.",
  lignes: new Map(),
};

/**
 * Envoie un geste avec sa clé d'idempotence (ADR 0007) et rend ce que la
 * route a enregistré (`Rendu` : une opération, un transfert, une commande),
 * ou un refus lisible. Ne lève jamais.
 */
export async function envoyerGeste<Rendu>(
  envoi: () => Promise<{
    data?: Rendu;
    error?: unknown;
    response: Response;
  }>,
): Promise<{ enregistre: Rendu } | { refus: Refus; statut: number }> {
  try {
    const { data, error, response } = await envoi();
    if (data !== undefined && response.ok) return { enregistre: data };
    return {
      refus: lireRefus(response.status, error),
      statut: response.status,
    };
  } catch {
    // Statut 0 : pas de réponse, le geste est peut-être enregistré.
    return { refus: COUPURE, statut: 0 };
  }
}

/** Nouvelle clé d'un geste : à l'ouverture, puis après chaque succès. */
export function nouvelleCle(): string {
  return crypto.randomUUID();
}
