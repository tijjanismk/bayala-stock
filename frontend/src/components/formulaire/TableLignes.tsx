import type { ReactNode, Ref } from "react";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { Icone } from "@/components/Icone";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

/**
 * La table des lignes d'un geste (E-21, porteur : « fais des collones pour
 * mes formulaire ») : N° | Article | les colonnes du geste | Retirer, puis
 * « Ajouter un article » en dernière ligne, le pied en bas. Sous 640 px de
 * cadre, chaque ligne se replie sur une grille de six colonnes, sans
 * défilement horizontal : rang 1, numéro, article, retirer ; puis chaque
 * colonne du geste sur son rang, avec son petit libellé, sous un filet. Côte
 * à côte, un champ de quantité et un site ne tiennent pas dans 288 px.
 * Les rôles sont écrits : une table repliée en grille garde sa sémantique.
 * Sans `ajout`, pas de dernière ligne « Ajouter un article » ; sans `retirable`
 * non plus, les lignes sont fixes (réception, retour, livraison, E-23), sans
 * « Retirer ». La commande (E-17) met sa recherche au-dessus, dans `avant`.
 */

/** Une colonne propre au geste : « Quantité », « Site ». */
export type Colonne = {
  entete: string;
  className?: string;
  /**
   * La case repliée (sous 640 px) : par défaut un rang entier, sous un filet.
   * Une table de lecture (E-23) met trois chiffres sur un même rang.
   */
  repli?: string;
};

/** Ce que la table sait d'un article : son nom et son code. */
export type NomDeLigne = { nom: string; code: string };

/**
 * Lignes serrées (E-38, porteur : « on diminue les marges et la taille des
 * inputs ») : moins de marge dans les cases ; champs et boutons de 36 px à la
 * souris, toujours 44 px au doigt (2.5.5).
 */
const CASE_SERREE = "px-2 py-1 align-middle";
export const CHAMP_SERRE = "pointer-fine:min-h-9 pointer-fine:py-1";

const REPLI_PAR_DEFAUT =
  "@max-[40rem]:col-span-6 @max-[40rem]:w-auto! @max-[40rem]:border-t @max-[40rem]:border-l-0!";

export function TableLignes({
  titre,
  idTitre,
  colonnes,
  prochain,
  ajout,
  pied,
  retirable = ajout !== undefined,
  avant,
  children,
}: {
  titre: string;
  idTitre: string;
  colonnes: Colonne[];
  /** Le numéro qu'aura la prochaine ligne, affiché devant « Ajouter un article ». */
  prochain?: number;
  ajout?: ReactNode;
  pied?: ReactNode;
  /**
   * Les lignes ont « Retirer » : par défaut avec `ajout` ; vrai sans lui quand
   * la recherche est au-dessus de la table (la commande, E-17).
   */
  retirable?: boolean;
  /** Ce qui vient entre le titre et la table : la recherche de la commande (T776). */
  avant?: ReactNode;
  children: ReactNode;
}) {
  const toutes = colonnes.length + (retirable ? 3 : 2);
  return (
    <section aria-labelledby={idTitre} className="min-w-0 space-y-2">
      <h2 id={idTitre} className="text-lg font-bold">
        {titre}
      </h2>
      {avant}
      <Table role="table" aria-label={titre}>
        <TableHeader role="rowgroup" className="@max-[40rem]:sr-only">
          <TableRow role="row" className="hover:bg-transparent">
            <TableHead role="columnheader" className="w-12 text-right">
              N°
            </TableHead>
            <TableHead role="columnheader" className="min-w-44">
              Article
            </TableHead>
            {colonnes.map((colonne) => (
              <TableHead
                key={colonne.entete}
                role="columnheader"
                className={colonne.className}
              >
                {colonne.entete}
              </TableHead>
            ))}
            {retirable && (
              <TableHead role="columnheader" className="w-16">
                <span className="sr-only">Retirer</span>
              </TableHead>
            )}
          </TableRow>
        </TableHeader>
        <TableBody role="rowgroup">
          {children}
          {ajout !== undefined && (
            <TableRow
              role="row"
              className="bg-fond hover:bg-fond @max-[40rem]:grid @max-[40rem]:grid-cols-6"
            >
              <TableCell
                role="cell"
                className="w-12 pt-11 text-right text-muted-foreground tabular-nums @max-[40rem]:col-span-1 @max-[40rem]:text-left"
              >
                {prochain}
              </TableCell>
              <TableCell
                role="cell"
                colSpan={toutes - 1}
                className="@max-[40rem]:col-span-5 @max-[40rem]:border-l-0!"
              >
                {ajout}
              </TableCell>
            </TableRow>
          )}
        </TableBody>
        {pied && (
          <tfoot role="rowgroup">
            <tr role="row" className="border-t">
              <td role="cell" colSpan={toutes} className="px-3 py-1.5">
                {pied}
              </td>
            </tr>
          </tfoot>
        )}
      </Table>
    </section>
  );
}

/**
 * Une ligne de la table : son numéro, l'article (nom en gras, code dessous),
 * les cases du geste dans l'ordre des colonnes, le bouton « Retirer ». Le
 * refus du serveur s'affiche sur un rang à lui, sous la ligne, bord gauche
 * couleur refus ; `idErreur` le relie au champ de la ligne.
 */
