import { useEffect, useRef, type ReactNode } from "react";
import type { components } from "@/api/schema";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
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
import { pluriel, type Refus } from "./commun";

// Pièces des écrans d'import (I-1, I-3, refaites en E-22 d'après
// `formulaires/import.html`) : trois étapes numérotées, le choix du fichier
// par un vrai bouton, les tables de l'aperçu et le refus du serveur.

type ErreurImport = components["schemas"]["ErreurImport"];

const MONTRES = 50; // lignes montrées par tableau ; le reste est compté
const MOMENT = new Intl.DateTimeFormat("fr-FR", {
  timeZone: "Africa/Bamako",
  dateStyle: "short",
  timeStyle: "short",
});

/**
 * Ce qui suit un clic sur « Importer » (E-22) : le bouton est dans la barre,
 * en bas ; le résultat ou le refus s'affiche plus haut. Le focus y va dès
 * qu'il paraît, pour qu'on le lise sans le chercher.
 */
export function Focalise({
  actif = true,
  className,
  children,
}: {
  actif?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const zone = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (actif) zone.current?.focus();
  }, [actif]);
  return (
    <div ref={zone} tabIndex={-1} className={className}>
      {children}
    </div>
  );
}

/** Une étape numérotée : son titre, une phrase, son contenu. */
export function Etape({
  numero,
  titre,
  phrase,
  className,
  children,
}: {
  numero: number;
  titre: string;
  phrase?: ReactNode;
  className?: string;
  children?: ReactNode;
}) {
  const id = `etape-${numero}`;
  return (
    <Card className={className}>
      <section aria-labelledby={id} className="min-w-0 space-y-4">
        <h2 id={id} className="text-lg font-bold">
          {numero}. {titre}
        </h2>
        {phrase && <p className="text-muted-foreground">{phrase}</p>}
        {children}
      </section>
    </Card>
  );
}

/**
 * Le choix du fichier (E-22) : le libellé a l'allure d'un bouton et ouvre le
 * sélecteur du système ; le champ natif, masqué, garde le focus et le
 * clavier (Entrée ou Espace), et son focus se voit sur le bouton. Le nom
 * choisi s'écrit sur sa propre ligne. Le champ est vidé à chaque ouverture :
 * le même fichier, corrigé dans Excel, se choisit de nouveau.
 */
export function ChoixDuFichier({
  nom,
  desactive = false,
  onChoisir,
}: {
  nom: string | null;
  desactive?: boolean;
  onChoisir: (fichier: File) => void;
}) {
  return (
    <div className="space-y-2">
      <label
        className={cn(
          buttonVariants({ variant: "outline" }),
          "cursor-pointer has-[:focus-visible]:outline-[3px] has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ring max-sm:w-full",
          desactive && "pointer-events-none text-muted-foreground",
        )}
      >
        Choisir le fichier Excel
        <input
          id="fichier"
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          className="sr-only"
          disabled={desactive}
          aria-describedby="fichier-nom"
          onClick={(evenement) => {
            evenement.currentTarget.value = "";
          }}
          onChange={(evenement) => {
            const choisi = evenement.target.files?.[0];
            if (choisi) onChoisir(choisi);
          }}
        />
      </label>
      <p id="fichier-nom" className="break-all">
        {nom ? (
          <>
            Fichier choisi : <span className="font-semibold">{nom}</span>
          </>
        ) : (
          "Aucun fichier choisi."
        )}
      </p>
    </div>
  );
}

/**
 * Ce que l'aperçu signale avant ses lignes : fichier déjà importé, colonnes
 * ignorées, erreurs, toutes montrées avec leur ligne (I-1).
 */
export function AlertesApercu({
  dejaImporteLe = null,
  colonnesIgnorees,
  erreurs,
}: {
  dejaImporteLe?: string | null;
  colonnesIgnorees: string[];
  erreurs: ErreurImport[];
}) {
  return (
    <>
      {dejaImporteLe && (
        <Alert variant="refus">
          <AlertTitle>Fichier déjà importé</AlertTitle>
          <AlertDescription>
            Ce fichier a déjà été importé le{" "}
            {MOMENT.format(new Date(dejaImporteLe))} : il ne sera pas importé
            une seconde fois.
          </AlertDescription>
        </Alert>
      )}
      {colonnesIgnorees.length > 0 && (
        <Alert variant="attention">
          <AlertDescription>
            Colonnes ignorées, rien n'en sera gardé :{" "}
            {colonnesIgnorees.join(", ")}.
          </AlertDescription>
        </Alert>
      )}
      {erreurs.length > 0 && (
        <>
          <Alert variant="refus">
            <AlertTitle>Le fichier contient des erreurs</AlertTitle>
            <AlertDescription>
              Corrigez-les dans Excel, puis choisissez le fichier de nouveau :
              rien ne sera importé tant qu'il en reste une.
            </AlertDescription>
          </Alert>
          <TableErreurs lignes={erreurs} />
        </>
      )}
    </>
  );
}

export function RefusImport({ refus }: { refus: Refus }) {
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

/** Toutes les erreurs, chacune avec sa ligne (I-1) : jamais coupées. */
export function TableErreurs({ lignes }: { lignes: ErreurImport[] }) {
  return (
    <Tableau
      tout
      titre="Erreurs"
      entetes={["Ligne", "Colonne", "Erreur"]}
      lignes={lignes.map((e) => [e.ligne, e.colonne || e.champ, e.message])}
    />
  );
}

export function Tableau({
  titre,
  entetes,
  lignes,
  tout = false,
}: {
  titre: string;
  entetes: string[];
  lignes: (string | number)[][];
  /** Montrer toutes les lignes, sans en couper au-delà de 50. */
  tout?: boolean;
}) {
  const montrees = tout ? lignes.length : MONTRES;
  const reste = lignes.length - montrees;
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
            {lignes.slice(0, montrees).map((ligne, rang) => (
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
