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
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { MESSAGE_RESEAU } from "@/stock/donnees";

// Écrans des rapports des commandes et des clients (E-9), réseau simulé :
// chaque requête est notée ; la réponse vient de la table selon le chemin.

const SITES = [
  {
    id: 3,
    code: "MED",
    nom: "Magasin Médine",
    nature: "magasin",
    archive: false,
    ecriture: true,
  },
  {
    id: 4,
    code: "DM1",
    nom: "Dépôt Médine 1",
    nature: "depot",
    archive: false,
    ecriture: true,
  },
  {
    id: 5,
    code: "SOG",
    nom: "Magasin Sogoniko",
    nature: "magasin",
    archive: false,
    ecriture: false,
  },
];

const SIDIBE = {
  id: 7,
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: false,
};

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Repondeur = (url: URL) => Response | Promise<Response>;

function simuler(reponses: Record<string, Repondeur>) {
  const requetes: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request | string) => {
      const url = new URL(
        typeof requete === "string" ? requete : requete.url,
        "http://localhost",
      );
      requetes.push(url);
      const reponse = reponses[url.pathname];
      if (!reponse) return json(404, { detail: "Introuvable." });
      return reponse(url);
    }),
  );
  return {
    requetes,
    vers: (chemin: string) => requetes.filter((u) => u.pathname === chemin),
  };
}

const ok = (corps: unknown) => () => json(200, corps);
const panne = () => Promise.reject(new TypeError("Failed to fetch"));

function afficher(chemin: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={routeur} />
    </QueryClientProvider>,
  );
  return routeur;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function ligneClient(i: number) {
  return {
    magasin_id: 3,
    magasin_code: "MED",
    magasin_nom: "Magasin Médine",
    article_id: i,
    article_code: `ART-${i}`,
    article_nom: `Article ${i}`,
    unite: "sac",
    commandee: "220.000",
    livre: "188.000",
    annule: "12.000",
    retourne: "2.000",
    reste: "20.000",
    commandes: 14,
  };
}

function pageClient(total: number, debut = 0, nombre = total) {
  return {
    client: { id: 7, nom: "Boutique Sidibé", quartier: "Niaréla" },
    depuis: "2026-11-01",
    jusqua: "2026-11-26",
    total,
    elements: Array.from({ length: nombre }, (_, i) =>
      ligneClient(debut + i + 1),
    ),
  };
}

function cellules(ligne: HTMLElement) {
  return within(ligne)
    .getAllByRole("cell")
    .map((c) => c.textContent);
}

// Page « Rapports »

test("la page Rapports range les rapports par section, chacun avec son écran", () => {
  simuler({});
  afficher("/rapports");
  expect(
    screen.getByRole("heading", { level: 1, name: "Rapports" }),
  ).toBeDefined();
  const section = screen
    .getByRole("heading", { name: "Commandes et clients" })
    .closest("section")!;
  const liens = within(section)
    .getAllByRole("link")
    .map((l) => [l.querySelector("span")!.textContent, l.getAttribute("href")]);
  // E-10 peut ajouter ses lignes : on vérifie les nôtres, pas la liste exacte.
  expect(liens).toEqual(
    expect.arrayContaining([
      ["Commandes et reste à livrer", "/rapports/commandes"],
      ["Rapport d'un client", "/rapports/client"],
      ["Clients par magasin", "/rapports/clients"],
    ]),
  );
  expect(screen.queryByText("À venir")).toBeNull();
});

// Rapport d'un client

test("sans client : l'écran le demande, n'interroge pas le rapport et n'offre pas l'export", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES) });
  afficher("/rapports/client");
  expect(
    await screen.findByText("Choisissez un client, puis « Afficher »."),
  ).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  expect(screen.getByRole("alert").textContent).toBe("Choisissez un client.");
  expect(reseau.vers("/api/rapports/client")).toHaveLength(0);
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
  expect(screen.queryByRole("button", { name: "Imprimer" })).toBeNull();
});

