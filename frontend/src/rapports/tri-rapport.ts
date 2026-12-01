// Tri et regroupement des écrans des rapports (E-26, A-20 ; T740 à T744).
// Aucune règle : le serveur ordonne, regroupe et additionne ; l'écran envoie
// `tri`, `sens` et `groupe` lus dans l'adresse, et montre ce que la réponse
// dit avoir appliqué (`aria-sort`, légende, lignes de groupe).

import { useSearchParams } from "react-router";
import type { operations } from "@/api/schema";

export type Sens = "asc" | "desc";

type Requete<Op extends keyof operations> = NonNullable<
  operations[Op]["parameters"]["query"]
>;
/** Les colonnes que l'API accepte pour `tri` : la liste du schéma, qui change avec lui. */
export type ColonneDe<Op extends keyof operations> = NonNullable<
  Requete<Op> extends { tri?: infer T } ? T : never
>;
/** Les regroupements que l'API accepte pour `groupe`. */
export type GroupeDe<Op extends keyof operations> = NonNullable<
  Requete<Op> extends { groupe?: infer T } ? T : never
>;
/** Ce que dit la colonne, pour la phrase de l'ordre : une date, un texte, un nombre ou un numéro (« ENV-41 », trié par son identifiant). */
export type Genre = "date" | "texte" | "nombre" | "numero";
export type SpecColonne = { libelle: string; genre: Genre };

/** Ce que la réponse d'un rapport dit du tri, du regroupement et des sous-totaux. */
export type PageReglee = {
  tri?: string | null;
  sens?: Sens | null;
  groupe?: string | null;
  sous_totaux?:
    | {
        groupe: string;
        libelle: string;
        lignes: number;
        commandes?: number | null;
        quantites?: { [cle: string]: string } | null;
      }[]
    | null;
};

function cleDe<K extends string>(
  table: Partial<Record<K, unknown>>,
  texte: string | null,
): K | undefined {
  return texte !== null && Object.hasOwn(table, texte)
    ? (texte as K)
    : undefined;
}

/**
 * Le tri et le regroupement de l'adresse : une valeur que le rapport ne permet
 * pas est ignorée (le serveur refuserait de toute façon, 422).
 */
export function useReglage<C extends string, G extends string>(
  colonnes: Partial<Record<C, SpecColonne>>,
  groupes: Partial<Record<G, string>>,
) {
  const [parametres, setParametres] = useSearchParams();
  const tri = cleDe(colonnes, parametres.get("tri"));
  const texteSens = parametres.get("sens");
  const sens: Sens | undefined =
    texteSens === "asc" || texteSens === "desc" ? texteSens : undefined;
  const groupe = cleDe(groupes, parametres.get("groupe"));

  return {
    colonnes,
    groupes,
    tri,
    sens,
    groupe,
    /** Pour la requête du rapport et le lien de l'export. */
    requete: { tri, sens, groupe },
    /** Les filtres réécrivent l'adresse : le tri reste (T744). */
    avec: (choix: Record<string, string | number | undefined>) => ({
      ...choix,
      tri,
      sens,
    }),
    /** Pour la clé de lecture : le tri change, les filtres non. */
    cle: [tri, sens, groupe],
    appliquer(page: PageReglee | undefined): TriApplique<C, G> {
      return {
        colonnes,
        groupes,
        appliquee: {
          tri: page?.tri ?? undefined,
          sens: page?.sens ?? undefined,
        },
        groupeApplique: cleDe(groupes, page?.groupe ?? null),
        trier(colonne: C) {
          const suivant: Sens =
            page?.tri === colonne
              ? page.sens === "asc"
                ? "desc"
                : "asc"
              : "asc";
          setParametres((avant) => {
            const nouveau = new URLSearchParams(avant);
            nouveau.set("tri", colonne);
            nouveau.set("sens", suivant);
            return nouveau;
          });
        },
      };
    },
  };
}

export type TriApplique<C extends string, G extends string = string> = {
  colonnes: Partial<Record<C, SpecColonne>>;
  groupes: Partial<Record<G, string>>;
  appliquee: { tri?: string; sens?: Sens };
  groupeApplique: G | undefined;
  trier: (colonne: C) => void;
};

const ORDRES: Record<Genre, [Sens, string][]> = {
  date: [
    ["asc", "du plus ancien au plus récent"],
    ["desc", "du plus récent au plus ancien"],
  ],
  texte: [
    ["asc", "de A à Z"],
    ["desc", "de Z à A"],
  ],
  numero: [
    ["asc", "par numéro croissant"],
    ["desc", "par numéro décroissant"],
  ],
  nombre: [
    ["asc", "du plus petit au plus grand"],
    ["desc", "du plus grand au plus petit"],
  ],
};

/**
 * L'ordre appliqué en mots, pour la légende du tableau : « tri : Date du
 * geste, du plus récent au plus ancien ; regroupement : Jour ». Vide tant que
 * le serveur n'a rien dit.
 */
export function phraseDeLOrdre<C extends string, G extends string>(
  tri: TriApplique<C, G>,
): string {
  const { tri: colonne, sens } = tri.appliquee;
  const parties: string[] = [];
  const spec = colonne
    ? (tri.colonnes as Record<string, SpecColonne | undefined>)[colonne]
    : undefined;
  if (spec && sens) {
    const ordre = ORDRES[spec.genre].find(([s]) => s === sens)?.[1];
    parties.push(`tri : ${spec.libelle}, ${ordre}`);
  }
  if (tri.groupeApplique)
    parties.push(
      `regroupement : ${tri.groupes[tri.groupeApplique] ?? tri.groupeApplique}`,
    );
  return parties.join(" ; ");
}

/** La légende d'un tableau : son titre, son compte, puis l'ordre. */
export function legendeAvecOrdre<C extends string, G extends string>(
  debut: string,
  tri: TriApplique<C, G>,
): string {
  const phrase = phraseDeLOrdre(tri);
  return phrase ? `${debut} ; ${phrase}` : debut;
}

/** Le choix du regroupement, pour le formulaire des filtres (valeur vide : aucun). */
export function optionsDeGroupes<G extends string>(
  groupes: Partial<Record<G, string>>,
): { valeur: string; libelle: string }[] {
  return Object.entries<string | undefined>(groupes).map(
    ([valeur, libelle]) => ({ valeur, libelle: libelle ?? valeur }),
  );
}
