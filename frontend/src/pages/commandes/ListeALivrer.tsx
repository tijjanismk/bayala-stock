import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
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
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import { nomAvecNature } from "@/lib/sites";
import { cn } from "@/lib/utils";
import { FiltresALivrer } from "@/pages/commandes/FiltresALivrer";
import {
  aUnFiltre,
  SANS_FILTRE,
  type FiltresDeLivraison,
} from "@/pages/commandes/liste-a-livrer";
import { DateEtHeure } from "@/pages/commandes/ListeRetours";
import { cheminLivraison } from "@/pages/commandes/livraison";
import { useColonnes } from "@/pages/parametres/colonnes";
import { lireRefus, RefusLu, type Refus } from "@/pages/saisie";
import { EnteteTri } from "@/rapports/ComposantsTri";
import {
  phraseDeLOrdre,
  useReglage,
  type ColonneDe,
  type SpecColonne,
} from "@/rapports/tri-rapport";
import { nombreLisible } from "@/stock/formats";

const FIL = [{ texte: "Accueil", chemin: "/" }];
const PAR_PAGE = 50;

type CommandeALivrer = components["schemas"]["CommandeResume"];
type PageCommandes = components["schemas"]["PageCommandes"];
type Colonne = ColonneDe<"lister_commandes">;

// Les trois colonnes que le serveur trie (A-31) ; les autres ne se cliquent pas.
const TRIS = {
  numero: { libelle: "Commande", genre: "numero" },
  date_reelle: { libelle: "Date", genre: "date" },
  client_nom: { libelle: "Client", genre: "texte" },
} as const satisfies Record<Colonne, SpecColonne>;

// Sous 640 px de cadre (`Table` est un conteneur de requêtes), la table se
// replie sans défilement horizontal, comme la table des lignes d'un geste
// (E-21) et la liste des retours (E-34) : chaque commande devient une grille
// de six colonnes. Le client, le reste et l'état se lisent avant le numéro,
// la date et les autres détails. Seuls les trois boutons de tri
// restent au-dessus des commandes. Les rôles sont écrits : la table repliée
// garde sa sémantique.
export const REPLI_LIGNE =
  "@max-[40rem]:grid @max-[40rem]:grid-cols-6 @max-[40rem]:py-1";
export const REPLI_CASE =
  "@min-[40rem]:align-middle @max-[40rem]:border-l-0! @max-[40rem]:py-1";
export const DEMI = `${REPLI_CASE} @max-[40rem]:col-span-3`;
export const ENTIER = `${REPLI_CASE} @max-[40rem]:col-span-6`;
export const CHIFFRE = `${DEMI} text-right whitespace-nowrap tabular-nums @max-[40rem]:text-left`;
export const REPLI_ENTETES =
  "hover:bg-transparent @max-[40rem]:flex @max-[40rem]:flex-wrap @max-[40rem]:gap-x-2 @max-[40rem]:px-3";
export const REPLI_ENTETE =
  "@max-[40rem]:border-l-0! @max-[40rem]:p-0 @max-[40rem]:[&>button]:min-w-11";
// Un en-tête sans tri : à la hauteur des boutons de ses voisins ; replié, il
// ne se lit plus qu'au lecteur d'écran, sa case porte son libellé.
export const SANS_TRI = "align-middle @max-[40rem]:sr-only";

/** Une case qui porte son libellé quand la table est repliée (l'en-tête n'est plus au-dessus d'elle). */
export function Case({
  libelle,
  className,
  children,
}: {
  libelle: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <TableCell role="cell" className={className}>
      <span
        aria-hidden="true"
        className="block text-sm font-semibold text-muted-foreground @min-[40rem]:hidden"
      >
        {libelle}
      </span>
      {children}
    </TableCell>
  );
}

/**
 * Une commande à livrer : chaque mot et chaque nombre vient de la réponse du
 * serveur. La ligne entière mène à l'écran de la livraison ; son lien dit le
 * client et le numéro.
 */
