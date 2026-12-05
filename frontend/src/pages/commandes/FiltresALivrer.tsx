// Les filtres de « Livrer » (E-39). Aucune règle : chaque choix part au serveur
// avec « Chercher », qui seul le juge ; son refus d'un filtre (422 qui nomme le
// champ) s'écrit sous ce filtre.

import { useId, useState, type FormEvent } from "react";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { AIDE_REFERENCE } from "@/pages/commandes/commandes";
import {
  aUnFiltre,
  SANS_FILTRE,
  type FiltresDeLivraison,
} from "@/pages/commandes/liste-a-livrer";
import { RechercheClient } from "@/pages/commandes/RechercheClient";
import { cn } from "@/lib/utils";
import { ChampJour } from "@/rapports/Filtres";
import { CLASSES_CHOIX } from "@/stock/donnees";

const LIVRAISONS: [FiltresDeLivraison["livraison"], string][] = [
  ["", "Toutes"],
  ["jamais", "Jamais livrées"],
  ["partielle", "Livrées en partie"],
];

/**
 * La recherche part à la validation, pas à chaque touche, et reste dans
 * l'écran (T560). `appliques` : ce que la liste montre ; « Tout afficher »
 * l'efface. Sous 640 px de fenêtre, les filtres attendent derrière
 * « Filtrer » : la première commande reste en haut du téléphone. Un filtre
 * posé les garde à l'écran, on ne cherche jamais avec un filtre caché.
 */
export function FiltresALivrer({
  appliques,
  refus,
  onChercher,
}: {
  appliques: FiltresDeLivraison;
  /** Les messages du serveur par filtre refusé (`champs` d'un 422). */
  refus: Record<string, string>;
  onChercher: (filtres: FiltresDeLivraison) => void;
}) {
  const id = useId();
  const [saisis, setSaisis] = useState(appliques);
  const changer = (choix: Partial<FiltresDeLivraison>) =>
    setSaisis((avant) => ({ ...avant, ...choix }));
  // « Tout afficher » vide aussi le texte tapé dans la recherche du client,
  // qui le garde chez elle : elle repart.
  const [tour, setTour] = useState(0);
  const [ouverts, setOuverts] = useState(false);
  const poses = aUnFiltre(appliques);

  const chercher = (evenement: FormEvent) => {
    evenement.preventDefault();
    setOuverts(true);
    onChercher({
      ...saisis,
      numero: saisis.numero.trim(),
      reference: saisis.reference.trim(),
    });
  };

  return (
    <>
      {!poses && (
        <Button
          type="button"
          variant="outline"
          className="self-start sm:hidden"
          aria-expanded={ouverts}
          aria-controls={`${id}-filtres`}
          onClick={() => setOuverts((avant) => !avant)}
        >
          Filtrer
        </Button>
      )}
      <form
        id={`${id}-filtres`}
        onSubmit={chercher}
        role="search"
        aria-label="Filtrer les commandes à livrer"
        className={cn(
          "grid grid-cols-1 items-start gap-3 sm:grid-cols-2 lg:grid-cols-4",
          !ouverts && !poses && "max-sm:hidden",
        )}
      >
        <div key={tour} className="sm:col-span-2">
          <RechercheClient
            client={saisis.client}
            erreur={refus.client}
            erreurAnnoncee={false}
            onChoisir={(client) => changer({ client })}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor={`${id}-numero`}>Numéro</Label>
          <Input
            id={`${id}-numero`}
            autoComplete="off"
            value={saisis.numero}
            aria-invalid={refus.numero ? true : undefined}
            aria-describedby={
              refus.numero
                ? `${id}-numero-aide ${id}-numero-erreur`
                : `${id}-numero-aide`
            }
            onChange={(evenement) =>
              changer({ numero: evenement.target.value })
            }
          />
          <p id={`${id}-numero-aide`} className="text-sm text-muted-foreground">
            Par exemple CMD-42.
          </p>
          {refus.numero && (
            <MessageDeChamp id={`${id}-numero-erreur`}>
              {refus.numero}
            </MessageDeChamp>
          )}
        </div>
        <div className="space-y-1">
          <Label htmlFor={`${id}-reference`}>Référence</Label>
          <Input
            id={`${id}-reference`}
            type="search"
            autoComplete="off"
            value={saisis.reference}
            aria-invalid={refus.reference ? true : undefined}
            aria-describedby={
              refus.reference
                ? `${id}-reference-aide ${id}-reference-erreur`
                : `${id}-reference-aide`
            }
            onChange={(evenement) =>
              changer({ reference: evenement.target.value })
            }
          />
          <p
            id={`${id}-reference-aide`}
            className="text-sm text-muted-foreground"
          >
            {AIDE_REFERENCE}
          </p>
          {refus.reference && (
            <MessageDeChamp id={`${id}-reference-erreur`}>
              {refus.reference}
            </MessageDeChamp>
          )}
        </div>
        <ChampJour
          id={`${id}-depuis`}
          libelle="Du"
          valeur={saisis.depuis}
          erreur={refus.depuis}
          onChange={(depuis) => changer({ depuis })}
        />
        <ChampJour
          id={`${id}-jusqua`}
          libelle="Au"
          valeur={saisis.jusqua}
          erreur={refus.jusqua}
          onChange={(jusqua) => changer({ jusqua })}
        />
        <div className="space-y-1">
          <Label htmlFor={`${id}-livraison`}>État</Label>
          <select
            id={`${id}-livraison`}
            className={CLASSES_CHOIX}
            value={saisis.livraison}
            aria-invalid={refus.livraison ? true : undefined}
            aria-describedby={
              refus.livraison ? `${id}-livraison-erreur` : undefined
            }
            onChange={(evenement) =>
              changer({
                livraison: evenement.target
                  .value as FiltresDeLivraison["livraison"],
              })
            }
          >
            {LIVRAISONS.map(([valeur, libelle]) => (
              <option key={valeur} value={valeur}>
                {libelle}
              </option>
            ))}
          </select>
          {refus.livraison && (
            <MessageDeChamp id={`${id}-livraison-erreur`}>
              {refus.livraison}
            </MessageDeChamp>
          )}
        </div>
        <div className="flex flex-wrap gap-2 sm:mt-6">
          <Button type="submit" variant="outline">
            Chercher
          </Button>
          {aUnFiltre(appliques) && (
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setSaisis(SANS_FILTRE);
                setTour((avant) => avant + 1);
                onChercher(SANS_FILTRE);
              }}
            >
              Tout afficher
            </Button>
          )}
        </div>
      </form>
    </>
  );
}
