import type { ReactNode } from "react";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { ImprimerPdf } from "@/components/ImprimerPdf";
import {
  appelerApi,
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  TOUS,
  useSites,
  type Site,
} from "@/stock/donnees";
import { nombreLisible, quantiteLisible } from "@/stock/formats";
import "@/stock/impression.css";
import { Suite } from "@/stock/Suite";
import { FiltresSiteArticle } from "./ChampsMouvements";
import {
  choixDeLAdresse,
  enChargement,
  FIL_RAPPORTS,
  periodeLisible,
  siteDeLaRequete,
  sansLecture,
  useRapport,
} from "./commun";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import { useArticle, useFiltresDeLAdresse } from "./journal";
import { EnteteTri } from "./ComposantsTri";
import {
  legendeAvecOrdre,
  useReglage,
  type ColonneDe,
  type Sens,
  type SpecColonne,
} from "./tri-rapport";

type ColonneRuptures = ColonneDe<"rapport_ruptures">;

// Les colonnes qui se trient et les regroupements permis (A-20, T700, T702).
const COLONNES_RUPTURES = {
  site_code: { libelle: "Magasin", genre: "texte" },
  article_nom: { libelle: "Article", genre: "texte" },
  quantite: { libelle: "Quantité annulée", genre: "nombre" },
  annulations: { libelle: "Annulations", genre: "nombre" },
} as const satisfies Partial<Record<ColonneRuptures, SpecColonne>>;

// Ruptures (A-5), filtrées par site, article et période (E-10). Le transit et
// les écarts des transferts sont retirés avec leurs routes (ADR 0024, A-23).

type Rapport = "ruptures";

const CHEMINS = {
  ruptures: "/api/rapports/ruptures",
} as const;

type Requete<C extends string, G extends string> = {
  site?: number;
  article?: number;
  depuis?: string;
  jusqua?: string;
  tri?: C;
  sens?: Sens;
  groupe?: G;
  page: number;
  par_page: number;
};

/** Les filtres de l'adresse, la lecture du rapport et ce qu'en dit l'écran. */
function useRapportSiteArticle<
  T extends { total: number; elements: unknown[] },
  C extends string,
  G extends string,
>(
  nom: Rapport,
  colonnes: Partial<Record<C, SpecColonne>>,
  groupes: Partial<Record<G, string>>,
  lire: (query: Requete<C, G>) => Promise<{ data?: T; error?: unknown }>,
) {
  const filtres = useFiltresDeLAdresse();
  const { site, articleId, depuis, jusqua } = filtres;
  const sites = useSites();
  const article = useArticle(articleId);
  const reglage = useReglage<C, G>(colonnes, groupes);
  const requete = {
    site: siteDeLaRequete(site),
    article: articleId ?? undefined,
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
    ...reglage.requete,
  };
  const rapport = useRapport(
    [nom, site, articleId, depuis, jusqua],
    (page) => appelerApi(() => lire({ ...requete, page, par_page: PAR_PAGE })),
    true,
    reglage.cle,
  );
  return { filtres, sites, article, requete, rapport, reglage };
}

type Lecture = Omit<
  ReturnType<typeof useRapportSiteArticle>,
  "rapport" | "reglage"
> & {
  reglage: {
    groupe?: string;
    avec: (
      choix: Record<string, string | number | undefined>,
    ) => Record<string, string | number | undefined>;
  };
  groupes: { valeur: string; libelle: string }[];
  rapport: {
    isError: boolean;
    isFetchNextPageError: boolean;
    error: Error | null;
    data?: unknown;
    isPending: boolean;
    isPlaceholderData: boolean;
    hasNextPage: boolean;
    isFetchingNextPage: boolean;
    fetchNextPage: () => Promise<{ hasNextPage: boolean }>;
  };
};

