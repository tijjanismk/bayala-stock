import type { ReactNode } from "react";
import { Link } from "react-router";

/**
 * Cadre d'un écran : le titre de l'onglet (2.4.2, posé par React 19), le fil
 * d'Ariane (2.4.8) et le seul `h1` de l'écran.
 */
export function Page({
  titre,
  sousTitre,
  fil,
  children,
}: {
  titre: string;
  sousTitre?: ReactNode;
  fil?: { texte: string; chemin: string }[];
  children?: ReactNode;
}) {
  return (
    <>
      <title>{`${titre}, Bayala Stock`}</title>
      {fil && (
        <nav aria-label="Fil d'Ariane" className="pas-a-l-impression">
          <ol className="flex flex-wrap items-center gap-x-2 text-sm text-muted-foreground">
            {fil.map((etape) => (
              <li
                key={etape.chemin}
                className="flex items-center after:ml-2 after:content-['/']"
              >
                <Link
                  to={etape.chemin}
                  className="inline-flex min-h-11 items-center text-bleu underline underline-offset-4"
                >
                  {etape.texte}
                </Link>
              </li>
            ))}
            <li aria-current="page" className="flex min-h-11 items-center">
              {titre}
            </li>
          </ol>
        </nav>
      )}
      <div className="space-y-1">
        <h1 className="text-2xl leading-tight font-bold tracking-tight lg:text-[1.75rem]">
          {titre}
        </h1>
        {sousTitre && <p className="text-muted-foreground">{sousTitre}</p>}
      </div>
      {children}
    </>
  );
}
