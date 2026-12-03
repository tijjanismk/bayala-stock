import { LienDeLigne } from "@/components/LienDeLigne";
import { Card } from "@/components/ui/card";
import { useSuperutilisateur } from "@/pages/commandes/commandes";
import { CAUSES } from "@/pages/commandes/livraison";
import { dateHeureCourte } from "./formats";
import { cheminDeLaFiche, useAnnulations } from "./remplacement";

// Une mention d'état, comme au journal des mouvements : des mots, sans signe (ADR 0021).
const MENTION =
  "rounded-full border border-attention bg-attention-fond px-2 py-0.5 font-semibold text-attention";

/**
 * Les annulations du non-livré d'une commande, chacune avec le lien de sa
 * fiche (E-35) : une annulation n'a pas de mouvement, rien d'autre n'y mène,
 * et c'est sur sa fiche que le superutilisateur la modifie (ADR 0020). La
 * liste n'est lue et montrée qu'à lui, sur une commande figée (elle a une
 * livraison ou une annulation) ; vide, elle ne s'affiche pas.
 */
export function AnnulationsDeLaCommande({
  commande,
}: {
  commande: { id: number; figee_le: string | null };
}) {
  const montree = useSuperutilisateur() && commande.figee_le !== null;
  const annulations = useAnnulations(commande.id, montree);
  if (!montree) return null;
  if (annulations.isError) {
    return <p>Les annulations du non-livré n'ont pas pu être lues.</p>;
  }
  if (!annulations.data?.length) return null;
  return (
    <Card role="region" aria-labelledby="titre-annulations">
      <h2 id="titre-annulations" className="text-lg font-bold">
        Annulations du non-livré
      </h2>
      <ul>
        {annulations.data.map((annulation) => (
          <li
            key={annulation.id}
            className="flex flex-wrap items-center gap-x-3"
          >
            <LienDeLigne to={cheminDeLaFiche(annulation.operation_id)}>
              {annulation.numero}
            </LienDeLigne>
            <span>
              {dateHeureCourte(annulation.date_reelle)},{" "}
              {CAUSES.find((choix) => choix.valeur === annulation.cause)
                ?.texte ?? annulation.cause}
            </span>
            {annulation.remplacee_par_numero && (
              <span className={MENTION}>
                remplacée par {annulation.remplacee_par_numero}
              </span>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
