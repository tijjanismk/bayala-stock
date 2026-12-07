import { Champ } from "@/components/formulaire/Champ";
import { Input } from "@/components/ui/input";
import { usePeutAntidater } from "@/coque/moi";
import { jourEnMots } from "@/pages/saisie";

/**
 * La date d'un geste (E-21, règle 4 de `docs/interface.md`) : un champ
 * pré-rempli d'aujourd'hui, dans la ligne d'en-tête du document. `jour` est
 * `null` tant qu'on n'y a pas touché ; le serveur prend alors son heure, et
 * dit jusqu'où on peut remonter.
 */
export function ChampDate({
  id,
  libelle,
  jour,
  aujourdhui,
  onChange,
}: {
  id: string;
  libelle: string;
  /** `null` : aujourd'hui, la date du serveur au moment de l'envoi. */
  jour: string | null;
  aujourdhui: string;
  onChange: (jour: string | null) => void;
}) {
  const modifiable = usePeutAntidater();
  const affiche = modifiable ? (jour ?? aujourdhui) : aujourdhui;
  return (
    <Champ
      id={id}
      libelle={libelle}
      aide={affiche === aujourdhui ? "aujourd'hui" : jourEnMots(affiche)}
    >
      {(attributs) => (
        <Input
          {...attributs}
          type="date"
          value={affiche}
          max={aujourdhui}
          readOnly={!modifiable}
          onChange={(evenement) => {
            if (!modifiable) return;
            const choisi = evenement.target.value;
            onChange(!choisi || choisi === aujourdhui ? null : choisi);
          }}
        />
      )}
    </Champ>
  );
}