test("rapport d'un client : filtres envoyés, quantités telles que le serveur les rend", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
  });
  afficher("/rapports/client?client=7&depuis=2026-11-01&jusqua=2026-11-26");

  const ligne = (await screen.findByText("Article 1")).closest("tr")!;
  expect(cellules(ligne)).toEqual([
    "Magasin Médine",
    "Article 1ART-1",
    "sac",
    "220",
    "188",
    "12",
    "2",
    "20",
    "14",
  ]);
  const appel = reseau.vers("/api/rapports/client")[0];
  expect(Object.fromEntries(appel.searchParams)).toEqual({
    client: "7",
    depuis: "2026-11-01",
    jusqua: "2026-11-26",
    page: "1",
    par_page: "50",
  });
  expect(
    screen.getByText(
      "Boutique Sidibé, du 01/11/2026 au 26/11/2026, tous mes sites",
    ),
  ).toBeDefined();
  // le client de l'adresse s'affiche choisi, avec « Changer de client »
  expect(await screen.findByText("Niaréla, 76 12 34 56")).toBeDefined();
  expect(screen.getByRole("status").textContent).toBe(
    "1 ligne affichée sur 1.",
  );
});

test("choisir un client, un magasin et une période met les filtres dans l'adresse", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients": ok({ total: 1, elements: [SIDIBE] }),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
  });
  const routeur = afficher("/rapports/client");
  await screen.findByRole("option", { name: "Magasin Sogoniko" });
  // seuls les magasins : le dépôt n'est pas proposé
  expect(screen.queryByRole("option", { name: "Dépôt Médine 1" })).toBeNull();

  fireEvent.change(screen.getByRole("combobox", { name: "Client" }), {
    target: { value: "Sidi" },
  });
  fireEvent.click(
    await screen.findByRole("option", { name: /Boutique Sidibé/ }),
  );
  fireEvent.change(screen.getByLabelText("Magasin"), {
    target: { value: "5" },
  });
  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2026-11-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  await screen.findByText("Article 1");
  expect(routeur.state.location.search).toBe(
    "?client=7&site=5&depuis=2026-11-01",
  );
  expect(reseau.vers("/api/rapports/client")[0].searchParams.get("site")).toBe(
    "5",
  );
});

test("l'export demande le même rapport en .xlsx, sans pagination, et enregistre le fichier", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.xlsx": () =>
      new Response("PK", {
        status: 200,
        headers: {
          "Content-Disposition":
            'attachment; filename="client_7_2026-11-01_au_2026-11-26.xlsx"',
        },
      }),
  });
  const creer = vi.fn(() => "blob:fichier");
  const liberer = vi.fn();
  vi.stubGlobal(
    "URL",
    Object.assign(URL, { createObjectURL: creer, revokeObjectURL: liberer }),
  );
  const clic = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe("client_7_2026-11-01_au_2026-11-26.xlsx");
    });

  afficher(
    "/rapports/client?client=7&site=3&depuis=2026-11-01&jusqua=2026-11-26",
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );

  await waitFor(() => expect(clic).toHaveBeenCalledOnce());
  const appel = reseau.vers("/api/rapports/client.xlsx")[0];
  expect(Object.fromEntries(appel.searchParams)).toEqual({
    client: "7",
    site: "3",
    depuis: "2026-11-01",
    jusqua: "2026-11-26",
  });
  expect(creer).toHaveBeenCalledOnce();
  await waitFor(() => expect(liberer).toHaveBeenCalledWith("blob:fichier"), {
    timeout: 5_000,
  });
  expect(screen.queryByText(/L'export a échoué/)).toBeNull();
});

test("un export refusé par le serveur dit pourquoi", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.xlsx": () =>
      json(422, { detail: "Plus de 50 000 lignes : réduisez la période." }),
  });
  afficher("/rapports/client?client=7");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  expect((await screen.findByText(/L'export a échoué/)).textContent).toBe(
    "L'export a échoué. Plus de 50 000 lignes : réduisez la période.",
  );
});

