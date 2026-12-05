import { useInfiniteQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  siteDeLAdresse,
  siteParDefaut,
  TOUS,
  useSites,
  type Site,
} from "./donnees";
import {
  estNegatif,
  jourLisible,
  nombreLisible,
  stockLisible,
} from "./formats";
import { LienExcel } from "./LienExcel";
import { OptionsSites } from "./OptionsSites";
import { Suite } from "./Suite";
import { LienDeLigne } from "@/components/LienDeLigne";

const JOUR = /^\d{4}-\d{2}-\d{2}$/;

/** Dans l'adresse de l'écran comme dans la requête : `negatifs=true`. */
const OUI = "true";

type Filtres = {
  site: string;
  jour: string;
  recherche: string;
  /** Les stocks négatifs seulement : le serveur filtre (ADR 0027, C2). */
  negatifs: boolean;
};

/** Les filtres de l'écran, tels que le JSON et l'Excel les reçoivent. */
function requeteStock({ jour, recherche, negatifs }: Filtres) {
  return {
    jour: jour || undefined,
    recherche: recherche || undefined,
    negatifs: negatifs || undefined,
  };
}

function cheminStock(site: string) {
  return site === TOUS ? "/api/stock/total" : `/api/stock/sites/${site}`;
}

function lirePage(filtres: Filtres, page: number) {
  const query = { page, par_page: PAR_PAGE, ...requeteStock(filtres) };
  return appelerApi(() =>
    filtres.site === TOUS
      ? api.GET("/api/stock/total", { params: { query } })
      : api.GET("/api/stock/sites/{site_id}", {
          params: { path: { site_id: Number(filtres.site) }, query },
        }),
  );
}

