import { useSearchParams } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { ImprimerPdf } from "@/components/ImprimerPdf";
import { LienDeLigne } from "@/components/LienDeLigne";
import { Alert } from "@/components/ui/alert";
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
import { useSession } from "@/coque/moi";
import { Page } from "@/coque/Page";
import { jourABamako } from "@/pages/saisie";
import {
  appelerApi,
  CLASSES_CHOIX,
  entierPositif,
  lienExcel,
  PAR_PAGE,
  useSites,
} from "@/stock/donnees";
import { jourLisible, quantiteLisible } from "@/stock/formats";
import { Suite } from "@/stock/Suite";
import { ChampArticle } from "./ChampsMouvements";
import {
  choixDeLAdresse,
  enChargement,
  FIL_RAPPORTS,
  jourDeLAdresse,
  sansLecture,
  useChoix,
  useRapport,
} from "./commun";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import { ChampJour, FormulaireRapport } from "./Filtres";
import { useArticle, useArticleAttendu, type ArticleChoisi } from "./journal";
import { OngletsBilan } from "./OngletsBilan";

const CHEMIN = "/api/rapports/bilan-journalier";
const DETAILS = {
  aucun: "Totaux seuls",
  commande: "Par commande",
  livraison: "Par livraison",
  retour: "Par retour",
} as const;
type Detail = keyof typeof DETAILS;
type Piece = components["schemas"]["PieceBilanJournalier"];

function estDetail(valeur: string | null): valeur is Detail {
  return valeur !== null && Object.hasOwn(DETAILS, valeur);
}

function QuantiteAvecPieces({
  total,
  pieces,
}: {
  total: string;
  pieces: Piece[];
}) {
  return (
    <TableCell className="text-right tabular-nums">
      <span className="whitespace-nowrap">{quantiteLisible(total)}</span>
      {pieces.length > 0 && (
        <ul className="mt-1 text-sm text-muted-foreground">
          {pieces.map((piece) => (
            <li key={piece.numero} className="whitespace-nowrap">
              {quantiteLisible(piece.quantite)} {piece.numero}
            </li>
          ))}
        </ul>
      )}
    </TableCell>
  );
}

