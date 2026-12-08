import { Link } from "react-router";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
import { ImprimerPdf } from "@/components/ImprimerPdf";
import { useColonnes } from "@/pages/parametres/colonnes";
import {
  appelerApi,
  CLASSES_CHOIX,
  entierPositif,
  lienExcel,
  PAR_PAGE,
} from "@/stock/donnees";
import { dateHeureCourte, nombreLisible } from "@/stock/formats";
import "@/stock/impression.css";
import { Suite } from "@/stock/Suite";
import {
  choixDeLAdresse,
  enChargement,
  FIL_RAPPORTS,
  periodeLisible,
  useChoix,
  sansLecture,
  useRapport,
} from "./commun";
import { ErreurRapport } from "./ErreurRapport";
import { ExportExcel } from "./ExportExcel";
import { ChampJour, FormulaireRapport } from "./Filtres";
import {
  DROIT_AUDIT,
  focaliserAfficher,
  TABLES_AUDIT,
  tableDeLAdresse,
  useFiltresDeLAdresse,
  type TableAudit,
} from "./journal";
import { EnteteTri } from "./ComposantsTri";
import {
  legendeAvecOrdre,
  useReglage,
  type ColonneDe,
  type SpecColonne,
} from "./tri-rapport";

type Colonne = ColonneDe<"rapport_audit">;

// Les colonnes qui se trient (A-20, T700) : le serveur ne trie pas les
// instantanés « avant » et « après » ; ce rapport ne se regroupe pas.
const COLONNES = {
  quand: { libelle: "Quand", genre: "date" },
  table_libelle: { libelle: "Quoi", genre: "texte" },
  action_libelle: { libelle: "Action", genre: "texte" },
  auteur_nom: { libelle: "Par", genre: "texte" },
} as const satisfies Partial<Record<Colonne, SpecColonne>>;

// Liens de ligne : en gras, sans soulignement hors survol et focus (E-21).
const LIEN =
  "inline-flex min-h-11 items-center font-semibold text-foreground no-underline underline-offset-4 hover:underline focus-visible:underline";

/**
 * Journal d'audit (E-10, A-7) : changements de référentiel, de droits et de
 * commandes, récents d'abord. Sans le droit, l'écran ne le demande pas ; le
 * serveur refuse de toute façon (403).
 */
