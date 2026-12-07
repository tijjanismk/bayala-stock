import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router";
import { LienDeLigne } from "@/components/LienDeLigne";
import { ImprimerPdf } from "@/components/ImprimerPdf";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
import { cn } from "@/lib/utils";
import { FiltresRetours } from "@/pages/commandes/FiltresRetours";
import {
  CAUSES,
  causeDeLAdresse,
  CHEMIN_NOUVEAU_RETOUR,
  lireRetours,
  type LigneRetour,
} from "@/pages/commandes/liste-retours";
import { peutRetourner } from "@/pages/commandes/retour";
import { useColonnes } from "@/pages/parametres/colonnes";
import { RefusLu } from "@/pages/saisie";
import {
  choixDeLAdresse,
  clientDeLAdresse,
  enChargement,
  jourDeLAdresse,
  magasinDeLAdresse,
  periodeLisible,
  sansLecture,
  siteDeLaRequete,
  useClient,
  useRapport,
} from "@/rapports/commun";
import { EnteteTri } from "@/rapports/ComposantsTri";
import { ErreurRapport } from "@/rapports/ErreurRapport";
import { ExportExcel } from "@/rapports/ExportExcel";
import { useArticle, useAuteurs } from "@/rapports/journal";
import { MENTION } from "@/rapports/LigneDuJournal";
import {
  legendeAvecOrdre,
  useReglage,
  type ColonneDe,
  type SpecColonne,
} from "@/rapports/tri-rapport";
import {
  entierPositif,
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
import { Suite } from "@/stock/Suite";

const FIL = [{ texte: "Accueil", chemin: "/" }];

type Colonne = ColonneDe<"rapport_retours">;

// Les colonnes de l'écran, toutes triées par le serveur (A-29) ; le quartier
// du client est une précision sous son nom, l'état dit le document remplacé.
const COLONNES = {
  date_reelle: { libelle: "Date", genre: "date" },
  numero: { libelle: "Numéro", genre: "numero" },
  client_nom: { libelle: "Client", genre: "texte" },
  commande_numero: { libelle: "Commande", genre: "numero" },
  livraison_numero: { libelle: "Livraison", genre: "numero" },
  site_nom: { libelle: "Site", genre: "texte" },
  articles: { libelle: "Articles", genre: "nombre" },
  quantite: { libelle: "Quantité rendue", genre: "nombre" },
  cause_libelle: { libelle: "Cause", genre: "texte" },
  motif: { libelle: "Motif", genre: "texte" },
  auteur: { libelle: "Par", genre: "texte" },
  document_etat: { libelle: "État", genre: "texte" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;

// Sous 640 px de cadre (`Table` est un conteneur de requêtes), la table se
// replie sans défilement horizontal, comme la table des lignes d'un geste
// (E-21) : chaque retour devient une grille de six colonnes. En tête, la date
// et le numéro, puis le client ; dessous, chaque autre case avec son petit
// libellé. Les en-têtes restent des boutons de tri, rangés en lignes au-dessus
// des retours. Les rôles sont écrits : la table repliée garde sa sémantique.
const REPLI_LIGNE =
  "@max-[40rem]:grid @max-[40rem]:grid-cols-6 @max-[40rem]:py-1";
const REPLI_CASE = "@max-[40rem]:border-l-0! @max-[40rem]:py-1";
const DEMI = `${REPLI_CASE} @max-[40rem]:col-span-3`;
const ENTIER = `${REPLI_CASE} @max-[40rem]:col-span-6`;
const CHIFFRE = `${DEMI} text-right whitespace-nowrap tabular-nums @max-[40rem]:text-left`;
const REPLI_ENTETES =
  "hover:bg-transparent @max-[40rem]:flex @max-[40rem]:flex-wrap @max-[40rem]:gap-x-4 @max-[40rem]:px-3";
// Repliés, les boutons de tri gardent 44 px de large (« Par » est court).
const REPLI_ENTETE =
  "@max-[40rem]:border-l-0! @max-[40rem]:p-0 @max-[40rem]:[&>button]:min-w-11";

/**
 * La date et l'heure d'un retour. Repliée à 320 px, la demi-largeur de la case
 * ne les tient pas sur une ligne : la coupure se fait entre le jour et
 * l'heure, jamais dans l'un des deux.
 */
export function DateEtHeure({ iso }: { iso: string }) {
  const texte = dateHeureCourte(iso);
  const coupure = texte.indexOf(" ");
  if (coupure < 0) return texte;
  return (
    <>
      <span className="whitespace-nowrap">{texte.slice(0, coupure)}</span>{" "}
      <span className="whitespace-nowrap">{texte.slice(coupure + 1)}</span>
    </>
  );
}

/** Une case qui porte son libellé quand la table est repliée (l'en-tête n'est plus au-dessus d'elle). */
function Case({
  colonne,
  className,
  children,
}: {
  colonne: keyof typeof COLONNES;
  className?: string;
  children: ReactNode;
}) {
  return (
    <TableCell role="cell" className={className}>
      <span
        aria-hidden="true"
        className="block text-sm font-semibold text-muted-foreground @min-[40rem]:hidden"
      >
        {COLONNES[colonne].libelle}
      </span>
      {children}
    </TableCell>
  );
}

/**
 * Un retour : chaque mot vient de la réponse du serveur. Le numéro ouvre la
 * fiche du retour, celui de la commande ouvre la commande ; un document
 * remplacé se dit en mots, avec le lien de son remplaçant, et le corrigé dit
 * ce qu'il remplace (ADR 0020, ADR 0021).
 */
function LigneDeRetour({
  ligne,
  visible,
}: {
  ligne: LigneRetour;
  visible: (id: string) => boolean;
}) {
  const remplace =
    ligne.remplace_operation_id != null && ligne.remplace_numero != null;
  return (
    <TableRow role="row" className={REPLI_LIGNE}>
      {visible("date_reelle") && (
        <TableCell
          role="cell"
          className={cn(
            "@max-[40rem]:self-center @min-[40rem]:whitespace-nowrap",
            DEMI,
          )}
        >
          <DateEtHeure iso={ligne.date_reelle} />
        </TableCell>
      )}
      <TableCell role="cell" className={DEMI}>
        <LienDeLigne to={`/operations/${ligne.operation_id}`}>
          {ligne.numero}
        </LienDeLigne>
      </TableCell>
      {visible("client_nom") && (
        <TableCell role="cell" className={cn("min-w-40", ENTIER)}>
          {ligne.client_nom}
          {ligne.client_quartier && (
            <span className="block text-sm text-muted-foreground">
              {ligne.client_quartier}
            </span>
          )}
        </TableCell>
      )}
      {visible("commande_numero") && (
        <Case colonne="commande_numero" className={DEMI}>
          <LienDeLigne to={`/commandes/${ligne.commande_id}`}>
            {ligne.commande_numero}
          </LienDeLigne>
        </Case>
      )}
      {visible("livraison_numero") && (
        <Case colonne="livraison_numero" className={DEMI}>
          {/* Repliée, à la hauteur du lien de la commande, sa voisine. */}
          <span className="@max-[40rem]:inline-flex @max-[40rem]:min-h-11 @max-[40rem]:items-center">
            {ligne.livraison_numero}
          </span>
        </Case>
      )}
      {visible("site_nom") && (
        <Case colonne="site_nom" className={cn("min-w-32", ENTIER)}>
          {ligne.site_nom}
        </Case>
      )}
      {visible("articles") && (
        <Case colonne="articles" className={CHIFFRE}>
          {nombreLisible(ligne.articles)}
        </Case>
      )}
      {visible("quantite") && (
        <Case colonne="quantite" className={CHIFFRE}>
          {quantiteLisible(ligne.quantite)}
        </Case>
      )}
      {visible("cause_libelle") && (
        <Case colonne="cause_libelle" className={ENTIER}>
          {ligne.cause_libelle}
        </Case>
      )}
      {visible("motif") && (
        <Case colonne="motif" className={cn("min-w-44 break-words", ENTIER)}>
          {ligne.motif}
        </Case>
      )}
      {visible("auteur") && (
        <Case colonne="auteur" className={ENTIER}>
          {ligne.auteur}
        </Case>
      )}
      <Case
        colonne="document_etat"
        className={cn(
          "@min-[40rem]:whitespace-nowrap",
          ENTIER,
          !ligne.document_etat && !remplace && "@max-[40rem]:hidden",
        )}
      >
        {ligne.document_etat && (
          <p>
            <span className={MENTION}>Document {ligne.document_etat}</span>
            {ligne.remplacant_operation_id != null &&
              ligne.remplacant_numero && (
                <>
                  {" "}
                  par{" "}
                  <LienDeLigne
                    to={`/operations/${ligne.remplacant_operation_id}`}
                  >
                    {ligne.remplacant_numero}
                  </LienDeLigne>
                </>
              )}
          </p>
        )}
        {remplace && (
          <p>
            Remplace{" "}
            <LienDeLigne to={`/operations/${ligne.remplace_operation_id}`}>
              {ligne.remplace_numero}
            </LienDeLigne>
          </p>
        )}
      </Case>
    </TableRow>
  );
}

/**
 * « Retours » (E-34, A-29 ; porteur, 2026-12-03 : « dans retours on doit voir
 * la liste des retours ») : un retour par ligne, filtres gardés dans
 * l'adresse, tri par colonne, pages, export Excel de la même requête.
 * « Enregistrer un retour » mène à la saisie d'E-5. L'écran ne juge rien : le
 * serveur filtre, trie, choisit la période par défaut et refuse en mots.
 */
export function ListeRetours() {
  const [parametres, setParametres] = useSearchParams();
  const session = useSession();
  const { visible, masquees } = useColonnes("retours");
  const sites = useSites();
  const site = magasinDeLAdresse(parametres.get("site"));
  const magasinId = entierPositif(parametres.get("magasin"));
  const clientId = clientDeLAdresse(parametres.get("client"));
  const articleId = entierPositif(parametres.get("article"));
  const commande = (parametres.get("commande") ?? "").trim();
  const cause = causeDeLAdresse(parametres.get("cause"));
  const auteurId = entierPositif(parametres.get("auteur"));
  const depuis = jourDeLAdresse(parametres.get("depuis"));
  const jusqua = jourDeLAdresse(parametres.get("jusqua"));
  const client = useClient(clientId);
  const article = useArticle(articleId);
  // La liste du journal (A-27) : les auteurs des mouvements que l'on lit.
  const auteurs = useAuteurs(true);
  const reglage = useReglage<Colonne, never>(COLONNES, {});
  const requete = {
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
    site: siteDeLaRequete(site),
    magasin: magasinId ?? undefined,
    client: clientId ?? undefined,
    commande: commande || undefined,
    article: articleId ?? undefined,
    cause,
    auteur: auteurId ?? undefined,
    tri: reglage.tri,
    sens: reglage.sens,
  };

  const rapport = useRapport(
    [
      "retours",
      site,
      magasinId,
      clientId,
      commande,
      articleId,
      cause,
      auteurId,
      depuis,
      jusqua,
    ],
    (page) => lireRetours({ ...requete, page, par_page: PAR_PAGE }),
    true,
    reglage.cle,
  );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  const tri = reglage.appliquer(premiere);
  // Les filtres que le serveur a refusés en les nommant (422, `champs`).
  const refus =
    rapport.error instanceof RefusLu ? (rapport.error.refus.champs ?? {}) : {};
  const auteurChoisi = auteurs.data?.elements.find((a) => a.id === auteurId);
  // La période appliquée est celle que le serveur rend, jamais calculée ici.
  const sousTitre = premiere
    ? [
        periodeLisible(premiere.depuis, premiere.jusqua),
        site === TOUS ? "tous mes sites" : nomDuSite(sites.data, Number(site)),
        magasinId !== null
          ? `${nomDuSite(sites.data, magasinId)} et ses entrepôts`
          : undefined,
        client.data?.nom,
        article.data?.nom,
        commande ? `commande ${commande}` : undefined,
        cause ? CAUSES[cause].toLowerCase() : undefined,
        auteurId !== null
          ? `par ${auteurChoisi?.identifiant ?? `l'auteur n° ${auteurId}`}`
          : undefined,
      ]
        .filter(Boolean)
        .join(", ")
    : undefined;

  return (
    <Page titre="Retours" sousTitre={sousTitre} fil={FIL}>
      <div className="space-y-3">
        <div className="flex flex-wrap items-start gap-2">
          {peutRetourner(session?.moi.droits ?? null) && (
            <Button asChild variant="outline">
              <Link to={CHEMIN_NOUVEAU_RETOUR}>Enregistrer un retour</Link>
            </Button>
          )}
          {premiere && (
            <>
              <ImprimerPdf
                chemin="/api/rapports/retours"
                requete={requete}
                colonnesMasquees={masquees}
              />
              <ExportExcel href={lienExcel("/api/rapports/retours", requete)} />
            </>
          )}
        </div>

        {sites.isError && (
          <Alert variant="refus">
            <p>
              La liste de vos sites n'a pas pu être lue. {sites.error.message}
            </p>
          </Alert>
        )}

        <FiltresRetours
          sites={sites.data}
          auteurs={auteurs.data?.elements}
          erreurAuteurs={auteurs.isError ? auteurs.error.message : null}
          valeurs={{
            client: client.data ?? null,
            site,
            magasin: magasinId === null ? "" : String(magasinId),
            depuis,
            jusqua,
            article: articleId ? { id: articleId } : null,
            commande,
            cause: cause ?? "",
            auteur: auteurId === null ? "" : String(auteurId),
          }}
          connu={article.data}
          refus={refus}
          onAfficher={(choix) =>
            setParametres(choixDeLAdresse(reglage.avec(choix)))
          }
        />

        {client.isError && (
          <Alert variant="refus">
            <p>Le client demandé n'a pas pu être lu. {client.error.message}</p>
          </Alert>
        )}
        {article.isError && (
          <Alert variant="refus">
            <p>L'article demandé n'a pas pu être lu. {article.error.message}</p>
          </Alert>
        )}

        <ErreurRapport rapport={rapport} />

        {lignes.length > 0 && (
          <Table
            role="table"
            aria-labelledby="legende-retours"
            aria-busy={enChargement(rapport)}
          >
            <TableCaption>
              <span id="legende-retours">
                {legendeAvecOrdre(
                  `Retours, ${nombreLisible(total ?? 0)} ${
                    total === 1 ? "retour" : "retours"
                  }`,
                  tri,
                )}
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
                {(Object.keys(COLONNES) as (keyof typeof COLONNES)[])
                  .filter(visible)
                  .map((colonne) => (
                    <EnteteTri
                      key={colonne}
                      tri={tri}
                      colonne={colonne}
                      droite={COLONNES[colonne].genre === "nombre"}
                      className={REPLI_ENTETE}
                    />
                  ))}
              </TableRow>
            </TableHeader>
            <TableBody role="rowgroup">
              {lignes.map((ligne) => (
                <LigneDeRetour
                  key={ligne.operation_id}
                  ligne={ligne}
                  visible={visible}
                />
              ))}
            </TableBody>
          </Table>
        )}

        {!sansLecture(rapport) && (
          <Suite
            chargement={
              enChargement(rapport) ? "Chargement des retours…" : null
            }
            vide="Aucun retour pour ces filtres."
            affiches={lignes.length}
            total={total}
            unite={["retour affiché", "retours affichés"]}
            aSuite={rapport.hasNextPage}
            suiteEnCours={rapport.isFetchingNextPage}
            chargerSuite={() => rapport.fetchNextPage()}
          />
        )}
      </div>
    </Page>
  );
}
