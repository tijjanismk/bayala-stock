import type { RouteObject } from "react-router";
import { Coque } from "@/coque/Coque";
import { MENU } from "@/coque/menu";
import { Accueil } from "@/pages/Accueil";
import { AVenir, Introuvable } from "@/pages/AVenir";
import { Correction } from "@/pages/Correction";
import { Entree } from "@/pages/Entree";

/**
 * Routes de l'application (E-1) : tout passe par la coque. Chaque entrée du
 * menu autre que l'accueil mène à « À venir » jusqu'à ce que son écran existe.
 */
export const routes: RouteObject[] = [
  {
    element: <Coque />,
    children: [
      { index: true, element: <Accueil /> },
      { path: "/entree", element: <Entree /> },
      { path: "/correction", element: <Correction /> },
      ...MENU.flatMap((groupe) => groupe.entrees)
        .filter(
          (entree) => !["/", "/entree", "/correction"].includes(entree.chemin),
        )
        .map((entree) => ({
          path: entree.chemin,
          element: <AVenir titre={entree.texte} />,
        })),
      { path: "*", element: <Introuvable /> },
    ],
  },
];
