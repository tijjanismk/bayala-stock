import type { UseQueryResult } from "@tanstack/react-query";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { RefusLu, type Site } from "@/pages/saisie";

/** Ce qu'un écran de saisie montre tant qu'il n'a pas de site où écrire. */
export function EtatDesSites({ requete }: { requete: UseQueryResult<Site[]> }) {
  if (requete.isPending) {
    return (
      <Alert>
        <AlertDescription>Chargement des sites…</AlertDescription>
      </Alert>
    );
  }
  if (requete.isError) {
    return (
      <Alert variant="refus">
        <AlertTitle>Les sites ne se chargent pas</AlertTitle>
        <AlertDescription>
          {requete.error instanceof RefusLu
            ? requete.error.refus.detail
            : "La connexion a coupé. Rechargez la page."}
        </AlertDescription>
      </Alert>
    );
  }
  return (
    <Alert variant="attention">
      <AlertTitle>Aucun site où saisir</AlertTitle>
      <AlertDescription>
        Vous n'êtes autorisé à écrire sur aucun site. Demandez au chef de vous
        en attribuer un.
      </AlertDescription>
    </Alert>
  );
}
