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
import type { components } from "@/api/schema";
import { routes } from "@/App";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";

// Tests d'E-39 : « Livrer » en tableau et les lignes serrées d'une livraison,
// réseau simulé (CONTEXT.md, Tests). Le faux serveur ne trie, ne filtre et ne
// compte rien : chaque test lui dit quoi rendre, et l'écran doit le montrer
// tel quel.

type CommandeALivrer = components["schemas"]["CommandeResume"];
type PageCommandes = components["schemas"]["PageCommandes"];

const MAGASIN = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin" as const,
  archive: false,
  ecriture: true,
};
const ENTREPOT = {
  id: 2,
  code: "SOG",
  nom: "Sogoniko",
  nature: "depot" as const,
  archive: false,
  ecriture: true,
};
const GESTIONNAIRE = ["commandes.livrer", "commandes.saisir_commande"];

function commande(changes: Partial<CommandeALivrer> = {}): CommandeALivrer {
  return {
    id: 42,
    numero: "CMD-42",
    client_id: 7,
    client_nom: "Boutique Sidibé",
    client_quartier: "Médina Coura",
    magasin_id: MAGASIN.id,
    magasin_code: MAGASIN.code,
    magasin_nom: MAGASIN.nom,
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    figee_le: null,
    soldee_le: null,
    reference: null,
    nombre_lignes: 3,
    lignes_a_livrer: 3,
    livraison_commencee: false,
    ...changes,
  };
}

/** Trois commandes dans un ordre que ni la date, ni le client, ni le numéro n'expliquent. */
const TROIS = [
  commande({
    id: 50,
    numero: "CMD-50",
    client_nom: "Kiosque Coulibaly",
    client_quartier: "",
    date_reelle: "2026-11-28T08:30:00Z",
    reference: "FAC-2026-118",
    nombre_lignes: 12,
    lignes_a_livrer: 4,
    livraison_commencee: true,
  }),
  commande({
    id: 7,
    numero: "CMD-7",
    client_nom: "Alimentation Traoré",
    client_quartier: "Badalabougou",
    date_reelle: "2026-11-30T16:45:00Z",
    nombre_lignes: 1,
    lignes_a_livrer: 1,
  }),
  commande(),
];

function page(
  elements: CommandeALivrer[],
  changes: Partial<PageCommandes> = {},
): PageCommandes {
  return {
    elements,
    total: elements.length,
    tri: "date_reelle",
    sens: "asc",
    ...changes,
  };
}

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

/** Ce que dit la requête : ses paramètres, tels qu'ils sont partis. */
type Lecture = Record<string, string>;

/**
 * Faux serveur. `liste` reçoit les paramètres de chaque lecture de
 * `/api/commandes` et rend la réponse ; les autres routes rendent ce que
 * l'écran d'une livraison et la recherche du client lisent.
 */
function fauxServeur(
  liste: (lecture: Lecture, rang: number) => Response | Promise<Response>,
  { fiche }: { fiche?: unknown } = {},
) {
  const lectures: Lecture[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      if (url.pathname === "/api/commandes") {
        const lecture = Object.fromEntries(url.searchParams);
        lectures.push(lecture);
        return liste(lecture, lectures.length);
      }
      if (url.pathname === "/api/clients")
        return json(200, {
          elements: [
            {
              id: 7,
              nom: "Boutique Sidibé",
              telephone: "",
              quartier: "Médina Coura",
              archive: false,
            },
          ],
          total: 1,
        });
      if (url.pathname === "/api/commandes/42" && fiche)
        return json(200, fiche);
      if (url.pathname === "/api/magasins/1/emplacements")
        return json(
          200,
          [MAGASIN, ENTREPOT].map((site) => ({
            site_id: site.id,
            site_code: site.code,
            site_nom: site.nom,
            nature: site.nature,
            article_id: 101,
            quantite: "50.000",
          })),
        );
      return json(404, { detail: "Introuvable." });
    }),
  );
  return { lectures };
}

