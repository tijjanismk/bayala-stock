import { useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { LienDeLigne } from "@/components/LienDeLigne";
import { Alert } from "@/components/ui/alert";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useSession } from "@/coque/moi";
import { Page } from "@/coque/Page";
import { ImprimerPdf } from "@/components/ImprimerPdf";
import {
  appelerApi,
  CLASSES_CHOIX,
  entierPositif,
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  useSites,
  type Site,
} from "@/stock/donnees";
import {
  mouvementLisible,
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
  jourDeLAdresse,
  periodeLisible,
  sansLecture,
  useChoix,
  useRapport,
} from "./commun";
import { EnteteTri } from "./ComposantsTri";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import { ChampJour, FormulaireRapport } from "./Filtres";
import "./impression-bilan.css";
import { useArticle, useArticleAttendu, type ArticleChoisi } from "./journal";
import { OngletsBilan } from "./OngletsBilan";
import {
  legendeAvecOrdre,
  useReglage,
  type ColonneDe,
  type SpecColonne,
} from "./tri-rapport";

type Colonne = ColonneDe<"rapport_bilan">;
type ColonneDeNature = components["schemas"]["ColonneDeNature"];

// Les colonnes qui ne sont pas une nature, sous les titres du fichier Excel
// (`COLONNES_BILAN` du serveur). Celles des natures, leur ordre et leur titre
// viennent de la réponse (`colonnes`) : l'écran n'en connaît aucune (T911).
const COLONNES_FIXES = {
  article_code: { libelle: "Article", genre: "texte" },
  article_nom: { libelle: "Nom de l'article", genre: "texte" },
  unite: { libelle: "Unité", genre: "texte" },
  stock_debut: { libelle: "Stock au début", genre: "nombre" },
  stock_fin: { libelle: "Stock à la fin", genre: "nombre" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;

// Sur papier, quatorze colonnes demandent la feuille en largeur ; la règle
// vit dans la page tant que cet écran est ouvert (T914).
const FEUILLE_EN_LARGEUR =
  "@media print { @page { size: A4 landscape; margin: 12mm; } }";

function memesColonnes(a: ColonneDeNature[], b: ColonneDeNature[]): boolean {
  return (
    a.length === b.length &&
    a.every((c, i) => c.cle === b[i].cle && c.titre === b[i].titre)
  );
}

/**
 * Bilan de période par article (E-31, A-25) : pour un site, le stock au début,
 * une colonne par nature de mouvement, le stock à la fin. L'écran ne calcule
 * rien : ni total, ni différence ; il montre ce que le serveur rend.
 */
export function BilanPeriode() {
  const [parametres, setParametres] = useSearchParams();
  const session = useSession();
  const sites = useSites();
  const siteId = entierPositif(parametres.get("site"));
  const articleId = entierPositif(parametres.get("article"));
  const depuis = jourDeLAdresse(parametres.get("depuis"));
  const jusqua = jourDeLAdresse(parametres.get("jusqua"));
  const article = useArticle(articleId);

  // Les natures que le serveur a rendues : tant qu'il n'a rien dit, seules
  // les colonnes fixes se trient depuis l'adresse (T911).
  const [natures, setNatures] = useState<ColonneDeNature[]>([]);
  const colonnes = useMemo<Record<string, SpecColonne>>(
    () => ({
      ...Object.fromEntries(
        natures.map((nature) => [
          nature.cle,
          { libelle: nature.titre, genre: "nombre" } satisfies SpecColonne,
        ]),
      ),
      ...COLONNES_FIXES,
    }),
    [natures],
  );
  const reglage = useReglage<string, never>(colonnes, {});
  const requete = {
    site: siteId ?? undefined,
    article: articleId ?? undefined,
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
    // Une colonne fixe, ou une nature que le serveur a rendue.
    tri: reglage.tri as Colonne | undefined,
    sens: reglage.sens,
  };

  const rapport = useRapport(
    ["bilan", siteId, articleId, depuis, jusqua],
    (page) =>
      appelerApi(() =>
        api.GET("/api/rapports/bilan", {
          params: {
            query: { ...requete, site: siteId ?? 0, page, par_page: PAR_PAGE },
          },
        }),
      ),
    // Le site est obligatoire : sans lui, rien à demander au serveur (T910).
    siteId !== null,
    reglage.cle,
  );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  if (premiere && !memesColonnes(premiere.colonnes, natures))
    setNatures(premiere.colonnes);
  const tri = reglage.appliquer(premiere);
  const sousTitre = premiere
    ? [
        periodeLisible(premiere.depuis, premiere.jusqua),
        nomDuSite(sites.data, premiere.site_id),
        article.data?.nom,
      ]
        .filter(Boolean)
        .join(", ")
    : undefined;

  /** Le journal de l'article : le site et la période que le serveur a appliqués (T913). */
  function lienJournal(page: NonNullable<typeof premiere>, id: number) {
    const choix = choixDeLAdresse({
      site: page.site_id,
      article: id,
      depuis: page.depuis ?? undefined,
      jusqua: page.jusqua ?? undefined,
    });
    return `/rapports/mouvements?${new URLSearchParams(choix).toString()}`;
  }

  return (
    <Page
      titre="Bilan de période par article"
      sousTitre={sousTitre}
      fil={FIL_RAPPORTS}
    >
      <OngletsBilan />
      <style>{FEUILLE_EN_LARGEUR}</style>
      <div className="impression-stock impression-bilan space-y-3">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <ImprimerPdf chemin="/api/rapports/bilan" requete={requete} />
            <ExportExcel href={lienExcel("/api/rapports/bilan", requete)} />
          </div>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresBilan
          sites={sites.data}
          valeurs={{
            site:
              siteId !== null
                ? String(siteId)
                : session?.site
                  ? String(session.site.id)
                  : "",
            article: articleId ? { id: articleId } : null,
            depuis,
            jusqua,
          }}
          connu={article.data}
          onAfficher={(choix) =>
            setParametres(choixDeLAdresse(reglage.avec(choix)))
          }
        />

        {siteId === null && (
          <p role="status">
            Un bilan porte sur un seul site : choisissez-le, puis « Afficher ».
          </p>
        )}

        {article.isError && (
          <Alert variant="refus">
            <p>L'article demandé n'a pas pu être lu. {article.error.message}</p>
          </Alert>
        )}

        <ErreurRapport rapport={rapport} />

        {lignes.length > 0 && premiere && (
          <>
            <p className="pas-a-l-impression text-sm text-muted-foreground">
              Le nom d'un article ouvre son journal des mouvements, sur le même
              site et la même période.
            </p>
            <Table
              aria-labelledby="legende-bilan"
              aria-busy={enChargement(rapport)}
            >
              <TableCaption id="legende-bilan">
                {legendeAvecOrdre(
                  `Bilan de période, ${nombreLisible(total ?? 0)} ${
                    total === 1 ? "article" : "articles"
                  }`,
                  tri,
                )}
              </TableCaption>
              <TableHeader>
                <TableRow>
                  <EnteteTri tri={tri} colonne="article_code" />
                  <EnteteTri tri={tri} colonne="article_nom" />
                  <EnteteTri tri={tri} colonne="unite" />
                  <EnteteTri tri={tri} colonne="stock_debut" droite />
                  {premiere.colonnes.map((nature) => (
                    <EnteteTri
                      key={nature.cle}
                      tri={tri}
                      colonne={nature.cle}
                      droite
                    />
                  ))}
                  <EnteteTri tri={tri} colonne="stock_fin" droite />
                </TableRow>
              </TableHeader>
              <TableBody>
                {lignes.map((ligne) => (
                  <TableRow key={ligne.article_id}>
                    <TableCell className="whitespace-nowrap">
                      {ligne.article_code}
                    </TableCell>
                    <TableCell className="min-w-44">
                      <LienDeLigne to={lienJournal(premiere, ligne.article_id)}>
                        {ligne.article_nom}
                        <span className="sr-only">
                          , journal des mouvements
                        </span>
                      </LienDeLigne>
                    </TableCell>
                    <TableCell>{ligne.unite}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">
                      {quantiteLisible(ligne.stock_debut)}
                    </TableCell>
                    {premiere.colonnes.map((nature) => (
                      <TableCell
                        key={nature.cle}
                        className="text-right whitespace-nowrap"
                      >
                        {Object.hasOwn(ligne.natures, nature.cle)
                          ? mouvementLisible(ligne.natures[nature.cle])
                          : ""}
                      </TableCell>
                    ))}
                    <TableCell className="text-right font-semibold whitespace-nowrap">
                      {quantiteLisible(ligne.stock_fin)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </>
        )}

        {siteId !== null && !sansLecture(rapport) && (
          <Suite
            chargement={enChargement(rapport) ? "Chargement du rapport…" : null}
            vide="Aucun article n'a de stock ni de mouvement pour ces filtres."
            affiches={lignes.length}
            total={total}
            unite={["article affiché", "articles affichés"]}
            aSuite={rapport.hasNextPage}
            suiteEnCours={rapport.isFetchingNextPage}
            chargerSuite={() => rapport.fetchNextPage()}
          />
        )}
      </div>
    </Page>
  );
}

type ValeursBilan = {
  site: string;
  /** Le numéro seul : le nom lu tard ne doit pas effacer un retrait (`useChoix`). */
  article: ArticleChoisi | null;
  depuis: string;
  jusqua: string;
};

/** Les filtres du bilan : le site, obligatoire, puis la période et l'article. */
function FiltresBilan({
  sites,
  valeurs,
  connu,
  onAfficher,
}: {
  sites: Site[] | undefined;
  valeurs: ValeursBilan;
  connu?: { id: number; nom: string; code: string };
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const attendu = useArticleAttendu();
  const [manque, setManque] = useState(false);
  // Un site de l'adresse absent de la liste garde son option : le serveur juge.
  const absent =
    choix.site !== "" && !sites?.some((site) => String(site.id) === choix.site);

  function afficher() {
    // Champ requis de la requête : sans site, rien à demander au serveur.
    if (!choix.site) {
      setManque(true);
      return;
    }
    if (!attendu.verifier(choix.article)) return;
    onAfficher({
      site: choix.site,
      article: choix.article?.id,
      depuis: choix.depuis,
      jusqua: choix.jusqua,
    });
  }

  return (
    <FormulaireRapport onAfficher={afficher}>
      <div className="space-y-1">
        <Label htmlFor="bilan-site">Site</Label>
        <select
          id="bilan-site"
          className={CLASSES_CHOIX}
          value={choix.site}
          aria-invalid={manque || undefined}
          aria-describedby={manque ? "bilan-site-erreur" : undefined}
          onChange={(e) => {
            changer({ site: e.target.value });
            if (e.target.value) setManque(false);
          }}
        >
          <option value="">Choisir un site</option>
          {sites?.map((site) => (
            <option key={site.id} value={site.id}>
              {site.nom}
              {site.archive ? " (archivé)" : ""}
            </option>
          ))}
          {absent && (
            <option value={choix.site}>
              {nomDuSite(sites, Number(choix.site))}
            </option>
          )}
        </select>
        {manque && (
          <p
            id="bilan-site-erreur"
            role="alert"
            className="text-sm font-semibold text-refus"
          >
            Choisissez un site.
          </p>
        )}
      </div>
      <ChampJour
        id="bilan-depuis"
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="bilan-jusqua"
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
    </FormulaireRapport>
  );
}