function LigneALivrer({
  commande,
  avecMagasin,
  visible,
}: {
  commande: CommandeALivrer;
  avecMagasin: boolean;
  visible: (id: string) => boolean;
}) {
  return (
    <TableRow role="row" className={cn("relative", REPLI_LIGNE)}>
      <TableCell
        role="cell"
        className={cn("min-w-0 @min-[40rem]:min-w-40", ENTIER)}
      >
        <LienDeLigne
          to={cheminLivraison(commande.id)}
          etire
          className="max-w-full [overflow-wrap:anywhere]"
        >
          {commande.client_nom}
          <span className="sr-only">, commande {commande.numero}</span>
        </LienDeLigne>
        {commande.client_quartier && (
          <span className="block text-sm text-muted-foreground [overflow-wrap:anywhere]">
            {commande.client_quartier}
          </span>
        )}
      </TableCell>
      <Case libelle="Reste à livrer" className={cn(CHIFFRE, "font-semibold")}>
        {nombreLisible(commande.lignes_a_livrer)}{" "}
        {commande.lignes_a_livrer === 1 ? "ligne" : "lignes"}
      </Case>
      <Case
        libelle="État"
        className={cn("@min-[40rem]:whitespace-nowrap", DEMI)}
      >
        {commande.livraison_commencee ? "Livrée en partie" : "Jamais livrée"}
      </Case>
      {visible("numero") && (
        <Case
          libelle="Commande"
          className={cn(
            "text-sm text-muted-foreground [overflow-wrap:anywhere]",
            DEMI,
          )}
        >
          {commande.numero}
        </Case>
      )}
      {visible("date_reelle") && (
        <Case
          libelle="Date"
          className={cn("text-sm text-muted-foreground", DEMI)}
        >
          <DateEtHeure iso={commande.date_reelle} />
        </Case>
      )}
      {avecMagasin && (
        <Case libelle="Magasin" className={ENTIER}>
          {commande.magasin_nom}
        </Case>
      )}
      {visible("reference") && (
        <Case
          libelle="Référence"
          className={cn(
            "break-words",
            ENTIER,
            !commande.reference && "@max-[40rem]:hidden",
          )}
        >
          {commande.reference}
        </Case>
      )}
      {visible("nombre_lignes") && (
        <Case libelle="Lignes au total" className={CHIFFRE}>
          {nombreLisible(commande.nombre_lignes)}
        </Case>
      )}
    </TableRow>
  );
}

/**
 * « Livrer » (E-4, E-39 ; A-31) : les commandes pas encore soldées, celles du
 * magasin courant s'il en est un, sinon toutes celles du périmètre, en
 * tableau. L'écran ne juge rien : le serveur filtre, trie (les plus anciennes
 * d'abord sans autre choix), compte les lignes et dit si la livraison a
 * commencé ; l'en-tête trié est celui que la réponse redit (T740). Les filtres
 * partent à « Chercher » et restent dans l'écran (T560) ; la liste d'avant
 * reste affichée pendant la lecture (T565).
 */
