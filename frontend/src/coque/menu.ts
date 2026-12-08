import type { NomIcone } from "@/components/Icone";

/** Une entrée du menu : l'écran d'un geste ou d'une liste. */
export type EntreeMenu = {
  id: string;
  texte: string;
  chemin: string;
  icone: NomIcone;
  /**
   * Droit (`app.codename`) sans lequel l'entrée est masquée ; absent : pour
   * tous. Plusieurs droits : l'un d'eux suffit (l'inventaire, E-33).
   */
  droit?: string | readonly string[];
  superutilisateur?: boolean;
};

/** Un groupe du menu, avec son titre (sauf l'accueil). `pliable` : ses entrées
 * sont cachées au départ, le titre les montre (« Paramètres », E-40). */
export type GroupeMenu = {
  titre: string | null;
  entrees: EntreeMenu[];
  pliable?: boolean;
};

// Même menu, mêmes mots, mêmes places partout (règle 8 de docs/interface.md),
// dans l'ordre des maquettes. Filtré par les droits de /api/moi (E-1b, T268),
// avec les tuiles de l'accueil ; tant qu'un écran n'est pas fait, il mène à
// « À venir ». L'écran masque, il ne protège rien : le serveur juge.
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
        id: "commandes",
        texte: "Commandes",
        chemin: "/commandes",
        icone: "commandes",
      },
      {
        id: "commande-nouvelle",
        texte: "Nouvelle commande",
        chemin: "/commandes/nouvelle",
        icone: "nouvelle-commande",
        droit: "commandes.saisir_commande",
      },
      {
        id: "livrer",
        texte: "Livrer",
        chemin: "/livrer",
        icone: "livrer",
        droit: "commandes.livrer",
      },
      // E-34 : la liste des retours se lit sans droit, comme sa route ; la
      // saisie (« Enregistrer un retour », sur la liste) garde le sien.
      {
        id: "retours",
        texte: "Retours",
        chemin: "/retours",
        icone: "retour",
      },
    ],
  },
  {
    titre: "Marchandise",
    entrees: [
      { id: "stock", texte: "Stock", chemin: "/stock", icone: "stock" },
      {
        id: "entree",
        texte: "Entrée",
        chemin: "/entree",
        icone: "entree",
        droit: "stock.saisir_entree",
      },
      // ADR 0024 (E-29) : préparer un déplacement demande le droit de l'ancien
      // envoi ; la liste se lit sans droit, comme sa route.
      {
        id: "deplacement-nouveau",
        texte: "Déplacer de la marchandise",
        chemin: "/deplacements/nouveau",
        icone: "envoyer",
        droit: "stock.envoyer_transfert",
      },
      {
        id: "deplacements",
        texte: "Déplacements",
        chemin: "/deplacements",
        icone: "recevoir",
      },
      {
        id: "correction",
        texte: "Correction",
        chemin: "/correction",
        icone: "correction",
        superutilisateur: true,
      },
      // ADR 0025 (E-33) : l'écran sert à qui compte ou à qui valide ; l'un des
      // deux droits suffit (T840). La liste elle-même se lit sans droit.
      {
        id: "inventaires",
        texte: "Inventaires",
        chemin: "/inventaires",
        icone: "inventaire",
        droit: ["stock.saisir_inventaire", "stock.valider_inventaire"],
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
      {
        id: "clients",
        texte: "Clients",
        chemin: "/clients",
        icone: "client",
        droit: "referentiels.gerer_clients",
      },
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
      {
        id: "bilan-journalier",
        texte: "Bilan journalier du stock",
        chemin: "/rapports/bilan-journalier",
        icone: "rapport",
      },
    ],
  },
  // Ce qui ne sert pas tous les jours, en dernier (porteur, 2026-11-28, T410).
  // Plié au départ (porteur, 2026-12-05, E-40).
  {
    titre: "Paramètres",
    pliable: true,
    entrees: [
      {
        id: "colonnes",
        texte: "Colonnes des listes",
        chemin: "/parametres/colonnes",
        icone: "reglages",
      },
      {
        id: "sites",
        texte: "Sites",
        chemin: "/sites",
        icone: "site",
        droit: "referentiels.gerer_sites",
      },
      {
        id: "import-articles",
        texte: "Import des articles",
        chemin: "/imports/articles",
        icone: "importer",
        droit: "referentiels.importer_referentiels",
      },
      {
        id: "import-clients",
        texte: "Import des clients",
        chemin: "/imports/clients",
        icone: "importer",
        droit: "referentiels.importer_referentiels",
      },
      {
        id: "import-stock-initial",
        texte: "Import du stock initial",
        chemin: "/imports/stock-initial",
        icone: "importer",
        droit: "stock.importer_stock_initial",
      },
    ],
  },
];

/** Vrai si l'entrée `id` du menu est permise avec ces droits (T268). */
export function estPermise(
  id: string,
  droits: readonly string[],
  superutilisateur = false,
): boolean {
  const entree = MENU.flatMap((groupe) => groupe.entrees).find(
    (e) => e.id === id,
  );
  if (!entree || (entree.superutilisateur && !superutilisateur)) return false;
  if (!entree.droit) return true;
  const exiges =
    typeof entree.droit === "string" ? [entree.droit] : entree.droit;
  return exiges.some((droit) => droits.includes(droit));
}

/** Le menu sans les entrées non permises, ni les groupes vidés. */
export function menuPermis(
  droits: readonly string[],
  superutilisateur = false,
): GroupeMenu[] {
  return MENU.map((groupe) => ({
    ...groupe,
    entrees: groupe.entrees.filter((e) =>
      estPermise(e.id, droits, superutilisateur),
    ),
  })).filter((groupe) => groupe.entrees.length > 0);
}
