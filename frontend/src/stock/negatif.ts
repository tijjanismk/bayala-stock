import { auSite, nomAvecNature } from "@/lib/sites";
import { avecUnite } from "@/pages/saisie";
import { quantiteLisible } from "./formats";

/**
 * Le stock négatif dit par le serveur après une écriture (ADR 0027, B2 ;
 * A-30, T1060). Aucune règle : `stock_negatif` n'est présent que si le stock
 * écrit après le geste est sous zéro ; l'écran le redit en mots, sans rien
 * calculer ni bloquer (E-36, T1080).
 */

/** Un stock écrit négatif : un article sur un site, tel que le serveur le rend. */
export type StockNegatif = {
  /** « site:article » : un site et un article ne se disent qu'une fois. */
  cle: string;
  /** Le nom de l'article. */
  article: string;
  unite: string;
  /** Chaîne décimale du serveur, « -3.000 ». */
  quantite: string;
  /** Où, dans une phrase : « au magasin Médine », « sur le site Kalaban ». */
  lieu: string;
};

/** Une ligne rendue par une écriture ; `nom` et `unite` selon la route. */
export type LigneEcrite = {
  article_id: number;
  stock_negatif?: string | null;
  nom?: string;
  unite?: string;
};

export type Designation = { nom: string; unite: string };

/**
 * Où est un site, dans une phrase : « au magasin Médine », « à l'entrepôt
 * Sogoniko » quand sa nature est connue ; sinon « sur le site Médine ». Un nom
 * que la réponse ne dit pas ne casse rien : « sur le site de l'opération ».
 */
export function lieuDuSite(
  nom: string | null | undefined,
  nature?: string | null,
): string {
  if (!nom) return "sur le site de l'opération";
  return nature
    ? auSite(nomAvecNature(nom, nature, false))
    : `sur le site ${nom}`;
}

/**
 * Les stocks négatifs des lignes d'une opération, sur son site. Absent ou
 * `null` : pas d'avertissement (le schéma dit `string | null`, la réponse
 * n'écrit jamais `null`). Une ligne sans nom le prend dans `articles` ; un
 * article que rien ne nomme se dit « Un article », jamais par sa clé (ADR 0018).
 */
export function stocksNegatifs(
  // Le geste est déjà enregistré : une réponse sans lignes ne dit rien, et
  // l'avertissement ne casse jamais le succès (T1085).
  lignes: readonly LigneEcrite[] | null | undefined,
  site: { id: number; lieu: string },
  articles?: ReadonlyMap<number, Designation>,
): StockNegatif[] {
  return (lignes ?? []).flatMap((ligne) => {
    if (typeof ligne.stock_negatif !== "string") return [];
    const connu = articles?.get(ligne.article_id);
    return [
      {
        cle: `${site.id}:${ligne.article_id}`,
        article: ligne.nom ?? connu?.nom ?? "Un article",
        unite: ligne.unite ?? connu?.unite ?? "",
        quantite: ligne.stock_negatif,
        lieu: site.lieu,
      },
    ];
  });
}

/**
 * Un site et un article ne se disent qu'une fois : le dernier constat reste,
 * à la place du premier (un remplacement répète le même stock sur le corrigé
 * et sur chaque retour corrigé, T1062, T1083).
 */
export function sansDoublons(
  negatifs: readonly StockNegatif[],
): StockNegatif[] {
  const parCle = new Map<string, StockNegatif>();
  for (const negatif of negatifs) parCle.set(negatif.cle, negatif);
  return [...parCle.values()];
}

/** Un document rendu par une écriture : opération, livraison ou retour. */
export type DocumentEcrit = {
  site_id: number;
  site_nom?: string | null;
  lignes?: readonly LigneEcrite[] | null;
};

/**
 * Les stocks négatifs de plusieurs documents rendus ensemble (un remplacement,
 * ADR 0020) : le nom d'un site ou d'un article que l'un ne dit pas se lit dans
 * un autre (un retour ne nomme ni son site ni ses articles, sa contre-passation
 * les nomme) ; chaque site et article ne se dit qu'une fois (T1083).
 */
export function negatifsDesDocuments(
  documents: readonly DocumentEcrit[],
  natures: ReadonlyMap<number, string> = new Map(),
): StockNegatif[] {
  const noms = new Map<number, string>();
  const designations = new Map<number, Designation>();
  for (const document of documents) {
    if (document.site_nom) noms.set(document.site_id, document.site_nom);
    for (const ligne of document.lignes ?? []) {
      if (ligne.nom) {
        designations.set(ligne.article_id, {
          nom: ligne.nom,
          unite: ligne.unite ?? "",
        });
      }
    }
  }
  return sansDoublons(
    documents.flatMap((document) =>
      stocksNegatifs(
        document.lignes,
        {
          id: document.site_id,
          lieu: lieuDuSite(
            noms.get(document.site_id),
            natures.get(document.site_id),
          ),
        },
        designations,
      ),
    ),
  );
}

/** « −3 sacs », « −1 284,5 kg » : le signe moins, collé au nombre (T1081). */
export function quantiteNegative(quantite: string, unite: string): string {
  // Le pluriel de l'unité se lit sur le « - » du clavier, que `Number` connaît.
  const texte = unite
    ? avecUnite(quantiteLisible(quantite), unite)
    : quantiteLisible(quantite);
  return texte.replace(/^-/, "−");
}

/** « Riz brisé 50 kg : le stock écrit est de −3 sacs au magasin Médine. » */
export function phraseDuStockNegatif(negatif: StockNegatif): string {
  return `${negatif.article} : le stock écrit est de ${quantiteNegative(negatif.quantite, negatif.unite)} ${negatif.lieu}.`;
}

function estObjet(valeur: unknown): valeur is Record<string, unknown> {
  return typeof valeur === "object" && valeur !== null;
}

/**
 * Les stocks négatifs reçus par la navigation (`state.negatifs`), après un
 * geste qui mène à une fiche : rien n'est cru sans être vérifié, comme
 * l'annonce.
 */
export function negatifsRecus(state: unknown): StockNegatif[] {
  if (!estObjet(state) || !Array.isArray(state.negatifs)) return [];
  return state.negatifs.filter(
    (negatif): negatif is StockNegatif =>
      estObjet(negatif) &&
      typeof negatif.cle === "string" &&
      typeof negatif.article === "string" &&
      typeof negatif.unite === "string" &&
      typeof negatif.quantite === "string" &&
      typeof negatif.lieu === "string",
  );
}
