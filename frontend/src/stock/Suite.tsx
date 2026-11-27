import { useRef } from "react";
import { Button } from "@/components/ui/button";
import { nombreLisible } from "./formats";

/**
 * Bas d'une liste paginée : un message d'état présent dès le premier rendu
 * (4.1.3), qui dit le chargement, la liste vide ou « 50 articles affichés sur
 * 60 », et le bouton « Afficher les suivants ». Quand la dernière page est
 * chargée, le bouton disparaît : le focus passe au message, pas sur la page.
 */
export function Suite({
  chargement,
  vide,
  affiches,
  total,
  unite,
  aSuite,
  suiteEnCours,
  chargerSuite,
}: {
  chargement: string | null;
  vide: string;
  affiches: number;
  total: number | null;
  unite: [singulier: string, pluriel: string];
  aSuite: boolean;
  suiteEnCours: boolean;
  chargerSuite: () => Promise<{ hasNextPage: boolean }>;
}) {
  const message = useRef<HTMLParagraphElement>(null);
  let texte = "";
  if (chargement) texte = chargement;
  else if (total === 0) texte = vide;
  else if (total !== null) {
    const [singulier, pluriel] = unite;
    texte = `${nombreLisible(affiches)} ${affiches > 1 ? pluriel : singulier} sur ${nombreLisible(total)}.`;
  }

  async function suivants() {
    const resultat = await chargerSuite();
    if (!resultat.hasNextPage) message.current?.focus();
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <p ref={message} role="status" tabIndex={-1}>
        {texte}
      </p>
      {aSuite && !chargement && (
        <Button
          type="button"
          variant="outline"
          className="pas-a-l-impression"
          disabled={suiteEnCours}
          onClick={suivants}
        >
          Afficher les suivants
        </Button>
      )}
    </div>
  );
}
