import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { useSession } from "@/coque/moi";
import { nomAvecNature } from "@/lib/sites";
import {
  envoyerGeste,
  lireRefus,
  quantitePourEnvoi,
  RefusLu,
  type Article,
  type Refus,
} from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";

/**
 * Aides des écrans de commande (E-3) : lecture d'une commande, recherche de
 * client, liste des changements d'une modification. Aucune règle métier : le
 * serveur juge la saisie, l'écran ne compare que des chaînes.
 */

export type Commande = components["schemas"]["CommandeDetail"];
export type LigneCommande = components["schemas"]["LigneDetail"];
export type Client = components["schemas"]["ClientSortie"];

/**
 * « Commande CMD-42 » : le numéro vient du serveur, tel quel (ADR 0018, E-16) ;
 * « Commande » tant que la commande n'est pas lue.
 */
export function nomDeLaCommande(numero?: string): string {
  return numero ? `Commande ${numero}` : "Commande";
}

/**
 * Le droit que seul le superutilisateur porte (T131 : `referentiels.gerer_sites`
 * n'est dans aucun groupe). `/api/moi` ne dit pas « superutilisateur » ; en
 * attendant qu'il le dise, l'écran le déduit de ce droit (T561). Il ne sert
 * qu'à montrer ou cacher un bouton : le serveur juge (403).
 */
export const DROIT_SUPERUTILISATEUR = "referentiels.gerer_sites";

/** Vrai pour le seul superutilisateur ; faux sans session connue. */
export function useSuperutilisateur(): boolean {
  const droits = useSession()?.moi.droits;
  return droits?.includes(DROIT_SUPERUTILISATEUR) ?? false;
}

/** Aide du champ « Référence » (ADR 0019) : ce que le serveur appelle ainsi. */
export const AIDE_REFERENCE =
  "n° de facture ou de commande de l'autre logiciel";

/**
 * Le refus du serveur qui vise la référence, ou rien. Le serveur la refuse par
 * un message seul (« La référence tient en 50 caractères au plus ») : on lit
 * `champs.reference` s'il vient un jour, sinon ce message-là (T562).
 */
export function refusDeLaReference(refus: Refus | null): string | undefined {
  if (!refus) return undefined;
  return (
    refus.champs?.reference ??
    (refus.detail.startsWith("La référence") ? refus.detail : undefined)
  );
}

/** Ce qui part au serveur : le texte sans ses bords, ou `null` s'il est vide. */
export function referencePourEnvoi(texte: string): string | null {
  return texte.trim() || null;
}

/**
 * Pose, change ou efface la référence d'une commande (A-17, T520) ; figée, le
 * serveur la réserve au superutilisateur. Rend la commande telle qu'enregistrée,
 * ou le refus. Ne lève jamais.
 */
export function changerLaReference(id: number, texte: string) {
  return envoyerGeste<Commande>(() =>
    api.PATCH("/api/commandes/{commande_id}", {
      params: { path: { commande_id: id } },
      body: { reference: referencePourEnvoi(texte) },
    }),
  );
}

/** « 3 articles », « 1 article ». */
export function articles(nombre: number): string {
  return `${nombre} ${nombre > 1 ? "articles" : "article"}`;
}

/** La commande et le reste à livrer de chaque ligne. */
export function useCommande(id: number) {
  return useQuery({
    queryKey: ["commandes", id],
    enabled: Number.isInteger(id) && id > 0,
    queryFn: () => lireCommande(id),
  });
}

export async function lireCommande(id: number): Promise<Commande> {
  const { data, error, response } = await api.GET(
    "/api/commandes/{commande_id}",
    { params: { path: { commande_id: id } } },
  );
  if (error || !data) throw new RefusLu(lireRefus(response.status, error));
  return data;
}

/**
 * Clients trouvés dès deux caractères (règle 6). Le terme reste dans l'écran,
 * jamais dans l'adresse : un téléphone cherché n'entre pas dans l'historique.
 */
export function useClientsTrouves(recherche: string) {
  const texte = recherche.trim();
  return useQuery({
    queryKey: ["clients", "recherche", texte],
    enabled: texte.length >= 2,
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/clients", {
        params: { query: { recherche: texte, par_page: 10 } },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data.elements;
    },
  });
}

/** L'article d'une ligne de commande, sous la forme qu'attend la saisie. */
export function articleDeLaLigne(ligne: LigneCommande): Article {
  return {
    id: ligne.article_id,
    code: ligne.article_code,
    nom: ligne.article_nom,
    unite: ligne.unite,
    archive: false,
  };
}

