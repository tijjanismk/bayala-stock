import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { ImprimerPdf } from "@/components/ImprimerPdf";
import { useColonnes } from "@/pages/parametres/colonnes";
import {
  appelerApi,
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  TOUS,
  useSites,
  type Requete,
} from "@/stock/donnees";
import {
  dateHeureCourte,
  mouvementLisible,
  natureLisible,
  nombreLisible,
  quantiteLisible,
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
import { FiltresDuJournal } from "./FiltresDuJournal";
import {
  filtresDuJournalDeLAdresse,
  focaliserAfficher,
  natureDeLAdresse,
  useArticleAttendu,
  useAuteurs,
  type ArticleChoisi,
  useArticle,
  useFiltresDeLAdresse,
} from "./journal";
import { LienDeLigne } from "@/components/LienDeLigne";
import { CorpsDuRapport, EnteteTri } from "./ComposantsTri";
import { LigneDuJournal } from "./LigneDuJournal";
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
// numéro, celui du journal par sa nature. Le journal montre l'entrée et la
// sortie à la place de la quantité (E-32) : « Quantité » y reste le nom de la
// somme nette d'un groupe, et un tri de l'adresse que le serveur accepte.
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
  entree: { libelle: "Entrée", genre: "nombre" },
  sortie: { libelle: "Sortie", genre: "nombre" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;
const ENTETES_JOURNAL = [
  "nature_libelle",
  "date_reelle",
  "site_nom",
  "article_nom",
  "entree",
  "sortie",
  "stock_apres",
  "auteur",
] as const;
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

// Les filtres d'A-26 et A-27 n'existent que pour le journal : les corrections
// ne les lisent pas et ne les envoient pas.
const SANS_FILTRES_DU_JOURNAL = {
  magasinId: null,
  commande: "",
  reference: "",
  apresCoup: false,
};

/** La somme d'un groupe : la quantité nette en mots, l'entrée et la sortie telles quelles. */
function sommeDuJournal(valeur: string, cle: string): string {
  return cle === "quantite"
    ? mouvementLisible(valeur)
    : quantiteLisible(valeur);
}

/**
 * Journal des mouvements (E-10, A-5 ; peaufiné par E-32), ou ses seules
 * corrections (`corrections`) : celles-ci gardent leurs colonnes et leurs
 * filtres d'avant, sans le filtre du geste, avec le motif.
 */
export function JournalMouvements({ corrections }: { corrections: boolean }) {
  const { visible, masquees } = useColonnes("mouvements");
  const filtres = useFiltresDeLAdresse();
  const { site, articleId, auteurId, depuis, jusqua } = filtres;
  const nature = corrections
    ? undefined
    : natureDeLAdresse(filtres.parametres.get("nature"));
  const { magasinId, commande, reference, apresCoup } = corrections
    ? SANS_FILTRES_DU_JOURNAL
    : filtresDuJournalDeLAdresse(filtres.parametres);
  const sites = useSites();
  const article = useArticle(articleId);
  const auteurs = useAuteurs(!corrections);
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
    magasin: magasinId ?? undefined,
    commande: commande || undefined,
    reference: reference || undefined,
    ...reglage.requete,
  };

  const rapport = useRapport(
    [
      chemin,
      site,
      articleId,
      auteurId,
      nature,
      depuis,
      jusqua,
      magasinId,
      commande,
      reference,
      apresCoup,
    ],
    (page) =>
      appelerApi(() =>
        api.GET(chemin, {
          params: {
            query: {
              ...requete,
              apres_coup: apresCoup || undefined,
              page,
              par_page: PAR_PAGE,
            },
          },
        }),
      ),
    true,
    reglage.cle,
  );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  const tri = reglage.appliquer(premiere);
  // « Stock après » et totaux : montrés quand le serveur les rend (un site et
  // un article filtrés, T891 ; un article, T893), jamais déduits de l'adresse.
  const avecStockApres = lignes.some((ligne) => ligne.stock_apres != null);
  const entetes = ENTETES_JOURNAL.filter(
    (colonne) =>
      visible(colonne) && (colonne !== "stock_apres" || avecStockApres),
  );
  const totaux = corrections ? null : premiere?.totaux;
  const titre = corrections ? "Corrections" : "Journal des mouvements";
  const auteurChoisi = auteurs.data?.elements.find((a) => a.id === auteurId);
  const sousTitre = premiere
    ? [
        nature ? natureLisible(nature) : undefined,
        periodeLisible(premiere.depuis, premiere.jusqua),
        site === TOUS ? "tous mes sites" : nomDuSite(sites.data, Number(site)),
        magasinId !== null
          ? `${nomDuSite(sites.data, magasinId)} et ses entrepôts`
          : undefined,
        article.data?.nom,
        auteurId !== null
          ? `par ${auteurChoisi?.identifiant ?? lignes[0]?.auteur ?? `l'auteur n° ${auteurId}`}`
          : undefined,
        commande ? `commande ${commande}` : undefined,
        reference ? `référence « ${reference} »` : undefined,
        apresCoup ? "saisis après coup" : undefined,
      ]
        .filter(Boolean)
        .join(", ")
    : undefined;
  const unite: [string, string] = corrections
    ? ["correction affichée", "corrections affichées"]
    : ["mouvement affiché", "mouvements affichés"];
  const afficher = (choix: Requete) =>
    filtres.setParametres(choixDeLAdresse(reglage.avec(choix)));

  return (
    <Page titre={titre} sousTitre={sousTitre} fil={FIL_RAPPORTS}>
      <div className="impression-stock space-y-3">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <ImprimerPdf
              chemin={chemin}
              colonnesMasquees={corrections ? undefined : masquees}
              requete={{
                ...requete,
                apres_coup: apresCoup ? "true" : undefined,
              }}
            />
            <ExportExcel
              href={lienExcel(chemin, {
                ...requete,
                apres_coup: apresCoup ? "true" : undefined,
              })}
            />
          </div>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        {corrections ? (
          <FiltresCorrections
            sites={sites.data}
            valeurs={{
              site,
              article: articleId ? { id: articleId } : null,
              auteur: auteurId,
              depuis,
              jusqua,
              groupe: reglage.groupe ?? "",
            }}
            connu={article.data}
            groupes={optionsDeGroupes(reglage.groupes)}
            onAfficher={afficher}
          />
        ) : (
          <FiltresDuJournal
            sites={sites.data}
            auteurs={auteurs.data?.elements}
            erreurAuteurs={auteurs.isError ? auteurs.error.message : null}
            valeurs={{
              site,
              magasin: magasinId === null ? "" : String(magasinId),
              article: articleId ? { id: articleId } : null,
              auteur: auteurId === null ? "" : String(auteurId),
              nature: nature ?? "",
              depuis,
              jusqua,
              commande,
              reference,
              apresCoup,
              groupe: reglage.groupe ?? "",
            }}
            connu={article.data}
            groupes={optionsDeGroupes(reglage.groupes)}
            onAfficher={afficher}
          />
        )}

        {article.isError && (
          <Alert variant="refus">
            <p>L'article demandé n'a pas pu être lu. {article.error.message}</p>
          </Alert>
        )}

        <ErreurRapport rapport={rapport} />

        {totaux && (
          <section aria-labelledby="totaux-journal" className="space-y-2">
            <h2 id="totaux-journal" className="font-semibold">
              Totaux de la période
            </h2>
            <dl className="grid grid-cols-2 gap-3 sm:max-w-md">
              <div className="rounded-xl border bg-card p-3">
                <dt className="text-muted-foreground">Entrées</dt>
                <dd className="text-2xl font-bold tabular-nums">
                  {quantiteLisible(totaux.entrees)}
                </dd>
              </div>
              <div className="rounded-xl border bg-card p-3">
                <dt className="text-muted-foreground">Sorties</dt>
                <dd className="text-2xl font-bold tabular-nums">
                  {quantiteLisible(totaux.sorties)}
                </dd>
              </div>
            </dl>
          </section>
        )}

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
              {corrections ? (
                <TableRow>
                  <EnteteTri tri={tri} colonne="numero" />
                  <EnteteTri tri={tri} colonne="date_reelle" />
                  <EnteteTri tri={tri} colonne="site_nom" />
                  <EnteteTri tri={tri} colonne="article_nom" />
                  <EnteteTri tri={tri} colonne="quantite" />
                  <EnteteTri tri={tri} colonne="auteur" />
                  <EnteteTri tri={tri} colonne="motif" />
                </TableRow>
              ) : (
                <TableRow>
                  {entetes.map((colonne) =>
                    colonne === "stock_apres" ? (
                      <TableHead key={colonne} className="text-right">
                        Stock après
                      </TableHead>
                    ) : (
                      <EnteteTri
                        key={colonne}
                        tri={tri}
                        colonne={colonne}
                        droite={COLONNES_JOURNAL[colonne].genre === "nombre"}
                      />
                    ),
                  )}
                </TableRow>
              )}
            </TableHeader>
            <CorpsDuRapport
              lignes={lignes}
              page={premiere}
              tri={tri}
              colonnes={corrections ? 7 : entetes.length}
              quantitesMasquees={corrections ? undefined : masquees}
              formaterQuantite={corrections ? mouvementLisible : sommeDuJournal}
              ligne={(ligne) =>
                corrections ? (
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
                        <span className="block text-sm">
                          ne change pas le stock
                        </span>
                      )}
                    </TableCell>
                    <TableCell>{ligne.auteur}</TableCell>
                    <TableCell>{ligne.motif}</TableCell>
                  </TableRow>
                ) : (
                  <LigneDuJournal
                    key={ligne.mouvement_id}
                    ligne={ligne}
                    colonnes={entetes}
                  />
                )
              }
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

type ValeursCorrections = {
  site: string;
  article: ArticleChoisi | null;
  auteur: number | null;
  depuis: string;
  jusqua: string;
  groupe: string;
};

/** Les filtres du rapport des corrections, inchangés par E-32. */
function FiltresCorrections({
  sites,
  valeurs,
  groupes,
  connu,
  onAfficher,
}: {
  sites: ReturnType<typeof useSites>["data"];
  valeurs: ValeursCorrections;
  groupes: { valeur: string; libelle: string }[];
  connu?: { id: number; nom: string; code: string };
  onAfficher: (choix: Requete) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const attendu = useArticleAttendu();

  return (
    <FormulaireRapport
      onAfficher={() => {
        if (!attendu.verifier(choix.article)) return;
        onAfficher({
          site: choix.site,
          article: choix.article?.id,
          auteur: choix.auteur ?? undefined,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
          groupe: choix.groupe,
        });
      }}
    >
      <ChampMagasin
        id="corrections-site"
        libelle="Site"
        sites={sites}
        valeur={choix.site}
        onChange={(site) => changer({ site })}
      />
      <ChampJour
        id="corrections-depuis"
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="corrections-jusqua"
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
        id="corrections-groupe"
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