export function BilanJournalier() {
  const [adresse, setAdresse] = useSearchParams();
  const session = useSession();
  const sites = useSites();
  const site = entierPositif(adresse.get("site"));
  const article = entierPositif(adresse.get("article"));
  const jour = jourDeLAdresse(adresse.get("jour")) || jourABamako();
  const detailAdresse = adresse.get("detail");
  const detail = estDetail(detailAdresse) ? detailAdresse : "aucun";
  const connu = useArticle(article);
  const attendu = useArticleAttendu();
  const [choix, changer] = useChoix({
    site: String(site ?? session?.site?.id ?? ""),
    jour,
    detail,
    article: article ? ({ id: article } as ArticleChoisi) : null,
  });
  const requete = {
    site: site ?? undefined,
    jour,
    article: article ?? undefined,
    detail,
  };
  const rapport = useRapport(
    ["bilan-journalier", site, jour, article, detail],
    (page) =>
      appelerApi(() =>
        api.GET(CHEMIN, {
          params: {
            query: { ...requete, site: site ?? 0, page, par_page: PAR_PAGE },
          },
        }),
      ),
    site !== null,
  );
  const premiere = rapport.data?.pages[0];
  const lignes = rapport.data?.pages.flatMap((page) => page.elements) ?? [];

  function afficher() {
    if (!choix.site || !choix.jour || !attendu.verifier(choix.article)) return;
    setAdresse(
      choixDeLAdresse({
        site: choix.site,
        jour: choix.jour,
        article: choix.article?.id,
        detail: choix.detail,
      }),
    );
  }

  return (
    <Page
      titre="Bilan journalier du stock"
      sousTitre={
        premiere && `${premiere.site_nom}, le ${jourLisible(premiere.jour)}`
      }
      fil={FIL_RAPPORTS}
    >
      <OngletsBilan journalier />
      <FormulaireRapport onAfficher={afficher}>
        <div className="space-y-1">
          <Label htmlFor="bilan-journalier-site">Site</Label>
          <select
            id="bilan-journalier-site"
            className={CLASSES_CHOIX}
            value={choix.site}
            onChange={(e) => changer({ site: e.target.value })}
            required
          >
            <option value="">Choisir un site</option>
            {sites.data?.map((lieu) => (
              <option key={lieu.id} value={lieu.id}>
                {lieu.nom}
                {lieu.archive ? " (archivé)" : ""}
              </option>
            ))}
          </select>
        </div>
        <ChampJour
          id="bilan-journalier-jour"
          libelle="Date"
          valeur={choix.jour}
          onChange={(jour) => changer({ jour })}
        />
        <div className="space-y-1">
          <Label htmlFor="bilan-journalier-detail">Détail des mouvements</Label>
          <select
            id="bilan-journalier-detail"
            className={CLASSES_CHOIX}
            value={choix.detail}
            onChange={(e) => {
              const valeur = e.target.value;
              if (estDetail(valeur)) changer({ detail: valeur });
            }}
          >
            {Object.entries(DETAILS).map(([valeur, libelle]) => (
              <option key={valeur} value={valeur}>
                {libelle}
              </option>
            ))}
          </select>
        </div>
        <ChampArticle
          article={choix.article}
          connu={connu.data}
          attendu={attendu}
          onChoisir={(article) => changer({ article })}
        />
      </FormulaireRapport>
      {sites.isError && (
        <Alert variant="refus">La liste des sites n’a pas pu être lue.</Alert>
      )}
      <ErreurRapport rapport={rapport} />
      {premiere && (
        <div className="flex flex-wrap gap-2">
          <ImprimerPdf chemin={CHEMIN} requete={requete} />
          <ExportExcel href={lienExcel(CHEMIN, requete)} />
        </div>
      )}
      {premiere && lignes.length > 0 && (
        <Table aria-busy={enChargement(rapport)}>
          <TableCaption>SI = stock initial. SF = stock final.</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>N°</TableHead>
              <TableHead>Désignation</TableHead>
              <TableHead className="text-right">SI</TableHead>
              <TableHead className="text-right">Entrée</TableHead>
              <TableHead className="text-right">Sortie</TableHead>
              <TableHead className="text-right">SF</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {lignes.map((ligne) => (
              <TableRow key={ligne.article_id}>
                <TableCell>{ligne.rang}</TableCell>
                <TableCell className="min-w-36">
                  <LienDeLigne
                    to={`/rapports/mouvements?${new URLSearchParams({
                      site: String(premiere.site_id),
                      article: String(ligne.article_id),
                      depuis: premiere.jour,
                      jusqua: premiere.jour,
                    })}`}
                  >
                    {ligne.article_nom}
                  </LienDeLigne>
                </TableCell>
                <TableCell className="text-right whitespace-nowrap">
                  {quantiteLisible(ligne.stock_debut)}
                </TableCell>
                <QuantiteAvecPieces
                  total={ligne.entree}
                  pieces={ligne.details_entree}
                />
                <QuantiteAvecPieces
                  total={ligne.sortie}
                  pieces={ligne.details_sortie}
                />
                <TableCell className="text-right font-semibold whitespace-nowrap">
                  {quantiteLisible(ligne.stock_fin)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {site !== null && !sansLecture(rapport) && (
        <Suite
          chargement={enChargement(rapport) ? "Chargement du bilan…" : null}
          vide="Aucun article n’a de stock ni de mouvement pour cette journée."
          affiches={lignes.length}
          total={premiere?.total ?? null}
          unite={["article affiché", "articles affichés"]}
          aSuite={rapport.hasNextPage}
          suiteEnCours={rapport.isFetchingNextPage}
          chargerSuite={() => rapport.fetchNextPage()}
        />
      )}
    </Page>
  );
}
