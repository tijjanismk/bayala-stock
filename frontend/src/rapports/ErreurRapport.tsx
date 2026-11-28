import { Alert } from "@/components/ui/alert";

/**
 * Le refus d'un rapport : la première page en échec remplace le tableau ;
 * une page suivante en échec garde les lignes lues et « Afficher les
 * suivants », avec son message au-dessus (relecture du 28, point 1).
 */
export function ErreurRapport({
  rapport,
}: {
  rapport: {
    isError: boolean;
    isFetchNextPageError: boolean;
    error: Error | null;
    data?: unknown;
  };
}) {
  if (!rapport.isError || !rapport.error) return null;
  return (
    <Alert variant="refus">
      <p>
        {rapport.isFetchNextPageError && rapport.data
          ? `La suite n'a pas pu être lue. ${rapport.error.message}`
          : rapport.error.message}
      </p>
    </Alert>
  );
}
