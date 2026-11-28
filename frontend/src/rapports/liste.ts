// Les rapports de la page « Rapports », par section (maquette `rapports.html`).
// Un rapport n'y entre qu'avec son écran : un lien sans route mènerait à
// « Introuvable ». Lignes d'E-9 et d'E-10 ; le journal
// d'audit (section « Contrôle ») porte son `droit`.

import { DROIT_AUDIT } from "./journal";

/** `droit` : le rapport (ou la section) n'est affiché qu'à qui a ce droit. */
export type Rapport = {
  titre: string;
  detail: string;
  chemin: string;
  droit?: string;
};
export type SectionRapports = {
  titre: string;
  rapports: Rapport[];
  droit?: string;
};

/**
 * Les sections et rapports permis par ces droits, sans les sections vidées.
 * `null` (hors de la garde de session, tests des écrans) : tout, comme
 * l'accueil. L'écran masque ; le serveur seul protège.
 */
export function sectionsPermises(
  sections: SectionRapports[],
  droits: readonly string[] | null,
): SectionRapports[] {
  if (!droits) return sections;
  const permis = (droit?: string) => !droit || droits.includes(droit);
  return sections
    .filter((section) => permis(section.droit))
    .map((section) => ({
      ...section,
      rapports: section.rapports.filter((rapport) => permis(rapport.droit)),
    }))
    .filter((section) => section.rapports.length > 0);
}

export const SECTIONS_RAPPORTS: SectionRapports[] = [
  {
    titre: "Marchandise",
    rapports: [
      {
        titre: "Stock par site et total",
        detail: "À la date de votre choix, transit compris",
        chemin: "/stock",
      },
      {
        titre: "Journal des mouvements",
        detail: "Par site, article, geste, auteur et période",
        chemin: "/rapports/mouvements",
      },
      {
        titre: "Marchandise en transit",
        detail: "Envois pas encore reçus",
        chemin: "/rapports/transit",
      },
      {
        titre: "Écarts des transferts",
        detail: "Envoyé, reçu, écart et motif de la réception",
        chemin: "/rapports/ecarts",
      },
      {
        titre: "Corrections",
        detail: "Chaque correction, son auteur et son motif",
        chemin: "/rapports/corrections",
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
      {
        titre: "Ruptures",
        detail: "Quantités annulées pour rupture, par article",
        chemin: "/rapports/ruptures",
      },
    ],
  },
  {
    titre: "Contrôle",
    rapports: [
      {
        titre: "Journal d'audit",
        detail:
          "Changements d'articles, de clients, de droits et de commandes : qui, quand, avant, après",
        chemin: "/rapports/audit",
        droit: DROIT_AUDIT,
      },
    ],
  },
];
