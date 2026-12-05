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
import { jourABamako, periodeDuRaccourci } from "./journal";

// Journal des mouvements peaufiné (E-32 ; A-26, A-27), réseau simulé. Le faux
// serveur rend ce que rend le vrai (`backend/rapports/api.py`, `LigneJournal`,
// `PageJournal`, `PageAuteurs`) ; il ne filtre ni ne calcule : l'écran doit
// envoyer chaque filtre et montrer chaque valeur telle qu'elle arrive.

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
    code: "EM1",
    nom: "Entrepôt Médine 1",
    nature: "depot",
    archive: false,
    ecriture: true,
    magasin: 3,
  },
];

const AUTEURS = {
  total: 2,
  elements: [
    { id: 5, identifiant: "awa" },
    { id: 8, identifiant: "moussa" },
  ],
};

const RIZ = {
  id: 12,
  code: "RIZ-50",
  nom: "Riz brisé 50 kg",
  unite: "sac",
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
    vers: (chemin: string) => requetes.filter((u) => u.pathname === chemin),
  };
}

const ok = (corps: unknown) => () => json(200, corps);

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
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const parametres = (url: URL | undefined) =>
  Object.fromEntries(url?.searchParams ?? []);

const adresse = (routeur: ReturnType<typeof afficher>) =>
  Object.fromEntries(new URLSearchParams(routeur.state.location.search));

/** Une ligne telle que le serveur d'A-27 la rend : une livraison de 12, sans document lu. */
function ligne(i: number, surcharge: Record<string, unknown> = {}) {
  return {
    mouvement_id: i,
    date_reelle: "2026-11-26T09:50:00Z",
    site_id: 3,
    site_code: "MED",
    site_nom: "Magasin Médine",
    article_id: 12,
    article_code: "RIZ-50",
    article_nom: "Riz brisé 50 kg",
    quantite: "-12.000",
    entree: "0.000",
    sortie: "-12.000",
    stock_apres: null,
    en_transit: false,
    nature: "livraison",
    nature_libelle: "livraison",
    operation_id: 900 + i,
    numero: `LIV-${900 + i}`,
    commande_id: null,
    commande_numero: null,
    client_id: null,
    client_nom: null,
    deplacement_id: null,
    deplacement_numero: null,
    origine_code: null,
    origine_nom: null,
    destination_code: null,
    destination_nom: null,
    annule_operation_id: null,
    annule_numero: null,
    document_etat: null,
    remplacant_operation_id: null,
    remplacant_numero: null,
    auteur: "awa",
    date_saisie: "2026-11-26T09:51:00Z",
    saisi_apres_coup: false,
    motif: "",
    reference: "",
    ...surcharge,
  };
}

function page(elements: unknown[], entete: Record<string, unknown> = {}) {
  return {
    depuis: "2026-08-28",
    jusqua: "2026-11-26",
    total: elements.length,
    tri: "date_reelle",
    sens: "desc",
    groupe: null,
    sous_totaux: null,
    totaux: null,
    elements,
    ...entete,
  };
}

function reseauDuJournal(
  elements: unknown[],
  entete: Record<string, unknown> = {},
  autres: Record<string, Repondeur> = {},
) {
  return simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    "/api/rapports/mouvements/auteurs": ok(AUTEURS),
    "/api/rapports/mouvements": ok(page(elements, entete)),
    ...autres,
  });
}

const entetes = () =>
  screen.getAllByRole("columnheader").map((e) => e.textContent);

const lignesDuTableau = () => screen.getAllByRole("row").slice(1);

const cellules = (rang: HTMLElement) =>
  within(rang)
    .getAllByRole("cell")
    .map((c) => c.textContent);

// Critère 1 : chaque filtre envoyé au serveur, gardé dans l'adresse, repris
// par l'export.

