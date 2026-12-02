import { MessageDeChamp } from "@/components/formulaire/Champ";
import { MessageRefus } from "@/components/formulaire/MessageEnvoi";
import { nomDuLieu, type Destination } from "@/deplacements/donnees";

/** L'`id` du premier choix : la cible du bandeau des points à corriger. */
export const ID_DESTINATION = "destination-0";

/**
 * La destination d'un déplacement, en boutons radio : les sites ouverts
 * (ADR 0014), l'origine exceptée. Aucun choix d'office. Le refus du serveur
 * (destination absente, archivée, magasin qui ne vend pas son propre stock)
 * se dit dessous, relié au groupe.
 */
export function ChoixDestination({
  sites,
  choisi,
  charge,
  panne,
  erreur,
  onChange,
}: {
  sites: Destination[];
  choisi: number | undefined;
  charge: boolean;
  panne?: string;
  erreur?: string;
  onChange: (id: number) => void;
}) {
  return (
    <fieldset
      className="space-y-2"
      aria-describedby={erreur ? "destination-erreur" : undefined}
    >
      <legend className="mb-1.5 font-medium">Destination</legend>
      {panne && (
        <MessageRefus
          titre="Les destinations ne se chargent pas"
          detail={panne}
        />
      )}
      {charge && sites.length === 0 && (
        <MessageRefus
          titre="Aucune destination"
          detail="Aucun autre site n'est ouvert : il n'y a nulle part où déplacer. Si un site manque, prévenez le chef."
        />
      )}
      <div className="grid gap-2 sm:grid-cols-2">
        {sites.map((choix, rang) => (
          <label
            key={choix.id}
            className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md border border-input px-3 py-2 has-checked:border-bleu has-checked:bg-bleu-pale"
          >
            <input
              id={`destination-${rang}`}
              type="radio"
              name="destination"
              value={choix.id}
              checked={choisi === choix.id}
              aria-invalid={erreur ? true : undefined}
              onChange={() => onChange(choix.id)}
              className="size-5 accent-bleu"
            />
            <span>{nomDuLieu(choix.nom, choix.nature)}</span>
          </label>
        ))}
      </div>
      {erreur && (
        <MessageDeChamp id="destination-erreur">{erreur}</MessageDeChamp>
      )}
    </fieldset>
  );
}
