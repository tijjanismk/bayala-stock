import { useSearchParams } from "react-router";
import { api } from "@/api/client";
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
import { Page } from "@/coque/Page";
import type { Client } from "@/pages/commandes/commandes";
import { RechercheClient } from "@/pages/commandes/RechercheClient";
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
  nombreLisible,
  quantiteLisible,
} from "@/stock/formats";
import "@/stock/impression.css";
import { Suite } from "@/stock/Suite";
import {
  choixDeLAdresse,
  FIL_RAPPORTS,
  clientDeLAdresse,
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
import { LienDeLigne } from "@/components/LienDeLigne";

const ETATS = {
  ouvertes: "Commandes ouvertes",
  soldees: "Commandes soldées",
  toutes: "Toutes les commandes",
} as const;

type Etat = keyof typeof ETATS;

function etatDeLAdresse(texte: string | null): Etat | undefined {
  return texte && Object.hasOwn(ETATS, texte) ? (texte as Etat) : undefined;
}

/** Commandes et reste à livrer (E-9, A-6), ligne par ligne. */
export function RapportCommandes() {
  const [parametres, setParametres] = useSearchParams();
  const sites = useSites();
  const site = magasinDeLAdresse(parametres.get("site"));
  const clientId = clientDeLAdresse(parametres.get("client"));
  const etat = etatDeLAdresse(parametres.get("etat"));
  const depuis = jourDeLAdresse(parametres.get("depuis"));
  const jusqua = jourDeLAdresse(parametres.get("jusqua"));
  const client = useClient(clientId);
  const requete = {
    site: siteDeLaRequete(site),
    client: clientId ?? undefined,
    etat,
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
  };

  const rapport = useRapport(
    ["commandes", site, clientId, etat, depuis, jusqua],
    (page) =>
      appelerApi(() =>
        api.GET("/api/rapports/commandes", {
          params: { query: { ...requete, page, par_page: PAR_PAGE } },
        }),
      ),
  );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  // L'état et la période appliqués sont ceux que le serveur rend (T213).
  const etatApplique = etatDeLAdresse(premiere?.etat ?? null);
  const nomMagasin =
    site === TOUS ? "tous mes sites" : nomDuSite(sites.data, Number(site));
  const sousTitre = premiere
    ? [
        etatApplique ? ETATS[etatApplique] : premiere.etat,
        periodeLisible(premiere.depuis, premiere.jusqua),
        nomMagasin,
        client.data?.nom,
      ]
        .filter(Boolean)
        .join(", ")
    : undefined;

  return (
    <Page
      titre="Commandes et reste à livrer"
      sousTitre={sousTitre}
      fil={FIL_RAPPORTS}
    >
      <div className="impression-stock space-y-4">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <BoutonImprimer />
            <ExportExcel href={lienExcel("/api/rapports/commandes", requete)} />
          </div>
        )}

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresCommandes
          sites={magasins(sites.data)}
          valeurs={{
            site,
            client: client.data ?? null,
            etat: etat ?? etatApplique ?? "ouvertes",
            depuis,
            jusqua,
          }}
          onAfficher={(choix) => setParametres(choixDeLAdresse(choix))}
        />

        {client.isError && (
          <Alert variant="refus">
            <p>Le client demandé n'a pas pu être lu. {client.error.message}</p>
          </Alert>
        )}

        <ErreurRapport rapport={rapport} />

        {lignes.length > 0 && (
          <Table aria-labelledby="legende-commandes">
            <TableCaption id="legende-commandes">
              Commandes et reste à livrer, {nombreLisible(total ?? 0)}{" "}
              {total === 1 ? "ligne" : "lignes"}
            </TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead>Date</TableHead>
                <TableHead>Commande</TableHead>
                <TableHead>Référence</TableHead>
                <TableHead>Magasin</TableHead>
                <TableHead>Client</TableHead>
                <TableHead>Article</TableHead>
                <TableHead>Unité</TableHead>
                <TableHead className="text-right">Commandé</TableHead>
                <TableHead className="text-right">Livré</TableHead>
                <TableHead className="text-right">Annulé</TableHead>
                <TableHead className="text-right">Retourné</TableHead>
                <TableHead className="text-right">Reste à livrer</TableHead>
                <TableHead>État</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {lignes.map((ligne) => (
                <TableRow key={`${ligne.commande_id}-${ligne.article_id}`}>
                  <TableCell className="whitespace-nowrap">
                    {dateHeureCourte(ligne.date_reelle)}
                  </TableCell>
                  <TableCell>
                    <LienDeLigne to={`/commandes/${ligne.commande_id}`}>
                      {ligne.commande_numero}
                    </LienDeLigne>
                  </TableCell>
                  <TableCell className="break-words">
                    {ligne.commande_reference}
                  </TableCell>
                  <TableCell>{ligne.magasin_nom}</TableCell>
                  <TableCell>
                    {ligne.client_nom}
                    {ligne.client_quartier && (
                      <span className="block text-sm text-muted-foreground">
                        {ligne.client_quartier}
                      </span>
                    )}
                  </TableCell>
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
                  <TableCell>{ligne.soldee ? "Soldée" : "Ouverte"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        {!sansLecture(rapport) && (
          <Suite
            chargement={rapport.isPending ? "Chargement du rapport…" : null}
            vide="Aucune commande pour ces filtres."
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

type ValeursCommandes = {
  site: string;
  client: Client | null;
  etat: Etat;
  depuis: string;
  jusqua: string;
};

function FiltresCommandes({
  sites,
  valeurs,
  onAfficher,
}: {
  sites: ReturnType<typeof magasins>;
  valeurs: ValeursCommandes;
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);

  return (
    <FormulaireRapport
      onAfficher={() =>
        onAfficher({
          site: choix.site,
          client: choix.client?.id,
          etat: choix.etat,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
        })
      }
    >
      <div className="space-y-1 sm:col-span-2">
        <RechercheClient
          client={choix.client}
          onChoisir={(client) => changer({ client })}
        />
        <p className="text-sm text-muted-foreground">
          Sans client choisi : tous les clients.
        </p>
      </div>
      <ChampMagasin
        id="commandes-magasin"
        sites={sites}
        valeur={choix.site}
        onChange={(site) => changer({ site })}
      />
      <div className="space-y-1">
        <Label htmlFor="commandes-etat">Commandes</Label>
        <select
          id="commandes-etat"
          className={CLASSES_CHOIX}
          value={choix.etat}
          onChange={(e) => changer({ etat: e.target.value as Etat })}
        >
          <option value="ouvertes">Ouvertes</option>
          <option value="soldees">Soldées</option>
          <option value="toutes">Toutes</option>
        </select>
      </div>
      <ChampJour
        id="commandes-depuis"
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="commandes-jusqua"
        libelle="Au"
        valeur={choix.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
    </FormulaireRapport>
  );
}