test("filtres : ceux de l'adresse partent au serveur, se relisent dans le formulaire et dans l'export Excel", async () => {
  const reseau = reseauDuJournal(
    [ligne(1)],
    {},
    {
      "/api/rapports/mouvements.xlsx": () =>
        new Response("PK", { status: 200 }),
    },
  );
  vi.stubGlobal(
    "URL",
    Object.assign(URL, {
      createObjectURL: vi.fn(() => "blob:fichier"),
      revokeObjectURL: vi.fn(),
    }),
  );
  const clic = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => {});
  afficher(
    "/rapports/mouvements?site=4&magasin=3&auteur=8&commande=CMD-42&reference=BL-7&apres_coup=true",
  );
  await screen.findByText("1 mouvement affiché sur 1.");

  const filtres = {
    site: "4",
    magasin: "3",
    auteur: "8",
    commande: "CMD-42",
    reference: "BL-7",
    apres_coup: "true",
  };
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    ...filtres,
    page: "1",
    par_page: "50",
  });
  // Le formulaire dit ce que l'écran a demandé.
  expect(
    (screen.getByLabelText("Magasin et ses entrepôts") as HTMLSelectElement)
      .selectedOptions[0].textContent,
  ).toBe("Magasin Médine");
  await waitFor(() =>
    expect(
      (screen.getByLabelText("Auteur") as HTMLSelectElement).selectedOptions[0]
        .textContent,
    ).toBe("moussa"),
  );
  expect(screen.getByLabelText("Numéro de commande")).toHaveProperty(
    "value",
    "CMD-42",
  );
  expect(screen.getByLabelText("Référence")).toHaveProperty("value", "BL-7");
  expect(screen.getByLabelText(/saisis après coup/)).toHaveProperty(
    "checked",
    true,
  );
  // Le sous-titre aussi, en mots.
  expect(
    screen.getByText(
      /Entrepôt Médine 1, Magasin Médine et ses entrepôts, par moussa, commande CMD-42, référence « BL-7 », saisis après coup$/,
    ),
  ).toBeDefined();

  fireEvent.click(screen.getByRole("button", { name: "Exporter en Excel" }));
  await waitFor(() => expect(clic).toHaveBeenCalledOnce());
  expect(parametres(reseau.vers("/api/rapports/mouvements.xlsx")[0])).toEqual(
    filtres,
  );
});

test.each([
  {
    nom: "magasin et ses entrepôts",
    choisir: () =>
      fireEvent.change(screen.getByLabelText("Magasin et ses entrepôts"), {
        target: { value: "3" },
      }),
    attendu: { magasin: "3" },
  },
  {
    nom: "auteur",
    choisir: () =>
      fireEvent.change(screen.getByLabelText("Auteur"), {
        target: { value: "8" },
      }),
    attendu: { auteur: "8" },
  },
  {
    nom: "numéro de commande",
    choisir: () =>
      fireEvent.change(screen.getByLabelText("Numéro de commande"), {
        target: { value: " CMD-42 " },
      }),
    attendu: { commande: "CMD-42" },
  },
  {
    nom: "référence",
    choisir: () =>
      fireEvent.change(screen.getByLabelText("Référence"), {
        target: { value: "conteneur 12" },
      }),
    attendu: { reference: "conteneur 12" },
  },
  {
    nom: "saisis après coup",
    choisir: () => fireEvent.click(screen.getByLabelText(/saisis après coup/)),
    attendu: { apres_coup: "true" },
  },
])(
  "filtre « $nom » : rien ne part avant « Afficher », puis il part au serveur et reste dans l'adresse",
  async ({ choisir, attendu }) => {
    const reseau = reseauDuJournal([ligne(1)]);
    const routeur = afficher("/rapports/mouvements?tri=auteur&sens=desc");
    await screen.findByText("1 mouvement affiché sur 1.");
    await screen.findByRole("option", { name: "moussa" });

    choisir();
    expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

    await waitFor(() =>
      expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(2),
    );
    expect(parametres(reseau.vers("/api/rapports/mouvements")[1])).toEqual({
      ...attendu,
      tri: "auteur",
      sens: "desc",
      page: "1",
      par_page: "50",
    });
    expect(adresse(routeur)).toEqual({
      site: "tous",
      ...attendu,
      tri: "auteur",
      sens: "desc",
    });
  },
);