function Carte({
  titre,
  valeur,
  detail,
}: {
  titre: string;
  valeur: number;
  detail?: string;
}) {
  return (
    <li>
      <Card className="h-full gap-1">
        <span className="text-muted-foreground">{titre}</span>
        <span className="text-2xl font-bold">{nombreLisible(valeur)}</span>
        {detail && (
          <span className="text-sm text-muted-foreground">{detail}</span>
        )}
      </Card>
    </li>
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
  const recherche = (parametres.get("recherche") ?? "").trim();
  const negatifs = parametres.get("negatifs") === OUI;
  const filtres: Filtres = { site, jour, recherche, negatifs };
  // sans site valable dans l'adresse, on attend la liste des sites (T250)
  const pret = siteChoisi !== null || !sites.isPending;

  const stock = useInfiniteQuery({
    queryKey: ["stock", site, jour, recherche, negatifs],
    queryFn: ({ pageParam }) => lirePage(filtres, pageParam),
    initialPageParam: 1,
    getNextPageParam: (derniere, pages) =>
      pages.length * PAR_PAGE < derniere.total ? pages.length + 1 : undefined,
    enabled: pret,
  });

  const lignes = stock.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = stock.data?.pages[0];
  const total = premiere?.total ?? null;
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
          {pret && (
            <LienExcel
              href={lienExcel(cheminStock(site), requeteStock(filtres))}
            />
          )}
        </div>

        {premiere && (
          // Les compteurs tels que le serveur les rend (A-11), sans les réinterpréter.
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Carte titre="Articles en stock" valeur={premiere.en_stock} />
            <Carte
              titre={
                site === TOUS
                  ? "Articles en transit"
                  : "Articles en transit vers ce site"
              }
              valeur={premiere.en_transit}
              detail={`dans ${nombreLisible(premiere.envois)} ${premiere.envois > 1 ? "envois" : "envoi"}`}
            />
            <Carte titre="Articles à zéro" valeur={premiere.a_zero} />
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
          recherche={recherche}
          negatifs={negatifs}
          onAfficher={(choix) => setParametres(choix)}
        />

        {stock.isError && (
          <Alert variant="refus">
            <AlertTitle>Le stock n'a pas pu être lu.</AlertTitle>
            <AlertDescription>{stock.error.message}</AlertDescription>
          </Alert>
        )}

        {lignes.length > 0 && (
          <Table aria-labelledby="legende-stock">
            <TableCaption id="legende-stock">
              {site === TOUS
                ? "Stock de tous mes sites, transit compris"
                : `Stock du site ${nomSite}`}
              {/* Le formulaire ne s'imprime pas : la légende dit le filtre. */}
              {negatifs ? ", stocks négatifs seulement" : ""},{" "}
              {nombreLisible(total ?? 0)} {total === 1 ? "article" : "articles"}
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Article</TableHead>
                <TableHead>Code</TableHead>
                <TableHead className="text-right">Disponible</TableHead>
                <TableHead className="text-right">En transit</TableHead>
                <TableHead className="text-right">Total</TableHead>
                <TableHead>Unité</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {lignes.map((ligne) => (
                <TableRow key={ligne.article_id}>
                  <TableCell>
                    <LienDeLigne to={`/articles/${ligne.article_id}`}>
                      {ligne.nom}
                    </LienDeLigne>
                  </TableCell>
                  <TableCell>{ligne.code}</TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {stockLisible(ligne.disponible)}
                    {estNegatif(ligne.disponible) && (
                      // L'état en mots, que la couleur redouble (ADR 0021, T1081).
                      <span className="block text-sm font-semibold text-attention">
                        négatif
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {stockLisible(ligne.transit)}
                  </TableCell>
                  <TableCell className="text-right font-semibold whitespace-nowrap">
                    {stockLisible(ligne.total)}
                  </TableCell>
                  <TableCell>{ligne.unite}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        <Suite
          chargement={stock.isPending && pret ? "Chargement du stock…" : null}
          vide={
            negatifs ? "Aucun stock négatif." : "Aucun article dans ce stock."
          }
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
  recherche,
  negatifs,
  onAfficher,
}: {
  sites: Site[] | undefined;
  site: string;
  jour: string;
  recherche: string;
  negatifs: boolean;
  onAfficher: (choix: Record<string, string>) => void;
}) {
  // Le formulaire suit l'adresse (retour arrière du navigateur) sans être
  // remonté, pour que le focus reste sur « Afficher ».
  const cle = `${site}|${jour}|${recherche}|${negatifs}`;
  const [suivi, setSuivi] = useState(cle);
  const [choixSite, setChoixSite] = useState(site);
  const [choixJour, setChoixJour] = useState(jour);
  const [choixRecherche, setChoixRecherche] = useState(recherche);
  const [choixNegatifs, setChoixNegatifs] = useState(negatifs);
  if (suivi !== cle) {
    setSuivi(cle);
    setChoixSite(site);
    setChoixJour(jour);
    setChoixRecherche(recherche);
    setChoixNegatifs(negatifs);
  }

  function afficher(evenement: FormEvent) {
    evenement.preventDefault();
    const choix: Record<string, string> = { site: choixSite };
    if (choixJour) choix.jour = choixJour;
    if (choixRecherche.trim()) choix.recherche = choixRecherche.trim();
    if (choixNegatifs) choix.negatifs = OUI;
    onAfficher(choix);
  }

  return (
    <form
      onSubmit={afficher}
      className="pas-a-l-impression grid grid-cols-1 items-start gap-3 sm:grid-cols-2 lg:grid-cols-3"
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
      <div className="space-y-1">
        <Label htmlFor="stock-recherche">Chercher un article</Label>
        <Input
          id="stock-recherche"
          type="search"
          value={choixRecherche}
          onChange={(e) => setChoixRecherche(e.target.value)}
          aria-describedby="stock-recherche-aide"
        />
        <p id="stock-recherche-aide" className="text-sm text-muted-foreground">
          Code ou nom ; vide : tous les articles.
        </p>
      </div>
      <label className="flex min-h-11 cursor-pointer items-center gap-2 sm:mt-7 lg:col-span-2 lg:mt-0">
        <input
          type="checkbox"
          className="size-5 shrink-0 accent-bleu"
          checked={choixNegatifs}
          onChange={(e) => setChoixNegatifs(e.target.checked)}
        />
        Stocks négatifs seulement
      </label>
      <Button type="submit" className="sm:col-span-2 lg:col-span-1">
        Afficher
      </Button>
    </form>
  );
}
