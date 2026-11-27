import { Button } from "@/components/ui/button";
import "./impression.css";

/** Imprime la page par la feuille de style d'impression du navigateur. */
export function BoutonImprimer() {
  return (
    <Button
      type="button"
      variant="outline"
      className="pas-a-l-impression"
      onClick={() => globalThis.print()}
    >
      Imprimer
    </Button>
  );
}
