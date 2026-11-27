import type { RouteObject } from "react-router";
import { Coque } from "@/coque/Coque";
import { MENU } from "@/coque/menu";
import { Accueil } from "@/pages/Accueil";
import { AVenir, Introuvable } from "@/pages/AVenir";
import { PageOperation } from "@/stock/PageOperation";
import { PageStock } from "@/stock/PageStock";

/**
 * Les écrans faits, une ligne par route. Une entrée du menu qui n'a pas sa
 * ligne ici mène à « À venir » (T228) : chaque écran ajoute la sienne, sans
 * compter sur l'ordre des routes.
 */
const ECRANS: RouteObject[] = [
  { path: "/stock", element: <PageStock /> }, // E-8
  { path: "/operations/:operationId", element: <PageOperation /> }, // E-8
];

const FAITS = new Set(["/", ...ECRANS.map((ecran) => ecran.path)]);

/** Routes de l'application (E-1) : tout passe par la coque. */
export const routes: RouteObject[] = [
  {
    element: <Coque />,
    children: [
      { index: true, element: <Accueil /> },
      ...ECRANS,
      ...MENU.flatMap((groupe) => groupe.entrees)
        .filter((entree) => !FAITS.has(entree.chemin))
        .map((entree) => ({
          path: entree.chemin,
          element: <AVenir titre={entree.texte} />,
        })),
      { path: "*", element: <Introuvable /> },
    ],
  },
];
