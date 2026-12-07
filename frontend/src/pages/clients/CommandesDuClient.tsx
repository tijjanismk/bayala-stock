import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { LienDeLigne } from "@/components/LienDeLigne";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import {
  Case,
  CHIFFRE,
  DEMI,
  ENTIER,
  REPLI_ENTETES,
  REPLI_LIGNE,
  SANS_TRI,
} from "@/pages/commandes/ListeALivrer";
import { DateEtHeure } from "@/pages/commandes/ListeRetours";
import {
  cheminAnnulation,
  cheminLivraison,
  cheminRetours,
  type GestesPermis,
} from "@/pages/clients/gestes-du-client";
import { enRefus, exiger } from "@/pages/referentiels/erreurs";
import { nombreLisible } from "@/stock/formats";

type Commande = components["schemas"]["CommandeResume"];

const A_LIVRER_PAR_PAGE = 50;
const SOLDEES_MONTREES = 5;

/** Les commandes d'un client dans un état, lues par la liste d'A-31. */
function useCommandesDuClient(
  client: number,
  etat: "ouvertes" | "soldees",
  page: number,
  parPage: number,
) {
  return useQuery({
    queryKey: ["commandes", "du-client", client, etat, page, parPage],
    queryFn: () =>
      exiger(
        api.GET("/api/commandes", {
          params: {
            query: { client, etat, page, par_page: parPage },
          },
        }),
      ),
    placeholderData: keepPreviousData,
    // Le serveur a répondu (403…) : relire ne changerait rien.
    retry: (essais, erreur) => enRefus(erreur).statut === null && essais < 3,
  });
}

/**
 * Le lien d'un geste sur une commande : son nom dit aussi le numéro, pour le
 * lecteur d'écran, après le texte visible (2.5.3).
 */
function Geste({
  vers,
  texte,
  numero,
}: {
  vers: string;
  texte: string;
  numero: string;
}) {
  return (
    <Button asChild variant="outline" className="whitespace-normal">
      <Link to={vers} aria-label={`${texte}, commande ${numero}`}>
        {texte}
      </Link>
    </Button>
  );
}

/**
 * Les gestes permis sur une commande : chacun ouvre l'écran qui existe déjà.
 * Tableau déplié, ils s'empilent et leur texte passe à la ligne : la colonne
 * reste étroite, le tableau tient dans un portable menu ouvert.
 */
function GestesDeLaCommande({
  commande,
  gestes,
  ouverte,
}: {
  commande: Commande;
  gestes: GestesPermis;
  ouverte: boolean;
}) {
  return (
    <div className="flex flex-wrap gap-2 @min-[40rem]:flex-col">
      {ouverte && gestes.livrer && (
        <Geste
          vers={cheminLivraison(commande.id)}
          texte="Livrer"
          numero={commande.numero}
        />
      )}
      {ouverte && gestes.annuler && (
        <Geste
          vers={cheminAnnulation(commande.id)}
          texte="Annuler le non-livré"
          numero={commande.numero}
        />
      )}
      {gestes.retour && commande.livraison_commencee && (
        <Geste
          vers={cheminRetours(commande.id)}
          texte="Retour"
          numero={commande.numero}
        />
      )}
    </div>
  );
}

/**
 * Le tableau des commandes d'un client, avec les cases et le repli de
 * « Livrer » (E-39) : à moins de 640 px de cadre, chaque commande devient une
 * grille, chaque case avec son libellé. Le numéro mène à la fiche de la
 * commande ; les gestes ont leur case.
 */
