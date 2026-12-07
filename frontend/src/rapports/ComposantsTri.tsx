// Composants du tri et du regroupement des écrans des rapports (E-26) :
// l'en-tête qui se clique et les lignes de groupe. La logique est dans
// `tri-rapport.ts`.

import type { ReactNode } from "react";
import { TableBody, TableHead } from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { nombreLisible, quantiteLisible } from "@/stock/formats";
import type { PageReglee, Sens, SpecColonne, TriApplique } from "./tri-rapport";

function Fleche({ ordre }: { ordre: Sens | undefined }) {
  return (
    <svg
      viewBox="0 0 12 16"
      aria-hidden="true"
      className="size-3 shrink-0"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path
        d="M6 2L2.5 6h7z"
        fill={ordre === "asc" ? "currentColor" : "none"}
      />
      <path
        d="M6 14L2.5 10h7z"
        fill={ordre === "desc" ? "currentColor" : "none"}
      />
    </svg>
  );
}

/**
 * Un en-tête qui se clique pour trier : un vrai bouton de 44 px dans la case,
 * `aria-sort` seulement sur la colonne que le serveur dit appliquée.
 */
export function EnteteTri<C extends string>({
  tri,
  colonne,
  droite,
  className,
}: {
  tri: TriApplique<C>;
  colonne: C;
  droite?: boolean;
  className?: string;
}) {
  const actif = tri.appliquee.tri === colonne;
  const ordre = actif ? tri.appliquee.sens : undefined;
  return (
    <TableHead
      // Écrit : dans une table repliée, l'en-tête reste un en-tête (E-34).
      role="columnheader"
      aria-sort={
        ordre === "asc"
          ? "ascending"
          : ordre === "desc"
            ? "descending"
            : undefined
      }
      className={cn(droite && "text-right", className)}
    >
      <button
        type="button"
        onClick={() => tri.trier(colonne)}
        className={cn(
          "inline-flex min-h-11 items-center gap-1.5 font-semibold hover:underline focus-visible:underline",
          droite && "w-full justify-end",
          actif ? "text-foreground" : "text-muted-foreground",
        )}
      >
        {tri.colonnes[colonne]?.libelle ?? colonne}
        <Fleche ordre={ordre} />
      </button>
    </TableHead>
  );
}

type Groupee = { groupe?: string | null; groupe_libelle?: string | null };

function pluriel(n: number, singulier: string, plurielDe: string): string {
  return `${nombreLisible(n)} ${n === 1 ? singulier : plurielDe}`;
}

/**
 * Les lignes d'une page, un bloc par groupe quand le serveur les a regroupées.
 * Il coupe l'ordre rendu au changement de `groupe` : il ne trie rien. Chaque
 * bloc s'ouvre par son libellé et son sous-total, calculé par le serveur sur
 * tout le jeu filtré (« en tout »), pas sur les seules lignes chargées.
 */
export function CorpsDuRapport<L extends Groupee, C extends string>({
  lignes,
  page,
  tri,
  colonnes,
  quantitesMasquees = [],
  formaterQuantite = quantiteLisible,
  ligne,
}: {
  lignes: L[];
  page: PageReglee | undefined;
  tri: TriApplique<C>;
  /** Nombre de colonnes du tableau, pour la ligne de groupe. */
  colonnes: number;
  /** Clés des colonnes à omettre dans le sous-total du groupe. */
  quantitesMasquees?: readonly string[];
  /** `cle` : la colonne additionnée (« entree », « sortie »), pour qui en écrit une autrement (E-32). */
  formaterQuantite?: (valeur: string, cle: string) => string;
  ligne: (ligne: L) => ReactNode;
}) {
  if (!tri.groupeApplique || !lignes.some((l) => l.groupe != null))
    return <TableBody>{lignes.map(ligne)}</TableBody>;

  const sousTotaux = new Map(
    (page?.sous_totaux ?? []).map((s) => [s.groupe, s]),
  );
  const blocs: { groupe: string; libelle: string; lignes: L[] }[] = [];
  for (const l of lignes) {
    const groupe = l.groupe ?? "";
    const dernier = blocs[blocs.length - 1];
    if (dernier && dernier.groupe === groupe) dernier.lignes.push(l);
    else
      blocs.push({ groupe, libelle: l.groupe_libelle ?? groupe, lignes: [l] });
  }
  const specs = tri.colonnes as Record<string, SpecColonne | undefined>;

  return (
    <>
      {blocs.map((bloc) => {
        const total = sousTotaux.get(bloc.groupe);
        const details = [
          total ? `${pluriel(total.lignes, "ligne", "lignes")} en tout` : null,
          total?.commandes != null
            ? pluriel(total.commandes, "commande", "commandes")
            : null,
          ...Object.entries(total?.quantites ?? {})
            .filter(([cle]) => !quantitesMasquees.includes(cle))
            .map(
              ([cle, valeur]) =>
                `${specs[cle]?.libelle ?? cle} : ${formaterQuantite(valeur, cle)}`,
            ),
        ].filter(Boolean);
        return (
          <TableBody key={bloc.groupe}>
            <tr data-slot="groupe" className="border-b bg-secondary">
              <th
                scope="rowgroup"
                colSpan={colonnes}
                className="px-3 py-2 text-left font-semibold text-secondary-foreground"
              >
                {/* Reste à l'écran quand la table défile à l'horizontale. */}
                <div className="sticky left-3 w-fit max-w-[calc(100cqw-1.5rem)]">
                  {bloc.libelle}
                  {details.length > 0 && (
                    <span className="block text-sm font-normal">
                      {details.join(" ; ")}
                    </span>
                  )}
                </div>
              </th>
            </tr>
            {bloc.lignes.map(ligne)}
          </TableBody>
        );
      })}
    </>
  );
}