test("un export sans réseau le dit, sans parler d'autre chose", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.xlsx": panne,
  });
  afficher("/rapports/client?client=7");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  expect((await screen.findByText(/L'export a échoué/)).textContent).toBe(
    `L'export a échoué. ${MESSAGE_RESEAU}`,
  );
});

test("client inconnu (404) : le message du serveur, ni tableau ni export", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/999": () => json(404, { detail: "Client inconnu." }),
    "/api/rapports/client": () => json(404, { detail: "Client inconnu." }),
  });
  afficher("/rapports/client?client=999");
  expect(await screen.findByText("Client inconnu.")).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
  // le client n'a pas pu être lu : la recherche reste offerte
  expect(screen.getByRole("combobox", { name: "Client" })).toBeDefined();
});

test("magasin hors de vos sites (403) : le message du serveur", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": () =>
      json(403, { detail: "Ce site ne fait pas partie de vos sites." }),
  });
  afficher("/rapports/client?client=7&site=99");
  expect(
    await screen.findByText("Ce site ne fait pas partie de vos sites."),
  ).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
});

test("période inversée (422) : le message du serveur", async () => {
  const detail =
    "La période est inversée : « depuis » doit précéder « jusqua ».";
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": () => json(422, { detail }),
  });
  afficher("/rapports/client?client=7&depuis=2026-11-30&jusqua=2026-11-01");
  expect(await screen.findByText(detail)).toBeDefined();
});

test("panne du réseau à la lecture : le message de la panne, pas un autre", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": panne,
  });
  afficher("/rapports/client?client=7");
  expect(await screen.findByText(MESSAGE_RESEAU)).toBeDefined();
});

test("aucune commande sur la période : l'écran le dit", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(0)),
  });
  afficher("/rapports/client?client=7");
  expect(
    await screen.findByText("Aucune commande de ce client sur cette période."),
  ).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});

test("adresse mal formée : client et dates ignorés, rien n'est demandé", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES) });
  afficher("/rapports/client?client=0x10&depuis=2026-13&jusqua=hier&site=abc");
  expect(
    await screen.findByText("Choisissez un client, puis « Afficher »."),
  ).toBeDefined();
  expect(reseau.vers("/api/rapports/client")).toHaveLength(0);
  expect(reseau.vers("/api/clients/16")).toHaveLength(0);
  expect((screen.getByLabelText("Du") as HTMLInputElement).value).toBe("");
  expect((screen.getByLabelText("Magasin") as HTMLSelectElement).value).toBe(
    "tous",
  );
});

test("« Afficher les suivants » demande la page 2", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": (url) =>
      json(
        200,
        url.searchParams.get("page") === "2"
          ? pageClient(60, 50, 10)
          : pageClient(60, 0, 50),
      ),
  });
  afficher("/rapports/client?client=7");
  fireEvent.click(
    await screen.findByRole("button", { name: "Afficher les suivants" }),
  );
  expect(await screen.findByText("Article 60")).toBeDefined();
  expect(reseau.vers("/api/rapports/client")[1].searchParams.get("page")).toBe(
    "2",
  );
  expect(screen.getByText("60 lignes affichées sur 60.")).toBeDefined();
});

// Commandes et reste à livrer

function ligneCommande(soldee: boolean) {
  return {
    commande_id: 42,
    commande_numero: "CMD-42",
    commande_reference: "FAC-2026-118",
    date_reelle: "2026-11-26T09:50:00Z",
    magasin_id: 3,
    magasin_code: "MED",
    magasin_nom: "Magasin Médine",
    client_id: 7,
    client_nom: "Boutique Sidibé",
    client_quartier: "Niaréla",
    article_id: 1,
    article_code: "RIZ-50",
    article_nom: "Riz brisé 50 kg",
    unite: "sac",
    commandee: "26.500",
    livre: "17.500",
    annule: "2.500",
    retourne: "0.000",
    reste: "6.500",
    soldee,
  };
}

