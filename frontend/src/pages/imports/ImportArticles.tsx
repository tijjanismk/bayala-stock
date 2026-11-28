import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { ExportExcel } from "@/rapports/ExportExcel";
import { MESSAGE_RESEAU } from "@/stock/donnees";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Articles", chemin: "/articles" },
];
const MONTRES = 50; // lignes montrées par tableau ; le reste est compté

type Apercu = components["schemas"]["ApercuArticles"];
type Resultat = components["schemas"]["ResultatImportArticles"];
type ErreurImport = components["schemas"]["ErreurImport"];
type Refus = { detail: string; lignes: ErreurImport[] };

const MOMENT = new Intl.DateTimeFormat("fr-FR", {
  timeZone: "Africa/Bamako",
  dateStyle: "short",
  timeStyle: "short",
});

function pluriel(nombre: number, un: string, plusieurs: string) {
  return `${nombre} ${nombre > 1 ? plusieurs : un}`;
}

/** Le refus du serveur : son message, et ses lignes quand il en donne. */
function lireRefus(corps: unknown, statut: number): Refus {
  const erreur = corps as { detail?: unknown; lignes?: unknown } | undefined;
  if (typeof erreur?.detail !== "string") {
    return {
      detail: `Le serveur a répondu par une erreur (${statut}). Recommencez ; si cela continue, prévenez l'administrateur.`,
      lignes: [],
    };
  }
  const lignes = Array.isArray(erreur.lignes)
    ? (erreur.lignes as ErreurImport[])
    : [];
  return { detail: erreur.detail, lignes };
}

function envoiDu(fichier: File) {
  return {
    body: { fichier: "" },
    bodySerializer: () => {
      const donnees = new FormData();
      donnees.append("fichier", fichier);
      return donnees;
    },
  };
}

/**
 * Import des articles (I-1) : choisir un `.xlsx`, voir l'aperçu (rien n'est
 * écrit), puis importer. Le serveur seul juge : l'écran montre ses erreurs,
 * ligne et colonne du fichier, et renvoie le même fichier à la validation.
 */