export function ListeALivrer() {
  const site = useSession()?.site ?? null;
  const magasin = site?.nature === "magasin" ? site : null;
  const { visible } = useColonnes("livraisons");
  const avecMagasin = !magasin && visible("magasin");
  const [page, setPage] = useState(1);
  const [filtres, setFiltres] = useState(SANS_FILTRE);
  const reglage = useReglage<Colonne, never>(TRIS, {});
  const liste = useQuery({
    queryKey: [
      "commandes",
      "ouvertes",
      magasin?.id ?? null,
      { ...filtres, client: filtres.client?.id ?? null },
      reglage.tri,
      reglage.sens,
      page,
    ],
    // Une recherche ne vide pas l'écran : le champ garde son focus pendant la lecture.
    placeholderData: keepPreviousData,
    queryFn: async (): Promise<PageCommandes | { refus: Refus }> => {
      const { data, error, response } = await api.GET("/api/commandes", {
        params: {
          query: {
            etat: "ouvertes",
            page,
            par_page: PAR_PAGE,
            ...(magasin ? { magasin: magasin.id } : {}),
            ...(filtres.client ? { client: filtres.client.id } : {}),
            ...(filtres.livraison ? { livraison: filtres.livraison } : {}),
            ...(filtres.depuis ? { depuis: filtres.depuis } : {}),
            ...(filtres.jusqua ? { jusqua: filtres.jusqua } : {}),
            ...(filtres.numero ? { numero: filtres.numero } : {}),
            ...(filtres.reference ? { reference: filtres.reference } : {}),
            ...(reglage.tri ? { tri: reglage.tri } : {}),
            ...(reglage.sens ? { sens: reglage.sens } : {}),
          },
        },
      });
      // Un filtre refusé est une réponse du serveur, pas une panne : elle se
      // lit tout de suite, sans les relances d'une lecture en échec.
      if (response.status === 422) return { refus: lireRefus(422, error) };
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });
  const lue = liste.data && "elements" in liste.data ? liste.data : undefined;
  const refus = liste.data && "refus" in liste.data ? liste.data.refus : null;
  // Sur un téléphone, le refus s'écrit sous les filtres, hors de la fenêtre :
  // il y revient, le focus reste dans le champ à corriger.
  const alerteDuRefus = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (refus) alerteDuRefus.current?.scrollIntoView?.({ block: "nearest" });
  }, [refus]);

  const ou = magasin
    ? ` du ${nomAvecNature(magasin.nom, "magasin", false)}`
    : "";
  const reglee = reglage.appliquer(lue);
  const tri = {
    ...reglee,
    trier: (colonne: Colonne) => {
      setPage(1);
      reglee.trier(colonne);
    },
  };
  // L'ordre appliqué, en mots : le titre de la carte dit déjà le reste.
  const ordre = phraseDeLOrdre(tri);
  const pages = lue ? Math.ceil(lue.total / PAR_PAGE) : 1;
  const seuleReference =
    filtres.reference !== "" && !aUnFiltre({ ...filtres, reference: "" });

  return (
    <Page titre="Livrer" fil={FIL}>
      <Card aria-labelledby="titre-a-livrer">
        <h2 id="titre-a-livrer" className="text-lg font-bold">
          Commandes à livrer{ou}
          {lue ? ` : ${nombreLisible(lue.total)}` : ""}
        </h2>
        <FiltresALivrer
          appliques={filtres}
          refus={refus?.champs ?? {}}
          onChercher={(choix: FiltresDeLivraison) => {
            setFiltres(choix);
            setPage(1);
          }}
        />
        {liste.isError && !liste.data ? (
          <Alert variant="refus">
            <AlertTitle>Les commandes ne se chargent pas</AlertTitle>
            <AlertDescription>
              {liste.error instanceof RefusLu
                ? liste.error.refus.detail
                : "La connexion a coupé : la liste ne s'est pas lue. Vérifiez la connexion, puis rechargez la page."}
            </AlertDescription>
          </Alert>
        ) : refus ? (
          <Alert ref={alerteDuRefus} variant="refus">
            <AlertTitle>La recherche est refusée</AlertTitle>
            <AlertDescription>{refus.detail}</AlertDescription>
          </Alert>
        ) : !lue ? (
          <Alert>
            <AlertDescription>Chargement des commandes…</AlertDescription>
          </Alert>
        ) : lue.elements.length === 0 ? (
          seuleReference ? (
            <p>
              Aucune commande à livrer{ou} n'a une référence qui contient «{" "}
              {filtres.reference} ».
            </p>
          ) : aUnFiltre(filtres) ? (
            <p>Aucune commande à livrer{ou} pour ces filtres.</p>
          ) : (
            <p>
              Aucune commande n'attend de livraison
              {ou}.{" "}
              <Link
                to="/commandes/nouvelle"
                className="inline-block py-2 text-bleu underline underline-offset-4"
              >
                Nouvelle commande
              </Link>
            </p>
          )
        ) : (
          <Table
            role="table"
            aria-labelledby="titre-a-livrer legende-a-livrer"
            aria-busy={liste.isPlaceholderData || undefined}
          >
            <TableCaption>
              <span id="legende-a-livrer">
                {ordre.charAt(0).toUpperCase() + ordre.slice(1)}
              </span>
              <span
                aria-hidden="true"
                className="block text-sm font-normal text-muted-foreground @min-[40rem]:hidden"
              >
                Trier par :
              </span>
            </TableCaption>
            <TableHeader role="rowgroup">
              <TableRow role="row" className={REPLI_ENTETES}>
                <EnteteTri
                  tri={tri}
                  colonne="client_nom"
                  className={REPLI_ENTETE}
                />
                <TableHead
                  role="columnheader"
                  className={cn("text-right", SANS_TRI)}
                >
                  Reste à livrer
                </TableHead>
                <TableHead role="columnheader" className={SANS_TRI}>
                  État
                </TableHead>
                {visible("numero") && (
                  <EnteteTri
                    tri={tri}
                    colonne="numero"
                    className={REPLI_ENTETE}
                  />
                )}
                {visible("date_reelle") && (
                  <EnteteTri
                    tri={tri}
                    colonne="date_reelle"
                    className={REPLI_ENTETE}
                  />
                )}
                {avecMagasin && (
                  <TableHead role="columnheader" className={SANS_TRI}>
                    Magasin
                  </TableHead>
                )}
                {visible("reference") && (
                  <TableHead role="columnheader" className={SANS_TRI}>
                    Référence
                  </TableHead>
                )}
                {visible("nombre_lignes") && (
                  <TableHead
                    role="columnheader"
                    className={cn("text-right", SANS_TRI)}
                  >
                    Lignes au total
                  </TableHead>
                )}
              </TableRow>
            </TableHeader>
            <TableBody role="rowgroup">
              {lue.elements.map((commande) => (
                <LigneALivrer
                  key={commande.id}
                  commande={commande}
                  avecMagasin={avecMagasin}
                  visible={visible}
                />
              ))}
            </TableBody>
          </Table>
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
    </Page>
  );
}
