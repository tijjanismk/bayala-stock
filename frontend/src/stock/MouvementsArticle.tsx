import { useInfiniteQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useLocation, useSearchParams } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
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
  appelerApi,
  CLASSES_CHOIX,
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  siteDeLAdresse,
  TOUS,
  useSites,
  type Site,
} from "./donnees";
import {
  dateHeureCourte,
  jourLisible,
  mouvementLisible,
  natureLisible,
  nombreLisible,
  quantiteLisible,
} from "./formats";
import { LienExcel } from "./LienExcel";
import { OptionsSites } from "./OptionsSites";
import { Suite } from "./Suite";
import { LienDeLigne } from "@/components/LienDeLigne";

type Filtres = { site: string; depuis: string; jusqua: string };

const JOUR = /^\d{4}-\d{2}-\d{2}$/;
const jourValable = (texte: string | null) =>
  texte && JOUR.test(texte) ? texte : "";

/**
 * Les filtres de la fiche, tels que le JSON et l'Excel les reçoivent. Sans
 * période, le serveur choisit (T189) ; l'écran n'invente aucune date.
 */
function requeteFiche(filtres: Filtres) {
  return {
    site: filtres.site === TOUS ? undefined : Number(filtres.site),
    depuis: filtres.depuis || undefined,
    jusqua: filtres.jusqua || undefined,
  };
}

function lirePage(articleId: number, filtres: Filtres, page: number) {
  return appelerApi(() =>
    api.GET("/api/stock/articles/{article_id}", {
      params: {
        path: { article_id: articleId },
        query: { page, par_page: PAR_PAGE, ...requeteFiche(filtres) },
      },
    }),
  );
}

type LigneDeFiche = components["schemas"]["LigneDeFiche"];

/**
 * Les lignes des pages chargées, sans doublon (T272, porteur : « Dédoublonner
 * dans l'écran ») : la fiche va du plus récent au plus ancien, paginée par
 * décalage ; un mouvement saisi pendant la lecture repousse d'un rang la
 * page suivante, qui rend alors une ligne déjà affichée. Le mouvement nouveau
 * apparaît au prochain chargement de la fiche.
 */
function sansDoublon(pages: { elements: LigneDeFiche[] }[]) {
  const vus = new Set<number>();
  return pages
    .flatMap((page) => page.elements)
    .filter((ligne) => {
      if (vus.has(ligne.mouvement_id)) return false;
      vus.add(ligne.mouvement_id);
      return true;
    });
}

/** « Pour ou depuis » : le client d'une livraison ou d'un retour, l'autre site d'un transfert. */
function pourOuDepuis(ligne: LigneDeFiche): string {
  if (ligne.client_nom)
    return ligne.client_quartier
      ? `${ligne.client_nom}, ${ligne.client_quartier}`
      : ligne.client_nom;
  return ligne.autre_site_nom ?? "";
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
 * (`/articles/:id`, à la marque « E-8 : mouvements et stock »), une fois par
 * page. Les filtres vivent dans l'adresse de la fiche (`site`, `depuis`,
 * `jusqua`), pour revenir du détail d'une opération sans les perdre.
 */
export function MouvementsArticle({ articleId }: { articleId: number }) {
  const [parametres, setParametres] = useSearchParams();
  const ici = useLocation();
  const filtres: Filtres = {
    site: siteDeLAdresse(parametres.get("site")) ?? TOUS,
    depuis: jourValable(parametres.get("depuis")),
    jusqua: jourValable(parametres.get("jusqua")),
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
  const lignes = sansDoublon(fiche.data?.pages ?? []);
  const total = premiere?.total ?? null;
  const ou =
    filtres.site === TOUS
      ? "sur tous mes sites"
      : `au site ${nomDuSite(sites.data, Number(filtres.site))}`;
  // La réponse dit la période appliquée : une borne que l'écran n'a pas
  // demandée vient du serveur.
  const borneParLeServeur =
    premiere !== undefined && !filtres.depuis && Boolean(premiere.depuis);

  return (
    <section
      aria-labelledby="titre-mouvements"
      className="impression-stock space-y-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="titre-mouvements" className="text-lg font-bold">
          Mouvements et stock après
        </h2>
        <div className="flex flex-wrap gap-2">
          <BoutonImprimer />
          <LienExcel
            href={lienExcel(
              `/api/stock/articles/${articleId}`,
              requeteFiche(filtres),
            )}
          />
        </div>
      </div>

      {sites.isError && (
        <Alert variant="refus">
          <p>
            La liste de vos sites n'a pas pu être lue. {sites.error.message}
          </p>
        </Alert>
      )}

      <FiltresFiche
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
          <AlertTitle>Les mouvements n'ont pas pu être lus.</AlertTitle>
          <AlertDescription>{fiche.error.message}</AlertDescription>
        </Alert>
      )}

      {premiere && (
        <p>
          Période : {periodeLisible(premiere.depuis, premiere.jusqua)}
          {borneParLeServeur &&
            " (période choisie par le serveur ; pour une période plus longue, choisissez une date de début)"}
          .
        </p>
      )}

      {premiere && lignes.length > 0 && (
        <Table aria-labelledby="legende-fiche">
          <TableCaption id="legende-fiche">
            Mouvements de {premiere.nom} ({premiere.code}, compté en{" "}
            {premiere.unite}) {ou}, du plus récent au plus ancien,{" "}
            {nombreLisible(premiere.total)} au total
          </TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>Date du geste</TableHead>
              <TableHead>Geste</TableHead>
              <TableHead>Site</TableHead>
              <TableHead className="text-right">Quantité</TableHead>
              <TableHead className="text-right">Stock après</TableHead>
              <TableHead>Par</TableHead>
              <TableHead>Pour ou depuis</TableHead>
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
                  <LienDeLigne
                    to={`/operations/${ligne.operation_id}?article=${articleId}`}
                    state={{ retour: `${ici.pathname}${ici.search}` }}
                  >
                    {natureLisible(ligne.nature)} {ligne.numero}
                  </LienDeLigne>
                </TableCell>
                <TableCell>
                  {ligne.site_nom}
                  {ligne.en_transit && (
                    <span className="block text-sm">
                      ne change pas le stock
                    </span>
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
                <TableCell>{pourOuDepuis(ligne)}</TableCell>
                <TableCell>
                  {[ligne.motif, ligne.reference].filter(Boolean).join(" ; ")}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}

      <Suite
        chargement={fiche.isPending ? "Chargement des mouvements…" : null}
        vide="Aucun mouvement sur cette période."
        affiches={lignes.length}
        total={total}
        unite={["mouvement affiché", "mouvements affichés"]}
        aSuite={fiche.hasNextPage}
        suiteEnCours={fiche.isFetchingNextPage}
        chargerSuite={() => fiche.fetchNextPage()}
      />
    </section>
  );
}

function FiltresFiche({
  sites,
  filtres,
  onAfficher,
}: {
  sites: Site[] | undefined;
  filtres: Filtres;
  onAfficher: (choix: Filtres) => void;
}) {
  // Le formulaire suit l'adresse (retour arrière du navigateur) sans être
  // remonté, pour que le focus reste sur « Afficher ».
  const cle = `${filtres.site}|${filtres.depuis}|${filtres.jusqua}`;
  const [suivi, setSuivi] = useState(cle);
  const [choix, setChoix] = useState(filtres);
  if (suivi !== cle) {
    setSuivi(cle);
    setChoix(filtres);
  }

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
          <OptionsSites sites={sites} choisi={choix.site} />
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
