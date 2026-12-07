import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";
import type { components } from "@/api/schema";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";

// E-42 : la fiche d'un client montre ses informations, ses commandes à livrer
// et terminées, et ses gestes, chacun selon son droit. Chaque geste mène à
// l'écran qui existe déjà, client ou commande déjà choisis.

type CommandeResume = components["schemas"]["CommandeResume"];

const MAGASIN = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin" as const,
  archive: false,
  ecriture: true,
};
const SIDIBE = {
  id: 12,
  code: "CLI-00012",
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: false,
};

function resume(
  id: number,
  changes: Partial<CommandeResume> = {},
): CommandeResume {
  return {
    id,
    numero: `CMD-${id}`,
    client_id: SIDIBE.id,
    client_nom: SIDIBE.nom,
    magasin_id: MAGASIN.id,
    magasin_code: MAGASIN.code,
    magasin_nom: "Médine",
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    figee_le: null,
    soldee_le: null,
    reference: null,
    client_quartier: SIDIBE.quartier,
    nombre_lignes: 3,
    lignes_a_livrer: 3,
    livraison_commencee: false,
    ...changes,
  };
}

// CMD-41 jamais livrée ; CMD-43 livrée en partie (un retour est possible).
const OUVERTES = [
  resume(41),
  resume(43, {
    figee_le: "2026-11-28T09:00:00Z",
    lignes_a_livrer: 1,
    livraison_commencee: true,
  }),
];
const SOLDEE = resume(30, {
  figee_le: "2026-11-20T09:00:00Z",
  soldee_le: "2026-11-20T09:00:00Z",
  lignes_a_livrer: 0,
  livraison_commencee: true,
});

const TOUS_LES_DROITS = [
  "commandes.saisir_commande",
  "commandes.livrer",
  "commandes.annuler_non_livre",
  "commandes.recevoir_retour",
  "referentiels.gerer_clients",
];

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

function page(elements: CommandeResume[], total = elements.length) {
  return json(200, {
    elements,
    total,
    tri: "date_reelle",
    sens: "desc",
  });
}

/** Faux serveur : le client, puis ses commandes par état. Rien ne s'envoie. */
function fauxServeur({
  client = SIDIBE,
  ouvertes = () => page(OUVERTES),
  soldees = () => page([SOLDEE], 8),
}: {
  client?: typeof SIDIBE;
  ouvertes?: () => Response;
  soldees?: () => Response;
} = {}) {
  const listes: URLSearchParams[] = [];
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    if (requete.method !== "GET") {
      throw new Error(`Envoi inattendu : ${url.pathname}`);
    }
    if (url.pathname === `/api/clients/${client.id}`) return json(200, client);
    // La saisie d'une commande, où mène « Nouvelle commande ».
    if (url.pathname === "/api/sites") return json(200, [MAGASIN]);
    if (url.pathname === "/api/commandes") {
      listes.push(url.searchParams);
      return url.searchParams.get("etat") === "soldees"
        ? soldees()
        : ouvertes();
    }
    return json(404, { detail: "Introuvable." });
  });
  vi.stubGlobal("fetch", faux);
  return { listes };
}

/** Affiche la fiche ; `droits` absent : pas de session (tests des écrans, T265). */
function afficher(droits?: string[], adresse = "/clients/12") {
  const requetes = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  const session: SessionOuverte | null = droits
    ? {
        moi: {
          identifiant: "awa",
          nom: "Awa",
          droits,
          sites: [MAGASIN],
          superutilisateur: false,
          administration: false,
        },
        site: MAGASIN,
        deconnecter: async () => null,
      }
    : null;
  render(
    <QueryClientProvider client={requetes}>
      <ContexteSession.Provider value={session}>
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
    </QueryClientProvider>,
  );
  return routeur;
}

function bloc(titre: RegExp | string): HTMLElement {
  return screen
    .getByRole("heading", { level: 2, name: titre })
    .closest("[data-slot='card']") as HTMLElement;
}

/** Les lignes de commande d'un tableau, sans celle des en-têtes. */
function lignes(dans: HTMLElement): HTMLElement[] {
  return within(dans).getAllByRole("row").slice(1);
}

/** Le contenu de l'écran, sans le menu de la coque (qui a aussi « Nouvelle commande »). */
function contenu(): HTMLElement {
  return screen.getByRole("heading", { level: 1 }).closest("main")!;
}

