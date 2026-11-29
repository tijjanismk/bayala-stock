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
import type { Article } from "@/pages/saisie";

/**
 * La table des lignes d'un geste (E-21, porteur : « fais des collones pour
 * mes formulaire ») : N° | Article | les colonnes du geste | Retirer, puis
 * « Ajouter un article » en dernière ligne, le pied en bas. Sous 640 px de
 * cadre, chaque ligne se replie sur une grille de six colonnes, sans
 * défilement horizontal : rang 1, numéro, article, retirer ; puis chaque
 * colonne du geste sur son rang, avec son petit libellé, sous un filet. Côte
 * à côte, un champ de quantité et un site ne tiennent pas dans 288 px.
 * Les rôles sont écrits : une table repliée en grille garde sa sémantique.
 */

/** Une colonne propre au geste : « Quantité », « Site ». */
export type Colonne = { entete: string; className?: string };

export function TableLignes({
  titre,
  idTitre,
  colonnes,
  prochain,
  ajout,
  pied,
  children,
}: {
  titre: string;
  idTitre: string;
  colonnes: Colonne[];
  /** Le numéro qu'aura la prochaine ligne, affiché devant « Ajouter un article ». */
  prochain: number;
  ajout: ReactNode;
  pied?: ReactNode;
  children: ReactNode;
}) {
  const toutes = colonnes.length + 3;
  return (
    <section aria-labelledby={idTitre} className="min-w-0 space-y-2">
      <h2 id={idTitre} className="text-lg font-bold">
        {titre}
      </h2>
      <Table role="table" aria-label={titre}>
        <TableHeader role="rowgroup" className="@max-[40rem]:sr-only">
          <TableRow role="row" className="hover:bg-transparent">
            <TableHead role="columnheader" className="w-12 text-right">
              N°
            </TableHead>
            <TableHead role="columnheader">Article</TableHead>
            {colonnes.map((colonne) => (
              <TableHead
                key={colonne.entete}
                role="columnheader"
                className={colonne.className}
              >
                {colonne.entete}
              </TableHead>
            ))}
            <TableHead role="columnheader" className="w-16">
              <span className="sr-only">Retirer</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody role="rowgroup">
          {children}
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
        </TableBody>
        {pied && (
          <tfoot role="rowgroup">
            <tr role="row" className="border-t">
              <td role="cell" colSpan={toutes} className="px-3 py-2">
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
  onRetirer,
}: {
  numero: number;
  article: Article;
  colonnes: Colonne[];
  cases: ReactNode[];
  erreur?: string;
  idErreur: string;
  onRetirer: () => void;
}) {
  const toutes = colonnes.length + 3;
  const repere = erreur && "border-l-4 border-l-refus";
  return (
    <>
      <TableRow
        role="row"
        className={cn(
          "hover:bg-transparent @max-[40rem]:grid @max-[40rem]:grid-cols-6",
          erreur && "border-b-0",
        )}
      >
        <TableCell
          role="cell"
          className={cn(
            "w-12 pt-3.5 text-right text-muted-foreground tabular-nums @max-[40rem]:col-span-1 @max-[40rem]:text-left",
            repere,
          )}
        >
          {numero}
        </TableCell>
        <TableCell
          role="cell"
          className="@max-[40rem]:col-span-4 @max-[40rem]:border-l-0!"
        >
          <p className="font-semibold break-words">{article.nom}</p>
          <p className="text-sm text-muted-foreground">{article.code}</p>
        </TableCell>
        {cases.map((contenu, rang) => (
          <TableCell
            key={colonnes[rang]?.entete ?? rang}
            role="cell"
            className={cn(
              colonnes[rang]?.className,
              "@max-[40rem]:col-span-6 @max-[40rem]:w-auto! @max-[40rem]:border-t @max-[40rem]:border-l-0!",
              repere && "@max-[40rem]:border-l-4! @max-[40rem]:border-l-refus",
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
        <TableCell
          role="cell"
          className="w-16 @max-[40rem]:col-start-6 @max-[40rem]:row-start-1 @max-[40rem]:justify-self-end @max-[40rem]:border-l-0!"
        >
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-label={`Retirer ${article.nom}`}
            onClick={onRetirer}
          >
            <Icone nom="fermer" />
          </Button>
        </TableCell>
      </TableRow>
      {erreur && (
        <TableRow role="row" className="hover:bg-transparent @max-[40rem]:grid">
          <TableCell
            role="cell"
            colSpan={toutes}
            className="border-l-4 border-l-refus pt-0 pb-3"
          >
            <MessageDeChamp id={idErreur}>{erreur}</MessageDeChamp>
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
  onChange,
  onSuivante,
}: {
  id: string;
  article: Article;
  valeur: string;
  erreur?: string;
  idErreur: string;
  champ: Ref<HTMLInputElement>;
  onChange: (valeur: string) => void;
  onSuivante: () => void;
}) {
  return (
    <div className="flex items-center gap-2">
      <label htmlFor={id} className="sr-only">
        Quantité de {article.nom}, en {article.unite}
      </label>
      <Input
        ref={champ}
        id={id}
        inputMode="decimal"
        autoComplete="off"
        className="w-28 text-right tabular-nums"
        value={valeur}
        aria-invalid={!!erreur}
        aria-describedby={erreur ? idErreur : undefined}
        onChange={(evenement) => onChange(evenement.target.value)}
        onKeyDown={(evenement) => {
          if (evenement.key !== "Enter") return;
          evenement.preventDefault();
          onSuivante();
        }}
      />
      <span className="text-muted-foreground">{article.unite}</span>
    </div>
  );
}