test("filtres : décocher « saisis après coup » et vider les textes les retire de l'adresse", async () => {
  const reseau = reseauDuJournal([ligne(1)]);
  const routeur = afficher(
    "/rapports/mouvements?commande=CMD-42&reference=BL-7&apres_coup=true&magasin=3&auteur=5",
  );
  await screen.findByText("1 mouvement affiché sur 1.");
  fireEvent.click(screen.getByLabelText(/saisis après coup/));
  fireEvent.change(screen.getByLabelText("Numéro de commande"), {
    target: { value: "" },
  });
  fireEvent.change(screen.getByLabelText("Référence"), {
    target: { value: "   " },
  });
  fireEvent.change(screen.getByLabelText("Magasin et ses entrepôts"), {
    target: { value: "" },
  });
  fireEvent.change(screen.getByLabelText("Auteur"), { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() => expect(adresse(routeur)).toEqual({ site: "tous" }));
  await waitFor(() =>
    expect(parametres(reseau.vers("/api/rapports/mouvements").at(-1))).toEqual({
      page: "1",
      par_page: "50",
    }),
  );
});

test("auteur : la liste vient du serveur, en une lecture ; les magasins seuls pour « magasin et ses entrepôts »", async () => {
  const reseau = reseauDuJournal([ligne(1)]);
  afficher("/rapports/mouvements");
  await screen.findByRole("option", { name: "moussa" });
  expect(
    within(screen.getByLabelText("Auteur"))
      .getAllByRole("option")
      .map((o) => o.textContent),
  ).toEqual(["Tout le monde", "awa", "moussa"]);
  expect(
    parametres(reseau.vers("/api/rapports/mouvements/auteurs")[0]),
  ).toEqual({ par_page: "200" });
  expect(
    within(screen.getByLabelText("Magasin et ses entrepôts"))
      .getAllByRole("option")
      .map((o) => o.textContent),
  ).toEqual(["Tous les magasins", "Magasin Médine"]);
});

test("auteur : un auteur de l'adresse absent de la liste garde son option, le serveur juge", async () => {
  const reseau = reseauDuJournal([]);
  afficher("/rapports/mouvements?auteur=77&magasin=9");
  await screen.findByRole("option", { name: "moussa" });
  expect(
    (screen.getByLabelText("Auteur") as HTMLSelectElement).selectedOptions[0]
      .textContent,
  ).toBe("Auteur n° 77");
  expect(
    (screen.getByLabelText("Magasin et ses entrepôts") as HTMLSelectElement)
      .selectedOptions[0].textContent,
  ).toBe("Site n° 9");
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toMatchObject({
    auteur: "77",
    magasin: "9",
  });
});

test("auteur : la liste en panne se dit sous le champ, le journal s'affiche quand même", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements/auteurs": () =>
      json(403, { detail: "Vous n'avez pas le droit de faire ce geste." }),
    "/api/rapports/mouvements": ok(page([ligne(1)])),
  });
  afficher("/rapports/mouvements?auteur=5");
  const message = await screen.findByText(
    "La liste des auteurs n'a pas pu être lue. Vous n'avez pas le droit de faire ce geste.",
  );
  expect(message.getAttribute("role")).toBe("alert");
  expect(screen.getByLabelText("Auteur").getAttribute("aria-describedby")).toBe(
    message.id,
  );
  expect(await screen.findByText("1 mouvement affiché sur 1.")).toBeDefined();
});

test("filtres : une valeur mal formée de l'adresse ne part pas", async () => {
  const reseau = reseauDuJournal([]);
  afficher("/rapports/mouvements?magasin=abc&apres_coup=oui&commande=%20");
  await screen.findByText("Aucun mouvement pour ces filtres.");
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    page: "1",
    par_page: "50",
  });
  expect(screen.getByLabelText(/saisis après coup/)).toHaveProperty(
    "checked",
    false,
  );
});

test("filtres : le serveur juge le numéro de commande (422), son message s'affiche", async () => {
  const refus = "Numéro de commande illisible : attendu « CMD-42 » ou « 42 ».";
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements/auteurs": ok(AUTEURS),
    "/api/rapports/mouvements": () => json(422, { detail: refus }),
  });
  afficher("/rapports/mouvements?commande=quarante");
  expect(await screen.findByText(refus)).toBeDefined();
  // L'écran n'a rien jugé : la valeur est partie telle quelle.
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0]).commande).toBe(
    "quarante",
  );
});

// Critère 2 : colonnes et mentions lues dans la réponse.

test("colonnes : « Entrée » et « Sortie » telles que le serveur les rend, sans « Stock après » ni totaux s'il ne les rend pas", async () => {
  reseauDuJournal([
    ligne(1),
    ligne(2, { quantite: "40.500", entree: "40.500", sortie: "0.000" }),
  ]);
  afficher("/rapports/mouvements");
  await screen.findByText("2 mouvements affichés sur 2.");
  expect(entetes()).toEqual([
    "Geste",
    "Date du geste",
    "Site",
    "Article",
    "Entrée",
    "Sortie",
    "Par",
  ]);
  const [sortie, entree] = lignesDuTableau();
  expect(cellules(sortie).slice(4)).toEqual(["0", "-12", "awa"]);
  expect(cellules(entree).slice(4)).toEqual(["40,5", "0", "awa"]);
  expect(screen.queryByText("Totaux de la période")).toBeNull();
  expect(screen.queryByText(/Stock après/)).toBeNull();
});