/** Le cadre commun : boutons, filtres, refus, tableau et bas de liste. */
function CadreRapport({
  nom,
  titre,
  libelleSite,
  sitesDuFiltre,
  lecture,
  premiere,
  affiches,
  vide,
  unite,
  children,
}: {
  nom: Rapport;
  titre: string;
  libelleSite: string;
  sitesDuFiltre: Site[] | undefined;
  lecture: Lecture;
  premiere:
    | { depuis?: string | null; jusqua?: string | null; total: number }
    | undefined;
  affiches: number;
  vide: string;
  unite: [string, string];
  children: ReactNode;
}) {
  const { filtres, sites, article, requete, rapport, reglage } = lecture;
  const sousTitre = premiere
    ? [
        periodeLisible(premiere.depuis, premiere.jusqua),
        filtres.site === TOUS
          ? "tous mes sites"
          : nomDuSite(sites.data, Number(filtres.site)),
        article.data?.nom,
      ]
        .filter(Boolean)
        .join(", ")
    : undefined;

  return (
    <Page titre={titre} sousTitre={sousTitre} fil={FIL_RAPPORTS}>
      <div className="impression-stock space-y-3">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <ImprimerPdf chemin={CHEMINS[nom]} requete={requete} />
            <ExportExcel href={lienExcel(CHEMINS[nom], requete)} />
          </div>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresSiteArticle
          prefixe={nom}
          libelleSite={libelleSite}
          sites={sitesDuFiltre}
          connu={article.data}
          valeurs={{
            site: filtres.site,
            article: filtres.articleId ? { id: filtres.articleId } : null,
            depuis: filtres.depuis,
            jusqua: filtres.jusqua,
            groupe: reglage.groupe ?? "",
          }}
          groupes={lecture.groupes}
          onAfficher={(choix) =>
            filtres.setParametres(choixDeLAdresse(reglage.avec(choix)))
          }
        />

        {article.isError && (
          <Alert variant="refus">
            <p>L'article demandé n'a pas pu être lu. {article.error.message}</p>
          </Alert>
        )}

        <ErreurRapport rapport={rapport} />

        {affiches > 0 && children}

        {!sansLecture(rapport) && (
          <Suite
            chargement={enChargement(rapport) ? "Chargement du rapport…" : null}
            vide={vide}
            affiches={affiches}
            total={premiere?.total ?? null}
            unite={unite}
            aSuite={rapport.hasNextPage}
            suiteEnCours={rapport.isFetchingNextPage}
            chargerSuite={() => rapport.fetchNextPage()}
          />
        )}
      </div>
    </Page>
  );
}

function legende(total: number, singulier: string, pluriel: string): string {
  return `${nombreLisible(total)} ${total === 1 ? singulier : pluriel}`;
}

/** Ruptures : quantités annulées pour rupture, par magasin et par article. */
export function RapportRuptures() {
  const lecture = useRapportSiteArticle(
    "ruptures",
    COLONNES_RUPTURES,
    {},
    (query) => api.GET("/api/rapports/ruptures", { params: { query } }),
  );
  const pages = lecture.rapport.data?.pages;
  const lignes = pages?.flatMap((p) => p.elements) ?? [];
  const premiere = pages?.[0];
  const tri = lecture.reglage.appliquer(premiere);
  return (
    <CadreRapport
      nom="ruptures"
      titre="Ruptures"
      libelleSite="Magasin"
      // Les magasins, et le site de l'adresse s'il n'en est pas un : il se
      // montre sous son nom, le serveur juge.
      sitesDuFiltre={lecture.sites.data?.filter(
        (site) =>
          site.nature === "magasin" || String(site.id) === lecture.filtres.site,
      )}
      lecture={{ ...lecture, groupes: [] }}
      premiere={premiere}
      affiches={lignes.length}
      vide="Aucune rupture pour ces filtres."
      unite={["ligne affichée", "lignes affichées"]}
    >
      <Table
        aria-labelledby="legende-ruptures"
        aria-busy={enChargement(lecture.rapport)}
      >
        <TableCaption id="legende-ruptures">
          {legendeAvecOrdre(
            `Quantités annulées pour rupture, ${legende(premiere?.total ?? 0, "ligne", "lignes")}`,
            tri,
          )}
        </TableCaption>
        <TableHeader>
          <TableRow>
            <EnteteTri tri={tri} colonne="site_code" />
            <EnteteTri tri={tri} colonne="article_nom" />
            <EnteteTri tri={tri} colonne="quantite" droite />
            <EnteteTri tri={tri} colonne="annulations" droite />
          </TableRow>
        </TableHeader>
        <TableBody>
          {lignes.map((ligne) => (
            <TableRow key={`${ligne.site_id}-${ligne.article_id}`}>
              <TableCell>{ligne.site_nom}</TableCell>
              <TableCell className="min-w-44">
                {ligne.article_nom}
                <span className="block text-sm text-muted-foreground">
                  {ligne.article_code}
                </span>
              </TableCell>
              <TableCell className="text-right whitespace-nowrap">
                {quantiteLisible(ligne.quantite)}
              </TableCell>
              <TableCell className="text-right">
                {nombreLisible(ligne.annulations)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </CadreRapport>
  );
}