/**
 * Forme comparable d'une quantité écrite : sans espaces, virgule en point,
 * zéros inutiles retirés (« 20.000 », « 20 » et « 20,0 » donnent « 20 »). Une
 * chaîne qui n'est pas un décimal reste telle quelle : le serveur la jugera.
 */
export function quantiteComparable(texte: string): string {
  const brute = quantitePourEnvoi(texte);
  const morceaux = /^(\d+)(?:\.(\d*))?$/.exec(brute);
  if (!morceaux) return brute;
  const entier = morceaux[1].replace(/^0+(?=\d)/, "");
  const decimales = (morceaux[2] ?? "").replace(/0+$/, "");
  return decimales ? `${entier}.${decimales}` : entier;
}

/** Quantité d'une ligne rouverte, écrite comme on la tape : « 6,5 ». */
export function quantiteDeDepart(valeur: string): string {
  return quantiteLisible(valeur);
}

export type Etape =
  | { genre: "reference"; reference: string | null }
  | { genre: "ajout"; article: number; quantite: string }
  | { genre: "quantite"; article: number; quantite: string }
  | { genre: "retrait"; article: number };

/**
 * Les appels qui amènent la commande enregistrée à la saisie de l'écran
 * (T275) : la référence si elle a changé (E-18 ; son refus ne laisse rien
 * d'enregistré), puis les ajouts, puis les quantités changées, puis les
 * retraits, car le serveur refuse de retirer la dernière ligne. `reference`
 * absent : l'écran ne la modifie pas.
 */
export function etapesDeModification(
  commande: Commande,
  saisie: { article: Article; quantite: string }[],
  reference?: string,
): Etape[] {
  const enregistrees = new Map(
    commande.lignes.map((ligne) => [ligne.article_id, ligne.quantite]),
  );
  const voulues = new Set(saisie.map((ligne) => ligne.article.id));
  const ajouts: Etape[] = [];
  const quantites: Etape[] = [];
  for (const ligne of saisie) {
    const quantite = quantitePourEnvoi(ligne.quantite);
    const avant = enregistrees.get(ligne.article.id);
    if (avant === undefined) {
      ajouts.push({ genre: "ajout", article: ligne.article.id, quantite });
    } else if (quantiteComparable(avant) !== quantiteComparable(quantite)) {
      quantites.push({
        genre: "quantite",
        article: ligne.article.id,
        quantite,
      });
    }
  }
  const retraits: Etape[] = commande.lignes
    .filter((ligne) => !voulues.has(ligne.article_id))
    .map((ligne) => ({ genre: "retrait", article: ligne.article_id }));
  const nouvelle =
    reference === undefined ? null : referencePourEnvoi(reference);
  const changee = reference !== undefined && nouvelle !== commande.reference;
  return [
    ...(changee ? [{ genre: "reference", reference: nouvelle } as const] : []),
    ...ajouts,
    ...quantites,
    ...retraits,
  ];
}

export type Emplacement = components["schemas"]["Emplacement"];

/**
 * Le stock présent d'articles dans un magasin et ses dépôts, le magasin
 * d'abord (A-13, ADR 0015) : lecture seule, rien n'est réservé. Sert à la
 * saisie de la commande (un article à la fois) et à la livraison (toutes les
 * lignes). Sans relecture au retour sur l'onglet, comme la commande à livrer.
 */
export function useEmplacements(magasin: number | undefined, ids: number[]) {
  const tries = [...new Set(ids)].sort((a, b) => a - b);
  return useQuery({
    queryKey: ["emplacements", magasin, tries],
    enabled: magasin !== undefined && tries.length > 0,
    refetchOnWindowFocus: false,
    queryFn: async () => {
      const { data, error, response } = await api.GET(
        "/api/magasins/{magasin_id}/emplacements",
        {
          params: {
            path: { magasin_id: magasin! },
            query: { article: tries },
          },
        },
      );
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
}

/**
 * « Magasin Médine », « Dépôt Kalaban » : la nature dite par le serveur, sauf
 * si le nom la porte déjà (« Dépôt BAC1 », jamais « Dépôt Dépôt BAC1 », E-21).
 */
export function nomDuSite(site: Pick<Emplacement, "nature" | "site_nom">) {
  return nomAvecNature(site.site_nom, site.nature);
}
