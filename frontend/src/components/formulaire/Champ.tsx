import type { ReactNode } from "react";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

/** Ce que le champ passe à son contrôle (`input`, `select`) pour l'accessibilité. */
export type AttributsDuControle = {
  id: string;
  "aria-describedby"?: string;
  "aria-invalid"?: true;
};

/**
 * Un champ de formulaire (E-21, maquette `docs/maquettes/formulaires/`) :
 * libellé au-dessus, « (facultatif) » quand on peut le laisser vide, le
 * contrôle, le refus du serveur dessous, en mots et en gras, sans signe
 * (ADR 0021), puis l'aide. Le refus est relié au contrôle par
 * `aria-describedby` ; le bandeau en tête du formulaire est la seule alerte.
 */
export function Champ({
  id,
  libelle,
  facultatif = false,
  aide,
  erreur,
  className,
  children,
}: {
  id: string;
  libelle: ReactNode;
  facultatif?: boolean;
  aide?: ReactNode;
  erreur?: string;
  className?: string;
  children: (controle: AttributsDuControle) => ReactNode;
}) {
  const decrit = [erreur && `${id}-erreur`, aide && `${id}-aide`]
    .filter(Boolean)
    .join(" ");
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <Label htmlFor={id}>
        {libelle}
        {facultatif && (
          <span className="font-normal text-muted-foreground">
            {" "}
            (facultatif)
          </span>
        )}
      </Label>
      {children({
        id,
        "aria-describedby": decrit || undefined,
        "aria-invalid": erreur ? true : undefined,
      })}
      {erreur && <MessageDeChamp id={`${id}-erreur`}>{erreur}</MessageDeChamp>}
      {aide && (
        <p id={`${id}-aide`} className="text-sm text-muted-foreground">
          {aide}
        </p>
      )}
    </div>
  );
}

/**
 * Le refus d'un champ ou d'une ligne : en mots, en gras, couleur du refus.
 * `alerte` l'annonce au lecteur d'écran, sur un écran sans bandeau des points
 * à corriger (un filtre de rapport) ; avec le bandeau, lui seul est l'alerte.
 */
export function MessageDeChamp({
  id,
  alerte = false,
  children,
}: {
  id: string;
  alerte?: boolean;
  children: ReactNode;
}) {
  return (
    <p
      id={id}
      role={alerte ? "alert" : undefined}
      className="font-semibold text-refus"
    >
      {children}
    </p>
  );
}

/**
 * Une valeur qui ne se change pas sur cet écran (le magasin quand il n'y en a
 * qu'un, le client d'une commande à modifier) : son libellé et sa valeur, à la
 * même place qu'un champ.
 */
export function ValeurLue({
  libelle,
  children,
  className,
}: {
  libelle: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <p className="font-semibold">{libelle}</p>
      <div className="flex min-h-11 flex-col justify-center break-words">
        {children}
      </div>
    </div>
  );
}