export function JournalAudit() {
  const session = useSession();
  const { visible, masquees } = useColonnes("audit");
  const permis = session?.moi.droits.includes(DROIT_AUDIT) ?? false;
  const filtres = useFiltresDeLAdresse();
  const { auteurId, depuis, jusqua } = filtres;
  const table = tableDeLAdresse(filtres.parametres.get("table"));
  // Un objet n'a de sens que dans sa table.
  const objetId = table ? entierPositif(filtres.parametres.get("objet")) : null;
  const reglage = useReglage<Colonne, never>(COLONNES, {});
  const requete = {
    table,
    objet: objetId ?? undefined,
    auteur: auteurId ?? undefined,
    depuis: depuis || undefined,
    jusqua: jusqua || undefined,
    tri: reglage.tri,
    sens: reglage.sens,
  };

  const rapport = useRapport(
    ["audit", table, objetId, auteurId, depuis, jusqua],
    (page) =>
      appelerApi(() =>
        api.GET("/api/rapports/audit", {
          params: { query: { ...requete, page, par_page: PAR_PAGE } },
        }),
      ),
    permis,
    reglage.cle,
  );

  if (!permis)
    return (
      <Page titre="Journal d'audit" fil={FIL_RAPPORTS}>
        <Alert variant="refus">
          <p>
            Vous n'avez pas le droit de lire le journal d'audit. Demandez-le à
            l'administrateur.
          </p>
        </Alert>
      </Page>
    );

  const lignes = rapport.data?.pages.flatMap((p) => p.elements) ?? [];
  const premiere = rapport.data?.pages[0];
  const total = premiere?.total ?? null;
  const tri = reglage.appliquer(premiere);
  const sousTitre = premiere
    ? [
        periodeLisible(premiere.depuis, premiere.jusqua),
        table ? TABLES_AUDIT[table] : "toutes les tables",
        objetId !== null ? `objet n° ${objetId}` : undefined,
        auteurId !== null
          ? `par ${lignes[0]?.auteur_nom ?? `l'auteur n° ${auteurId}`}`
          : undefined,
      ]
        .filter(Boolean)
        .join(", ")
    : undefined;

  return (
    <Page titre="Journal d'audit" sousTitre={sousTitre} fil={FIL_RAPPORTS}>
      <div className="impression-stock space-y-3">
        {premiere && (
          <div className="flex flex-wrap items-start gap-2">
            <ImprimerPdf
              chemin="/api/rapports/audit"
              requete={requete}
              colonnesMasquees={masquees}
            />
            <ExportExcel href={lienExcel("/api/rapports/audit", requete)} />
          </div>
        )}

        <FiltresAudit
          valeurs={{
            table: table ?? "",
            objet: objetId,
            auteur: auteurId,
            depuis,
            jusqua,
          }}
          onAfficher={(choix) =>
            filtres.setParametres(choixDeLAdresse(reglage.avec(choix)))
          }
        />

        <ErreurRapport rapport={rapport} />

        {lignes.length > 0 && (
          <Table
            aria-labelledby="legende-audit"
            aria-busy={enChargement(rapport)}
          >
            <TableCaption id="legende-audit">
              {legendeAvecOrdre(
                `Journal d'audit, ${nombreLisible(total ?? 0)} ${
                  total === 1 ? "changement" : "changements"
                }`,
                tri,
              )}
            </TableCaption>
            <TableHeader>
              <TableRow>
                <EnteteTri tri={tri} colonne="quand" />
                <EnteteTri tri={tri} colonne="table_libelle" />
                <EnteteTri tri={tri} colonne="action_libelle" />
                {visible("auteur_nom") && (
                  <EnteteTri tri={tri} colonne="auteur_nom" />
                )}
                {visible("avant") && <TableHead>Avant</TableHead>}
                {visible("apres") && <TableHead>Après</TableHead>}
              </TableRow>
            </TableHeader>
            <TableBody>
              {lignes.map((ligne) => (
                <TableRow key={ligne.id}>
                  <TableCell className="whitespace-nowrap">
                    {dateHeureCourte(ligne.quand)}
                  </TableCell>
                  <TableCell>
                    {tableDeLAdresse(ligne.table_suivie) ? (
                      <Link
                        to={avec(filtres.parametres, {
                          table: ligne.table_suivie,
                          objet: String(ligne.objet_id),
                        })}
                        className={LIEN}
                      >
                        {ligne.table_libelle}, n° {ligne.objet_id}
                      </Link>
                    ) : (
                      `${ligne.table_libelle}, n° ${ligne.objet_id}`
                    )}
                    {ligne.compte_nom && (
                      <p className="text-sm break-words">
                        Compte concerné&nbsp;: {ligne.compte_nom}
                      </p>
                    )}
                  </TableCell>
                  <TableCell>{ligne.action_libelle}</TableCell>
                  {visible("auteur_nom") && (
                    <TableCell>
                      {ligne.auteur_id !== null &&
                      ligne.auteur_id !== undefined ? (
                        <Link
                          to={avec(filtres.parametres, {
                            auteur: String(ligne.auteur_id),
                          })}
                          className={LIEN}
                        >
                          {ligne.auteur_nom}
                        </Link>
                      ) : (
                        ligne.auteur_nom || "Hors de l'application"
                      )}
                    </TableCell>
                  )}
                  {visible("avant") && (
                    <TableCell className="min-w-48">
                      <Instantane valeurs={ligne.avant_lisible} />
                    </TableCell>
                  )}
                  {visible("apres") && (
                    <TableCell className="min-w-48">
                      <Instantane valeurs={ligne.apres_lisible} />
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        {!sansLecture(rapport) && (
          <Suite
            chargement={enChargement(rapport) ? "Chargement du journal…" : null}
            vide="Aucun changement pour ces filtres."
            affiches={lignes.length}
            total={total}
            unite={["changement affiché", "changements affichés"]}
            aSuite={rapport.hasNextPage}
            suiteEnCours={rapport.isFetchingNextPage}
            chargerSuite={() => rapport.fetchNextPage()}
          />
        )}
      </div>
    </Page>
  );
}

/** L'adresse actuelle (période, table, auteur…) avec ces filtres changés. */
function avec(parametres: URLSearchParams, changes: Record<string, string>) {
  const suite = new URLSearchParams(parametres);
  for (const [nom, valeur] of Object.entries(changes)) suite.set(nom, valeur);
  return `?${suite}`;
}

/** Une valeur d'un instantané, écrite telle que le serveur la rend. */
function valeurLisible(valeur: unknown): string {
  if (valeur === null || valeur === undefined || valeur === "") return "vide";
  if (valeur === true) return "oui";
  if (valeur === false) return "non";
  if (typeof valeur === "object") return JSON.stringify(valeur);
  return String(valeur);
}

/** L'avant ou l'après d'un changement : chaque champ et sa valeur. */
function Instantane({
  valeurs,
}: {
  valeurs: Record<string, unknown> | null | undefined;
}) {
  if (!valeurs) return <span className="text-muted-foreground">rien</span>;
  return (
    <dl className="space-y-0.5 text-sm">
      {Object.entries(valeurs).map(([nom, valeur]) => (
        <div key={nom}>
          <dt className="inline font-semibold">{nom} : </dt>
          <dd className="inline break-words">{valeurLisible(valeur)}</dd>
        </div>
      ))}
    </dl>
  );
}

type ValeursAudit = {
  table: TableAudit | "";
  objet: number | null;
  auteur: number | null;
  depuis: string;
  jusqua: string;
};

function FiltresAudit({
  valeurs,
  onAfficher,
}: {
  valeurs: ValeursAudit;
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  return (
    <FormulaireRapport
      onAfficher={() =>
        onAfficher({
          table: choix.table,
          objet: choix.table ? (choix.objet ?? undefined) : undefined,
          auteur: choix.auteur ?? undefined,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
        })
      }
    >
      <div className="space-y-1">
        <Label htmlFor="audit-table">Table</Label>
        <select
          id="audit-table"
          className={CLASSES_CHOIX}
          value={choix.table}
          onChange={(e) =>
            changer({ table: e.target.value as TableAudit | "", objet: null })
          }
        >
          <option value="">Toutes les tables</option>
          {Object.entries(TABLES_AUDIT).map(([code, libelle]) => (
            <option key={code} value={code}>
              {libelle}
            </option>
          ))}
        </select>
      </div>
      <ChampJour
        id="audit-depuis"
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="audit-jusqua"
        libelle="Au"
        valeur={choix.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
      {choix.objet !== null && (
        <FiltreRetenu
          libelle="Objet"
          texte={`n° ${choix.objet}`}
          retirer="Tous les objets"
          onRetirer={() => changer({ objet: null })}
        />
      )}
      {choix.auteur !== null && (
        <FiltreRetenu
          libelle="Auteur"
          texte={`n° ${choix.auteur}`}
          retirer="Tout le monde"
          onRetirer={() => changer({ auteur: null })}
        />
      )}
    </FormulaireRapport>
  );
}

function FiltreRetenu({
  libelle,
  texte,
  retirer,
  onRetirer,
}: {
  libelle: string;
  texte: string;
  retirer: string;
  onRetirer: () => void;
}) {
  return (
    <div className="space-y-1">
      <p className="text-sm font-medium">{libelle}</p>
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-semibold">{texte}</p>
        <Button
          type="button"
          variant="outline"
          onClick={(e) => {
            focaliserAfficher(e.currentTarget);
            onRetirer();
          }}
        >
          {retirer}
        </Button>
      </div>
    </div>
  );
}