function lien(nom: string | RegExp): string | null {
  return within(contenu())
    .getByRole("link", { name: nom })
    .getAttribute("href");
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("blocs de la fiche", () => {
  test("les informations du client, en lecture", async () => {
    fauxServeur();
    afficher(TOUS_LES_DROITS);

    await screen.findByRole("heading", { level: 1, name: SIDIBE.nom });
    const informations = bloc("Informations");
    const lu = (terme: string) =>
      within(informations).getByText(terme).nextElementSibling?.textContent;
    expect(lu("Code")).toBe("CLI-00012");
    expect(lu("Téléphone")).toBe("76 12 34 56");
    expect(lu("Quartier")).toBe("Niaréla");
    expect(lu("État")).toBe("Actif");
  });

  test("un téléphone vide se dit « Non renseigné », un client archivé « Archivé »", async () => {
    fauxServeur({ client: { ...SIDIBE, telephone: "", archive: true } });
    afficher(TOUS_LES_DROITS);

    await screen.findByRole("heading", { level: 1, name: SIDIBE.nom });
    const informations = bloc("Informations");
    const lu = (terme: string) =>
      within(informations).getByText(terme).nextElementSibling?.textContent;
    expect(lu("Téléphone")).toBe("Non renseigné");
    expect(lu("État")).toBe("Archivé");
  });

  test("ses commandes à livrer : celles du client, état et reste dits par le serveur", async () => {
    const serveur = fauxServeur();
    afficher(TOUS_LES_DROITS);

    await screen.findByRole("heading", {
      level: 2,
      name: "Commandes à livrer : 2",
    });
    const ouverte = serveur.listes.find((q) => q.get("etat") === "ouvertes")!;
    expect(ouverte.get("client")).toBe("12");
    expect(ouverte.get("magasin")).toBeNull();

    const [premiere, seconde] = lignes(bloc(/^Commandes à livrer/));
    expect(
      within(premiere)
        .getByRole("link", { name: "CMD-41" })
        .getAttribute("href"),
    ).toBe("/commandes/41");
    expect(within(premiere).getByText("Médine")).toBeDefined();
    expect(within(premiere).getByText("Jamais livrée")).toBeDefined();
    expect(within(seconde).getByText("Livrée en partie")).toBeDefined();
    expect(within(seconde).getByText("1")).toBeDefined();
  });

  test("ses dernières commandes terminées : les cinq plus récentes, le total dit", async () => {
    const serveur = fauxServeur();
    afficher(TOUS_LES_DROITS);

    await screen.findByText("Les 1 plus récentes sur 8.");
    const soldees = serveur.listes.find((q) => q.get("etat") === "soldees")!;
    expect(soldees.get("client")).toBe("12");
    expect(soldees.get("par_page")).toBe("5");
    const [seule] = lignes(bloc("Dernières commandes terminées"));
    expect(within(seule).getByRole("link", { name: "CMD-30" })).toBeDefined();
  });

  test("un client sans commandes le dit dans chaque bloc", async () => {
    fauxServeur({ ouvertes: () => page([]), soldees: () => page([]) });
    afficher(TOUS_LES_DROITS);

    expect(
      await screen.findByText(
        "Aucune commande n'attend de livraison pour ce client.",
      ),
    ).toBeDefined();
    expect(
      await screen.findByText("Aucune commande terminée pour ce client."),
    ).toBeDefined();
    expect(screen.queryByRole("table")).toBeNull();
  });

  test("une lecture refusée des commandes s'affiche avec le mot du serveur", async () => {
    fauxServeur({
      ouvertes: () => json(403, { detail: "Vous n'êtes pas autorisé." }),
      soldees: () => json(403, { detail: "Vous n'êtes pas autorisé." }),
    });
    afficher(TOUS_LES_DROITS);

    await waitFor(() => expect(screen.getAllByRole("alert")).toHaveLength(2));
    const alertes = screen.getAllByRole("alert");
    for (const alerte of alertes) {
      expect(within(alerte).getByText("Les commandes ne se chargent pas"));
      expect(within(alerte).getByText("Vous n'êtes pas autorisé."));
    }
    // Le formulaire de la fiche reste là.
    expect(
      screen.getByRole("button", { name: "Enregistrer le client" }),
    ).toBeDefined();
  });
});

describe("gestes de la fiche", () => {
  test("avec tous les droits, chaque geste mène à son écran, client ou commande choisis", async () => {
    fauxServeur();
    afficher(TOUS_LES_DROITS);

    await screen.findByRole("heading", {
      level: 2,
      name: "Commandes à livrer : 2",
    });
    expect(lien("Nouvelle commande")).toBe("/commandes/nouvelle?client=12");
    expect(lien("Rapport du client")).toBe("/rapports/client?client=12");
    expect(lien("Livrer, commande CMD-41")).toBe("/commandes/41/livraison");
    expect(lien("Annuler le non-livré, commande CMD-41")).toBe(
      "/commandes/41/livraison?annuler=oui",
    );
    expect(lien("Retour, commande CMD-43")).toBe("/commandes/43/retours");
    await screen.findByRole("link", { name: "CMD-30" });
    expect(lien("Retour, commande CMD-30")).toBe("/commandes/30/retours");
    // Rien n'est livré sur CMD-41 : pas de retour ; une terminée ne se livre plus.
    expect(
      screen.queryByRole("link", { name: "Retour, commande CMD-41" }),
    ).toBeNull();
    expect(
      screen.queryByRole("link", { name: "Livrer, commande CMD-30" }),
    ).toBeNull();
  });

  test("« Nouvelle commande » arrive dans la saisie avec le client choisi", async () => {
    fauxServeur();
    const routeur = afficher(TOUS_LES_DROITS);

    await screen.findByRole("heading", { level: 2, name: "Informations" });
    fireEvent.click(
      await within(bloc("Informations")).findByRole("link", {
        name: "Nouvelle commande",
      }),
    );
    await waitFor(() =>
      expect(routeur.state.location.pathname).toBe("/commandes/nouvelle"),
    );
    expect(routeur.state.location.search).toBe("?client=12");
    expect(
      await screen.findByRole("button", { name: "Changer de client" }),
    ).toBeDefined();
  });

  test("« Modifier la fiche » porte le focus sur le nom, dans le formulaire", async () => {
    fauxServeur();
    afficher(TOUS_LES_DROITS);

    fireEvent.click(
      await screen.findByRole("button", { name: "Modifier la fiche" }),
    );
    expect(document.activeElement).toBe(screen.getByLabelText("Nom"));
  });

  test.each([
    ["commandes.saisir_commande", "Nouvelle commande"],
    ["commandes.livrer", "Livrer, commande CMD-41"],
    ["commandes.annuler_non_livre", "Annuler le non-livré, commande CMD-41"],
    ["commandes.recevoir_retour", "Retour, commande CMD-43"],
  ])(
    "sans %s, « %s » est caché, les autres gestes restent",
    async (droit, geste) => {
      fauxServeur();
      afficher(TOUS_LES_DROITS.filter((choix) => choix !== droit));

      await screen.findByRole("heading", {
        level: 2,
        name: "Commandes à livrer : 2",
      });
      await screen.findByRole("link", { name: "CMD-30" });
      expect(within(contenu()).queryByRole("link", { name: geste })).toBeNull();
      const autres = [
        "Nouvelle commande",
        "Livrer, commande CMD-41",
        "Annuler le non-livré, commande CMD-41",
        "Retour, commande CMD-43",
      ].filter((nom) => nom !== geste);
      for (const nom of autres) {
        expect(lien(nom)).not.toBeNull();
      }
    },
  );

  test("sans le droit de gérer les clients, ni « Modifier la fiche » ni formulaire", async () => {
    fauxServeur();
    afficher(
      TOUS_LES_DROITS.filter((droit) => droit !== "referentiels.gerer_clients"),
    );

    await screen.findByRole("heading", { level: 2, name: "Informations" });
    expect(
      screen.queryByRole("button", { name: "Modifier la fiche" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Enregistrer le client" }),
    ).toBeNull();
    expect(screen.queryByLabelText("Nom")).toBeNull();
  });

  test("sans aucun droit, seul « Rapport du client » reste, sans colonne de gestes", async () => {
    fauxServeur();
    afficher([]);

    await screen.findByRole("heading", {
      level: 2,
      name: "Commandes à livrer : 2",
    });
    await screen.findByRole("link", { name: "CMD-30" });
    expect(lien("Rapport du client")).toBe("/rapports/client?client=12");
    expect(
      within(contenu()).queryByRole("link", { name: "Nouvelle commande" }),
    ).toBeNull();
    expect(screen.queryByRole("link", { name: /, commande CMD-/ })).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Gestes" })).toBeNull();
  });

  test("un client archivé n'offre pas « Nouvelle commande »", async () => {
    fauxServeur({ client: { ...SIDIBE, archive: true } });
    afficher(TOUS_LES_DROITS);

    await screen.findByRole("heading", { level: 2, name: "Informations" });
    expect(
      within(contenu()).queryByRole("link", { name: "Nouvelle commande" }),
    ).toBeNull();
    expect(lien("Rapport du client")).toBe("/rapports/client?client=12");
  });
});
