import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { COUPURE, type Refus } from "@/pages/saisie";

/**
 * Les messages d'un envoi qui n'a pas abouti : refus général, saisie figée
 * ou abandonnée (T249), et les deux seuls gestes d'une saisie figée. Venus
 * de `Saisie.tsx`, retiré par E-23.
 */

/** Message du refus général, en tête de l'écran ou près du bouton. */
export function MessageRefus({
  detail,
  titre = "Rien n'est enregistré",
}: {
  detail: string;
  titre?: string;
}) {
  return (
    <Alert variant="refus">
      <AlertTitle>{titre}</AlertTitle>
      <AlertDescription>{detail}</AlertDescription>
    </Alert>
  );
}

/**
 * Message après un envoi qui n'a pas abouti (T249) : saisie figée tant que le
 * serveur n'a pas répondu, refus sinon ; saisie abandonnée.
 */
export function MessageEnvoi({
  refus,
  figee,
  abandonnee,
  geste,
  masculin = false,
  verifier = `Vérifiez au stock avant de ${masculin ? "le" : "la"} refaire.`,
}: {
  refus: Refus | null;
  figee: boolean;
  abandonnee: boolean;
  /** « L'entrée », « La correction », « L'envoi ». */
  geste: string;
  /** Le geste est un nom masculin (« L'envoi », « Le retour », E-7) : les accords suivent. */
  masculin?: boolean;
  /** Où vérifier après un abandon (E-3 : la liste des commandes du client). */
  verifier?: string;
}) {
  const enregistre = masculin ? "enregistré" : "enregistrée";
  if (abandonnee) {
    return (
      <Alert>
        <AlertTitle>Saisie abandonnée</AlertTitle>
        <AlertDescription>
          {geste} est peut-être {enregistre}. {verifier}
        </AlertDescription>
      </Alert>
    );
  }
  if (!refus) return null;
  if (!figee) return <MessageRefus detail={refus.detail} />;
  return (
    <Alert variant="attention">
      <AlertTitle>
        {refus === COUPURE ? "Réponse non reçue" : "Envoi en suspens"}
      </AlertTitle>
      <AlertDescription>
        {refus === COUPURE ? "" : `${refus.detail} `}
        {geste} est peut-être déjà {enregistre}. La saisie est figée : réessayez
        le même envoi, il ne s'enregistrera qu'une fois.
      </AlertDescription>
    </Alert>
  );
}

/** Les deux seuls gestes d'une saisie figée (T249). */
export function BoutonsFiges({
  envoi,
  onReessayer,
  onAbandonner,
}: {
  envoi: boolean;
  onReessayer: () => void;
  onAbandonner: () => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      <Button type="button" variant="outline" onClick={onAbandonner}>
        Abandonner cette saisie
      </Button>
      <Button type="button" disabled={envoi} onClick={onReessayer}>
        {envoi ? "Nouvel essai…" : "Réessayer le même envoi"}
      </Button>
    </div>
  );
}
