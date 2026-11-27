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
  appelerApi,
  CLASSES_CHOIX,
  nomDuSite,
  PAR_PAGE,
  siteDeLAdresse,
  siteParDefaut,
  TOUS,
  useSites,
  type Site,
} from "./donnees";
import { jourLisible, nombreLisible, quantiteLisible } from "./formats";
import { OptionsSites } from "./OptionsSites";
import { Suite } from "./Suite";

const JOUR = /^\d{4}-\d{2}-\d{2}$/;

function lirePage(site: string, jour: string, page: number) {
  const query = { page, par_page: PAR_PAGE, jour: jour || undefined };
  return appelerApi(() =>
    site === TOUS
      ? api.GET("/api/stock/total", { params: { query } })
      : api.GET("/api/stock/sites/{site_id}", {
          params: { path: { site_id: Number(site) }, query },
        }),
  );
}

/** Écran du stock (E-8) : un site ou tous, présent ou à la fin d'un jour. */
export function PageStock() {
  const [parametres, setParametres] = useSearchParams();
  const sites = useSites();
  const siteChoisi = siteDeLAdresse(parametres.get("site"));
  const site = siteChoisi ?? siteParDefaut(sites.data);
  const jourAdresse = parametres.get("jour") ?? "";
  const jour = JOUR.test(jourAdresse) ? jourAdresse : "";
  // sans site valable dans l'adresse, on attend la liste des sites (T250)
  const pret = siteChoisi !== null || !sites.isPending;

  const stock = useInfiniteQuery({
    queryKey: ["stock", site, jour],
    queryFn: ({ pageParam }) => lirePage(site, jour, pageParam),
    initialPageParam: 1,
    getNextPageParam: (derniere, pages) =>
      pages.length * PAR_PAGE < derniere.total ? pages.length + 1 : undefined,
    enabled: pret,
  });

  const lignes = stock.data?.pages.flatMap((p) => p.elements) ?? [];
  const total = stock.data?.pages[0]?.total ?? null;
  const jourServeur = stock.data?.pages[0]?.jour;
  const nomSite =
    site === TOUS ? "Tous mes sites" : nomDuSite(sites.data, Number(site));
  const sousTitre = jourServeur
    ? `${nomSite}, au ${jourLisible(jourServeur)}`
    : nomSite;

  return (
    <Page
      titre="Stock"
      sousTitre={sousTitre}
      fil={[{ texte: "Accueil", chemin: "/" }]}
    >
      <div className="impression-stock space-y-4">
        <div className="flex flex-wrap gap-2">
          <BoutonImprimer />
        </div>

        {total !== null && (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <li>
              <Card className="gap-1">
                <span className="text-muted-foreground">Articles listés</span>
                <span className="text-2xl font-bold">
                  {nombreLisible(total)}
                </span>
              </Card>
            </li>
          </ul>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresStock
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

        {lignes.length > 0 && (
          <Table aria-labelledby="legende-stock">
            <TableCaption id="legende-stock">
              {site === TOUS
                ? "Stock de tous mes sites, transit compris"
                : `Stock du site ${nomSite}`}
              , {nombreLisible(total ?? 0)}{" "}
              {total === 1 ? "article" : "articles"}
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
        )}

        <Suite
          chargement={stock.isPending && pret ? "Chargement du stock…" : null}
          vide="Aucun article dans ce stock."
          affiches={lignes.length}
          total={total}
          unite={["article affiché", "articles affichés"]}
          aSuite={stock.hasNextPage}
          suiteEnCours={stock.isFetchingNextPage}
          chargerSuite={() => stock.fetchNextPage()}
        />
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
  // Le formulaire suit l'adresse (retour arrière du navigateur) sans être
  // remonté, pour que le focus reste sur « Afficher ».
  const cle = `${site}|${jour}`;
  const [suivi, setSuivi] = useState(cle);
  const [choixSite, setChoixSite] = useState(site);
  const [choixJour, setChoixJour] = useState(jour);
  if (suivi !== cle) {
    setSuivi(cle);
    setChoixSite(site);
    setChoixJour(jour);
  }

  function afficher(evenement: FormEvent) {
    evenement.preventDefault();
    onAfficher(
      choixJour ? { site: choixSite, jour: choixJour } : { site: choixSite },
    );
  }

  return (
    <form
      onSubmit={afficher}
      className="pas-a-l-impression grid grid-cols-1 items-start gap-3 sm:grid-cols-[1fr_1fr_auto]"
    >
      <div className="space-y-1">
        <Label htmlFor="stock-site">Site</Label>
        <select
          id="stock-site"
          className={CLASSES_CHOIX}
          value={choixSite}
          onChange={(e) => setChoixSite(e.target.value)}
        >
          <OptionsSites sites={sites} choisi={choixSite} />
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
      <Button type="submit" className="sm:mt-7">
        Afficher
      </Button>
    </form>
  );
}
