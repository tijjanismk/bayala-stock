import type { ComponentProps, ReactNode } from "react";
import { useLocation } from "react-router";
import { Icone } from "@/components/Icone";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Refus } from "@/pages/referentiels/erreurs";

// Pièces des formulaires des articles et des clients (E-2), d'après
// `article-nouveau.html` et `client.html` : libellé au-dessus, aide dessous,
// refus du serveur sous le champ en « alert » (3.3.1, 4.1.3), barre de
// validation en bas avec le seul bouton principal (règle 3 de l'interface).

/** Un champ de texte, son libellé, son aide et le refus du serveur. */
export function ChampTexte({
  id,
  libelle,
  aide,
  erreur,
  ...props
}: {
  id: string;
  libelle: string;
  aide?: string;
  erreur?: string;
} & Omit<ComponentProps<"input">, "id">) {
  const decrit = [erreur && `erreur-${id}`, aide && `aide-${id}`]
    .filter(Boolean)
    .join(" ");
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      <Input
        id={id}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={decrit || undefined}
        {...props}
      />
      {erreur && (
        <span
          id={`erreur-${id}`}
          role="alert"
          className="flex items-start gap-1.5 font-semibold text-refus"
        >
          <Icone nom="alerte" className="size-5" />
          {erreur}
        </span>
      )}
      {aide && (
        <span id={`aide-${id}`} className="text-sm text-muted-foreground">
          {aide}
        </span>
      )}
    </div>
  );
}

/**
 * Le refus en tête du formulaire : ce qui n'est pas enregistré, puis le
 * message du serveur, sauf s'il est déjà dit sous un champ affiché, et les
 * refus des champs que l'écran ne montre pas.
 */
export function MessageRefus({
  prefixe,
  titre,
  refus,
  champsAffiches,
}: {
  prefixe: string;
  titre: string;
  refus: Refus | null;
  champsAffiches: string[];
}) {
  if (!refus) return null;
  const autres = Object.entries(refus.champs).filter(
    ([nom]) => !champsAffiches.includes(nom),
  );
  const ditSousUnChamp = champsAffiches.some((nom) => nom in refus.champs);
  return (
    <Alert variant="refus" id={`${prefixe}-refus`} tabIndex={-1}>
      <AlertTitle>{titre}</AlertTitle>
      {!ditSousUnChamp && <p>{refus.message}</p>}
      {autres.map(([nom, message]) => (
        <p key={nom}>{message}</p>
      ))}
    </Alert>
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

/** Barre de validation, collée au bas de l'écran ; le résumé à gauche. */
export function BarreValidation({
  resume,
  children,
}: {
  resume?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center justify-between gap-3 border-t bg-card px-4 py-3 lg:-mx-6 lg:px-6 pas-a-l-impression">
      <p className="min-w-0 text-muted-foreground">{resume}</p>
      {children}
    </div>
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