test("colonnes : « Stock après » et les totaux de la période quand le serveur les rend", async () => {
  reseauDuJournal(
    [
      ligne(2, { stock_apres: "88.000" }),
      ligne(1, {
        quantite: "100.000",
        entree: "100.000",
        sortie: "0.000",
        stock_apres: "100.000",
      }),
    ],
    { totaux: { entrees: "1100.000", sorties: "-12.500" } },
  );
  afficher("/rapports/mouvements?site=3&article=12");
  await screen.findByText("2 mouvements affichés sur 2.");
  expect(entetes()).toEqual([
    "Geste",
    "Date du geste",
    "Site",
    "Article",
    "Entrée",
    "Sortie",
    "Stock après",
    "Par",
  ]);
  // Lu ligne à ligne, dans l'ordre du serveur : l'écran n'additionne rien.
  expect(lignesDuTableau().map((l) => cellules(l).slice(4, 7))).toEqual([
    ["0", "-12", "88"],
    ["100", "0", "100"],
  ]);
  // « Stock après » ne se trie pas (T891) : ce n'est pas un bouton.
  expect(screen.queryByRole("button", { name: "Stock après" })).toBeNull();

  const totaux = screen.getByRole("region", { name: "Totaux de la période" });
  expect(
    within(totaux)
      .getAllByRole("term")
      .map((t) => t.textContent),
  ).toEqual(["Entrées", "Sorties"]);
  expect(
    within(totaux)
      .getAllByRole("definition")
      .map((d) => d.textContent),
  ).toEqual(["1 100", "-12,5"]);
});

test("colonnes : un clic sur « Entrée » ou « Sortie » demande ce tri au serveur", async () => {
  const reseau = reseauDuJournal([ligne(1)]);
  const routeur = afficher("/rapports/mouvements");
  fireEvent.click(await screen.findByRole("button", { name: "Sortie" }));
  await waitFor(() =>
    expect(adresse(routeur)).toEqual({ tri: "sortie", sens: "asc" }),
  );
  await waitFor(() =>
    expect(
      parametres(reseau.vers("/api/rapports/mouvements").at(-1)),
    ).toMatchObject({ tri: "sortie", sens: "asc" }),
  );
  expect(screen.getByRole("button", { name: "Entrée" })).toBeDefined();
});

test("sous-totaux : chaque groupe dit ses entrées et ses sorties, calculées par le serveur", async () => {
  reseauDuJournal(
    [
      ligne(2, { groupe: "2026-11-26", groupe_libelle: "2026-11-26" }),
      ligne(1, { groupe: "2026-11-26", groupe_libelle: "2026-11-26" }),
    ],
    {
      total: 14,
      groupe: "jour",
      sous_totaux: [
        {
          groupe: "2026-11-26",
          libelle: "2026-11-26",
          lignes: 14,
          commandes: null,
          quantites: {
            quantite: "-7.000",
            entree: "5.000",
            sortie: "-12.000",
          },
        },
      ],
    },
  );
  afficher("/rapports/mouvements?article=12&groupe=jour");
  const titre = await screen.findByRole("rowheader", { name: /2026-11-26/ });
  expect(titre.textContent).toBe(
    "2026-11-2614 lignes en tout ; Quantité : sort 7 ; Entrée : 5 ; Sortie : -12",
  );
  // La ligne du groupe couvre toutes les colonnes du journal.
  expect(titre.getAttribute("colspan")).toBe("7");
});

test("sous le geste : la commande et son client, avec le lien de la commande", async () => {
  reseauDuJournal([
    ligne(1, {
      commande_id: 42,
      commande_numero: "CMD-42",
      client_id: 7,
      client_nom: "Boutique Sidibé",
    }),
  ]);
  afficher("/rapports/mouvements");
  await screen.findByText("1 mouvement affiché sur 1.");
  const geste = within(lignesDuTableau()[0]).getAllByRole("cell")[0];
  expect(
    within(geste).getByRole("link", { name: "CMD-42" }).getAttribute("href"),
  ).toBe("/commandes/42");
  expect(within(geste).getByText(/Boutique Sidibé/).textContent).toBe(
    "Commande CMD-42, Boutique Sidibé",
  );
  // Le geste lui-même garde son lien vers l'opération.
  expect(
    within(geste)
      .getByRole("link", { name: "livraison LIV-901" })
      .getAttribute("href"),
  ).toBe("/operations/901");
});

