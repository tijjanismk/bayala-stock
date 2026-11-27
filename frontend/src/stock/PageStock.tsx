import { useInfiniteQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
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
import { Page } from "@/coque/Page";
import { BoutonImprimer } from "./BoutonImprimer";
import {
  CLASSES_CHOIX,
  messageErreur,
  PAR_PAGE,
  siteParDefaut,
  TOUS,
  useSites,
  type Site,
} from "./donnees";
import { OptionsSites } from "./OptionsSites";
import { jourLisible, quantiteLisible } from "./formats";

async function lirePage(site: string, jour: string, page: number) {
  const query = { page, par_page: PAR_PAGE, jour: jour || undefined };
  const { data, error } =
    site === TOUS
      ? await api.GET("/api/stock/total", { params: { query } })
      : await api.GET("/api/stock/sites/{site_id}", {
          params: { path: { site_id: Number(site) }, query },
        });
  if (!data) throw new Error(messageErreur(error));
  return data;
}

/** Écran du stock (E-8) : un site ou tous, présent ou à la fin d'un jour. */
export function PageStock() {
  const [parametres, setParametres] = useSearchParams();
  const sites = useSites();
  const site = parametres.get("site") ?? siteParDefaut(sites.data);
  const jour = parametres.get("jour") ?? "";
  const pret = parametres.has("site") || !sites.isPending;

  const stock = useInfiniteQuery({
    queryKey: ["stock", site, jour],
    queryFn: ({ pageParam }) => lirePage(site, jour, pageParam),
    initialPageParam: 1,
    getNextPageParam: (derniere, pages) =>
      pages.length * PAR_PAGE < derniere.total ? pages.length + 1 : undefined,
    enabled: pret,
  });

  const lignes = stock.data?.pages.flatMap((p) => p.elements) ?? [];
  const total = stock.data?.pages[0]?.total ?? 0;
  const jourServeur = stock.data?.pages[0]?.jour;
  const nomSite =
    site === TOUS
      ? "Tous mes sites"
      : (sites.data?.find((s) => String(s.id) === site)?.nom ?? "");
  const sousTitre = [
    nomSite,
    jourServeur ? `au ${jourLisible(jourServeur)}` : "",
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <Page
      titre="Stock"
      sousTitre={sousTitre || undefined}
      fil={[{ texte: "Accueil", chemin: "/" }]}
    >
      <div className="impression-stock space-y-4">
        <div className="flex flex-wrap gap-2">
          <BoutonImprimer />
        </div>

        {stock.data && (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <li>
              <Card className="gap-1">
                <span className="text-muted-foreground">Articles listés</span>
                <span className="text-2xl font-bold">
                  {quantiteLisible(String(total))}
                </span>
              </Card>
            </li>
          </ul>
        )}

        <FiltresStock
          key={`${site}|${jour}`}
          sites={sites.data}
          site={site}
          jour={jour}
          onAfficher={(choix) => setParametres(choix)}
        />

        {stock.isError && (
          <Alert variant="refus">
            <p>{stock.error.message}</p>
          </Alert>
        )}
        {stock.isPending && pret && <p role="status">Chargement du stock…</p>}

        {stock.data && (
          <>
            <Table aria-labelledby="legende-stock">
              <TableCaption id="legende-stock">
                {site === TOUS
                  ? "Stock de tous mes sites, transit compris"
                  : `Stock du site ${nomSite}`}
                , {quantiteLisible(String(total))} articles
              </TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead>Article</TableHead>
                  <TableHead>Code</TableHead>
                  <TableHead className="text-right">Disponible</TableHead>
                  <TableHead className="text-right">En transit</TableHead>
                  <TableHead className="text-right">Total</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {lignes.map((ligne) => (
                  <TableRow key={ligne.article_id}>
                    <TableCell>
                      <Link
                        to={`/articles/${ligne.article_id}`}
                        className="inline-flex min-h-11 items-center text-bleu underline underline-offset-4"
                      >
                        {ligne.nom}
                      </Link>
                    </TableCell>
                    <TableCell>{ligne.code}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">
                      {quantiteLisible(ligne.disponible)}
                    </TableCell>
                    <TableCell className="text-right whitespace-nowrap">
                      {quantiteLisible(ligne.transit)}
                    </TableCell>
                    <TableCell className="text-right font-semibold whitespace-nowrap">
                      {quantiteLisible(ligne.total)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <p className="flex flex-wrap items-center gap-3">
              <span>
                {lignes.length} articles affichés sur{" "}
                {quantiteLisible(String(total))}.
              </span>
              {stock.hasNextPage && (
                <Button
                  type="button"
                  variant="outline"
                  className="pas-a-l-impression"
                  disabled={stock.isFetchingNextPage}
                  onClick={() => stock.fetchNextPage()}
                >
                  Afficher les suivants
                </Button>
              )}
            </p>
          </>
        )}
      </div>
    </Page>
  );
}

function FiltresStock({
  sites,
  site,
  jour,
  onAfficher,
}: {
  sites: Site[] | undefined;
  site: string;
  jour: string;
  onAfficher: (choix: Record<string, string>) => void;
}) {
  const [choixSite, setChoixSite] = useState(site);
  const [choixJour, setChoixJour] = useState(jour);

  function afficher(evenement: FormEvent) {
    evenement.preventDefault();
    onAfficher(
      choixJour ? { site: choixSite, jour: choixJour } : { site: choixSite },
    );
  }

  return (
    <form
      onSubmit={afficher}
      className="pas-a-l-impression grid grid-cols-1 items-end gap-3 sm:grid-cols-[1fr_1fr_auto]"
    >
      <div className="space-y-1">
        <Label htmlFor="stock-site">Site</Label>
        <select
          id="stock-site"
          className={CLASSES_CHOIX}
          value={choixSite}
          onChange={(e) => setChoixSite(e.target.value)}
        >
          <OptionsSites sites={sites} />
        </select>
      </div>
      <div className="space-y-1">
        <Label htmlFor="stock-jour">Stock à la fin du jour</Label>
        <Input
          id="stock-jour"
          type="date"
          value={choixJour}
          onChange={(e) => setChoixJour(e.target.value)}
          aria-describedby="stock-jour-aide"
        />
        <p id="stock-jour-aide" className="text-sm text-muted-foreground">
          Vide : le stock présent.
        </p>
      </div>
      <Button type="submit" className="sm:mb-7">
        Afficher
      </Button>
    </form>
  );
}
