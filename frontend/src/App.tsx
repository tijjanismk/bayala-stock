import type { RouteObject } from "react-router";
import { Coque } from "@/coque/Coque";
import { MENU } from "@/coque/menu";
import { Accueil } from "@/pages/Accueil";
import { ListeArticles } from "@/pages/articles/ListeArticles";
import { NouvelArticle } from "@/pages/articles/NouvelArticle";
import { AVenir, Introuvable } from "@/pages/AVenir";
import { ListeClients } from "@/pages/clients/ListeClients";
import { NouveauClient } from "@/pages/clients/NouveauClient";

// Entrées du menu dont l'écran existe : retirées des « À venir » (E-2).
const ECRANS_FAITS = ["/articles", "/clients"];

/**
 * Routes de l'application (E-1) : tout passe par la coque. Chaque entrée du
 * menu autre que l'accueil mène à « À venir » jusqu'à ce que son écran existe.
 */
export const routes: RouteObject[] = [
  {
    element: <Coque />,
    children: [
      { index: true, element: <Accueil /> },
      // E-2 : articles et clients.
      { path: "/articles", element: <ListeArticles /> },
      { path: "/articles/nouveau", element: <NouvelArticle /> },
      { path: "/clients", element: <ListeClients /> },
      { path: "/clients/nouveau", element: <NouveauClient /> },
      ...MENU.flatMap((groupe) => groupe.entrees)
        .filter(
          (entree) =>
            entree.chemin !== "/" && !ECRANS_FAITS.includes(entree.chemin),
        )
        .map((entree) => ({
          path: entree.chemin,
          element: <AVenir titre={entree.texte} />,
        })),
      { path: "*", element: <Introuvable /> },
    ],
  },
];
