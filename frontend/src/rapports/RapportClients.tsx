import { useSearchParams } from "react-router";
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
} from "@/stock/donnees";
import { dateHeureCourte, nombreLisible } from "@/stock/formats";
import "@/stock/impression.css";
import { Suite } from "@/stock/Suite";
import {
  choixDeLAdresse,
  enChargement,
  FIL_RAPPORTS,
  jourDeLAdresse,
  magasinDeLAdresse,
  magasins,
  periodeLisible,
  siteDeLaRequete,
  useChoix,
  sansLecture,
  useRapport,
} from "./commun";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import { ChampJour, ChampMagasin, FormulaireRapport } from "./Filtres";
import { LienDeLigne } from "@/components/LienDeLigne";
import { EnteteTri } from "./ComposantsTri";
import {
  legendeAvecOrdre,
  useReglage,
  type ColonneDe,
  type SpecColonne,
} from "./tri-rapport";

type Colonne = ColonneDe<"rapport_clients">;

// Les colonnes qui se trient (A-20, T700) ; ce rapport ne se regroupe pas.
const COLONNES = {
  client_nom: { libelle: "Client", genre: "texte" },
  client_quartier: { libelle: "Quartier", genre: "texte" },
  magasins: { libelle: "Magasins", genre: "texte" },
  commandes: { libelle: "Commandes", genre: "nombre" },
  commandes_ouvertes: { libelle: "Ouvertes", genre: "nombre" },
  lignes_a_livrer: { libelle: "Lignes à livrer", genre: "nombre" },
  derniere_commande: { libelle: "Dernière commande", genre: "date" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;

/**
 * Rapport global des clients (E-9, A-6) : une ligne par client, avec ses
 * magasins (H26). Le nom mène au rapport du client sur la même période.
 */
export function RapportClients() {
  const [parametres, setParametres] = useSearchParams();
  const sites = useSites();
  const site = magasinDeLAdresse(parametres.get("site"));
  const depuis = jourDeLAdresse(parametres.get("depuis"));
  const jusqua = jourDeLAdresse(parametres.get("jusqua"));
  const reglage = useReglage<Colonne, never>(COLONNES, {});
  const requete = {
    site: siteDeLaRequete(site),
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
    tri: reglage.tri,
    sens: reglage.sens,
  };

  const rapport = useRapport(
    ["clients", site, depuis, jusqua],
    (page) =>
      appelerApi(() =>
        api.GET("/api/rapports/clients", {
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
  const nomMagasin =
    site === TOUS ? "tous mes sites" : nomDuSite(sites.data, Number(site));
  const sousTitre = premiere
    ? `${periodeLisible(premiere.depuis, premiere.jusqua)}, ${nomMagasin}`
    : undefined;

  /** Le rapport d'un client sur la période que le serveur a appliquée. */
  function lienClient(id: number) {
    const choix = choixDeLAdresse({
      client: id,
      site: site === TOUS ? undefined : site,
      depuis: premiere?.depuis ?? undefined,
      jusqua: premiere?.jusqua ?? undefined,
    });
    return `/rapports/client?${new URLSearchParams(choix).toString()}`;
  }

  return (
    <Page titre="Clients par magasin" sousTitre={sousTitre} fil={FIL_RAPPORTS}>
      <div className="impression-stock space-y-3">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <ImprimerPdf chemin="/api/rapports/clients" requete={requete} />
            <ExportExcel href={lienExcel("/api/rapports/clients", requete)} />
          </div>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresClients
          sites={magasins(sites.data)}
          valeurs={{ site, depuis, jusqua }}
          onAfficher={(choix) =>
            setParametres(choixDeLAdresse(reglage.avec(choix)))
          }
        />

        <ErreurRapport rapport={rapport} />

        {lignes.length > 0 && (
          <Table
            aria-labelledby="legende-clients"
            aria-busy={enChargement(rapport)}
          >
            <TableCaption id="legende-clients">
              {legendeAvecOrdre(
                `Clients qui ont commandé, ${nombreLisible(total ?? 0)} ${
                  total === 1 ? "client" : "clients"
                }`,
                tri,
              )}
            </TableCaption>
            <TableHeader>
              <TableRow>
                <EnteteTri tri={tri} colonne="client_nom" />
                <EnteteTri tri={tri} colonne="client_quartier" />
                <EnteteTri tri={tri} colonne="magasins" />
                <EnteteTri tri={tri} colonne="commandes" droite />
                <EnteteTri tri={tri} colonne="commandes_ouvertes" droite />
                <EnteteTri tri={tri} colonne="lignes_a_livrer" droite />
                <EnteteTri tri={tri} colonne="derniere_commande" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {lignes.map((ligne) => (
                <TableRow key={ligne.client_id}>
                  <TableCell>
                    <LienDeLigne to={lienClient(ligne.client_id)}>
                      {ligne.client_nom}
                    </LienDeLigne>
                  </TableCell>
                  <TableCell>{ligne.client_quartier}</TableCell>
                  <TableCell>{ligne.magasins}</TableCell>
                  <TableCell className="text-right">
                    {nombreLisible(ligne.commandes)}
                  </TableCell>
                  <TableCell className="text-right">
                    {nombreLisible(ligne.commandes_ouvertes)}
                  </TableCell>
                  <TableCell className="text-right">
                    {nombreLisible(ligne.lignes_a_livrer)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    {dateHeureCourte(ligne.derniere_commande)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        {!sansLecture(rapport) && (
          <Suite
            chargement={enChargement(rapport) ? "Chargement du rapport…" : null}
            vide="Aucun client n'a commandé sur cette période."
            affiches={lignes.length}
            total={total}
            unite={["client affiché", "clients affichés"]}
            aSuite={rapport.hasNextPage}
            suiteEnCours={rapport.isFetchingNextPage}
            chargerSuite={() => rapport.fetchNextPage()}
          />
        )}
      </div>
    </Page>
  );
}

function FiltresClients({
  sites,
  valeurs,
  onAfficher,
}: {
  sites: ReturnType<typeof magasins>;
  valeurs: { site: string; depuis: string; jusqua: string };
  onAfficher: (choix: Record<string, string>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  return (
    <FormulaireRapport onAfficher={() => onAfficher(choix)}>
      <ChampMagasin
        id="clients-magasin"
        sites={sites}
        valeur={choix.site}
        onChange={(site) => changer({ site })}
      />
      <ChampJour
        id="clients-depuis"
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="clients-jusqua"
        libelle="Au"
        valeur={choix.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
    </FormulaireRapport>
  );
}
