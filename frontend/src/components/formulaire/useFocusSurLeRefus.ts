import { useEffect, useEffectEvent } from "react";
import type { Point } from "@/components/formulaire/BandeauPoints";

/**
 * Après un refus qui désigne des points (E-23), le focus va sur le premier :
 * celui qui corrige n'a pas à chercher le bandeau, en haut de page, hors de
 * l'écran sur un téléphone. Une saisie figée n'est pas un refus à corriger.
 * `refus` change à chaque envoi refusé ; les points de ce rendu sont lus.
 */
export function useFocusSurLeRefus(
  refus: unknown,
  figee: boolean,
  points: Point[],
) {
  const premier = points[0]?.cible;
  const aller = useEffectEvent(() => {
    if (premier) document.getElementById(premier)?.focus();
  });
  useEffect(() => {
    if (refus && !figee) aller();
  }, [refus, figee]);
}