test("commandes sans filtre : le serveur choisit (ouvertes, toute date), l'écran le dit", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/commandes": ok({
      depuis: null,
      jusqua: null,
      etat: "ouvertes",
      total: 1,
      elements: [ligneCommande(false)],
    }),
  });
  afficher("/rapports/commandes");

  const ligne = (await screen.findByText("Riz brisé 50 kg")).closest("tr")!;
  expect(cellules(ligne)).toEqual([
    "26/11/2026 09 h 50",
    "CMD-42",
    "FAC-2026-118",
    "Magasin Médine",
    "Boutique SidibéNiaréla",
    "Riz brisé 50 kgRIZ-50",
    "sac",
    "26,5",
    "17,5",
    "2,5",
    "0",
    "6,5",
    "Ouverte",
  ]);
  expect(
    within(ligne).getByRole("link", { name: "CMD-42" }).getAttribute("href"),
  ).toBe("/commandes/42");
  expect(
    Object.fromEntries(reseau.vers("/api/rapports/commandes")[0].searchParams),
  ).toEqual({
    page: "1",
    par_page: "50",
  });
  expect(
    screen.getByText("Commandes ouvertes, de toute date, tous mes sites"),
  ).toBeDefined();
});

test("commandes filtrées : filtres envoyés au serveur, export avec les mêmes", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/commandes": ok({
      depuis: "2026-11-01",
      jusqua: null,
      etat: "soldees",
      total: 1,
      elements: [ligneCommande(true)],
    }),
    "/api/rapports/commandes.xlsx": () =>
      json(403, { detail: "Ce site ne fait pas partie de vos sites." }),
  });
  afficher(
    "/rapports/commandes?site=3&client=7&etat=soldees&depuis=2026-11-01",
  );
  expect(await screen.findByText("Terminée")).toBeDefined();
  expect(
    Object.fromEntries(reseau.vers("/api/rapports/commandes")[0].searchParams),
  ).toEqual({
    site: "3",
    client: "7",
    etat: "soldees",
    depuis: "2026-11-01",
    page: "1",
    par_page: "50",
  });
  expect(
    await screen.findByText(
      "Commandes terminées, depuis le 01/11/2026, Magasin Médine, Boutique Sidibé",
    ),
  ).toBeDefined();
  expect((screen.getByLabelText("Commandes") as HTMLSelectElement).value).toBe(
    "soldees",
  );

  fireEvent.click(screen.getByRole("button", { name: "Exporter en Excel" }));
  expect((await screen.findByText(/L'export a échoué/)).textContent).toBe(
    "L'export a échoué. Ce site ne fait pas partie de vos sites.",
  );
  expect(
    Object.fromEntries(
      reseau.vers("/api/rapports/commandes.xlsx")[0].searchParams,
    ),
  ).toEqual({
    site: "3",
    client: "7",
    etat: "soldees",
    depuis: "2026-11-01",
  });
});

test("commandes : un état inconnu dans l'adresse n'est pas envoyé ; aucune ligne, l'écran le dit", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/commandes": ok({
      depuis: null,
      jusqua: null,
      etat: "ouvertes",
      total: 0,
      elements: [],
    }),
  });
  afficher("/rapports/commandes?etat=perdues&client=-3");
  expect(
    await screen.findByText("Aucune commande pour ces filtres."),
  ).toBeDefined();
  const appel = reseau.vers("/api/rapports/commandes")[0];
  expect(appel.searchParams.get("etat")).toBeNull();
  expect(appel.searchParams.get("client")).toBeNull();
});

