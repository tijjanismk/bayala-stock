import { Champ } from "@/components/formulaire/Champ";
import { Input } from "@/components/ui/input";
import { AIDE_REFERENCE } from "@/pages/commandes/commandes";

/** L'`id` du champ, cible du bandeau des points à corriger. */
export const ID_REFERENCE = "commande-reference";

/**
 * Le champ « Référence » de la commande (E-18, ADR 0019) : un texte libre,
 * facultatif, que le serveur juge (50 caractères, bords retirés). Il sert à la
 * saisie, à la modification et au changement sur une commande figée.
 */
export function ChampReference({
  id = ID_REFERENCE,
  valeur,
  onChange,
  erreur,
  className,
}: {
  id?: string;
  valeur: string;
  onChange: (texte: string) => void;
  erreur?: string;
  className?: string;
}) {
  return (
    <Champ
      id={id}
      libelle="Référence"
      facultatif
      aide={AIDE_REFERENCE}
      erreur={erreur}
      className={className}
    >
      {(attributs) => (
        <Input
          {...attributs}
          type="text"
          autoComplete="off"
          value={valeur}
          onChange={(evenement) => onChange(evenement.target.value)}
        />
      )}
    </Champ>
  );
}
