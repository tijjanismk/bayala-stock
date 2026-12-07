import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import type { components, operations } from "@/api/schema";
import { Champ } from "@/components/formulaire/Champ";
import { LienDeLigne } from "@/components/LienDeLigne";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { cn } from "@/lib/utils";
import { AIDE_REFERENCE, type Client } from "@/pages/commandes/commandes";
import {
  Case,
  DEMI,
  REPLI_ENTETE,
  REPLI_ENTETES,
  REPLI_LIGNE,
  SANS_TRI,
} from "@/pages/commandes/ListeALivrer";
import { DateEtHeure } from "@/pages/commandes/ListeRetours";
import { RechercheClient } from "@/pages/commandes/RechercheClient";
import { enRefus, exiger } from "@/pages/referentiels/erreurs";
import { EnteteTri } from "@/rapports/ComposantsTri";
import { ChampJour } from "@/rapports/Filtres";
import {
  useReglage,
  type ColonneDe,
  type SpecColonne,
} from "@/rapports/tri-rapport";
import { CLASSES_CHOIX } from "@/stock/donnees";
import { nombreLisible } from "@/stock/formats";

const FIL = [{ texte: "Accueil", chemin: "/" }];
const PAR_PAGE = 50;
type Requete = NonNullable<
  operations["lister_commandes"]["parameters"]["query"]
>;
type Etat = NonNullable<Requete["etat"]>;
type Colonne = ColonneDe<"lister_commandes">;
type Commande = components["schemas"]["CommandeResume"];

const TRIS = {
  numero: { libelle: "Numéro", genre: "numero" },
  client_nom: { libelle: "Client", genre: "texte" },
  date_reelle: { libelle: "Date", genre: "date" },
} as const satisfies Record<Colonne, SpecColonne>;

type Filtres = {
  client: Client | null;
  etat: Etat;
  numero: string;
  reference: string;
  depuis: string;
  jusqua: string;
};

const SANS_FILTRE: Filtres = {
  client: null,
  etat: "toutes",
  numero: "",
  reference: "",
  depuis: "",
  jusqua: "",
};

function LigneCommande({ commande }: { commande: Commande }) {
  return (
    <TableRow role="row" className={cn("relative", REPLI_LIGNE)}>
      <TableCell role="cell" className={cn("min-w-0 py-0", DEMI)}>
        <LienDeLigne
          to={`/commandes/${commande.id}`}
          etire
          className="max-w-full [overflow-wrap:anywhere]"
        >
          {commande.numero}
        </LienDeLigne>
      </TableCell>
      <Case libelle="Client" className={cn(DEMI, "[overflow-wrap:anywhere]")}>
        {commande.client_nom}
      </Case>
      <Case libelle="Date" className={DEMI}>
        <DateEtHeure iso={commande.date_reelle} />
      </Case>
      <Case libelle="Magasin" className={cn(DEMI, "[overflow-wrap:anywhere]")}>
        {commande.magasin_nom}
      </Case>
      <Case
        libelle="Référence"
        className={cn(DEMI, "[overflow-wrap:anywhere]")}
      >
        {commande.reference || "—"}
      </Case>
      <Case libelle="État" className={DEMI}>
        {commande.soldee_le ? "Terminée" : "Ouverte"}
      </Case>
    </TableRow>
  );
}

