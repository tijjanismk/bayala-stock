import { useLocation } from "react-router";
import {
  BandeauPoints,
  type Point,
} from "@/components/formulaire/BandeauPoints";
import { Alert, AlertTitle } from "@/components/ui/alert";
import type { Refus } from "@/pages/referentiels/erreurs";

// Pièces des fiches d'article, de client et de site (E-2, refaites en E-22
// sur celles d'E-21, `components/formulaire/`) : le refus en tête, le
// message de retour, l'état en mots.

/**
 * Le refus en tête d'une fiche (E-22) : quand le serveur vise des champs
 * affichés, le bandeau compte les points et lie chacun à son champ (le
 * message reste sous le champ) ; sinon, ou pour un champ que l'écran ne
 * montre pas, ce qui n'est pas enregistré et le message du serveur, avec
 * l'id `<prefixe>-refus` où `useEnvoi` pose le focus.
 */
export function RefusDuFormulaire({
  prefixe,
  titre,
  refus,
  libelles,
}: {
  prefixe: string;
  titre: string;
  refus: Refus | null;
  /** Les champs affichés, dans l'ordre de l'écran, et leur libellé. */
  libelles: Record<string, string>;
}) {
  if (!refus) return null;
  const points: Point[] = Object.entries(libelles)
    .filter(([nom]) => nom in refus.champs)
    .map(([nom, libelle]) => ({
      cible: `${prefixe}-${nom}`,
      texte: `${libelle} : ${refus.champs[nom]}`,
    }));
  const autres = Object.entries(refus.champs).filter(
    ([nom]) => !(nom in libelles),
  );
  return (
    <>
      <BandeauPoints points={points} />
      {(!points.length || autres.length > 0) && (
        <Alert variant="refus" id={`${prefixe}-refus`} tabIndex={-1}>
          <AlertTitle>{titre}</AlertTitle>
          {!points.length && <p>{refus.message}</p>}
          {autres.map(([nom, message]) => (
            <p key={nom}>{message}</p>
          ))}
        </Alert>
      )}
    </>
  );
}

/** Rien n'a changé dans une fiche : rien n'est envoyé (relecture d'E-2). */
export function MessageInchange({ visible }: { visible: boolean }) {
  if (!visible) return null;
  return (
    <Alert>
      <p>Rien n'a changé : il n'y a rien à enregistrer.</p>
    </Alert>
  );
}

/** Message laissé par l'écran précédent (« Article SEL-025 enregistré. »). */
export type MessageSucces = { titre: string; detail?: string };

export function MessageDeRetour() {
  const etat = useLocation().state as { succes?: MessageSucces } | null;
  if (!etat?.succes) return null;
  return (
    <Alert variant="succes">
      <AlertTitle>{etat.succes.titre}</AlertTitle>
      {etat.succes.detail && <p>{etat.succes.detail}</p>}
    </Alert>
  );
}

/** État d'un article ou d'un client, en mots (règle 7 de l'interface). */
export function Etat({ archive }: { archive: boolean }) {
  return archive ? (
    <span className="inline-block rounded-md border border-current bg-fond px-2 text-sm font-semibold text-encre-douce">
      Archivé
    </span>
  ) : (
    <span className="inline-block rounded-md border border-current bg-succes-fond px-2 text-sm font-semibold text-succes">
      Actif
    </span>
  );
}
