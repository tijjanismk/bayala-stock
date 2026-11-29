import type { ReactNode } from "react";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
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
import { BoutonImprimer } from "@/stock/BoutonImprimer";
import {
  appelerApi,
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  TOUS,
  useSites,
  type Site,
} from "@/stock/donnees";
import {
  dateHeureCourte,
  nombreLisible,
  quantiteLisible,
} from "@/stock/formats";
import "@/stock/impression.css";
import { Suite } from "@/stock/Suite";
import { FiltresSiteArticle } from "./ChampsMouvements";
import {
  choixDeLAdresse,
  FIL_RAPPORTS,
  periodeLisible,
  siteDeLaRequete,
  sansLecture,
  useRapport,
} from "./commun";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import { useArticle, useFiltresDeLAdresse } from "./journal";

// Ruptures (A-5), marchandise en transit et écarts des transferts (A-7) :
// trois rapports filtrés par site, article et période (E-10).

type Rapport = "ruptures" | "transit" | "ecarts";

const CHEMINS = {
  ruptures: "/api/rapports/ruptures",
  transit: "/api/rapports/transit",
  ecarts: "/api/rapports/ecarts",
} as const;

type Requete = {
  site?: number;
  article?: number;
  depuis?: string;
  jusqua?: string;
  page: number;
  par_page: number;
};

/** Les filtres de l'adresse, la lecture du rapport et ce qu'en dit l'écran. */
function useRapportSiteArticle<
  T extends { total: number; elements: unknown[] },
>(
  nom: Rapport,
  lire: (query: Requete) => Promise<{ data?: T; error?: unknown }>,
) {
  const filtres = useFiltresDeLAdresse();
  const { site, articleId, depuis, jusqua } = filtres;
  const sites = useSites();
  const article = useArticle(articleId);
  const requete = {
    site: siteDeLaRequete(site),
    article: articleId ?? undefined,
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
  };
  const rapport = useRapport([nom, site, articleId, depuis, jusqua], (page) =>
    appelerApi(() => lire({ ...requete, page, par_page: PAR_PAGE })),
  );
  return { filtres, sites, article, requete, rapport };
}

type Lecture = Omit<ReturnType<typeof useRapportSiteArticle>, "rapport"> & {
  rapport: {
    isError: boolean;
    isFetchNextPageError: boolean;
    error: Error | null;
    data?: unknown;
    isPending: boolean;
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
  const { filtres, sites, article, requete, rapport } = lecture;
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
      <div className="impression-stock space-y-4">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <BoutonImprimer />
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
          }}
          onAfficher={(choix) => filtres.setParametres(choixDeLAdresse(choix))}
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
            chargement={rapport.isPending ? "Chargement du rapport…" : null}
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
  const lecture = useRapportSiteArticle("ruptures", (query) =>
    api.GET("/api/rapports/ruptures", { params: { query } }),
  );
  const pages = lecture.rapport.data?.pages;
  const lignes = pages?.flatMap((p) => p.elements) ?? [];
  const premiere = pages?.[0];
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
      lecture={lecture}
      premiere={premiere}
      affiches={lignes.length}
      vide="Aucune rupture pour ces filtres."
      unite={["ligne affichée", "lignes affichées"]}
    >
      <Table aria-labelledby="legende-ruptures">
        <TableCaption id="legende-ruptures">
          Quantités annulées pour rupture,{" "}
          {legende(premiere?.total ?? 0, "ligne", "lignes")}
        </TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead>Magasin</TableHead>
            <TableHead>Article</TableHead>
            <TableHead className="text-right">Quantité annulée</TableHead>
            <TableHead className="text-right">Annulations</TableHead>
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

/** Colonnes communes du transit et des écarts : l'envoi et son article. */
function CellulesEnvoi({
  ligne,
}: {
  ligne: {
    transfert_numero: string;
    date_envoi: string;
    origine_nom: string;
    destination_nom: string;
    article_nom: string;
    article_code: string;
    envoye: string;
  };
}) {
  return (
    <>
      <TableCell className="whitespace-nowrap">
        {ligne.transfert_numero}
      </TableCell>
      <TableCell className="whitespace-nowrap">
        {dateHeureCourte(ligne.date_envoi)}
      </TableCell>
      <TableCell>{ligne.origine_nom}</TableCell>
      <TableCell>{ligne.destination_nom}</TableCell>
      <TableCell className="min-w-44">
        {ligne.article_nom}
        <span className="block text-sm text-muted-foreground">
          {ligne.article_code}
        </span>
      </TableCell>
      <TableCell className="text-right whitespace-nowrap">
        {quantiteLisible(ligne.envoye)}
      </TableCell>
    </>
  );
}