export function ListeCommandes() {
  const id = useId();
  const [saisis, setSaisis] = useState(SANS_FILTRE);
  const [filtres, setFiltres] = useState(SANS_FILTRE);
  const [tour, setTour] = useState(0);
  const [page, setPage] = useState(1);
  const reglage = useReglage<Colonne, never>(TRIS, {});
  const query: Requete = {
    page,
    par_page: PAR_PAGE,
    etat: filtres.etat,
    client: filtres.client?.id,
    numero: filtres.numero || undefined,
    reference: filtres.reference || undefined,
    depuis: filtres.depuis || undefined,
    jusqua: filtres.jusqua || undefined,
    tri: reglage.tri ?? "date_reelle",
    sens: reglage.sens ?? (reglage.tri ? undefined : "desc"),
  };
  const liste = useQuery({
    queryKey: ["commandes", "liste", query],
    queryFn: ({ signal }) =>
      exiger(api.GET("/api/commandes", { params: { query }, signal })),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const lue = liste.data;
  const refus = liste.isError ? enRefus(liste.error) : null;
  const erreurDeFiltre = refus?.statut === 422;
  const reglee = reglage.appliquer(lue);
  const tri = {
    ...reglee,
    trier: (colonne: Colonne) => {
      setPage(1);
      reglee.trier(colonne);
    },
  };
  const pages = Math.max(1, Math.ceil((lue?.total ?? 0) / PAR_PAGE));
  const filtree = Object.entries(filtres).some(([champ, valeur]) =>
    champ === "etat" ? valeur !== "toutes" : Boolean(valeur),
  );
  const changer = (choix: Partial<Filtres>) =>
    setSaisis((avant) => ({ ...avant, ...choix }));
  const chercher = (choix: Filtres) => {
    setFiltres(choix);
    setPage(1);
  };

  return (
    <Page titre="Commandes" fil={FIL}>
      <Button asChild variant="outline">
        <Link to="/rapports/commandes">Rapport des commandes</Link>
      </Button>
      <Card>
        <form
          role="search"
          aria-label="Filtrer les commandes"
          className="grid items-start gap-3 sm:grid-cols-2 xl:grid-cols-4"
          onSubmit={(evenement) => {
            evenement.preventDefault();
            chercher({
              ...saisis,
              numero: saisis.numero.trim(),
              reference: saisis.reference.trim(),
            });
          }}
        >
          <RechercheClient
            key={tour}
            client={saisis.client}
            erreur={refus?.champs.client}
            erreurAnnoncee={false}
            onChoisir={(client) => changer({ client })}
          />
          <Champ
            id={`${id}-numero`}
            libelle="Numéro"
            aide="Par exemple CMD-42."
            erreur={refus?.champs.numero}
          >
            {(controle) => (
              <Input
                {...controle}
                value={saisis.numero}
                onChange={(e) => changer({ numero: e.target.value })}
              />
            )}
          </Champ>
          <Champ
            id={`${id}-reference`}
            libelle="Référence"
            aide={AIDE_REFERENCE}
            erreur={refus?.champs.reference}
          >
            {(controle) => (
              <Input
                {...controle}
                type="search"
                value={saisis.reference}
                onChange={(e) => changer({ reference: e.target.value })}
              />
            )}
          </Champ>
          <Champ id={`${id}-etat`} libelle="État" erreur={refus?.champs.etat}>
            {(controle) => (
              <select
                {...controle}
                className={CLASSES_CHOIX}
                value={saisis.etat}
                onChange={(e) => changer({ etat: e.target.value as Etat })}
              >
                <option value="toutes">Toutes</option>
                <option value="ouvertes">Ouvertes</option>
                <option value="soldees">Terminées</option>
              </select>
            )}
          </Champ>
          <ChampJour
            id={`${id}-depuis`}
            libelle="Du"
            valeur={saisis.depuis}
            erreur={refus?.champs.depuis}
            onChange={(depuis) => changer({ depuis })}
          />
          <ChampJour
            id={`${id}-jusqua`}
            libelle="Au"
            valeur={saisis.jusqua}
            erreur={refus?.champs.jusqua}
            onChange={(jusqua) => changer({ jusqua })}
          />
          <div className="flex flex-wrap gap-2 sm:col-span-2 sm:self-end">
            <Button type="submit">Chercher</Button>
            {filtree && (
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  setSaisis(SANS_FILTRE);
                  setTour((avant) => avant + 1);
                  chercher(SANS_FILTRE);
                }}
              >
                Tout afficher
              </Button>
            )}
          </div>
        </form>
      </Card>
      <Card aria-labelledby={`${id}-resultats`}>
        <h2 id={`${id}-resultats`} className="text-lg font-bold">
          Résultats{lue ? ` (${nombreLisible(lue.total)})` : ""}
        </h2>
        {refus ? (
          <Alert variant="refus">
            <AlertTitle>
              {erreurDeFiltre
                ? "La recherche est refusée"
                : "Les commandes ne se chargent pas"}
            </AlertTitle>
            <AlertDescription>{refus.message}</AlertDescription>
            {!erreurDeFiltre && (
              <div className="mt-2">
                <Button
                  type="button"
                  variant="outline"
                  disabled={liste.isFetching}
                  onClick={() => void liste.refetch()}
                >
                  Réessayer
                </Button>
              </div>
            )}
          </Alert>
        ) : !lue ? (
          <p role="status">Chargement des commandes…</p>
        ) : lue.elements.length === 0 ? (
          <p role="status">
            {page > 1
              ? "Aucune commande sur cette page."
              : filtree
                ? "Aucune commande pour ces filtres."
                : "Aucune commande à afficher."}
          </p>
        ) : (
          <Table
            role="table"
            aria-labelledby={`${id}-resultats`}
            aria-busy={liste.isPlaceholderData || undefined}
          >
            <TableHeader role="rowgroup">
              <TableRow role="row" className={REPLI_ENTETES}>
                {(["numero", "client_nom", "date_reelle"] as const).map(
                  (colonne) => (
                    <EnteteTri
                      key={colonne}
                      tri={tri}
                      colonne={colonne}
                      className={REPLI_ENTETE}
                    />
                  ),
                )}
                {["Magasin", "Référence", "État"].map((libelle) => (
                  <TableHead
                    key={libelle}
                    role="columnheader"
                    className={SANS_TRI}
                  >
                    {libelle}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody role="rowgroup">
              {lue.elements.map((commande) => (
                <LigneCommande key={commande.id} commande={commande} />
              ))}
            </TableBody>
          </Table>
        )}
        {(pages > 1 || page > 1) && (
          <nav
            aria-label="Pages de commandes"
            className="flex flex-wrap items-center gap-2"
          >
            <Button
              type="button"
              variant="outline"
              disabled={page <= 1 || liste.isPlaceholderData}
              onClick={() => setPage((avant) => avant - 1)}
            >
              Précédente
            </Button>
            <span role="status">
              Page {page}
              {page <= pages ? ` sur ${pages}` : ""}
            </span>
            <Button
              type="button"
              variant="outline"
              disabled={page >= pages || liste.isPlaceholderData}
              onClick={() => setPage((avant) => avant + 1)}
            >
              Suivante
            </Button>
          </nav>
        )}
      </Card>
    </Page>
  );
}