test("sous le geste : un déplacement se dit « de A vers B », avec son numéro et son lien", async () => {
  reseauDuJournal([
    ligne(1, {
      nature: "envoi",
      nature_libelle: "envoi",
      numero: "ENV-901",
      deplacement_id: 7,
      deplacement_numero: "DPL-7",
      origine_code: "MED",
      origine_nom: "Magasin Médine",
      destination_code: "EM1",
      destination_nom: "Entrepôt Médine 1",
    }),
    // Un envoi d'avant l'ADR 0024 : le serveur ne rend pas de déplacement.
    ligne(2, {
      nature: "envoi",
      nature_libelle: "envoi",
      numero: "ENV-902",
      origine_code: "MED",
      origine_nom: "Magasin Médine",
      destination_code: "EM1",
      destination_nom: "Entrepôt Médine 1",
    }),
  ]);
  afficher("/rapports/mouvements");
  await screen.findByText("2 mouvements affichés sur 2.");
  const [recent, ancien] = lignesDuTableau().map(
    (l) => within(l).getAllByRole("cell")[0],
  );
  expect(
    within(recent).getByRole("link", { name: "DPL-7" }).getAttribute("href"),
  ).toBe("/deplacements/7");
  expect(within(recent).getByText(/vers/).textContent).toBe(
    "Déplacement DPL-7, de Magasin Médine vers Entrepôt Médine 1",
  );
  expect(within(ancien).getByText(/vers/).textContent).toBe(
    "Marchandise déplacée de Magasin Médine vers Entrepôt Médine 1",
  );
  expect(within(ancien).getAllByRole("link")).toHaveLength(1);
});

test("sous le geste : le motif, la référence, la date de saisie et « saisi après coup » en mots", async () => {
  reseauDuJournal([
    ligne(1, {
      motif: "Sac déchiré",
      reference: "BL-7",
      date_saisie: "2026-11-28T08:02:00Z",
      saisi_apres_coup: true,
    }),
    ligne(2),
  ]);
  afficher("/rapports/mouvements");
  await screen.findByText("2 mouvements affichés sur 2.");
  const [apresCoup, leJourMeme] = lignesDuTableau().map(
    (l) => within(l).getAllByRole("cell")[0],
  );
  expect(
    within(apresCoup)
      .getAllByRole("listitem")
      .map((li) => li.textContent),
  ).toEqual([
    "Référence : BL-7",
    "Motif : Sac déchiré",
    "Saisi le 28/11/2026 08 h 02 Saisi après coup",
  ]);
  // Le serveur dit « saisi le jour même » : l'écran ne compare pas les dates.
  expect(
    within(leJourMeme)
      .getAllByRole("listitem")
      .map((li) => li.textContent),
  ).toEqual(["Saisi le 26/11/2026 09 h 51"]);
});

test("sous le geste : un document remplacé ou contre-passé se dit en mots, avec le lien de son remplaçant", async () => {
  reseauDuJournal([
    ligne(1, {
      document_etat: "remplacé",
      remplacant_operation_id: 950,
      remplacant_numero: "LIV-950",
    }),
    ligne(2, { document_etat: "contre-passé" }),
    ligne(3, {
      nature: "contre_passation",
      nature_libelle: "contre-passation",
      numero: "CPA-903",
      quantite: "12.000",
      entree: "12.000",
      sortie: "0.000",
      annule_operation_id: 901,
      annule_numero: "LIV-901",
    }),
  ]);
  afficher("/rapports/mouvements");
  await screen.findByText("3 mouvements affichés sur 3.");
  const [remplace, contrePasse, contrePassation] = lignesDuTableau().map(
    (l) => within(l).getAllByRole("cell")[0],
  );
  expect(within(remplace).getByText(/remplacé/).textContent).toBe(
    "Document remplacé",
  );
  expect(
    within(remplace)
      .getByText(/remplacé/)
      .closest("li")?.textContent,
  ).toBe("Document remplacé par LIV-950");
  expect(
    within(remplace)
      .getByRole("link", { name: "LIV-950" })
      .getAttribute("href"),
  ).toBe("/operations/950");
  expect(
    within(contrePasse)
      .getByText(/contre-passé/)
      .closest("li")?.textContent,
  ).toBe("Document contre-passé");
  expect(within(contrePasse).getAllByRole("link")).toHaveLength(1);
  expect(
    within(contrePassation)
      .getByRole("link", { name: "LIV-901" })
      .getAttribute("href"),
  ).toBe("/operations/901");
  expect(within(contrePassation).getByText(/Annule/).textContent).toBe(
    "Annule LIV-901",
  );
});

