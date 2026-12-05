import { queryOptions, useQuery } from "@tanstack/react-query";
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
import {
  lieuDuSite,
  sansDoublons,
  stocksNegatifs,
  type Designation,
  type DocumentEcrit,
  type StockNegatif,
} from "@/stock/negatif";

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
 * Vrai pour le seul superutilisateur actif, tel que `/api/moi` le dit (T561) ;
 * faux sans session connue. Il ne sert qu'à montrer ou cacher un bouton : le
 * serveur juge (403).
 */
export function useSuperutilisateur(): boolean {
  return useSession()?.moi.superutilisateur ?? false;
}

/**
 * Vrai quand `/api/moi` dit que ce magasin ne vend pas son propre stock
 * (`vend_son_stock` à faux, ADR 0023) ; faux s'il le vend, ou sans session
 * connue. Il ne sert qu'à ne pas prendre le magasin d'office pour une ligne :
 * le serveur juge le site de chaque ligne.
 */
export function useMagasinSansStockPropre(magasin: number): boolean {
  return (
    useSession()?.moi.sites.some(
      (site) => site.id === magasin && site.vend_son_stock === false,
    ) ?? false
  );
}

/**
 * Le site d'une ligne en mots (ADR 0022) : « Magasin Médine » si c'est celui de
 * la commande, sinon « Entrepôt Kalaban » ; le serveur ne met sur une ligne que
 * le magasin de la commande ou l'un de ses entrepôts. L'écran ne fait qu'écrire.
 */
export function nomDuSiteDeLaLigne(
  commande: Pick<Commande, "magasin_id">,
  ligne: Pick<LigneCommande, "site_id" | "site_nom">,
): string {
  return nomAvecNature(
    ligne.site_nom,
    ligne.site_id === commande.magasin_id ? "magasin" : "depot",
  );
}

/** Le nom et l'unité de chaque article d'une commande, que ses gestes ne redisent pas. */
function designationsDe(
  commande: Pick<Commande, "lignes">,
): Map<number, Designation> {
  return new Map(
    commande.lignes.map((ligne) => [
      ligne.article_id,
      { nom: ligne.article_nom, unite: ligne.unite },
    ]),
  );
}

/**
 * Les stocks négatifs que le serveur dit après un geste d'une commande
 * (livraisons, retour ; ADR 0027, T1060) : le stock est celui du site du
 * geste, d'où part la livraison, où revient le retour. Un site d'une commande
 * est son magasin ou l'un de ses entrepôts, comme pour ses lignes.
 */
export function negatifsDesGestes(
  commande: Pick<Commande, "magasin_id" | "lignes">,
  gestes: readonly DocumentEcrit[],
): StockNegatif[] {
  const designations = designationsDe(commande);
  return sansDoublons(
    gestes.flatMap((geste) =>
      stocksNegatifs(
        geste.lignes,
        {
          id: geste.site_id,
          lieu: lieuDuSite(
            geste.site_nom,
            geste.site_id === commande.magasin_id ? "magasin" : "depot",
          ),
        },
        designations,
      ),
    ),
  );
}

/** « 3 articles » : les articles distincts des lignes, un article pouvant en avoir deux (un par site). */
export function nombreDArticles(lignes: Pick<LigneCommande, "article_id">[]) {
  return new Set(lignes.map((ligne) => ligne.article_id)).size;
}

/** Aide du champ « Référence » (ADR 0019) : ce que le serveur appelle ainsi. */
export const AIDE_REFERENCE =
  "n° de facture ou de commande de l'autre logiciel";

