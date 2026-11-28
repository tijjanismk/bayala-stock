import { Link } from "react-router";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
import { BoutonImprimer } from "@/stock/BoutonImprimer";
import {
  appelerApi,
  CLASSES_CHOIX,
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  TOUS,
  useSites,
} from "@/stock/donnees";
import {
  dateHeureCourte,
  mouvementLisible,
  natureLisible,
  nombreLisible,
} from "@/stock/formats";
import "@/stock/impression.css";
import { Suite } from "@/stock/Suite";
import {
  ChampArticle,
  ChampSite,
  type ArticleChoisi,
} from "./ChampsMouvements";
import {
  choixDeLAdresse,
  FIL_RAPPORTS,
  periodeLisible,
  siteDeLaRequete,
  useChoix,
  useRapport,
} from "./commun";
import { ExportExcel } from "./ExportExcel";
import { ChampJour, FormulaireRapport } from "./Filtres";
import {
  focaliserAfficher,
  natureDeLAdresse,
  NATURES,
  useArticle,
  useFiltresDeLAdresse,
} from "./journal";

/**
 * Journal des mouvements (E-10, A-5), ou ses seules corrections
 * (`corrections`) : mêmes lignes, sans le filtre du geste, avec le motif.
 */
export function JournalMouvements({ corrections }: { corrections: boolean }) {
  const filtres = useFiltresDeLAdresse();
  const { site, articleId, auteurId, depuis, jusqua } = filtres;
  const nature = corrections
    ? undefined
    : natureDeLAdresse(filtres.parametres.get("nature"));
  const sites = useSites();
  const article = useArticle(articleId);
  const chemin = corrections
    ? "/api/rapports/corrections"
    : "/api/rapports/mouvements";
  const requete = {
    site: siteDeLaRequete(site),
    article: articleId ?? undefined,
    auteur: auteurId ?? undefined,
    nature,
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
  };

  const rapport = useRapport(
    [chemin, site, articleId, auteurId, nature, depuis, jusqua],
    (page) =>
      appelerApi(() =>
        api.GET(chemin, {
          params: { query: { ...requete, page, par_page: PAR_PAGE } },
        }),
      ),
  );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  const titre = corrections ? "Corrections" : "Journal des mouvements";
  const sousTitre = premiere
    ? [
        nature ? natureLisible(nature) : undefined,
        periodeLisible(premiere.depuis, premiere.jusqua),
        site === TOUS ? "tous mes sites" : nomDuSite(sites.data, Number(site)),
        article.data?.nom,
        auteurId !== null
          ? `par ${lignes[0]?.auteur ?? `l'auteur n° ${auteurId}`}`
          : undefined,
      ]
        .filter(Boolean)
        .join(", ")
    : undefined;
  const unite: [string, string] = corrections
    ? ["correction affichée", "corrections affichées"]
    : ["mouvement affiché", "mouvements affichés"];

  return (
    <Page titre={titre} sousTitre={sousTitre} fil={FIL_RAPPORTS}>
      <div className="impression-stock space-y-4">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <BoutonImprimer />
            <ExportExcel href={lienExcel(chemin, requete)} />
          </div>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresJournal
          corrections={corrections}
          sites={sites.data}
          valeurs={{
            site,
            article: articleId
              ? {
                  id: articleId,
                  nom: article.data?.nom,
                  code: article.data?.code,
                }
              : null,
            auteur: auteurId,
            nature: nature ?? "",
            depuis,
            jusqua,
          }}
          onAfficher={(choix) => filtres.setParametres(choixDeLAdresse(choix))}
        />

        {article.isError && (
          <Alert variant="refus">
            <p>L'article demandé n'a pas pu être lu. {article.error.message}</p>
          </Alert>
        )}

        {rapport.isError && (
          <Alert variant="refus">
            <p>
              {premiere && "La suite du rapport n'a pas pu être lue. "}
              {rapport.error.message}
            </p>
          </Alert>
        )}

        {lignes.length > 0 && (
          <Table aria-labelledby="legende-journal">
            <TableCaption id="legende-journal">
              {titre}, {nombreLisible(total ?? 0)}{" "}
              {corrections
                ? total === 1
                  ? "correction"
                  : "corrections"
                : total === 1
                  ? "mouvement"
                  : "mouvements"}
              , du plus récent au plus ancien
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Geste</TableHead>
                <TableHead>Date du geste</TableHead>
                <TableHead>Site</TableHead>
                <TableHead>Article</TableHead>
                <TableHead>Quantité</TableHead>
                <TableHead>Par</TableHead>
                {corrections && <TableHead>Motif</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {lignes.map((ligne) => (
                <TableRow key={ligne.mouvement_id}>
                  <TableCell>
                    <Link
                      to={`/operations/${ligne.operation_id}`}
                      className="inline-flex min-h-11 items-center whitespace-nowrap text-bleu underline underline-offset-4"
                    >
                      {ligne.nature_libelle} n° {ligne.operation_id}
                    </Link>
                    {ligne.reference && (
                      <span className="block text-sm text-muted-foreground">
                        {ligne.reference}
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    {dateHeureCourte(ligne.date_reelle)}
                  </TableCell>
                  <TableCell>{ligne.site_nom}</TableCell>
                  <TableCell className="min-w-44">
                    {ligne.article_nom}
                    <span className="block text-sm text-muted-foreground">
                      {ligne.article_code}
                    </span>
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    {mouvementLisible(ligne.quantite)}
                    {ligne.en_transit && (
                      <span className="block text-sm">en transit</span>
                    )}
                  </TableCell>
                  <TableCell>{ligne.auteur}</TableCell>
                  {corrections && <TableCell>{ligne.motif}</TableCell>}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        {(!rapport.isError || premiere) && (
          <Suite
            chargement={rapport.isPending ? "Chargement du rapport…" : null}
            vide={
              corrections
                ? "Aucune correction pour ces filtres."
                : "Aucun mouvement pour ces filtres."
            }
            affiches={lignes.length}
            total={total}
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

type ValeursJournal = {
  site: string;
  article: ArticleChoisi | null;
  auteur: number | null;
  nature: string;
  depuis: string;
  jusqua: string;
};

function FiltresJournal({
  corrections,
  sites,
  valeurs,
  onAfficher,
}: {
  corrections: boolean;
  sites: ReturnType<typeof useSites>["data"];
  valeurs: ValeursJournal;
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const prefixe = corrections ? "corrections" : "journal";

  return (
    <FormulaireRapport
      onAfficher={() =>
        onAfficher({
          site: choix.site,
          article: choix.article?.id,
          auteur: choix.auteur ?? undefined,
          nature: choix.nature,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
        })
      }
    >
      <ChampSite
        id={`${prefixe}-site`}
        sites={sites}
        valeur={choix.site}
        onChange={(site) => changer({ site })}
      />
      {!corrections && (
        <div className="space-y-1">
          <Label htmlFor="journal-nature">Geste</Label>
          <select
            id="journal-nature"
            className={CLASSES_CHOIX}
            value={choix.nature}
            onChange={(e) => changer({ nature: e.target.value })}
          >
            <option value="">Tous les gestes</option>
            {NATURES.map((nature) => (
              <option key={nature} value={nature}>
                {natureLisible(nature)}
              </option>
            ))}
          </select>
        </div>
      )}
      <ChampJour
        id={`${prefixe}-depuis`}
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id={`${prefixe}-jusqua`}
        libelle="Au"
        valeur={choix.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
      <ChampArticle
        article={choix.article}
        onChoisir={(article) => changer({ article })}
      />
      {choix.auteur !== null && (
        <div className="space-y-1 sm:col-span-2">
          <p className="text-sm font-medium">Auteur</p>
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-semibold">Auteur n° {choix.auteur}</p>
            <Button
              type="button"
              variant="outline"
              onClick={(e) => {
                focaliserAfficher(e.currentTarget);
                changer({ auteur: null });
              }}
            >
              Tout le monde
            </Button>
          </div>
        </div>
      )}
    </FormulaireRapport>
  );
}