// E-48 (ADR 0024) : la mention ne dit plus « transit » ; la quantité reste.
test("une ligne que le serveur rend en transit n'a ni entrée ni sortie : sa quantité se dit en mots sous le geste, sans le mot « transit »", async () => {
  reseauDuJournal([
    ligne(1, {
      quantite: "5.000",
      entree: null,
      sortie: null,
      en_transit: true,
    }),
  ]);
  afficher("/rapports/mouvements");
  await screen.findByText("1 mouvement affiché sur 1.");
  const rang = lignesDuTableau()[0];
  expect(cellules(rang).slice(4)).toEqual(["", "", "awa"]);
  expect(within(rang).getByText(/Ne change pas le stock/).textContent).toBe(
    "Ne change pas le stock : entre 5",
  );
  expect(screen.getByRole("main").textContent).not.toMatch(/transit/i);
});

test("corrections : une ligne rendue en transit garde sa quantité, sans le mot « transit » (E-48)", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/corrections": ok(
      page([
        ligne(1, {
          nature: "correction",
          nature_libelle: "correction",
          numero: "COR-901",
          quantite: "5.000",
          entree: null,
          sortie: null,
          en_transit: true,
        }),
      ]),
    ),
  });
  afficher("/rapports/corrections");
  await screen.findByText("1 correction affichée sur 1.");
  expect(cellules(lignesDuTableau()[0])[4]).toBe(
    "entre 5ne change pas le stock",
  );
  expect(screen.getByRole("main").textContent).not.toMatch(/transit/i);
});

test("aucun signe dessiné dans les lignes ni dans les totaux : l'état se dit en mots (ADR 0021)", async () => {
  reseauDuJournal(
    [
      ligne(1, {
        saisi_apres_coup: true,
        document_etat: "remplacé",
        remplacant_operation_id: 950,
        remplacant_numero: "LIV-950",
        stock_apres: "88.000",
      }),
    ],
    { totaux: { entrees: "0.000", sorties: "-12.000" } },
  );
  afficher("/rapports/mouvements?site=3&article=12");
  await screen.findByText("1 mouvement affiché sur 1.");
  expect(lignesDuTableau()[0].querySelector("svg, img")).toBeNull();
  expect(
    screen
      .getByRole("region", { name: "Totaux de la période" })
      .querySelector("svg, img"),
  ).toBeNull();
});

// Critère 3 : raccourcis de période, dates du calendrier à Bamako.

test("raccourcis : le jour est celui de Bamako, quel que soit le fuseau du poste", () => {
  // 23 h 30 à Bamako le 30 novembre : déjà le 1er décembre à Tokyo.
  vi.stubEnv("TZ", "Asia/Tokyo");
  const soir = new Date("2026-11-30T23:30:00Z");
  expect(soir.getDate()).toBe(1); // le poste, lui, est bien au lendemain
  expect(jourABamako(soir)).toBe("2026-11-30");
  expect(periodeDuRaccourci("aujourdhui", soir)).toEqual({
    depuis: "2026-11-30",
    jusqua: "2026-11-30",
  });
  expect(periodeDuRaccourci("ce_mois", soir)).toEqual({
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
  });

  // 0 h 10 à Bamako le 1er décembre : encore le 30 novembre à Los Angeles.
  vi.stubEnv("TZ", "America/Los_Angeles");
  const nuit = new Date("2026-12-01T00:10:00Z");
  expect(nuit.getDate()).toBe(30);
  expect(periodeDuRaccourci("aujourdhui", nuit)).toEqual({
    depuis: "2026-12-01",
    jusqua: "2026-12-01",
  });
  expect(periodeDuRaccourci("ce_mois", nuit)).toEqual({
    depuis: "2026-12-01",
    jusqua: "2026-12-01",
  });
  expect(periodeDuRaccourci("sept_jours", nuit)).toEqual({
    depuis: "2026-11-25",
    jusqua: "2026-12-01",
  });
});