function EntetesEnvoi() {
  return (
    <>
      <TableHead>Envoi</TableHead>
      <TableHead>Envoyé le</TableHead>
      <TableHead>De</TableHead>
      <TableHead>Vers</TableHead>
      <TableHead>Article</TableHead>
      <TableHead className="text-right">Envoyé</TableHead>
    </>
  );
}

/** Marchandise en transit : les envois pas encore reçus. */
export function RapportTransit() {
  const lecture = useRapportSiteArticle("transit", (query) =>
    api.GET("/api/rapports/transit", { params: { query } }),
  );
  const pages = lecture.rapport.data?.pages;
  const lignes = pages?.flatMap((p) => p.elements) ?? [];
  const premiere = pages?.[0];
  return (
    <CadreRapport
      nom="transit"
      titre="Marchandise en transit"
      libelleSite="Site d'origine ou de destination"
      sitesDuFiltre={lecture.sites.data}
      lecture={lecture}
      premiere={premiere}
      affiches={lignes.length}
      vide="Aucun envoi en transit pour ces filtres."
      unite={["ligne affichée", "lignes affichées"]}
    >
      <Table aria-labelledby="legende-transit">
        <TableCaption id="legende-transit">
          Envois pas encore reçus,{" "}
          {legende(premiere?.total ?? 0, "ligne", "lignes")}
        </TableCaption>
        <TableHeader>
          <TableRow>
            <EntetesEnvoi />
            <TableHead>Par</TableHead>
            <TableHead>Référence</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {lignes.map((ligne) => (
            <TableRow key={`${ligne.transfert_id}-${ligne.article_id}`}>
              <CellulesEnvoi ligne={ligne} />
              <TableCell>{ligne.auteur_envoi}</TableCell>
              <TableCell>{ligne.reference}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </CadreRapport>
  );
}

/** Écarts des transferts : envoyé, reçu, écart et motif de la réception. */
export function RapportEcarts() {
  const lecture = useRapportSiteArticle("ecarts", (query) =>
    api.GET("/api/rapports/ecarts", { params: { query } }),
  );
  const pages = lecture.rapport.data?.pages;
  const lignes = pages?.flatMap((p) => p.elements) ?? [];
  const premiere = pages?.[0];
  return (
    <CadreRapport
      nom="ecarts"
      titre="Écarts des transferts"
      libelleSite="Site d'origine ou de destination"
      sitesDuFiltre={lecture.sites.data}
      lecture={lecture}
      premiere={premiere}
      affiches={lignes.length}
      vide="Aucun écart pour ces filtres."
      unite={["ligne affichée", "lignes affichées"]}
    >
      <Table aria-labelledby="legende-ecarts">
        <TableCaption id="legende-ecarts">
          Écarts à la réception,{" "}
          {legende(premiere?.total ?? 0, "ligne", "lignes")}
        </TableCaption>
        <TableHeader>
          <TableRow>
            <EntetesEnvoi />
            <TableHead className="text-right">Reçu</TableHead>
            <TableHead className="text-right">Écart</TableHead>
            <TableHead>Reçu le</TableHead>
            <TableHead>Reçu par</TableHead>
            <TableHead>Motif</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {lignes.map((ligne) => (
            <TableRow key={`${ligne.transfert_id}-${ligne.article_id}`}>
              <CellulesEnvoi ligne={ligne} />
              <TableCell className="text-right whitespace-nowrap">
                {quantiteLisible(ligne.recu)}
              </TableCell>
              <TableCell className="text-right font-semibold whitespace-nowrap">
                {quantiteLisible(ligne.ecart)}
              </TableCell>
              <TableCell className="whitespace-nowrap">
                {dateHeureCourte(ligne.date_reception)}
                {ligne.retour_expediteur && (
                  <span className="block text-sm">retour à l'expéditeur</span>
                )}
              </TableCell>
              <TableCell>{ligne.auteur_reception}</TableCell>
              <TableCell>{ligne.motif_reception}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </CadreRapport>
  );
}
