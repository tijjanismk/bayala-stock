import { cn } from "@/lib/utils";

// Icônes dessinées pour les maquettes (docs/maquettes/maquettes.js, E-0),
// reprises telles quelles : pas de bibliothèque d'icônes (T229, ADR 0013).
const TRACES = {
  menu: "M4 7h16M4 12h16M4 17h16",
  accueil: "M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-4v-6H9v6H5a1 1 0 0 1-1-1z",
  livrer:
    "M2 6h11v10H2zM13 9h4l4 4v3h-8zM6.5 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM17 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  retour: "M9 5l-5 5 5 5M4 10h11a5 5 0 0 1 0 10h-3",
  entree:
    "M12 3v11M7.5 9.5L12 14l4.5-4.5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4",
  envoyer: "M3 7h8v10H3zM13 12h8M17.5 8.5L21 12l-3.5 3.5",
  recevoir: "M13 7h8v10h-8zM2 12h8M6.5 8.5L10 12l-3.5 3.5",
  stock: "M3 13h8v8H3zM13 13h8v8h-8zM8 3h8v8H8z",
  article: "M3 12V4a1 1 0 0 1 1-1h8l9 9-9 9zM7.5 7.5h.01",
  client: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0",
  rapport: "M5 20V10M12 20V4M19 20v-7M3 20h18",
  correction: "M4 8h6M7 5v6M14 17h6M18 5L6 19",
  // Une feuille de comptage et ses lignes (E-33) ; dessinée ici, sans maquette.
  inventaire:
    "M9 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-3M9 3h6v4H9zM8.5 11.5h7M8.5 15h7",
  site: "M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11zM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z",
  fermer: "M6 6l12 12M18 6L6 18",
  sortir: "M10 4H5v16h5M14 8l4 4-4 4M18 12H9",
  // Groupe du menu qui se plie (E-40) ; dessinées ici, sans maquette.
  chevron: "M6 9l6 6 6-6",
  reglages: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4",
  // La loupe de la palette de commandes (E-43) ; dessinée ici, sans maquette.
  recherche: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4",
} as const;

const ICONES_PARTAGEES = [
  "commandes",
  "nouvelle-commande",
  "importer",
] as const;

export type NomIcone = keyof typeof TRACES | (typeof ICONES_PARTAGEES)[number];

function estPartagee(nom: NomIcone): nom is (typeof ICONES_PARTAGEES)[number] {
  return ICONES_PARTAGEES.some((icone) => icone === nom);
}

/** Icône décorative : le texte voisin dit ce qu'elle montre (1.1.1). */
export function Icone({
  nom,
  className,
}: {
  nom: NomIcone;
  className?: string;
}) {
  if (estPartagee(nom)) {
    return (
      <span
        aria-hidden="true"
        style={{ maskImage: `url("/static/bayala/icones/${nom}.svg")` }}
        className={cn(
          "inline-block size-6 shrink-0 bg-current mask-contain mask-center mask-no-repeat",
          className,
        )}
      />
    );
  }
  return (
    <svg
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
      className={cn(
        "size-6 shrink-0 fill-none stroke-current stroke-[1.8]",
        className,
      )}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={TRACES[nom]} />
    </svg>
  );
}
