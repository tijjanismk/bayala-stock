import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

/**
 * La barre de validation (E-21, règle 3 de `docs/interface.md`, changée le
 * 2026-11-29) : collée au bas de la fenêtre, même sur un formulaire court. À
 * gauche le résumé, à droite le seul bouton principal ; sous 640 px, le
 * bouton seul, sur toute la largeur (le résumé passe au pied de la table).
 * À gauche, elle commence après le menu (16 rem).
 *
 * Une cale de la hauteur de la barre garde le bas du formulaire visible, et
 * `--hauteur-barre` règle la marge de défilement d'`index.css` : le champ qui
 * prend le focus s'arrête au-dessus de la barre (2.4.11), même quand elle
 * grandit (deux boutons empilés d'une saisie figée, texte agrandi).
 */
export function BarreValidation({
  resume,
  children,
}: {
  resume?: ReactNode;
  children: ReactNode;
}) {
  const barre = useRef<HTMLDivElement>(null);
  const [hauteur, setHauteur] = useState<number>();

  useLayoutEffect(() => {
    const element = barre.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const racine = document.documentElement;
    const mesurer = () => {
      const valeur = element.getBoundingClientRect().height;
      setHauteur(valeur);
      racine.style.setProperty("--hauteur-barre", `${valeur}px`);
    };
    mesurer();
    const observateur = new ResizeObserver(mesurer);
    observateur.observe(element);
    return () => {
      observateur.disconnect();
      racine.style.removeProperty("--hauteur-barre");
    };
  }, []);

  return (
    <>
      <div
        aria-hidden="true"
        className="pas-a-l-impression h-18"
        style={hauteur ? { height: hauteur } : undefined}
      />
      <div
        ref={barre}
        data-barre-validation
        className="pas-a-l-impression fixed inset-x-0 bottom-0 z-20 border-t border-input bg-card lg:left-64"
      >
        <div className="flex items-center gap-3 px-4 py-3 lg:max-w-[76rem] lg:px-6">
          {resume && <p className="hidden min-w-0 flex-1 sm:block">{resume}</p>}
          <div className="flex flex-1 flex-wrap justify-end gap-2 sm:flex-none max-sm:[&_button]:w-full">
            {children}
          </div>
        </div>
      </div>
    </>
  );
}
