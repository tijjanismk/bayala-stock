import type { ComponentProps } from "react";
import { Link } from "react-router";
import { cn } from "@/lib/utils";

/**
 * Le lien d'une ligne de liste ou de tableau (E-21, porteur : « Gras, sans
 * soulignement ») : le nom en gras, couleur du texte, souligné seulement au
 * survol et au focus. Le gras et la place du lien dans sa colonne le
 * distinguent sans la couleur (1.4.1). `etire` couvre toute la ligne : la
 * ligne (`tr`) doit alors être `relative`, et ne porter qu'un seul lien.
 */
export function LienDeLigne({
  etire = false,
  className,
  ...props
}: ComponentProps<typeof Link> & { etire?: boolean }) {
  return (
    <Link
      className={cn(
        "inline-flex min-h-11 items-center py-2 font-semibold text-foreground no-underline underline-offset-4 hover:underline focus-visible:underline",
        etire && "after:absolute after:inset-0 after:content-['']",
        className,
      )}
      {...props}
    />
  );
}

/**
 * Le titre d'un bloc entièrement cliquable (commande à livrer, transfert,
 * rapport) : en gras, couleur du texte, souligné au survol et au focus du
 * bloc, qui porte la classe `group`.
 */
export const TITRE_DE_BLOC =
  "font-semibold text-foreground underline-offset-4 group-hover:underline group-focus-visible:underline";