/** Le refus du serveur qui nomme la référence (`champs.reference`, T562), ou rien. */
export function refusDeLaReference(refus: Refus | null): string | undefined {
  return refus?.champs?.reference;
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

/**
 * Une ligne se désigne par son article et son site (ADR 0022, E-27). Un ajout
 * sans site (`null`, E-28) : le serveur donne le sien à la ligne, ou le
 * demande (ADR 0023).
 */
export type Etape =
  | { genre: "reference"; reference: string | null }
  | { genre: "ajout"; article: number; site: number | null; quantite: string }
  | { genre: "quantite"; article: number; site: number; quantite: string }
  | { genre: "retrait"; article: number; site: number };

type LigneVoulue = { article: Article; quantite: string; site?: number | null };

/**
 * La ligne enregistrée que désigne chaque ligne saisie, dans l'ordre de la
 * saisie : celle de son article et de son site (E-27). Une ligne saisie sans
 * site désigne la ligne de son article qu'aucune autre ne désigne : celle que
 * le serveur a mise au site de son choix (E-28). `undefined` : pas enregistrée.
 */
export function lignesDesignees(
  commande: Commande,
  saisie: Pick<LigneVoulue, "article" | "site">[],
): (LigneCommande | undefined)[] {
  const parSite = saisie.map((ligne) =>
    ligne.site == null
      ? undefined
      : commande.lignes.find(
          (enregistree) =>
            enregistree.article_id === ligne.article.id &&
            enregistree.site_id === ligne.site,
        ),
  );
  const prises = new Set(parSite.flatMap((ligne) => (ligne ? [ligne.id] : [])));
  return saisie.map((ligne, rang) => {
    if (ligne.site != null) return parSite[rang];
    const libre = commande.lignes.find(
      (enregistree) =>
        enregistree.article_id === ligne.article.id &&
        !prises.has(enregistree.id),
    );
    if (libre) prises.add(libre.id);
    return libre;
  });
}

/**
 * Les appels qui amènent la commande enregistrée à la saisie de l'écran
 * (T275) : la référence si elle a changé (E-18 ; son refus ne laisse rien
 * d'enregistré), puis les ajouts, puis les quantités changées, puis les
 * retraits, car le serveur refuse de retirer la dernière ligne. `reference`
 * absent : l'écran ne la modifie pas. Les lignes se comparent par article et
 * site (E-27, `lignesDesignees`) ; une ligne saisie sans site et pas encore
 * enregistrée part sans site (E-28).
 */
export function etapesDeModification(
  commande: Commande,
  saisie: LigneVoulue[],
  reference?: string,
): Etape[] {
  const designees = lignesDesignees(commande, saisie);
  const ajouts: Etape[] = [];
  const quantites: Etape[] = [];
  saisie.forEach((ligne, rang) => {
    const article = ligne.article.id;
    const quantite = quantitePourEnvoi(ligne.quantite);
    const enregistree = designees[rang];
    if (!enregistree) {
      ajouts.push({
        genre: "ajout",
        article,
        site: ligne.site ?? null,
        quantite,
      });
    } else if (
      quantiteComparable(enregistree.quantite) !== quantiteComparable(quantite)
    ) {
      quantites.push({
        genre: "quantite",
        article,
        site: enregistree.site_id,
        quantite,
      });
    }
  });
  const gardees = new Set(
    designees.flatMap((ligne) => (ligne ? [ligne.id] : [])),
  );
  const retraits: Etape[] = commande.lignes
    .filter((ligne) => !gardees.has(ligne.id))
    .map((ligne) => ({
      genre: "retrait",
      article: ligne.article_id,
      site: ligne.site_id,
    }));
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
  return useQuery(requeteEmplacements(magasin, ids));
}

/** La lecture d'`useEmplacements`, pour `useQueries` (un article par ligne, E-17). */
export function requeteEmplacements(
  magasin: number | undefined,
  ids: number[],
) {
  const tries = [...new Set(ids)].sort((a, b) => a - b);
  return queryOptions({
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
 * « Magasin Médine », « Entrepôt Kalaban » : la nature dite par le serveur,
 * sauf si le nom la porte déjà (`nomAvecNature`, E-21, E-30).
 */
export function nomDuSite(site: Pick<Emplacement, "nature" | "site_nom">) {
  return nomAvecNature(site.site_nom, site.nature);
}
