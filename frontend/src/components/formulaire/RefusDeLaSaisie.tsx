import {
  BandeauPoints,
  type Point,
} from "@/components/formulaire/BandeauPoints";
import { MessageEnvoi } from "@/components/formulaire/MessageEnvoi";
import type { Refus } from "@/pages/saisie";

/**
 * Ce que le formulaire dit en tête après un envoi (E-21, E-23) : le bandeau
 * qui compte les points à corriger, ou, quand aucun ne vise un champ ou une
 * ligne (droit, client archivé, coupure), le message du refus général, de la
 * saisie figée ou abandonnée. Un refus qui visait des lignes est dit sous
 * elles et compté par le bandeau ; corrigées, il ne revient pas en message.
 */
export function RefusDeLaSaisie({
  points,
  refus,
  figee,
  abandonnee,
  geste,
  masculin,
  verifier,
}: {
  points: Point[];
  refus: Refus | null;
  figee: boolean;
  abandonnee: boolean;
  /** « L'entrée », « La correction », « L'envoi ». */
  geste: string;
  masculin?: boolean;
  verifier?: string;
}) {
  if (points.length > 0 && !figee) return <BandeauPoints points={points} />;
  return (
    <MessageEnvoi
      refus={figee || !refus?.lignes.size ? refus : null}
      figee={figee}
      abandonnee={abandonnee}
      geste={geste}
      masculin={masculin}
      verifier={verifier}
    />
  );
}