test("commandes : un client de l'adresse illisible est signalé", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/8": () => json(404, { detail: "Client inconnu." }),
    "/api/rapports/commandes": ok({
      depuis: null,
      jusqua: null,
      etat: "ouvertes",
      total: 0,
      elements: [],
    }),
  });
  afficher("/rapports/commandes?client=8");
  expect(
    await screen.findByText(
      "Le client demandé n'a pas pu être lu. Client inconnu.",
    ),
  ).toBeDefined();
});

test("commandes : magasin hors de vos sites (403), le message du serveur, sans export", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/commandes": () =>
      json(403, { detail: "Ce site ne fait pas partie de vos sites." }),
  });
  afficher("/rapports/commandes?site=99");
  expect(
    await screen.findByText("Ce site ne fait pas partie de vos sites."),
  ).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
});

test("commandes : panne du réseau à la lecture", async () => {
  simuler({ "/api/sites": ok(SITES), "/api/rapports/commandes": panne });
  afficher("/rapports/commandes");
  expect(await screen.findByText(MESSAGE_RESEAU)).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
});

// Clients par magasin

const LIGNE_CLIENTS = {
  client_id: 7,
  client_nom: "Boutique Sidibé",
  client_quartier: "Niaréla",
  magasins: "MED, SOG",
  commandes: 14,
  commandes_ouvertes: 3,
  lignes_a_livrer: 1284,
  derniere_commande: "2026-11-26T09:50:00Z",
};

test("clients : une ligne par client, le nom mène à son rapport sur la même période", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/clients": ok({
      depuis: "2026-08-28",
      jusqua: null,
      total: 1,
      elements: [LIGNE_CLIENTS],
    }),
  });
  afficher("/rapports/clients?site=3");
  const ligne = (await screen.findByText("Boutique Sidibé")).closest("tr")!;
  expect(cellules(ligne)).toEqual([
    "Boutique Sidibé",
    "Niaréla",
    "MED, SOG",
    "14",
    "3",
    "1 284",
    "26/11/2026 09 h 50",
  ]);
  expect(within(ligne).getByRole("link").getAttribute("href")).toBe(
    "/rapports/client?client=7&site=3&depuis=2026-08-28",
  );
  expect(
    Object.fromEntries(reseau.vers("/api/rapports/clients")[0].searchParams),
  ).toEqual({ site: "3", page: "1", par_page: "50" });
  expect(
    screen.getByText("depuis le 28/08/2026, Magasin Médine"),
  ).toBeDefined();
});

test("clients : aucun client sur la période, l'écran le dit", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/clients": ok({
      depuis: "2026-08-28",
      jusqua: null,
      total: 0,
      elements: [],
    }),
  });
  afficher("/rapports/clients");
  expect(
    await screen.findByText("Aucun client n'a commandé sur cette période."),
  ).toBeDefined();
});

test("clients : magasin hors de vos sites (403), le message du serveur", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/clients": () =>
      json(403, { detail: "Ce site ne fait pas partie de vos sites." }),
  });
  afficher("/rapports/clients?site=99");
  expect(
    await screen.findByText("Ce site ne fait pas partie de vos sites."),
  ).toBeDefined();
  // le site demandé garde son option : la liste dit ce que l'écran demande
  expect((screen.getByLabelText("Magasin") as HTMLSelectElement).value).toBe(
    "99",
  );
});

// Relecture du 28 (points 1 à 7)

const PAGES_EN_DEUX: [
  string,
  string,
  (debut: number, nombre: number) => unknown,
][] = [
  [
    "/rapports/client?client=7",
    "/api/rapports/client",
    (d, n) => pageClient(60, d, n),
  ],
  [
    "/rapports/commandes",
    "/api/rapports/commandes",
    (d, n) => ({
      depuis: null,
      jusqua: null,
      etat: "ouvertes",
      total: 60,
      elements: Array.from({ length: n }, (_, i) => ({
        ...ligneCommande(false),
        commande_id: d + i + 1,
      })),
    }),
  ],
  [
    "/rapports/clients",
    "/api/rapports/clients",
    (d, n) => ({
      depuis: "2026-08-28",
      jusqua: null,
      total: 60,
      elements: Array.from({ length: n }, (_, i) => ({
        ...LIGNE_CLIENTS,
        client_id: d + i + 1,
      })),
    }),
  ],
];

