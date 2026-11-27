import type { NomIcone } from "@/components/Icone";

/** Une entrée du menu : l'écran d'un geste ou d'une liste. */
export type EntreeMenu = {
  id: string;
  texte: string;
  chemin: string;
  icone: NomIcone;
};

/** Un groupe du menu, avec son titre (sauf l'accueil). */
export type GroupeMenu = { titre: string | null; entrees: EntreeMenu[] };

// Même menu, mêmes mots, mêmes places partout (règle 8 de docs/interface.md),
// dans l'ordre des maquettes. E-1b le filtre par les droits de /api/moi et le
// passe à la coque (T228) ; tant qu'un écran n'est pas fait, il mène à
// « À venir ».
export const MENU: GroupeMenu[] = [
  {
    titre: null,
    entrees: [
      { id: "accueil", texte: "Accueil", chemin: "/", icone: "accueil" },
    ],
  },
  {
    titre: "Commandes",
    entrees: [
      {
        id: "commande-nouvelle",
        texte: "Nouvelle commande",
        chemin: "/commandes/nouvelle",
        icone: "commande",
      },
      { id: "livrer", texte: "Livrer", chemin: "/livrer", icone: "livrer" },
      { id: "retours", texte: "Retours", chemin: "/retours", icone: "retour" },
    ],
  },
  {
    titre: "Marchandise",
    entrees: [
      { id: "stock", texte: "Stock", chemin: "/stock", icone: "stock" },
      { id: "entree", texte: "Entrée", chemin: "/entree", icone: "entree" },
      {
        id: "envoyer",
        texte: "Envoyer un transfert",
        chemin: "/transferts/envoi",
        icone: "envoyer",
      },
      {
        id: "recevoir",
        texte: "Recevoir un transfert",
        chemin: "/transferts/arrivees",
        icone: "recevoir",
      },
      {
        id: "correction",
        texte: "Correction",
        chemin: "/correction",
        icone: "correction",
      },
    ],
  },
  {
    titre: "Référentiels",
    entrees: [
      {
        id: "articles",
        texte: "Articles",
        chemin: "/articles",
        icone: "article",
      },
      { id: "clients", texte: "Clients", chemin: "/clients", icone: "client" },
    ],
  },
  {
    titre: "Rapports",
    entrees: [
      {
        id: "rapports",
        texte: "Rapports",
        chemin: "/rapports",
        icone: "rapport",
      },
    ],
  },
];