function afficher(
  adresse: string,
  {
    site = MAGASIN,
    superutilisateur = false,
    client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    }),
  }: {
    site?: typeof MAGASIN | typeof ENTREPOT;
    superutilisateur?: boolean;
    client?: QueryClient;
  } = {},
) {
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  const session: SessionOuverte = {
    moi: {
      identifiant: "awa",
      nom: "Awa",
      droits: GESTIONNAIRE,
      sites: [MAGASIN, ENTREPOT],
      superutilisateur,
      administration: false,
    },
    site,
    deconnecter: async () => null,
  };
  render(
    <QueryClientProvider client={client}>
      <ContexteSession.Provider value={session}>
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
    </QueryClientProvider>,
  );
  return routeur;
}

const tableau = () => screen.getByRole("table");
/** Les lignes des commandes, sans celle des en-têtes. */
const lignes = () => within(tableau()).getAllByRole("row").slice(1);
const cases = (ligne: HTMLElement) =>
  within(ligne)
    .getAllByRole("cell")
    // Le petit libellé d'une case repliée n'est pas lu (aria-hidden) : il sort du texte comparé.
    .map((c) =>
      [...c.childNodes]
        .filter(
          (n) => !(n instanceof HTMLElement && n.getAttribute("aria-hidden")),
        )
        .map((n) => n.textContent)
        .join(""),
    );
const entetes = () =>
  within(tableau())
    .getAllByRole("columnheader")
    .map((e) => e.textContent);
const entete = (nom: string) =>
  within(tableau()).getByRole("columnheader", { name: nom });
const chercher = () =>
  fireEvent.click(screen.getByRole("button", { name: "Chercher" }));

afterEach(() => {
  cleanup();
  window.localStorage.removeItem("bayala.colonnes.livraisons.awa");
  vi.unstubAllGlobals();
});

