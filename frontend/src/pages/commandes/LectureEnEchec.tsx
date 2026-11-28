import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { RefusLu } from "@/pages/saisie";

/**
 * Une commande qui ne se lit pas (fiche, modification). Le serveur a répondu :
 * son message (« Commande inconnue. » pour un 404). Pas de réponse : la
 * connexion, jamais « inconnue », pour qu'on ne ressaisisse pas une commande
 * qui existe (relecture d'E-3, point 1).
 */
export function LectureEnEchec({ erreur }: { erreur: unknown }) {
  return (
    <Alert variant="refus">
      <AlertTitle>La commande ne se charge pas</AlertTitle>
      <AlertDescription>
        {erreur instanceof RefusLu
          ? erreur.refus.detail
          : erreur === null
            ? "Commande inconnue."
            : "La connexion a coupé : la commande ne s'est pas lue. Vérifiez la connexion, puis rechargez la page."}
      </AlertDescription>
    </Alert>
  );
}