test.each([
  // Sept jours, aujourd'hui compris, bornes comprises.
  ["sept_jours", "2026-12-02T10:00:00Z", "2026-11-26", "2026-12-02"],
  ["sept_jours", "2027-01-03T10:00:00Z", "2026-12-28", "2027-01-03"],
  ["sept_jours", "2028-03-02T10:00:00Z", "2028-02-25", "2028-03-02"], // année bissextile
  ["ce_mois", "2026-12-31T23:59:59Z", "2026-12-01", "2026-12-31"],
  ["ce_mois", "2028-02-29T12:00:00Z", "2028-02-01", "2028-02-29"],
  ["aujourdhui", "2026-12-02T00:00:00Z", "2026-12-02", "2026-12-02"],
] as const)(
  "raccourcis : %s à %s va du %s au %s",
  (raccourci, instant, depuis, jusqua) => {
    expect(periodeDuRaccourci(raccourci, new Date(instant))).toEqual({
      depuis,
      jusqua,
    });
  },
);

test.each([
  ["Aujourd'hui", "2026-12-02", "2026-12-02"],
  ["Sept jours", "2026-11-26", "2026-12-02"],
  ["Ce mois", "2026-12-01", "2026-12-02"],
])(
  "raccourci « %s » : il remplit « Du » et « Au », puis « Afficher » les envoie et les garde dans l'adresse",
  async (nom, depuis, jusqua) => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-02T10:00:00Z"));
    const reseau = reseauDuJournal([ligne(1)]);
    const routeur = afficher("/rapports/mouvements?nature=livraison");
    await screen.findByText("1 mouvement affiché sur 1.");

    const raccourcis = screen.getByRole("group", {
      name: "Raccourcis de période",
    });
    fireEvent.click(within(raccourcis).getByRole("button", { name: nom }));
    expect(screen.getByLabelText("Du")).toHaveProperty("value", depuis);
    expect(screen.getByLabelText("Au")).toHaveProperty("value", jusqua);
    // Un raccourci est un choix du formulaire : rien ne part sans « Afficher ».
    expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
    await waitFor(() =>
      expect(adresse(routeur)).toEqual({
        site: "tous",
        nature: "livraison",
        depuis,
        jusqua,
      }),
    );
    await waitFor(() =>
      expect(
        parametres(reseau.vers("/api/rapports/mouvements").at(-1)),
      ).toEqual({
        nature: "livraison",
        depuis,
        jusqua,
        page: "1",
        par_page: "50",
      }),
    );
  },
);

// Critère 4 : le rapport des corrections garde ses colonnes.

test("corrections : colonnes, lignes et filtres d'avant, même quand le serveur rend les champs du journal", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    "/api/rapports/corrections": ok(
      page(
        [
          ligne(1, {
            nature: "correction",
            nature_libelle: "correction",
            numero: "COR-901",
            motif: "Sac déchiré",
            reference: "INV-3",
            stock_apres: "88.000",
            saisi_apres_coup: true,
            document_etat: "remplacé",
            remplacant_operation_id: 950,
            remplacant_numero: "COR-950",
          }),
        ],
        { totaux: { entrees: "0.000", sorties: "-12.000" } },
      ),
    ),
  });
  afficher(
    "/rapports/corrections?site=3&article=12&magasin=3&commande=CMD-42&reference=BL&apres_coup=true",
  );
  await screen.findByText("1 correction affichée sur 1.");
  expect(entetes()).toEqual([
    "Geste",
    "Date du geste",
    "Site",
    "Article",
    "Quantité",
    "Par",
    "Motif",
  ]);
  expect(cellules(lignesDuTableau()[0])).toEqual([
    "correction COR-901INV-3",
    "26/11/2026 09 h 50",
    "Magasin Médine",
    "Riz brisé 50 kgRIZ-50",
    "sort 12",
    "awa",
    "Sac déchiré",
  ]);
  expect(screen.queryByText("Totaux de la période")).toBeNull();
  expect(screen.queryByText(/après coup/)).toBeNull();
  // Ni les filtres du journal, ni sa liste des auteurs.
  for (const nom of [
    "Magasin et ses entrepôts",
    "Auteur",
    "Numéro de commande",
    "Référence",
    "Geste",
  ])
    expect(screen.queryByLabelText(nom)).toBeNull();
  expect(
    screen.queryByRole("group", { name: "Raccourcis de période" }),
  ).toBeNull();
  expect(parametres(reseau.vers("/api/rapports/corrections")[0])).toEqual({
    site: "3",
    article: "12",
    page: "1",
    par_page: "50",
  });
  expect(reseau.vers("/api/rapports/mouvements/auteurs")).toHaveLength(0);
});