describe("E-39 /livrer : le tableau", () => {
  test("les colonnes masquées dans Paramètres retirent aussi les valeurs des lignes", async () => {
    fauxServeur(() => json(200, page(TROIS)));
    const routeur = afficher("/parametres/colonnes");
    const choix = await screen.findByRole("group", { name: "À livrer" });
    fireEvent.click(within(choix).getByRole("checkbox", { name: "Référence" }));
    await routeur.navigate("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    expect(entetes()).not.toContain("Référence");
    expect(screen.queryByText("FAC-2026-118")).toBeNull();
    expect(within(lignes()[0]).getAllByRole("cell")).toHaveLength(
      entetes().length,
    );
    expect(within(lignes()[0]).getByRole("link").getAttribute("href")).toBe(
      "/commandes/50/livraison",
    );
  });

  test("chaque colonne s'affiche, dans l'ordre de la réponse : l'écran ne trie rien", async () => {
    const serveur = fauxServeur(() => json(200, page(TROIS)));
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");

    // Le magasin courant est choisi : pas de colonne « Magasin ».
    expect(entetes()).toEqual([
      "Client",
      "Reste à livrer",
      "État",
      "Commande",
      "Date",
      "Référence",
      "Lignes au total",
    ]);
    // L'ordre rendu par le serveur, que rien n'explique : il est gardé.
    expect(lignes().map(cases)).toEqual([
      [
        "Kiosque Coulibaly, commande CMD-50",
        "4 lignes",
        "Livrée en partie",
        "CMD-50",
        "28/11/2026 08 h 30",
        "FAC-2026-118",
        "12",
      ],
      [
        "Alimentation Traoré, commande CMD-7Badalabougou",
        "1 ligne",
        "Jamais livrée",
        "CMD-7",
        "30/11/2026 16 h 45",
        "",
        "1",
      ],
      [
        "Boutique Sidibé, commande CMD-42Médina Coura",
        "3 lignes",
        "Jamais livrée",
        "CMD-42",
        "27/11/2026 10 h 00",
        "",
        "3",
      ],
    ]);
    // Les nombres s'alignent à droite.
    const [, reste, , , , , nombre] = within(lignes()[0]).getAllByRole("cell");
    expect(nombre.className).toContain("text-right");
    expect(reste.className).toContain("text-right");

    // Ce qui part : les commandes ouvertes du magasin courant, sans tri ni filtre choisis.
    expect(serveur.lectures).toEqual([
      { etat: "ouvertes", page: "1", par_page: "50", magasin: "1" },
    ]);
  });

  test("sans magasin courant : la colonne « Magasin », et tout le périmètre demandé", async () => {
    const serveur = fauxServeur(() =>
      json(
        200,
        page([commande({ magasin_nom: "Kalaban", magasin_code: "KAL" })]),
      ),
    );
    afficher("/livrer", { site: ENTREPOT });
    await screen.findByText("Commandes à livrer : 1");
    expect(entetes()).toEqual([
      "Client",
      "Reste à livrer",
      "État",
      "Commande",
      "Date",
      "Magasin",
      "Référence",
      "Lignes au total",
    ]);
    expect(cases(lignes()[0])[5]).toBe("Kalaban");
    expect(serveur.lectures[0]).not.toHaveProperty("magasin");
  });

  test("la ligne entière mène à l'écran de la livraison", async () => {
    fauxServeur(() => json(200, page(TROIS)));
    const routeur = afficher("/livrer");
    const lien = await screen.findByRole("link", {
      name: "Alimentation Traoré, commande CMD-7",
    });
    expect(lien.getAttribute("href")).toBe("/commandes/7/livraison");
    // Un seul lien par ligne, étiré sur elle (la ligne est son repère).
    expect(within(lignes()[1]).getAllByRole("link")).toEqual([lien]);
    expect(lien.className).toContain("after:absolute");
    expect(lignes()[1].className).toContain("relative");
    fireEvent.click(lien);
    await waitFor(() =>
      expect(routeur.state.location.pathname).toBe("/commandes/7/livraison"),
    );
  });

  test("l'état en mots suit « livraison_commencee », jamais « figee_le »", async () => {
    fauxServeur(() =>
      json(
        200,
        page([
          // Figée par une annulation seule : rien n'a été livré.
          commande({
            id: 1,
            numero: "CMD-1",
            figee_le: "2026-11-28T09:00:00Z",
          }),
          commande({ id: 2, numero: "CMD-2", livraison_commencee: true }),
        ]),
      ),
    );
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 2");
    expect(lignes().map((l) => cases(l)[2])).toEqual([
      "Jamais livrée",
      "Livrée en partie",
    ]);
  });

  test("aucune commande : le dit, avec ou sans filtre", async () => {
    fauxServeur(() => json(200, page([])));
    afficher("/livrer");
    await screen.findByText(/Aucune commande n'attend de livraison/);
    // Dans la carte, pas dans le menu : le lien qui suit la phrase.
    expect(
      within(screen.getByRole("main")).getByRole("link", {
        name: "Nouvelle commande",
      }),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();

    fireEvent.change(screen.getByLabelText("État"), {
      target: { value: "partielle" },
    });
    chercher();
    await screen.findByText(
      "Aucune commande à livrer du magasin Médine pour ces filtres.",
    );
  });

  test("plusieurs pages : « Suivantes » demande la page d'après", async () => {
    const serveur = fauxServeur(() => json(200, page(TROIS, { total: 120 })));
    afficher("/livrer");
    await screen.findByText("Page 1 sur 3");
    fireEvent.click(screen.getByRole("button", { name: "Suivantes" }));
    await screen.findByText("Page 2 sur 3");
    expect(serveur.lectures[1].page).toBe("2");
  });
});

describe("E-39 /livrer : le tri", () => {
  test("l'en-tête trié est celui que la réponse redit, défaut compris", async () => {
    fauxServeur(() => json(200, page(TROIS)));
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    expect(entete("Date").getAttribute("aria-sort")).toBe("ascending");
    expect(entete("Commande").hasAttribute("aria-sort")).toBe(false);
    expect(entete("Client").hasAttribute("aria-sort")).toBe(false);
    expect(
      screen.getByText("Tri : Date, du plus ancien au plus récent"),
    ).toBeTruthy();
  });

  test("seuls Commande, Date et Client se trient, par de vrais boutons", async () => {
    fauxServeur(() => json(200, page(TROIS)));
    afficher("/livrer", { site: ENTREPOT });
    await screen.findByText("Commandes à livrer : 3");
    const boutons = within(tableau()).getAllByRole("button");
    expect(boutons.map((b) => b.textContent)).toEqual([
      "Client",
      "Commande",
      "Date",
    ]);
    for (const bouton of boutons) {
      expect(bouton.tagName).toBe("BUTTON");
      expect(bouton.getAttribute("type")).toBe("button");
      expect(bouton.tabIndex).toBe(0);
    }
  });

  test("un clic sur un en-tête envoie « tri » et « sens » ; l'en-tête reflète la réponse et garde le focus", async () => {
    const serveur = fauxServeur((lecture) =>
      json(
        200,
        // Le serveur redit ce qu'il a appliqué ; l'ordre des lignes ne change pas ici.
        page(TROIS, {
          tri: (lecture.tri as PageCommandes["tri"]) ?? "date_reelle",
          sens: (lecture.sens as PageCommandes["sens"]) ?? "asc",
        }),
      ),
    );
    const routeur = afficher("/livrer");
    const client = await screen.findByRole("button", { name: "Client" });
    client.focus();
    fireEvent.click(client);
    await waitFor(() => expect(serveur.lectures).toHaveLength(2));
    // Une autre colonne que celle appliquée : croissant.
    expect(serveur.lectures[1]).toEqual({
      etat: "ouvertes",
      page: "1",
      par_page: "50",
      magasin: "1",
      tri: "client_nom",
      sens: "asc",
    });
    await waitFor(() =>
      expect(entete("Client").getAttribute("aria-sort")).toBe("ascending"),
    );
    expect(entete("Date").hasAttribute("aria-sort")).toBe(false);
    expect(screen.getByText("Tri : Client, de A à Z")).toBeTruthy();
    expect(routeur.state.location.search).toBe("?tri=client_nom&sens=asc");
    // Le même bouton, resté dans la page : le focus n'est pas tombé.
    expect(screen.getByRole("button", { name: "Client" })).toBe(client);
    expect(document.activeElement).toBe(client);
    // L'ordre affiché reste celui de la réponse : l'écran n'a rien trié.
    expect(lignes().map((l) => cases(l)[3])).toEqual([
      "CMD-50",
      "CMD-7",
      "CMD-42",
    ]);

    // Sur la colonne appliquée : le sens s'inverse.
    fireEvent.click(client);
    await waitFor(() => expect(serveur.lectures).toHaveLength(3));
    expect(serveur.lectures[2]).toMatchObject({
      tri: "client_nom",
      sens: "desc",
    });
    await waitFor(() =>
      expect(entete("Client").getAttribute("aria-sort")).toBe("descending"),
    );

    fireEvent.click(screen.getByRole("button", { name: "Commande" }));
    await waitFor(() => expect(serveur.lectures).toHaveLength(4));
    expect(serveur.lectures[3]).toMatchObject({ tri: "numero", sens: "asc" });
    await waitFor(() =>
      expect(
        screen.getByText("Tri : Commande, par numéro croissant"),
      ).toBeTruthy(),
    );
  });

  test("l'en-tête ne suit pas le clic mais la réponse", async () => {
    // Un serveur qui garde son ordre malgré la demande.
    const serveur = fauxServeur(() =>
      json(200, page(TROIS, { tri: "numero", sens: "desc" })),
    );
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    expect(entete("Commande").getAttribute("aria-sort")).toBe("descending");
    fireEvent.click(screen.getByRole("button", { name: "Client" }));
    await waitFor(() => expect(serveur.lectures).toHaveLength(2));
    await waitFor(() => expect(tableau().closest("[aria-busy]")).toBeNull());
    expect(entete("Commande").getAttribute("aria-sort")).toBe("descending");
    expect(entete("Client").hasAttribute("aria-sort")).toBe(false);
  });

  test("un tri repart de la première page", async () => {
    const serveur = fauxServeur(() => json(200, page(TROIS, { total: 120 })));
    afficher("/livrer");
    await screen.findByText("Page 1 sur 3");
    fireEvent.click(screen.getByRole("button", { name: "Suivantes" }));
    await screen.findByText("Page 2 sur 3");
    fireEvent.click(screen.getByRole("button", { name: "Client" }));
    await screen.findByText("Page 1 sur 3");
    expect(serveur.lectures.at(-1)).toMatchObject({
      tri: "client_nom",
      page: "1",
    });
  });
});

describe("E-39 /livrer : les filtres", () => {
  test("chaque filtre envoie son paramètre, à la validation seulement", async () => {
    const serveur = fauxServeur(() => json(200, page(TROIS)));
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    const filtres = screen.getByRole("search", {
      name: "Filtrer les commandes à livrer",
    });

    // Le client : cherché, puis choisi au clavier.
    const client = within(filtres).getByRole("combobox", { name: "Client" });
    fireEvent.change(client, { target: { value: "sid" } });
    await screen.findByRole("option", { name: /Boutique Sidibé/ });
    fireEvent.keyDown(client, { key: "Enter" });
    await within(filtres).findByRole("button", { name: "Changer de client" });

    fireEvent.change(within(filtres).getByLabelText("Numéro"), {
      target: { value: " CMD-42 " },
    });
    fireEvent.change(
      within(filtres).getByRole("searchbox", { name: "Référence" }),
      { target: { value: " 2026-1 " } },
    );
    fireEvent.change(within(filtres).getByLabelText("Du"), {
      target: { value: "2026-11-01" },
    });
    fireEvent.change(within(filtres).getByLabelText("Au"), {
      target: { value: "2026-11-30" },
    });
    const etat = within(filtres).getByLabelText("État");
    expect(
      within(etat)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Toutes", "Jamais livrées", "Livrées en partie"]);
    fireEvent.change(etat, { target: { value: "jamais" } });

    // Rien n'est parti à la frappe.
    expect(serveur.lectures).toHaveLength(1);
    // Entrée dans un champ valide le formulaire.
    fireEvent.submit(filtres);
    await waitFor(() => expect(serveur.lectures).toHaveLength(2));
    expect(serveur.lectures[1]).toEqual({
      etat: "ouvertes",
      page: "1",
      par_page: "50",
      magasin: "1",
      client: "7",
      numero: "CMD-42",
      reference: "2026-1",
      depuis: "2026-11-01",
      jusqua: "2026-11-30",
      livraison: "jamais",
    });

    fireEvent.change(etat, { target: { value: "partielle" } });
    chercher();
    await waitFor(() => expect(serveur.lectures).toHaveLength(3));
    expect(serveur.lectures[2].livraison).toBe("partielle");

    // « Tout afficher » efface chaque filtre, à l'écran et dans la requête.
    fireEvent.click(screen.getByRole("button", { name: "Tout afficher" }));
    await waitFor(() => expect(serveur.lectures).toHaveLength(4));
    expect(serveur.lectures[3]).toEqual(serveur.lectures[0]);
    expect(within(filtres).getByLabelText("Numéro")).toHaveProperty(
      "value",
      "",
    );
    expect(within(filtres).getByLabelText("Du")).toHaveProperty("value", "");
    expect(within(filtres).getByLabelText("Au")).toHaveProperty("value", "");
    expect(etat).toHaveProperty("value", "");
    expect(
      within(filtres).getByRole("combobox", { name: "Client" }),
    ).toHaveProperty("value", "");
    expect(screen.queryByRole("button", { name: "Tout afficher" })).toBeNull();
  });

  test("sur un écran étroit, les filtres attendent derrière « Filtrer » ; un filtre posé les garde à l'écran", async () => {
    fauxServeur(() => json(200, page(TROIS)));
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    const filtres = screen.getByRole("search", {
      name: "Filtrer les commandes à livrer",
    });
    const bouton = screen.getByRole("button", { name: "Filtrer" });
    // Le bouton n'existe que sous 640 px de fenêtre, où il cache le formulaire.
    expect(bouton.className).toContain("sm:hidden");
    expect(bouton.getAttribute("aria-expanded")).toBe("false");
    expect(bouton.getAttribute("aria-controls")).toBe(filtres.id);
    expect(filtres.className).toContain("max-sm:hidden");

    fireEvent.click(bouton);
    expect(bouton.getAttribute("aria-expanded")).toBe("true");
    expect(filtres.className).not.toContain("max-sm:hidden");
    fireEvent.click(bouton);
    expect(bouton.getAttribute("aria-expanded")).toBe("false");
    expect(filtres.className).toContain("max-sm:hidden");

    // Un filtre posé : plus de bouton pour le cacher, le formulaire reste.
    fireEvent.change(screen.getByLabelText("État"), {
      target: { value: "jamais" },
    });
    fireEvent.submit(filtres);
    await waitFor(() =>
      expect(screen.queryByRole("button", { name: "Filtrer" })).toBeNull(),
    );
    expect(filtres.className).not.toContain("max-sm:hidden");
    // « Tout afficher » rend le bouton ; les filtres qu'on vient d'utiliser restent ouverts.
    fireEvent.click(screen.getByRole("button", { name: "Tout afficher" }));
    const revenu = await screen.findByRole("button", { name: "Filtrer" });
    expect(revenu.getAttribute("aria-expanded")).toBe("true");
    expect(filtres.className).not.toContain("max-sm:hidden");
  });

  test("un filtre garde le tri choisi et repart de la première page", async () => {
    const serveur = fauxServeur(() => json(200, page(TROIS, { total: 120 })));
    afficher("/livrer?tri=numero&sens=desc");
    await screen.findByText("Page 1 sur 3");
    fireEvent.click(screen.getByRole("button", { name: "Suivantes" }));
    await screen.findByText("Page 2 sur 3");
    fireEvent.change(screen.getByLabelText("État"), {
      target: { value: "jamais" },
    });
    chercher();
    await waitFor(() => expect(serveur.lectures).toHaveLength(3));
    expect(serveur.lectures[2]).toMatchObject({
      tri: "numero",
      sens: "desc",
      livraison: "jamais",
      page: "1",
    });
  });

  test("pendant la lecture, la liste d'avant reste affichée et le champ garde le focus", async () => {
    let rendre: (reponse: Response) => void = () => {};
    const serveur = fauxServeur((_, rang) =>
      rang === 1
        ? json(200, page(TROIS))
        : new Promise<Response>((resolve) => {
            rendre = resolve;
          }),
    );
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    const numero = screen.getByLabelText("Numéro");
    numero.focus();
    fireEvent.change(numero, { target: { value: "42" } });
    chercher();
    await waitFor(() => expect(serveur.lectures).toHaveLength(2));
    // La réponse n'est pas arrivée : les trois commandes d'avant sont là.
    expect(lignes()).toHaveLength(3);
    expect(tableau().closest("[aria-busy='true']")).not.toBeNull();
    expect(screen.getByLabelText("Numéro")).toBe(numero);
    expect(document.activeElement).toBe(numero);

    rendre(json(200, page([commande()])));
    await screen.findByText("Commandes à livrer du magasin Médine : 1");
    expect(lignes()).toHaveLength(1);
  });

  test("un filtre refusé (422) se lit tout de suite, sous son champ, et le formulaire reste", async () => {
    const REFUS = "Numéro de commande invalide.";
    const serveur = fauxServeur((lecture) =>
      lecture.numero
        ? json(422, { detail: REFUS, champs: { numero: REFUS } })
        : json(200, page(TROIS)),
    );
    // Le client de l'application relance trois fois une lecture en échec : un
    // refus n'en est pas une, il ne doit ni attendre ni repartir.
    afficher("/livrer", { client: new QueryClient() });
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    const numero = screen.getByLabelText("Numéro");
    fireEvent.change(numero, { target: { value: "quarante" } });
    chercher();

    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toBe(`La recherche est refusée${REFUS}`);
    expect(serveur.lectures).toHaveLength(2);
    expect(screen.queryByRole("table")).toBeNull();
    // Le champ en défaut le dit, relié à son message.
    expect(screen.getByLabelText("Numéro")).toBe(numero);
    expect(numero.getAttribute("aria-invalid")).toBe("true");
    expect(
      (numero.getAttribute("aria-describedby") ?? "")
        .split(" ")
        .map((id) => document.getElementById(id)?.textContent),
    ).toEqual(["Par exemple CMD-42.", REFUS]);

    // Corrigé sur place : la liste revient.
    fireEvent.change(numero, { target: { value: "" } });
    chercher();
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(numero.hasAttribute("aria-invalid")).toBe(false);
  });

  test("un refus qui ne nomme aucun champ (période inversée) se lit dans l'alerte", async () => {
    const REFUS = "La période est inversée : « Du » vient après « Au ».";
    fauxServeur((lecture) =>
      lecture.depuis ? json(422, { detail: REFUS }) : json(200, page(TROIS)),
    );
    afficher("/livrer");
    await screen.findByText("Commandes à livrer du magasin Médine : 3");
    fireEvent.change(screen.getByLabelText("Du"), {
      target: { value: "2026-12-02" },
    });
    fireEvent.change(screen.getByLabelText("Au"), {
      target: { value: "2026-12-01" },
    });
    chercher();
    expect((await screen.findByRole("alert")).textContent).toContain(REFUS);
    expect(screen.getByLabelText("Du")).toHaveProperty("value", "2026-12-02");
    expect(screen.getByRole("button", { name: "Tout afficher" })).toBeTruthy();
  });
});

describe("E-39 : les lignes serrées d'une livraison", () => {
  const FICHE = {
    ...commande(),
    lignes: [
      {
        id: 1101,
        site_id: MAGASIN.id,
        site_code: MAGASIN.code,
        site_nom: MAGASIN.nom,
        article_id: 101,
        article_code: "RIZ-050",
        article_nom: "Riz brisé 50 kg",
        unite: "sac",
        quantite: "20.000",
        livre: "5.000",
        annule: "0.000",
        repris: "0.000",
        reste: "15.000",
      },
    ],
  };

  test("cases, champ, site et liste du superutilisateur : 36 px à la souris, 44 px au doigt ; nombres à droite", async () => {
    fauxServeur(() => json(200, page([])), { fiche: FICHE });
    afficher("/commandes/42/livraison", { superutilisateur: true });
    const champ = await screen.findByDisplayValue("15");
    const ligne = champ.closest("tr")!;
    const lesCases = within(ligne).getAllByRole("cell");
    // N°, Article, Commandé, Déjà livré, Reste, Site, À livrer.
    expect(lesCases).toHaveLength(7);
    for (const uneCase of lesCases) {
      expect(uneCase.className).toContain("px-2 py-1 align-middle");
    }
    // Les trois nombres lus et le champ s'alignent à droite.
    expect(
      lesCases
        .slice(2, 5)
        .map((c) => [
          c.className.includes("text-right"),
          within(c).getByText(/^\d+$/).className.includes("tabular-nums"),
        ]),
    ).toEqual([
      [true, true],
      [true, true],
      [true, true],
    ]);
    expect(lesCases.slice(2, 5).map((c) => c.lastChild?.textContent)).toEqual([
      "20",
      "5",
      "15",
    ]);
    expect(champ.className).toContain("text-right");

    // 44 px par défaut (le doigt), 36 px quand le pointeur est fin (la souris).
    const serre = (element: Element) => {
      expect(element.className).toContain("min-h-11");
      expect(element.className).toContain("pointer-fine:min-h-9");
    };
    serre(champ);
    serre(within(lesCases[5]).getByText("Magasin Médine").parentElement!);
    serre(await within(ligne).findByLabelText(/Livrer depuis/));
  });
});