export function LigneTable({
  numero,
  article,
  colonnes,
  cases,
  erreur,
  idErreur,
  messages,
  onRetirer,
  precision,
  serree = false,
}: {
  numero: number;
  article: NomDeLigne;
  colonnes: Colonne[];
  cases: ReactNode[];
  erreur?: string;
  idErreur: string;
  /**
   * Plusieurs refus pour une ligne (un par site d'une livraison, E-23), chacun
   * relié à son champ ; remplace `erreur`.
   */
  messages?: { id: string; texte: string }[];
  /** Absent d'une table à lignes fixes : pas de bouton « Retirer ». */
  onRetirer?: () => void;
  /** Ce qui distingue deux lignes d'un même article : « ligne 2 » (T774). */
  precision?: string;
  /** Lignes serrées : la commande (E-38). */
  serree?: boolean;
}) {
  const marge = serree && CASE_SERREE;
  const toutes = colonnes.length + (onRetirer ? 3 : 2);
  const refus = messages ?? (erreur ? [{ id: idErreur, texte: erreur }] : []);
  const enErreur = refus.length > 0;
  const repere = enErreur && "border-l-4 border-l-refus";
  return (
    <>
      <TableRow
        role="row"
        className={cn(
          "hover:bg-transparent @max-[40rem]:grid @max-[40rem]:grid-cols-6",
          enErreur && "border-b-0",
        )}
      >
        <TableCell
          role="cell"
          className={cn(
            "w-12 pt-3.5 text-right text-muted-foreground tabular-nums @max-[40rem]:col-span-1 @max-[40rem]:text-left",
            marge,
            repere,
          )}
        >
          {numero}
        </TableCell>
        <TableCell
          role="cell"
          className={cn(
            "min-w-44 @max-[40rem]:border-l-0!",
            marge,
            onRetirer ? "@max-[40rem]:col-span-4" : "@max-[40rem]:col-span-5",
          )}
        >
          <p className="font-semibold break-words">{article.nom}</p>
          <p className="text-sm text-muted-foreground">{article.code}</p>
        </TableCell>
        {cases.map((contenu, rang) => (
          <TableCell
            key={colonnes[rang]?.entete ?? rang}
            role="cell"
            className={cn(
              marge,
              colonnes[rang]?.className,
              colonnes[rang]?.repli ?? REPLI_PAR_DEFAUT,
              repere &&
                !colonnes[rang]?.repli &&
                "@max-[40rem]:border-l-4! @max-[40rem]:border-l-refus",
            )}
          >
            <span
              aria-hidden="true"
              className="mb-1 block text-sm font-semibold text-muted-foreground @min-[40rem]:hidden"
            >
              {colonnes[rang]?.entete}
            </span>
            {contenu}
          </TableCell>
        ))}
        {onRetirer && (
          <TableCell
            role="cell"
            className={cn(
              "w-16 @max-[40rem]:col-start-6 @max-[40rem]:row-start-1 @max-[40rem]:justify-self-end @max-[40rem]:border-l-0!",
              marge,
            )}
          >
            <Button
              type="button"
              variant="outline"
              size="icon"
              className={serree ? "pointer-fine:size-9" : undefined}
              aria-label={`Retirer ${article.nom}${precision ? `, ${precision}` : ""}`}
              onClick={onRetirer}
            >
              <Icone nom="fermer" />
            </Button>
          </TableCell>
        )}
      </TableRow>
      {enErreur && (
        <TableRow role="row" className="hover:bg-transparent @max-[40rem]:grid">
          <TableCell
            role="cell"
            colSpan={toutes}
            className="space-y-1 border-l-4 border-l-refus pt-0 pb-3"
          >
            {refus.map((message) => (
              <MessageDeChamp key={message.id} id={message.id}>
                {message.texte}
              </MessageDeChamp>
            ))}
          </TableCell>
        </TableRow>
      )}
    </>
  );
}

/**
 * La quantité d'une ligne : champ aligné à droite, unité après. Entrée ramène
 * à la recherche ; elle ne valide jamais le formulaire.
 */
export function CaseQuantite({
  id,
  article,
  valeur,
  erreur,
  idErreur,
  champ,
  libelle,
  onChange,
  onSuivante,
  serree = false,
}: {
  id: string;
  article: { nom: string; unite: string };
  valeur: string;
  erreur?: string;
  idErreur: string;
  champ?: Ref<HTMLInputElement>;
  /** Le nom du champ pour un lecteur d'écran ; par défaut « Quantité de … ». */
  libelle?: string;
  onChange: (valeur: string) => void;
  /** Absent : Entrée ne fait rien (le formulaire ne se valide jamais ainsi). */
  onSuivante?: () => void;
  /** Champ de 36 px à la souris : la commande (E-38). */
  serree?: boolean;
}) {
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="sr-only">
        {libelle ?? `Quantité de ${article.nom}, en ${article.unite}`}
      </label>
      <Input
        ref={champ}
        id={id}
        inputMode="decimal"
        autoComplete="off"
        className={cn("w-28 text-right tabular-nums", serree && CHAMP_SERRE)}
        value={valeur}
        aria-invalid={!!erreur}
        aria-describedby={erreur ? idErreur : undefined}
        onChange={(evenement) => onChange(evenement.target.value)}
        onKeyDown={(evenement) => {
          if (evenement.key !== "Enter") return;
          evenement.preventDefault();
          onSuivante?.();
        }}
      />
      <span className="text-muted-foreground">{article.unite}</span>
    </div>
  );
}
