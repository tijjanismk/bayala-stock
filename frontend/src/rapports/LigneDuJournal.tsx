// Une ligne du journal des mouvements peaufiné (E-32, A-26, A-27). Aucune
// règle : chaque mot vient de la réponse du serveur ; l'écran ne juge ni ne
// calcule (ni signe, ni somme, ni « après coup »).

import { Fragment, type ReactNode } from "react";
import type { components } from "@/api/schema";
import { LienDeLigne } from "@/components/LienDeLigne";
import { TableCell, TableRow } from "@/components/ui/table";
import {
  dateHeureCourte,
  mouvementLisible,
  quantiteLisible,
} from "@/stock/formats";

export type LigneJournal = components["schemas"]["LigneJournal"];

// Une mention d'état : des mots, que le cadre coloré et le gras redoublent,
// sans signe dessiné (ADR 0021). La liste des retours la reprend (E-34).
export const MENTION =
  "rounded-full border border-attention bg-attention-fond px-2 py-0.5 font-semibold text-attention";

/** Une quantité du serveur, ou rien quand il n'en rend pas (ligne en transit, T891). */
function quantiteOuVide(valeur: string | null | undefined): string {
  return valeur == null ? "" : quantiteLisible(valeur);
}

/**
 * Le document d'origine d'un mouvement : la commande et son client, ou le
 * déplacement « de A vers B », avec le lien du document. Vide quand le
 * serveur ne le rend pas (hors du périmètre, T892).
 */
function Origine({ ligne }: { ligne: LigneJournal }): ReactNode {
  if (ligne.commande_id != null && ligne.commande_numero)
    return (
      <li>
        Commande{" "}
        <LienDeLigne to={`/commandes/${ligne.commande_id}`}>
          {ligne.commande_numero}
        </LienDeLigne>
        {ligne.client_nom && `, ${ligne.client_nom}`}
      </li>
    );
  const trajet =
    ligne.origine_nom && ligne.destination_nom
      ? `de ${ligne.origine_nom} vers ${ligne.destination_nom}`
      : "";
  if (ligne.deplacement_id != null && ligne.deplacement_numero)
    return (
      <li>
        Déplacement{" "}
        <LienDeLigne to={`/deplacements/${ligne.deplacement_id}`}>
          {ligne.deplacement_numero}
        </LienDeLigne>
        {trajet && `, ${trajet}`}
      </li>
    );
  // Un envoi d'avant l'ADR 0024 : un trajet, sans déplacement à ouvrir.
  if (trajet) return <li>Marchandise déplacée {trajet}</li>;
  return null;
}

/**
 * Sous le geste : le document d'origine, l'original qu'une contre-passation
 * défait, l'état d'un document remplacé ou contre-passé et son remplaçant
 * (ADR 0020), le motif, la date de saisie et « saisi après coup ».
 */
function DetailDuGeste({ ligne }: { ligne: LigneJournal }) {
  return (
    <>
      <LienDeLigne to={`/operations/${ligne.operation_id}`}>
        {ligne.nature_libelle} {ligne.numero}
      </LienDeLigne>
      <ul className="space-y-1 text-sm">
        {ligne.reference && <li>Référence : {ligne.reference}</li>}
        <Origine ligne={ligne} />
        {ligne.annule_operation_id != null && ligne.annule_numero && (
          <li>
            Annule{" "}
            <LienDeLigne to={`/operations/${ligne.annule_operation_id}`}>
              {ligne.annule_numero}
            </LienDeLigne>
          </li>
        )}
        {ligne.document_etat && (
          <li>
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
          </li>
        )}
        {ligne.motif && <li>Motif : {ligne.motif}</li>}
        <li>
          Saisi le {dateHeureCourte(ligne.date_saisie)}
          {ligne.saisi_apres_coup && (
            <>
              {" "}
              <span className={MENTION}>Saisi après coup</span>
            </>
          )}
        </li>
        {ligne.en_transit && (
          <li>Ne change pas le stock : {mouvementLisible(ligne.quantite)}</li>
        )}
      </ul>
    </>
  );
}

/**
 * La ligne du journal : le geste et son détail, la date du geste, le site,
 * l'article, l'entrée et la sortie telles que le serveur les rend (la sortie
 * avec son signe, T891, T915), le stock après si le serveur le rend, l'auteur.
 */
function cellulesDuJournal(ligne: LigneJournal) {
  return {
    nature_libelle: (
      <TableCell className="min-w-64">
        <DetailDuGeste ligne={ligne} />
      </TableCell>
    ),
    date_reelle: (
      <TableCell className="whitespace-nowrap">
        {dateHeureCourte(ligne.date_reelle)}
      </TableCell>
    ),
    site_nom: <TableCell>{ligne.site_nom}</TableCell>,
    article_nom: (
      <TableCell className="min-w-44">
        {ligne.article_nom}
        <span className="block text-sm text-muted-foreground">
          {ligne.article_code}
        </span>
      </TableCell>
    ),
    entree: (
      <TableCell className="text-right whitespace-nowrap tabular-nums">
        {quantiteOuVide(ligne.entree)}
      </TableCell>
    ),
    sortie: (
      <TableCell className="text-right whitespace-nowrap tabular-nums">
        {quantiteOuVide(ligne.sortie)}
      </TableCell>
    ),
    stock_apres: (
      <TableCell className="text-right font-semibold whitespace-nowrap tabular-nums">
        {quantiteOuVide(ligne.stock_apres)}
      </TableCell>
    ),
    auteur: <TableCell>{ligne.auteur}</TableCell>,
  };
}

export function LigneDuJournal({
  ligne,
  colonnes,
}: {
  ligne: LigneJournal;
  colonnes: readonly (keyof ReturnType<typeof cellulesDuJournal>)[];
}) {
  const cellules = cellulesDuJournal(ligne);
  return (
    <TableRow>
      {colonnes.map((colonne) => (
        <Fragment key={colonne}>{cellules[colonne]}</Fragment>
      ))}
    </TableRow>
  );
}