test.each(PAGES_EN_DEUX)(
  "%s : après l'échec de la page 2, le message s'affiche et « Afficher les suivants » reste",
  async (adresse, chemin, page) => {
    simuler({
      "/api/sites": ok(SITES),
      "/api/clients/7": ok(SIDIBE),
      [chemin]: (url) =>
        url.searchParams.get("page") === "2"
          ? json(500, { detail: "Erreur du serveur." })
          : json(200, page(0, 50)),
    });
    afficher(adresse);
    fireEvent.click(
      await screen.findByRole("button", { name: "Afficher les suivants" }),
    );
    expect(
      await screen.findByText("La suite du rapport n'a pas pu être lue."),
    ).toBeDefined();
    expect(
      screen.getByRole("button", { name: "Afficher les suivants" }),
    ).toBeDefined();
    expect(screen.getAllByRole("row")).toHaveLength(51);
  },
);

test("un état qui vient des prototypes (« toString ») n'est pas envoyé", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/commandes": ok({
      depuis: null,
      jusqua: null,
      etat: "ouvertes",
      total: 0,
      elements: [],
    }),
  });
  afficher("/rapports/commandes?etat=toString");
  await screen.findByText("Aucune commande pour ces filtres.");
  expect(
    reseau.vers("/api/rapports/commandes")[0].searchParams.get("etat"),
  ).toBeNull();
});

test("une date impossible de l'adresse est ignorée : ni envoyée, ni gardée", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
  });
  const routeur = afficher("/rapports/client?client=7&depuis=2026-02-30");
  await screen.findByText("Article 1");
  expect(
    reseau.vers("/api/rapports/client")[0].searchParams.get("depuis"),
  ).toBeNull();
  await screen.findByText("Niaréla, 76 12 34 56");
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() =>
    expect(routeur.state.location.search).toBe("?client=7&site=tous"),
  );
});

test("une date tapée avant l'arrivée du client n'est pas effacée par sa réponse", async () => {
  let livrer: (r: Response) => void = () => {};
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": () => new Promise<Response>((r) => (livrer = r)),
    "/api/rapports/client": ok(pageClient(1)),
  });
  const routeur = afficher("/rapports/client?client=7");
  await screen.findByText("Article 1");
  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2026-11-01" },
  });
  livrer(json(200, SIDIBE));
  expect(await screen.findByText("Niaréla, 76 12 34 56")).toBeDefined();
  expect((screen.getByLabelText("Du") as HTMLInputElement).value).toBe(
    "2026-11-01",
  );
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() =>
    expect(routeur.state.location.search).toBe(
      "?client=7&site=tous&depuis=2026-11-01",
    ),
  );
});

test("rapport d'un client : la lecture du client en échec est signalée", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": () => json(500, { detail: "Erreur du serveur." }),
    "/api/rapports/client": ok(pageClient(1)),
  });
  afficher("/rapports/client?client=7");
  expect(
    await screen.findByText(
      "Le client demandé n'a pas pu être lu. Erreur du serveur.",
    ),
  ).toBeDefined();
  expect(screen.getByText("Article 1")).toBeDefined();
});

test("un export en 500 sans message lisible dit que le serveur a répondu par une erreur", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.xlsx": () =>
      new Response("<html>Server Error</html>", {
        status: 500,
        headers: { "Content-Type": "text/html" },
      }),
  });
  afficher("/rapports/client?client=7");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  expect((await screen.findByText(/L'export a échoué/)).textContent).toBe(
    "L'export a échoué. Le serveur a répondu par une erreur (500). Réessayez plus tard.",
  );
});

