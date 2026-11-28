import type { RouteObject } from "react-router";
import { Coque } from "@/coque/Coque";
import { MENU } from "@/coque/menu";
import { Accueil } from "@/pages/Accueil";
import { ListeArticles } from "@/pages/articles/ListeArticles";
import { NouvelArticle } from "@/pages/articles/NouvelArticle";
import { AVenir, Introuvable } from "@/pages/AVenir";
import { ListeClients } from "@/pages/clients/ListeClients";
import { NouveauClient } from "@/pages/clients/NouveauClient";
import { Correction } from "@/pages/Correction";
import { Entree } from "@/pages/Entree";
import { PageOperation } from "@/stock/PageOperation";
import { PageStock } from "@/stock/PageStock";
import { EnvoiTransfert } from "@/transferts/EnvoiTransfert";
import { ListeTransferts } from "@/transferts/ListeTransferts";
import { ReceptionTransfert } from "@/transferts/ReceptionTransfert";

/**
 * Les écrans faits, une ligne par route. Une entrée du menu qui n'a pas sa
 * ligne ici mène à « À venir » (T228) : chaque écran ajoute la sienne, sans
 * compter sur l'ordre des routes.
 */
const ECRANS: RouteObject[] = [
  { path: "/articles", element: <ListeArticles /> }, // E-2
  { path: "/articles/nouveau", element: <NouvelArticle /> }, // E-2
  { path: "/clients", element: <ListeClients /> }, // E-2
  { path: "/clients/nouveau", element: <NouveauClient /> }, // E-2
  { path: "/entree", element: <Entree /> }, // E-6
  { path: "/correction", element: <Correction /> }, // E-6
  { path: "/stock", element: <PageStock /> }, // E-8
  { path: "/operations/:operationId", element: <PageOperation /> }, // E-8
  { path: "/transferts/envoi", element: <EnvoiTransfert /> }, // E-7
  { path: "/transferts/envois", element: <ListeTransferts sens="envois" /> }, // E-7
  {
    path: "/transferts/arrivees",
    element: <ListeTransferts sens="arrivees" />,
  }, // E-7
  {
    path: "/transferts/:transfertId/reception",
    element: <ReceptionTransfert retour={false} />,
  }, // E-7
  {
    path: "/transferts/:transfertId/retour",
    element: <ReceptionTransfert retour />,
  }, // E-7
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
