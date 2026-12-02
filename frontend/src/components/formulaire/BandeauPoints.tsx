import type { MouseEvent, ReactNode } from "react";

/** Un point à corriger : l'`id` du champ en cause et ce qu'il faut y faire. */
export type Point = { cible: string; texte: string };

/**
 * Le bandeau en tête du formulaire après un refus (E-21) : combien de points
 * corriger, puis un lien vers chacun, qui y pose le focus. Il remplace le
 * rappel d'erreur en bas de page ; le message lui-même reste sous son champ ou
 * sa ligne. Seule alerte de l'écran (4.1.3) ; sans signe (ADR 0021).
 */
export function BandeauPoints({
  points,
  children,
}: {
  points: Point[];
  /** Une offre liée au refus, annoncée avec lui (la commande, T775). */
  children?: ReactNode;
}) {
  if (!points.length) return null;
  const titre = `${points.length} ${
    points.length > 1 ? "points" : "point"
  } à corriger avant d'enregistrer`;
  const aller = (evenement: MouseEvent, cible: string) => {
    evenement.preventDefault();
    document.getElementById(cible)?.focus();
  };
  return (
    <div
      role="alert"
      className="rounded-md border border-l-4 border-refus bg-refus-fond px-4 py-3 text-refus"
    >
      <p className="font-bold">{titre}</p>
      <ul className="mt-1">
        {points.map((point) => (
          <li key={point.cible}>
            <a
              href={`#${point.cible}`}
              onClick={(evenement) => aller(evenement, point.cible)}
              className="inline-flex min-h-11 items-center py-1 font-semibold text-refus underline underline-offset-4"
            >
              {point.texte}
            </a>
          </li>
        ))}
      </ul>
      {children}
    </div>
  );
}