test.each([
  [401, "Vous n'êtes pas connecté."],
  [404, "Client inconnu."],
])("un export en %i affiche le message du serveur", async (statut, detail) => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.xlsx": () => json(statut, { detail }),
  });
  afficher("/rapports/client?client=7");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  expect((await screen.findByText(/L'export a échoué/)).textContent).toBe(
    `L'export a échoué. ${detail}`,
  );
});

test("un double clic sur l'export ne demande le fichier qu'une fois", async () => {
  let livrer: (r: Response) => void = () => {};
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.xlsx": () =>
      new Promise<Response>((r) => (livrer = r)),
  });
  afficher("/rapports/client?client=7");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  const enCours = await screen.findByRole("button", {
    name: "Export en cours…",
  });
  expect((enCours as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(enCours);
  expect(reseau.vers("/api/rapports/client.xlsx")).toHaveLength(1);
  livrer(json(422, { detail: "Trop de lignes." }));
  expect(await screen.findByText(/L'export a échoué/)).toBeDefined();
});

test("« Imprimer » envoie le format et les filtres du rapport au serveur", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.pdf": () =>
      json(422, { detail: "Le PDF dépasse 5 000 lignes." }),
  });
  afficher("/rapports/client?client=7");
  const bouton = await screen.findByRole("button", { name: "Imprimer" });
  fireEvent.click(bouton);
  fireEvent.click(screen.getByRole("button", { name: "A5" }));
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    "Le PDF dépasse 5 000 lignes.",
  );
  const parametres = reseau.vers("/api/rapports/client.pdf")[0]?.searchParams;
  expect(parametres?.get("format")).toBe("a5");
  expect(parametres?.get("client")).toBe("7");
  expect(screen.queryByTitle(/Aperçu PDF/)).toBeNull();
});

test("l’aperçu A4 et A5 reste dans le même onglet", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok(SIDIBE),
    "/api/rapports/client": ok(pageClient(1)),
    "/api/rapports/client.pdf": () =>
      new Response("%PDF-1.4", {
        headers: {
          "Content-Type": "application/pdf",
          "Content-Disposition": 'inline; filename="rapport-client.pdf"',
        },
      }),
  });
  const ouvrir = vi.fn();
  const liberer = vi.fn();
  const creer = vi
    .fn()
    .mockReturnValueOnce("blob:a4")
    .mockReturnValueOnce("blob:a5");
  vi.stubGlobal("open", ouvrir);
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = creer;
      static revokeObjectURL = liberer;
    },
  );
  afficher("/rapports/client?client=7");
  fireEvent.click(await screen.findByRole("button", { name: "Imprimer" }));
  fireEvent.click(screen.getByRole("button", { name: "A4" }));
  expect((await screen.findByTitle("Aperçu PDF A4")).getAttribute("src")).toBe(
    "blob:a4",
  );
  fireEvent.click(screen.getByRole("button", { name: "A5" }));
  expect((await screen.findByTitle("Aperçu PDF A5")).getAttribute("src")).toBe(
    "blob:a5",
  );
  expect(
    screen
      .getByRole("link", { name: "Télécharger le PDF" })
      .getAttribute("download"),
  ).toBe("rapport-client.pdf");
  expect(ouvrir).not.toHaveBeenCalled();
  await waitFor(() => expect(liberer).toHaveBeenCalledWith("blob:a4"));
  fireEvent.click(screen.getByRole("button", { name: "Fermer" }));
  await waitFor(() => expect(liberer).toHaveBeenCalledWith("blob:a5"));
});

test("le rapport d'un client archivé s'affiche comme les autres", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/clients/7": ok({ ...SIDIBE, archive: true }),
    "/api/rapports/client": ok(pageClient(1)),
  });
  afficher("/rapports/client?client=7");
  expect(await screen.findByText("Article 1")).toBeDefined();
  expect(await screen.findByText("Niaréla, 76 12 34 56")).toBeDefined();
  expect(
    screen.getByRole("button", { name: "Exporter en Excel" }),
  ).toBeDefined();
});
