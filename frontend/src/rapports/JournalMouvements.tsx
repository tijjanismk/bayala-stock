import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableCaption,
  TableCell,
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
import { ChampArticle } from "./ChampsMouvements";
import {
  choixDeLAdresse,
  enChargement,
  FIL_RAPPORTS,
  periodeLisible,
  siteDeLaRequete,
  useChoix,
  sansLecture,
  useRapport,
} from "./commun";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import {
  ChampGroupe,
  ChampJour,
  ChampMagasin,
  FormulaireRapport,
} from "./Filtres";
import {
  focaliserAfficher,
  natureDeLAdresse,
  useArticleAttendu,
  type ArticleChoisi,
  NATURES,
  useArticle,
  useFiltresDeLAdresse,
} from "./journal";
import { LienDeLigne } from "@/components/LienDeLigne";
import { CorpsDuRapport, EnteteTri } from "./ComposantsTri";
import {
  legendeAvecOrdre,
  optionsDeGroupes,
  useReglage,
  type ColonneDe,
  type GroupeDe,
  type SpecColonne,
} from "./tri-rapport";

type Colonne = ColonneDe<"rapport_mouvements">;
type Groupe = GroupeDe<"rapport_mouvements">;

// Les colonnes qui se trient et les regroupements permis (A-20, T700, T702) :
// la liste du schéma de l'API ; le « Geste » des corrections se trie par son
// numéro, celui du journal par sa nature.
const COLONNES_COMMUNES = {
  date_reelle: { libelle: "Date du geste", genre: "date" },
  site_nom: { libelle: "Site", genre: "texte" },
  article_nom: { libelle: "Article", genre: "texte" },
  quantite: { libelle: "Quantité", genre: "nombre" },
  auteur: { libelle: "Par", genre: "texte" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;
const COLONNES_JOURNAL = {
  ...COLONNES_COMMUNES,
  nature_libelle: { libelle: "Geste", genre: "texte" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;
const COLONNES_CORRECTIONS = {
  ...COLONNES_COMMUNES,
  numero: { libelle: "Geste", genre: "numero" },
  motif: { libelle: "Motif", genre: "texte" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;
const GROUPES_JOURNAL = {
  jour: "Jour",
  site: "Site",
  nature: "Geste",
  article: "Article",
} as const satisfies Partial<Record<Groupe, string>>;
const GROUPES_CORRECTIONS = {
  jour: "Jour",
  site: "Site",
  article: "Article",
} as const satisfies Partial<Record<Groupe, string>>;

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
  const reglage = useReglage<Colonne, Groupe>(
    corrections ? COLONNES_CORRECTIONS : COLONNES_JOURNAL,
    corrections ? GROUPES_CORRECTIONS : GROUPES_JOURNAL,
  );
  const requete = {
    site: siteDeLaRequete(site),
    article: articleId ?? undefined,
    auteur: auteurId ?? undefined,
    nature,
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
    ...reglage.requete,
  };

  const rapport = useRapport(
    [chemin, site, articleId, auteurId, nature, depuis, jusqua],
    (page) =>
      appelerApi(() =>
        api.GET(chemin, {
          params: { query: { ...requete, page, par_page: PAR_PAGE } },
        }),
      ),
    true,
    reglage.cle,
  );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  const tri = reglage.appliquer(premiere);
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
            article: articleId ? { id: articleId } : null,
            auteur: auteurId,
            nature: nature ?? "",
            depuis,
            jusqua,
            groupe: reglage.groupe ?? "",
          }}
          connu={article.data}
          groupes={optionsDeGroupes(reglage.groupes)}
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

        {lignes.length > 0 && (
          <Table
            aria-labelledby="legende-journal"
            aria-busy={enChargement(rapport)}
          >
            <TableCaption id="legende-journal">
              {legendeAvecOrdre(
                `${titre}, ${nombreLisible(total ?? 0)} ${
                  corrections
                    ? total === 1
                      ? "correction"
                      : "corrections"
                    : total === 1
                      ? "mouvement"
                      : "mouvements"
                }`,
                tri,
              )}
            </TableCaption>
            <TableHeader>
              <TableRow>
                <EnteteTri
                  tri={tri}
                  colonne={corrections ? "numero" : "nature_libelle"}
                />
                <EnteteTri tri={tri} colonne="date_reelle" />
                <EnteteTri tri={tri} colonne="site_nom" />
                <EnteteTri tri={tri} colonne="article_nom" />
                <EnteteTri tri={tri} colonne="quantite" />
                <EnteteTri tri={tri} colonne="auteur" />
                {corrections && <EnteteTri tri={tri} colonne="motif" />}
              </TableRow>
            </TableHeader>
            <CorpsDuRapport
              lignes={lignes}
              page={premiere}
              tri={tri}
              colonnes={corrections ? 7 : 6}
              formaterQuantite={mouvementLisible}
              ligne={(ligne) => (
                <TableRow key={ligne.mouvement_id}>
                  <TableCell>
                    <LienDeLigne to={`/operations/${ligne.operation_id}`}>
                      {ligne.nature_libelle} {ligne.numero}
                    </LienDeLigne>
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
              )}
            />
          </Table>
        )}

        {!sansLecture(rapport) && (
          <Suite
            chargement={enChargement(rapport) ? "Chargement du rapport…" : null}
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
  groupe: string;
};

function FiltresJournal({
  corrections,
  sites,
  valeurs,
  groupes,
  connu,
  onAfficher,
}: {
  corrections: boolean;
  sites: ReturnType<typeof useSites>["data"];
  valeurs: ValeursJournal;
  groupes: { valeur: string; libelle: string }[];
  connu?: { id: number; nom: string; code: string };
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const attendu = useArticleAttendu();
  const prefixe = corrections ? "corrections" : "journal";

  return (
    <FormulaireRapport
      onAfficher={() => {
        if (!attendu.verifier(choix.article)) return;
        onAfficher({
          site: choix.site,
          article: choix.article?.id,
          auteur: choix.auteur ?? undefined,
          nature: choix.nature,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
          groupe: choix.groupe,
        });
      }}
    >
      <ChampMagasin
        id={`${prefixe}-site`}
        libelle="Site"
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
        connu={connu}
        attendu={attendu}
        onChoisir={(article) => changer({ article })}
      />
      <ChampGroupe
        id={`${prefixe}-groupe`}
        options={groupes}
        valeur={choix.groupe}
        onChange={(groupe) => changer({ groupe })}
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