// Critère 5, ce qui se vérifie sans navigateur : la table défile dans son
// cadre, les cibles font 44 px, le clavier suit l'ordre de lecture, les mots
// sont ceux des écrans. (320 px et impression : au vrai serveur.)

function nomDuChamp(element: Element): string {
  const libelle = (element as HTMLInputElement).labels?.[0]?.textContent;
  return (libelle || element.textContent || "").trim();
}

test("étroit et clavier : la table défile dans son cadre, cibles de 44 px, ordre du clavier celui de la lecture", async () => {
  reseauDuJournal(
    [
      ligne(1, {
        commande_id: 42,
        commande_numero: "CMD-42",
        client_nom: "Boutique Sidibé",
        document_etat: "remplacé",
        remplacant_operation_id: 950,
        remplacant_numero: "LIV-950",
      }),
    ],
    { totaux: { entrees: "0.000", sorties: "-12.000" } },
  );
  afficher("/rapports/mouvements?site=3&article=12");
  await screen.findByText("1 mouvement affiché sur 1.");
  await screen.findByRole("option", { name: "moussa" });

  // La table défile dans son cadre, que le clavier atteint ; pas la page.
  const table = screen.getByRole("table");
  const cadre = table.parentElement!;
  expect(cadre.className).toContain("overflow-x-auto");
  expect(cadre.getAttribute("role")).toBe("region");
  expect(cadre.tabIndex).toBe(0);

  // Le formulaire : une colonne à l'écran étroit, chaque cible à 44 px.
  const formulaire = screen
    .getByRole("button", { name: "Afficher" })
    .closest("form")!;
  expect(formulaire.className).toContain("grid-cols-1");
  const champs = [
    ...formulaire.querySelectorAll("select, input, button"),
  ] as HTMLElement[];
  for (const champ of champs) {
    const cible = champ.matches('input[type="checkbox"]')
      ? champ.closest("label")!
      : champ;
    expect(cible.className, nomDuChamp(champ)).toContain("min-h-11");
  }
  for (const lien of within(table).getAllByRole("link"))
    expect(lien.className, lien.textContent ?? "").toContain("min-h-11");
  for (const bouton of within(table).getAllByRole("button"))
    expect(bouton.className, bouton.textContent ?? "").toContain("min-h-11");

  // L'ordre du clavier est celui du document : aucun `tabindex` positif.
  expect(champs.map(nomDuChamp)).toEqual([
    "Site",
    "Magasin et ses entrepôts",
    "Geste",
    "Auteur",
    "Du",
    "Au",
    "Aujourd'hui",
    "Sept jours",
    "Ce mois",
    "Tous les articles",
    "Numéro de commande",
    "Référence",
    "Seulement les gestes saisis après coup",
    "Regrouper par",
    "Afficher",
  ]);
  expect(
    document.querySelector('[tabindex]:not([tabindex="0"], [tabindex="-1"])'),
  ).toBeNull();
});

test("mots : « entrepôt » et « déplacement », jamais « dépôt » ni « transfert »", async () => {
  reseauDuJournal(
    [
      ligne(1, {
        nature: "envoi",
        nature_libelle: "envoi",
        numero: "ENV-901",
        deplacement_id: 7,
        deplacement_numero: "DPL-7",
        origine_nom: "Magasin Médine",
        destination_nom: "Entrepôt Médine 1",
      }),
      ligne(2, {
        quantite: "5.000",
        entree: null,
        sortie: null,
        en_transit: true,
      }),
    ],
    { totaux: { entrees: "0.000", sorties: "-12.000" } },
  );
  afficher("/rapports/mouvements?site=3&article=12&magasin=3");
  await screen.findByText("2 mouvements affichés sur 2.");
  // Tout l'écran, hors du menu de la coque (ses mots sont à E-30).
  const texte = screen.getByRole("main").textContent ?? "";
  expect(texte).toContain("Magasin et ses entrepôts");
  expect(texte).toContain("Déplacement DPL-7");
  expect(texte).not.toMatch(/d[ée]p[ôo]ts?\b/i);
  expect(texte).not.toMatch(/transfert/i);
  expect(texte).not.toMatch(/transit/i); // E-48
});