function TableauCommandes({
  commandes,
  ouvertes,
  gestes,
  titre,
}: {
  commandes: Commande[];
  ouvertes: boolean;
  gestes: GestesPermis;
  titre: string;
}) {
  const avecGestes = ouvertes
    ? gestes.livrer || gestes.annuler || gestes.retour
    : gestes.retour;
  return (
    <Table role="table" aria-labelledby={titre}>
      <TableHeader role="rowgroup">
        <TableRow role="row" className={REPLI_ENTETES}>
          <TableHead role="columnheader" className={SANS_TRI}>
            Commande
          </TableHead>
          <TableHead role="columnheader" className={SANS_TRI}>
            Date
          </TableHead>
          <TableHead role="columnheader" className={SANS_TRI}>
            Magasin
          </TableHead>
          <TableHead role="columnheader" className={cn("text-right", SANS_TRI)}>
            Lignes
          </TableHead>
          {ouvertes && (
            <>
              <TableHead
                role="columnheader"
                className={cn("text-right", SANS_TRI)}
              >
                Reste à livrer
              </TableHead>
              <TableHead role="columnheader" className={SANS_TRI}>
                État
              </TableHead>
            </>
          )}
          {avecGestes && (
            <TableHead role="columnheader" className={SANS_TRI}>
              Gestes
            </TableHead>
          )}
        </TableRow>
      </TableHeader>
      <TableBody role="rowgroup">
        {commandes.map((commande) => (
          <TableRow key={commande.id} role="row" className={REPLI_LIGNE}>
            <TableCell
              role="cell"
              className={cn("py-0 @min-[40rem]:whitespace-nowrap", DEMI)}
            >
              <LienDeLigne to={`/commandes/${commande.id}`}>
                {commande.numero}
              </LienDeLigne>
            </TableCell>
            <TableCell
              role="cell"
              className={cn("@max-[40rem]:self-center", DEMI)}
            >
              <DateEtHeure iso={commande.date_reelle} />
            </TableCell>
            <Case libelle="Magasin" className={ENTIER}>
              {commande.magasin_nom}
            </Case>
            <Case libelle="Lignes" className={CHIFFRE}>
              {nombreLisible(commande.nombre_lignes)}
            </Case>
            {ouvertes && (
              <>
                <Case libelle="Reste à livrer" className={CHIFFRE}>
                  {nombreLisible(commande.lignes_a_livrer)}
                </Case>
                {/* Les mots de l'état de « Livrer » (E-39), lus du serveur. */}
                <Case libelle="État" className={ENTIER}>
                  {commande.livraison_commencee
                    ? "Livrée en partie"
                    : "Jamais livrée"}
                </Case>
              </>
            )}
            {avecGestes && (
              <Case libelle="Gestes" className={ENTIER}>
                <GestesDeLaCommande
                  commande={commande}
                  gestes={gestes}
                  ouverte={ouvertes}
                />
              </Case>
            )}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

/** Une lecture des commandes qui n'a pas abouti, en mots. */
function LectureRatee({ erreur }: { erreur: Error }) {
  return (
    <Alert variant="refus">
      <AlertTitle>Les commandes ne se chargent pas</AlertTitle>
      <AlertDescription>{erreur.message}</AlertDescription>
    </Alert>
  );
}

/**
 * Les commandes à livrer d'un client (E-42 ; A-31) : celles de tout le
 * périmètre, les plus anciennes d'abord, comme « Livrer ». Le serveur filtre,
 * compte les lignes et dit si la livraison a commencé.
 */
export function CommandesALivrer({
  client,
  gestes,
}: {
  client: number;
  gestes: GestesPermis;
}) {
  const [page, setPage] = useState(1);
  const lecture = useCommandesDuClient(
    client,
    "ouvertes",
    page,
    A_LIVRER_PAR_PAGE,
  );
  const lue = lecture.data;
  const pages = lue ? Math.ceil(lue.total / A_LIVRER_PAR_PAGE) : 1;
  return (
    <Card aria-labelledby="titre-commandes-a-livrer">
      <h2 id="titre-commandes-a-livrer" className="text-lg font-bold">
        Commandes à livrer{lue ? ` : ${nombreLisible(lue.total)}` : ""}
      </h2>
      {lecture.isError && !lue ? (
        <LectureRatee erreur={lecture.error} />
      ) : !lue ? (
        <p role="status">Chargement des commandes…</p>
      ) : lue.elements.length === 0 ? (
        <p>Aucune commande n'attend de livraison pour ce client.</p>
      ) : (
        <TableauCommandes
          commandes={lue.elements}
          ouvertes
          gestes={gestes}
          titre="titre-commandes-a-livrer"
        />
      )}
      {pages > 1 && (
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={page <= 1}
            onClick={() => setPage((avant) => avant - 1)}
          >
            Précédentes
          </Button>
          <span>
            Page {page} sur {pages}
          </span>
          <Button
            type="button"
            variant="outline"
            disabled={page >= pages}
            onClick={() => setPage((avant) => avant + 1)}
          >
            Suivantes
          </Button>
        </div>
      )}
    </Card>
  );
}

/** Les dernières commandes terminées d'un client, les plus récentes d'abord. */
export function CommandesSoldees({
  client,
  gestes,
}: {
  client: number;
  gestes: GestesPermis;
}) {
  const lecture = useCommandesDuClient(client, "soldees", 1, SOLDEES_MONTREES);
  const lue = lecture.data;
  return (
    <Card aria-labelledby="titre-commandes-soldees">
      <h2 id="titre-commandes-soldees" className="text-lg font-bold">
        Dernières commandes terminées
      </h2>
      {lecture.isError && !lue ? (
        <LectureRatee erreur={lecture.error} />
      ) : !lue ? (
        <p role="status">Chargement des commandes…</p>
      ) : lue.elements.length === 0 ? (
        <p>Aucune commande terminée pour ce client.</p>
      ) : (
        <>
          {lue.total > lue.elements.length && (
            <p className="text-muted-foreground">
              Les {nombreLisible(lue.elements.length)} plus récentes sur{" "}
              {nombreLisible(lue.total)}.
            </p>
          )}
          <TableauCommandes
            commandes={lue.elements}
            ouvertes={false}
            gestes={gestes}
            titre="titre-commandes-soldees"
          />
        </>
      )}
    </Card>
  );
}
