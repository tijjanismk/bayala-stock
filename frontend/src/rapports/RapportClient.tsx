import { useState } from "react";
import { useSearchParams } from "react-router";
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
import type { Client } from "@/pages/commandes/commandes";
import { RechercheClient } from "@/pages/commandes/RechercheClient";
import { BoutonImprimer } from "@/stock/BoutonImprimer";
import {
  appelerApi,
  lienExcel,
  nomDuSite,
  PAR_PAGE,
  TOUS,
  useSites,
} from "@/stock/donnees";
import { nombreLisible, quantiteLisible } from "@/stock/formats";
import "@/stock/impression.css";
import { Suite } from "@/stock/Suite";
import {
  choixDeLAdresse,
  clientDeLAdresse,
  FIL_RAPPORTS,
  jourDeLAdresse,
  magasinDeLAdresse,
  magasins,
  periodeLisible,
  siteDeLaRequete,
  useChoix,
  useClient,
  sansLecture,
  useRapport,
} from "./commun";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import { ChampJour, ChampMagasin, FormulaireRapport } from "./Filtres";

/** Rapport d'un client (E-9, A-6) : commandé, livré, annulé, retourné et reste, par magasin et par article. */
export function RapportClient() {
  const [parametres, setParametres] = useSearchParams();
  const sites = useSites();
  const clientId = clientDeLAdresse(parametres.get("client"));
  const site = magasinDeLAdresse(parametres.get("site"));
  const depuis = jourDeLAdresse(parametres.get("depuis"));
  const jusqua = jourDeLAdresse(parametres.get("jusqua"));
  const client = useClient(clientId);
  const requete = {
    client: clientId ?? undefined,
    site: siteDeLaRequete(site),
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
  };

  const rapport = useRapport(
    ["client", clientId, site, depuis, jusqua],
    (page) =>
      appelerApi(() =>
        api.GET("/api/rapports/client", {
          params: {
            query: {
              ...requete,
              client: clientId ?? 0,
              page,
              par_page: PAR_PAGE,
            },
          },
        }),
      ),
    clientId !== null,
  );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  const nomMagasin =
    site === TOUS ? "tous mes sites" : nomDuSite(sites.data, Number(site));
  const sousTitre = premiere
    ? `${premiere.client.nom}, ${periodeLisible(premiere.depuis, premiere.jusqua)}, ${nomMagasin}`
    : undefined;

  return (
    <Page titre="Rapport d'un client" sousTitre={sousTitre} fil={FIL_RAPPORTS}>
      <div className="impression-stock space-y-4">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <BoutonImprimer />
            <ExportExcel href={lienExcel("/api/rapports/client", requete)} />
          </div>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresClient
          sites={magasins(sites.data)}
          valeurs={{ client: client.data ?? null, site, depuis, jusqua }}
          onAfficher={(choix) => setParametres(choixDeLAdresse(choix))}
        />

        {clientId === null && (
          <p role="status">Choisissez un client, puis « Afficher ».</p>
        )}

        {client.isError && !rapport.isError && (
          <Alert variant="refus">
            <p>Le client demandé n'a pas pu être lu. {client.error.message}</p>
          </Alert>
        )}

        <ErreurRapport rapport={rapport} />

        {lignes.length > 0 && premiere && (
          <Table aria-labelledby="legende-client">
            <TableCaption id="legende-client">
              {premiere.client.nom}, par magasin et par article,{" "}
              {nombreLisible(total ?? 0)} {total === 1 ? "ligne" : "lignes"}
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Magasin</TableHead>
                <TableHead>Article</TableHead>
                <TableHead>Unité</TableHead>
                <TableHead className="text-right">Commandé</TableHead>
                <TableHead className="text-right">Livré</TableHead>
                <TableHead className="text-right">Annulé</TableHead>
                <TableHead className="text-right">Retourné</TableHead>
                <TableHead className="text-right">Reste à livrer</TableHead>
                <TableHead className="text-right">Commandes</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {lignes.map((ligne) => (
                <TableRow key={`${ligne.magasin_id}-${ligne.article_id}`}>
                  <TableCell>{ligne.magasin_nom}</TableCell>
                  <TableCell>
                    {ligne.article_nom}
                    <span className="block text-sm text-muted-foreground">
                      {ligne.article_code}
                    </span>
                  </TableCell>
                  <TableCell>{ligne.unite}</TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {quantiteLisible(ligne.commandee)}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {quantiteLisible(ligne.livre)}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {quantiteLisible(ligne.annule)}
                  </TableCell>
                  <TableCell className="text-right whitespace-nowrap">
                    {quantiteLisible(ligne.retourne)}
                  </TableCell>
                  <TableCell className="text-right font-semibold whitespace-nowrap">
                    {quantiteLisible(ligne.reste)}
                  </TableCell>
                  <TableCell className="text-right">
                    {nombreLisible(ligne.commandes)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        {clientId !== null && !sansLecture(rapport) && (
          <Suite
            chargement={rapport.isPending ? "Chargement du rapport…" : null}
            vide="Aucune commande de ce client sur cette période."
            affiches={lignes.length}
            total={total}
            unite={["ligne affichée", "lignes affichées"]}
            aSuite={rapport.hasNextPage}
            suiteEnCours={rapport.isFetchingNextPage}
            chargerSuite={() => rapport.fetchNextPage()}
          />
        )}
      </div>
    </Page>
  );
}

type ValeursClient = {
  client: Client | null;
  site: string;
  depuis: string;
  jusqua: string;
};

function FiltresClient({
  sites,
  valeurs,
  onAfficher,
}: {
  sites: ReturnType<typeof magasins>;
  valeurs: ValeursClient;
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const [manque, setManque] = useState(false);

  function afficher() {
    // Champ requis de la requête : sans client, rien à demander au serveur.
    if (!choix.client) {
      setManque(true);
      return;
    }
    onAfficher({
      client: choix.client.id,
      site: choix.site,
      depuis: choix.depuis,
      jusqua: choix.jusqua,
    });
  }

  return (
    <FormulaireRapport onAfficher={afficher}>
      <div className="sm:col-span-2">
        <RechercheClient
          client={choix.client}
          onChoisir={(client) => {
            changer({ client });
            if (client) setManque(false);
          }}
          erreur={manque ? "Choisissez un client." : undefined}
        />
      </div>
      <ChampMagasin
        id="client-magasin"
        sites={sites}
        valeur={choix.site}
        onChange={(site) => changer({ site })}
      />
      <div aria-hidden className="hidden lg:block" />
      <ChampJour
        id="client-depuis"
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="client-jusqua"
        libelle="Au"
        valeur={choix.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
    </FormulaireRapport>
  );
}