export function ImportArticles() {
  const champ = useRef<HTMLInputElement>(null);
  const [fichier, setFichier] = useState<File | null>(null);
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const [refus, setRefus] = useState<Refus | null>(null);
  const [enCours, setEnCours] = useState<"apercu" | "import" | null>(null);

  async function appeler<T>(
    etape: "apercu" | "import",
    appel: () => Promise<{ data?: T; error?: unknown; response: Response }>,
  ): Promise<T | null> {
    setEnCours(etape);
    setRefus(null);
    try {
      const { data, error, response } = await appel();
      if (data !== undefined) return data;
      setRefus(lireRefus(error, response.status));
    } catch {
      setRefus({ detail: MESSAGE_RESEAU, lignes: [] });
    } finally {
      setEnCours(null);
    }
    return null;
  }

  async function voirApercu(evenement: FormEvent) {
    evenement.preventDefault();
    setResultat(null);
    setApercu(null);
    if (!fichier) {
      setRefus({ detail: "Choisissez d'abord un fichier.", lignes: [] });
      champ.current?.focus();
      return;
    }
    setApercu(
      await appeler("apercu", () =>
        api.POST("/api/imports/articles/apercu", envoiDu(fichier)),
      ),
    );
  }

  async function importer() {
    if (!fichier) return;
    const fait = await appeler("import", () =>
      api.POST("/api/imports/articles", envoiDu(fichier)),
    );
    if (!fait) return;
    setResultat(fait);
    setApercu(null);
    setFichier(null);
    if (champ.current) champ.current.value = "";
  }

  const importable =
    !!apercu &&
    apercu.erreurs.length === 0 &&
    apercu.deja_importe_le === null &&
    apercu.a_creer.length > 0;

  return (
    <Page
      titre="Import des articles"
      fil={FIL}
      sousTitre="Créer les articles d'un fichier Excel ; les codes déjà connus sont ignorés."
    >
      <div className="space-y-5">
        {resultat && (
          <Alert variant="succes">
            <AlertTitle>Import terminé</AlertTitle>
            <AlertDescription>
              {pluriel(resultat.crees, "article créé", "articles créés")}
              {resultat.deja_connus > 0 &&
                `, ${pluriel(resultat.deja_connus, "code déjà connu ignoré", "codes déjà connus ignorés")}`}
              .{" "}
              {!resultat.fichier_conserve &&
                "Le fichier n'a pas pu être gardé sur le serveur : prévenez l'administrateur. "}
              <Link to="/articles" className="text-bleu underline">
                Voir les articles
              </Link>
            </AlertDescription>
          </Alert>
        )}

        <Card>
          <form
            onSubmit={voirApercu}
            noValidate
            aria-label="Choix du fichier"
            className="space-y-4"
          >
            <h2 className="text-lg font-bold">1. Le fichier</h2>
            <p className="text-muted-foreground">
              Une ligne par article, colonnes « code », « nom » et « unité »
              (facultative, « pièce » si vide). Partez du gabarit.
            </p>
            <ExportExcel
              href="/api/imports/articles/gabarit.xlsx"
              libelle="Télécharger le gabarit"
              echec="Le gabarit n'a pas pu être téléchargé."
            />
            <div className="space-y-1.5">
              <Label htmlFor="fichier">Fichier Excel (.xlsx)</Label>
              <input
                id="fichier"
                ref={champ}
                type="file"
                accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className="block min-h-11 w-full max-w-full text-base file:mr-3 file:min-h-11 file:rounded-md file:border file:border-input file:bg-card file:px-4 file:font-semibold"
                onChange={(evenement) => {
                  setFichier(evenement.target.files?.[0] ?? null);
                  setApercu(null);
                  setRefus(null);
                }}
              />
            </div>
            <Button type="submit" disabled={enCours !== null}>
              {enCours === "apercu" ? "Lecture du fichier…" : "Voir l'aperçu"}
            </Button>
          </form>
        </Card>

        {refus && <RefusImport refus={refus} />}

        {apercu && (
          <Card className="space-y-4">
            <h2 className="text-lg font-bold">2. L'aperçu</h2>
            <p>
              <span className="font-semibold">{apercu.nom_fichier}</span> :{" "}
              {pluriel(
                apercu.a_creer.length,
                "article à créer",
                "articles à créer",
              )}
              ,{" "}
              {pluriel(
                apercu.deja_connus.length,
                "code déjà connu",
                "codes déjà connus",
              )}
              , {pluriel(apercu.erreurs.length, "erreur", "erreurs")}. Rien
              n'est encore écrit.
            </p>
            {apercu.deja_importe_le && (
              <Alert variant="refus">
                <AlertTitle>Fichier déjà importé</AlertTitle>
                <AlertDescription>
                  Ce fichier a déjà été importé le{" "}
                  {MOMENT.format(new Date(apercu.deja_importe_le))} : il ne sera
                  pas importé une seconde fois.
                </AlertDescription>
              </Alert>
            )}
            {apercu.colonnes_ignorees.length > 0 && (
              <Alert variant="attention">
                <AlertDescription>
                  Colonnes ignorées : {apercu.colonnes_ignorees.join(", ")}.
                </AlertDescription>
              </Alert>
            )}
            {apercu.erreurs.length > 0 && (
              <>
                <Alert variant="refus">
                  <AlertTitle>Le fichier contient des erreurs</AlertTitle>
                  <AlertDescription>
                    Corrigez-les dans Excel, puis recommencez : rien ne sera
                    importé tant qu'il en reste une.
                  </AlertDescription>
                </Alert>
                <TableErreurs lignes={apercu.erreurs} />
              </>
            )}
            {apercu.a_creer.length > 0 && (
              <Tableau
                titre="Articles à créer"
                entetes={["Ligne", "Code", "Nom", "Unité"]}
                lignes={apercu.a_creer.map((a) => [
                  a.ligne,
                  a.code,
                  a.nom,
                  a.unite,
                ])}
              />
            )}
            {apercu.deja_connus.length > 0 && (
              <Tableau
                titre="Codes déjà connus, ignorés"
                entetes={["Ligne", "Code"]}
                lignes={apercu.deja_connus.map((c) => [c.ligne, c.code])}
              />
            )}
            {importable && (
              <Button
                type="button"
                disabled={enCours !== null}
                onClick={importer}
              >
                {enCours === "import"
                  ? "Import en cours…"
                  : `Importer ${pluriel(apercu.a_creer.length, "article", "articles")}`}
              </Button>
            )}
          </Card>
        )}
      </div>
    </Page>
  );
}

function RefusImport({ refus }: { refus: Refus }) {
  return (
    <div className="space-y-3">
      <Alert variant="refus">
        <AlertTitle>Import refusé</AlertTitle>
        <AlertDescription>{refus.detail}</AlertDescription>
      </Alert>
      {refus.lignes.length > 0 && <TableErreurs lignes={refus.lignes} />}
    </div>
  );
}

function TableErreurs({ lignes }: { lignes: ErreurImport[] }) {
  return (
    <Tableau
      titre="Erreurs"
      entetes={["Ligne", "Colonne", "Erreur"]}
      lignes={lignes.map((e) => [e.ligne, e.colonne || e.champ, e.message])}
    />
  );
}

function Tableau({
  titre,
  entetes,
  lignes,
}: {
  titre: string;
  entetes: string[];
  lignes: (string | number)[][];
}) {
  const reste = lignes.length - MONTRES;
  return (
    <section aria-label={titre} className="space-y-2">
      <h3 className="font-semibold">{titre}</h3>
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              {entetes.map((entete) => (
                <TableHead key={entete}>{entete}</TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {lignes.slice(0, MONTRES).map((ligne, rang) => (
              <TableRow key={rang}>
                {ligne.map((valeur, colonne) => (
                  <TableCell key={colonne}>{valeur}</TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {reste > 0 && (
        <p className="text-sm text-muted-foreground">
          Et {pluriel(reste, "autre ligne", "autres lignes")}.
        </p>
      )}
    </section>
  );
}
