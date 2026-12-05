import { useEffect, useRef } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { phraseDuStockNegatif, type StockNegatif } from "./negatif";

/**
 * L'avertissement de stock négatif (ADR 0027, B2 ; E-36, T1080) : après un
 * geste enregistré, ce que le serveur a constaté, en mots, sans signe dessiné
 * (ADR 0021). Il n'empêche rien : le geste est déjà écrit. Rien à dire, rien
 * d'affiché.
 *
 * Il se met lui-même à l'écran quand il paraît hors de vue (T1087) : sur un
 * téléphone, le bouton qui enregistre est en bas de la page et le message en
 * haut. Le défilement va au plus près et le focus ne bouge pas : la saisie
 * reprend où le geste l'a laissée.
 */
export function AvertissementStockNegatif({
  negatifs,
}: {
  negatifs: readonly StockNegatif[];
}) {
  const alerte = useRef<HTMLDivElement>(null);
  // Un nouveau constat, même sur un message resté affiché, se remontre.
  const constat = negatifs
    .map((negatif) => `${negatif.cle}=${negatif.quantite}`)
    .join(" ");
  useEffect(() => {
    // jsdom n'a pas `scrollIntoView` : l'appel est gardé, comme à la recherche.
    if (constat) alerte.current?.scrollIntoView?.({ block: "nearest" });
  }, [constat]);
  if (negatifs.length === 0) return null;
  return (
    <Alert ref={alerte} variant="attention" className="scroll-my-4">
      <AlertTitle>Stock négatif</AlertTitle>
      {negatifs.length === 1 ? (
        <AlertDescription className="break-words">
          {phraseDuStockNegatif(negatifs[0])}
        </AlertDescription>
      ) : (
        <ul className="list-disc space-y-1 pl-5 break-words">
          {negatifs.map((negatif) => (
            <li key={negatif.cle}>{phraseDuStockNegatif(negatif)}</li>
          ))}
        </ul>
      )}
      <AlertDescription>
        C'est enregistré. Si la marchandise est là, son entrée reste à saisir ;
        sinon, vérifiez l'article et le site.
      </AlertDescription>
    </Alert>
  );
}
