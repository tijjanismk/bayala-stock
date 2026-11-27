import { useInfiniteQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { BoutonImprimer } from "./BoutonImprimer";
import {
  CLASSES_CHOIX,
  messageErreur,
  nomDuSite,
  PAR_PAGE,
  TOUS,
  useSites,
} from "./donnees";
import {
  dateHeureCourte,
  jourLisible,
  mouvementLisible,
  natureLisible,
  quantiteLisible,
} from "./formats";
import { OptionsSites } from "./OptionsSites";

type Filtres = { site: string; depuis: string; jusqua: string };

async function lirePage(articleId: number, filtres: Filtres, page: number) {
  // Sans période, le serveur choisit : les trois derniers mois pour tous les
  // sites (T189), tout l'historique pour un site. L'écran n'invente aucune date.
  const { data, error } = await api.GET("/api/stock/articles/{article_id}", {
    params: {
      path: { article_id: articleId },
      query: {
        page,
        par_page: PAR_PAGE,
        site: filtres.site === TOUS ? undefined : Number(filtres.site),
        depuis: filtres.depuis || undefined,
        jusqua: filtres.jusqua || undefined,
      },
    },
  });
  if (!data) throw new Error(messageErreur(error));
  return data;
}

function periodeLisible(depuis?: string | null, jusqua?: string | null) {
  if (depuis && jusqua)
    return `du ${jourLisible(depuis)} au ${jourLisible(jusqua)}`;
  if (depuis) return `depuis le ${jourLisible(depuis)}`;
  if (jusqua) return `jusqu'au ${jourLisible(jusqua)}`;
  return "depuis le premier mouvement";
}

/**
 * Mouvements d'un article et stock après chacun (E-8), avec filtres par site
 * et période. Sans titre de page : il se pose dans la fiche article d'E-2
 * (`/articles/:id`, à la marque « E-8 : mouvements et stock »). Les filtres
 * vivent dans l'adresse, pour revenir du détail d'une opération sans les perdre.
 */
export function MouvementsArticle({ articleId }: { articleId: number }) {
  const [parametres, setParametres] = useSearchParams();
  const filtres: Filtres = {
    site: parametres.get("site") ?? TOUS,
    depuis: parametres.get("depuis") ?? "",
    jusqua: parametres.get("jusqua") ?? "",
  };
  const sites = useSites();

  const fiche = useInfiniteQuery({
    queryKey: [
      "fiche",
      articleId,
      filtres.site,
      filtres.depuis,
      filtres.jusqua,
    ],
    queryFn: ({ pageParam }) => lirePage(articleId, filtres, pageParam),
    initialPageParam: 1,
    getNextPageParam: (derniere, pages) =>
      pages.length * PAR_PAGE < derniere.total ? pages.length + 1 : undefined,
  });

  const premiere = fiche.data?.pages[0];
  const lignes = fiche.data?.pages.flatMap((p) => p.elements) ?? [];
  const total = premiere?.total ?? 0;
  const ou =
    filtres.site === TOUS
      ? "sur tous mes sites"
      : `au site ${nomDuSite(sites.data, Number(filtres.site))}`;
  const troisMois = filtres.site === TOUS && !filtres.depuis && !filtres.jusqua;

  return (
    <section
      aria-labelledby="titre-mouvements"
      className="impression-stock space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="titre-mouvements" className="text-lg font-bold">
          Mouvements et stock après
        </h2>
        <BoutonImprimer />
      </div>

      <FiltresFiche
        key={`${filtres.site}|${filtres.depuis}|${filtres.jusqua}`}
        sites={sites.data}
        filtres={filtres}
        onAfficher={(choix) => {
          const suivants = new URLSearchParams(parametres);
          for (const [nom, valeur] of Object.entries(choix)) {
            if (valeur) suivants.set(nom, valeur);
            else suivants.delete(nom);
          }
          setParametres(suivants);
        }}
      />

      {fiche.isError && (
        <Alert variant="refus">
          <p>{fiche.error.message}</p>
        </Alert>
      )}
      {fiche.isPending && <p role="status">Chargement des mouvements…</p>}

      {premiere && (
        <>
          <p>
            Période : {periodeLisible(premiere.depuis, premiere.jusqua)}
            {troisMois &&
              " (les trois derniers mois ; pour une période plus longue, choisissez une date de début)"}
            .
          </p>
          <Table aria-labelledby="legende-fiche">
            <TableCaption id="legende-fiche">
              Mouvements de {premiere.nom} ({premiere.code}) {ou},{" "}
              {quantiteLisible(String(total))} au total
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Date du geste</TableHead>
                <TableHead>Geste</TableHead>
                <TableHead>Site</TableHead>
                <TableHead className="text-right">Quantité</TableHead>
                <TableHead className="text-right">Stock après</TableHead>
                <TableHead>Par</TableHead>
                <TableHead>Motif ou référence</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {lignes.map((ligne) => (
                <TableRow key={ligne.mouvement_id}>
                  <TableCell className="whitespace-nowrap">
                    {dateHeureCourte(ligne.date_reelle)}
                  </TableCell>
                  <TableCell>
                    <Link
                      to={`/operations/${ligne.operation_id}?article=${articleId}`}
                      className="inline-flex min-h-11 items-center text-bleu underline underline-offset-4"
                    >
                      {natureLisible(ligne.nature)} n° {ligne.operation_id}
                    </Link>
                  </TableCell>
                  <TableCell>
                    {nomDuSite(sites.data, ligne.site_id)}
                    {ligne.en_transit && (
                      <span className="block text-sm">en transit</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {mouvementLisible(ligne.quantite)}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {ligne.stock_apres === null ? (
                      <>
                        <span aria-hidden="true">—</span>
                        <span className="sr-only">
                          non calculé : ligne vue depuis un autre site
                        </span>
                      </>
                    ) : (
                      quantiteLisible(ligne.stock_apres)
                    )}
                  </TableCell>
                  <TableCell>{ligne.auteur}</TableCell>
                  <TableCell>
                    {[ligne.motif, ligne.reference].filter(Boolean).join(" ; ")}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="flex flex-wrap items-center gap-3">
            <span>
              {lignes.length} mouvements affichés sur{" "}
              {quantiteLisible(String(total))}.
            </span>
            {fiche.hasNextPage && (
              <Button
                type="button"
                variant="outline"
                className="pas-a-l-impression"
                disabled={fiche.isFetchingNextPage}
                onClick={() => fiche.fetchNextPage()}
              >
                Afficher les suivants
              </Button>
            )}
          </p>
        </>
      )}
    </section>
  );
}

function FiltresFiche({
  sites,
  filtres,
  onAfficher,
}: {
  sites: ReturnType<typeof useSites>["data"];
  filtres: Filtres;
  onAfficher: (choix: Filtres) => void;
}) {
  const [choix, setChoix] = useState(filtres);

  function afficher(evenement: FormEvent) {
    evenement.preventDefault();
    onAfficher(choix);
  }

  return (
    <form
      onSubmit={afficher}
      className="pas-a-l-impression grid grid-cols-1 items-end gap-3 sm:grid-cols-[1fr_1fr_1fr_auto]"
    >
      <div className="space-y-1">
        <Label htmlFor="fiche-site">Site</Label>
        <select
          id="fiche-site"
          className={CLASSES_CHOIX}
          value={choix.site}
          onChange={(e) => setChoix({ ...choix, site: e.target.value })}
        >
          <OptionsSites sites={sites} />
        </select>
      </div>
      <div className="space-y-1">
        <Label htmlFor="fiche-depuis">Du</Label>
        <Input
          id="fiche-depuis"
          type="date"
          value={choix.depuis}
          onChange={(e) => setChoix({ ...choix, depuis: e.target.value })}
        />
      </div>
      <div className="space-y-1">
        <Label htmlFor="fiche-jusqua">Au</Label>
        <Input
          id="fiche-jusqua"
          type="date"
          value={choix.jusqua}
          onChange={(e) => setChoix({ ...choix, jusqua: e.target.value })}
        />
      </div>
      <Button type="submit">Afficher</Button>
    </form>
  );
}
