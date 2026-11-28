// Les rapports de la page « Rapports », par section (maquette `rapports.html`).
// Un rapport n'y entre qu'avec son écran : un lien sans route mènerait à
// « Introuvable ». E-10 ajoute ici ses lignes (mouvements, corrections,
// transferts, ruptures) et la section « Contrôle » (journal d'audit, selon le droit).

export type Rapport = { titre: string; detail: string; chemin: string };
export type SectionRapports = { titre: string; rapports: Rapport[] };

export const SECTIONS_RAPPORTS: SectionRapports[] = [
  {
    titre: "Marchandise",
    rapports: [
      {
        titre: "Stock par site et total",
        detail: "À la date de votre choix, transit compris",
        chemin: "/stock",
      },
    ],
  },
  {
    titre: "Commandes et clients",
    rapports: [
      {
        titre: "Commandes et reste à livrer",
        detail: "Par magasin, client et période",
        chemin: "/rapports/commandes",
      },
      {
        titre: "Rapport d'un client",
        detail: "Commandé, livré, annulé, retourné, reste, sur une période",
        chemin: "/rapports/client",
      },
      {
        titre: "Clients par magasin",
        detail: "Tous les clients d'un magasin sur une période",
        chemin: "/rapports/clients",
      },
    ],
  },
];
