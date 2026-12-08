import type { RouteObject } from "react-router";
import { Coque } from "@/coque/Coque";
import { MENU } from "@/coque/menu";
import { Session } from "@/coque/Session";
import { FicheDeplacement } from "@/deplacements/FicheDeplacement";
import { ListeDeplacements } from "@/deplacements/ListeDeplacements";
import { ModifierDeplacement } from "@/deplacements/ModifierDeplacement";
import { NouveauDeplacement } from "@/deplacements/NouveauDeplacement";
import { FicheInventaire } from "@/inventaires/FicheInventaire";
import { ListeInventaires } from "@/inventaires/ListeInventaires";
import { Accueil } from "@/pages/Accueil";
import { FicheArticle } from "@/pages/articles/FicheArticle";
import { ListeArticles } from "@/pages/articles/ListeArticles";
import { NouvelArticle } from "@/pages/articles/NouvelArticle";
import { AVenir, Introuvable } from "@/pages/AVenir";
import { FicheClient } from "@/pages/clients/FicheClient";
import { ListeClients } from "@/pages/clients/ListeClients";
import { FicheCommande } from "@/pages/commandes/FicheCommande";
import { ModifierCommande } from "@/pages/commandes/ModifierCommande";
import { ListeALivrer } from "@/pages/commandes/ListeALivrer";
import { ListeCommandes } from "@/pages/commandes/ListeCommandes";
import { ListeRetours } from "@/pages/commandes/ListeRetours";
import { LivrerCommande } from "@/pages/commandes/LivrerCommande";
import { LivraisonsARetourner } from "@/pages/commandes/LivraisonsARetourner";
import { RetourLivraison } from "@/pages/commandes/RetourLivraison";
import { RetourParCommande } from "@/pages/commandes/RetourParCommande";
import { NouvelleCommande } from "@/pages/commandes/NouvelleCommande";
import { NouveauClient } from "@/pages/clients/NouveauClient";
import { Connexion } from "@/pages/Connexion";
import { Correction } from "@/pages/Correction";
import { Entree } from "@/pages/Entree";
import { ListeSites } from "@/pages/sites/ListeSites";
import { FicheSite, NouveauSite } from "@/pages/sites/PagesSite";
import { ImportArticles } from "@/pages/imports/ImportArticles";
import { ImportClients } from "@/pages/imports/ImportClients";
import { ImportStockInitial } from "@/pages/imports/ImportStockInitial";
import { PageColonnes } from "@/pages/parametres/PageColonnes";
import { BilanJournalier } from "@/rapports/BilanJournalier";
import { BilanPeriode } from "@/rapports/BilanPeriode";
import { JournalAudit } from "@/rapports/JournalAudit";
import { JournalMouvements } from "@/rapports/JournalMouvements";
import { PageRapports } from "@/rapports/PageRapports";
import { RapportClient } from "@/rapports/RapportClient";
import { RapportClients } from "@/rapports/RapportClients";
import { RapportCommandes } from "@/rapports/RapportCommandes";
import { RapportRuptures } from "@/rapports/RapportsSiteArticle";
import { ModifierOperation } from "@/stock/ModifierOperation";
import { PageOperation } from "@/stock/PageOperation";
import { PageStock } from "@/stock/PageStock";

/**
 * Les écrans faits, une ligne par route. Une entrée du menu qui n'a pas sa
 * ligne ici mène à « À venir » (T228) : chaque écran ajoute la sienne, sans
 * compter sur l'ordre des routes.
 */
const ECRANS: RouteObject[] = [
  { path: "/articles", element: <ListeArticles /> }, // E-2
  { path: "/articles/nouveau", element: <NouvelArticle /> }, // E-2
  { path: "/articles/:id", element: <FicheArticle /> }, // E-2
  { path: "/clients", element: <ListeClients /> }, // E-2
  { path: "/clients/nouveau", element: <NouveauClient /> }, // E-2
  { path: "/clients/:id", element: <FicheClient /> }, // E-2
  { path: "/sites", element: <ListeSites /> }, // E-13
  { path: "/sites/nouveau", element: <NouveauSite /> }, // E-13
  { path: "/sites/:id", element: <FicheSite /> }, // E-13
  { path: "/entree", element: <Entree /> }, // E-6
  { path: "/correction", element: <Correction /> }, // E-6
  { path: "/deplacements", element: <ListeDeplacements /> }, // E-29
  { path: "/deplacements/nouveau", element: <NouveauDeplacement /> }, // E-29
  { path: "/deplacements/:deplacementId", element: <FicheDeplacement /> }, // E-29
  {
    path: "/deplacements/:deplacementId/modifier",
    element: <ModifierDeplacement />,
  }, // E-29
  { path: "/inventaires", element: <ListeInventaires /> }, // E-33
  { path: "/inventaires/:inventaireId", element: <FicheInventaire /> }, // E-33
  { path: "/stock", element: <PageStock /> }, // E-8
  { path: "/commandes", element: <ListeCommandes /> },
  { path: "/commandes/nouvelle", element: <NouvelleCommande /> }, // E-3
  { path: "/commandes/:commandeId", element: <FicheCommande /> }, // E-3
  { path: "/commandes/:commandeId/modifier", element: <ModifierCommande /> }, // E-3
  { path: "/commandes/:commandeId/livraison", element: <LivrerCommande /> }, // E-4
  { path: "/livrer", element: <ListeALivrer /> }, // E-4
  { path: "/retours", element: <ListeRetours /> }, // E-34
  { path: "/retours/nouveau", element: <RetourParCommande /> }, // E-5, E-34
  { path: "/commandes/:commandeId/retours", element: <LivraisonsARetourner /> }, // E-5
  {
    path: "/commandes/:commandeId/livraisons/:livraisonId/retour",
    element: <RetourLivraison />,
  }, // E-5
  { path: "/operations/:operationId", element: <PageOperation /> }, // E-8
  { path: "/operations/:operationId/modifier", element: <ModifierOperation /> }, // E-19
  { path: "/rapports", element: <PageRapports /> }, // E-9
  { path: "/rapports/commandes", element: <RapportCommandes /> }, // E-9
  { path: "/rapports/client", element: <RapportClient /> }, // E-9
  { path: "/rapports/clients", element: <RapportClients /> }, // E-9
  {
    path: "/rapports/mouvements",
    element: <JournalMouvements key="mouvements" corrections={false} />,
  }, // E-10
  {
    path: "/rapports/corrections",
    element: <JournalMouvements key="corrections" corrections />,
  }, // E-10
  { path: "/rapports/ruptures", element: <RapportRuptures /> }, // E-10
  { path: "/rapports/audit", element: <JournalAudit /> }, // E-10
  { path: "/rapports/bilan", element: <BilanPeriode /> }, // E-31
  { path: "/rapports/bilan-journalier", element: <BilanJournalier /> },
  { path: "/imports/articles", element: <ImportArticles /> }, // I-1
  { path: "/imports/clients", element: <ImportClients /> }, // I-2
  { path: "/imports/stock-initial", element: <ImportStockInitial /> }, // I-3
  { path: "/parametres/colonnes", element: <PageColonnes /> },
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

/**
 * L'application montée par main.tsx (E-1b, T265) : l'écran de connexion, et
 * les routes derrière la garde de session (`/api/moi`). `routes` reste sans
 * garde pour les tests des écrans.
 */
export const application: RouteObject[] = [
  { path: "/connexion", element: <Connexion /> },
  { element: <Session />, children: routes },
];
