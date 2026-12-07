import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { estPermise } from "@/coque/menu";
import { useSession } from "@/coque/moi";
import { Page } from "@/coque/Page";
import { DROIT_AUDIT } from "@/rapports/journal";
import { useColonnes, type ListePersonnalisable } from "./colonnes";

function ChoixDesColonnes({
  tableau,
  titre,
}: {
  tableau: ListePersonnalisable;
  titre: string;
}) {
  const colonnes = useColonnes(tableau);
  return (
    <Card>
      <fieldset className="min-w-0 space-y-2">
        <legend className="text-lg font-bold">{titre}</legend>
        <div className="grid gap-x-3 sm:grid-cols-2 lg:grid-cols-3">
          {colonnes.options.map(([id, libelle]) => (
            <label key={id} className="flex min-h-11 items-center gap-2">
              <input
                type="checkbox"
                className="size-5 shrink-0 accent-bleu"
                checked={colonnes.visible(id)}
                onChange={(e) => colonnes.masquer(id, !e.target.checked)}
              />
              {libelle}
            </label>
          ))}
        </div>
        <Button
          type="button"
          variant="outline"
          disabled={colonnes.toutesVisibles}
          onClick={colonnes.reinitialiser}
        >
          Réafficher toutes les colonnes
        </Button>
      </fieldset>
    </Card>
  );
}

export function PageColonnes() {
  const session = useSession();
  const voitLivraisons = !session || estPermise("livrer", session.moi.droits);
  return (
    <Page
      titre="Colonnes des listes"
      sousTitre="Décochez les colonnes à masquer. Vos choix sont mémorisés dans ce navigateur pour votre compte."
      fil={[{ texte: "Accueil", chemin: "/" }]}
    >
      <div className="space-y-3">
        {voitLivraisons && (
          <ChoixDesColonnes tableau="livraisons" titre="À livrer" />
        )}
        <ChoixDesColonnes tableau="retours" titre="Retours" />
        <ChoixDesColonnes tableau="mouvements" titre="Journal des mouvements" />
        {session?.moi.droits.includes(DROIT_AUDIT) && (
          <ChoixDesColonnes tableau="audit" titre="Journal d'audit" />
        )}
      </div>
    </Page>
  );
}
