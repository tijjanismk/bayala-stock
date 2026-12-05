import { focusManager } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import {
  afficher,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";

// E-2, partie 2 : les fiches s'ouvrent par leur adresse (lien d'une liste,
// lien direct, rechargement), par `GET /api/articles/{id}` et
// `GET /api/clients/{id}` (A-11, T260).

// E-37 : les gestes d'archivage sont cachés à l'écran ; ce fichier garde leurs
// tests, l'interrupteur forcé à vrai. Le cas caché : `archivage-cache.test.tsx`.
vi.mock("@/pages/referentiels/DialogueArchivage", async (original) => ({
  ...(await original<
    typeof import("@/pages/referentiels/DialogueArchivage")
  >()),
  ARCHIVAGE_A_L_ECRAN: true,
}));

const SUCRE = {
  id: 7,
  code: "SUC-050",
  nom: "Sucre en poudre 50 kg",
  unite: "sac",
  archive: false,
};
const SIDIBE = {
  id: 12,
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: true,
};
const MOUVEMENTS_VIDES = {
  total: 0,
  article_id: 7,
  code: "SUC-050",
  nom: "Sucre en poudre 50 kg",
  site_id: null,
  depuis: "2026-08-27",
  jusqua: null,
  elements: [],
};

// Le formulaire d'article lit les unités du serveur (M-16, E-15).
const UNITES = {
  "GET /api/unites": () =>
    reponseJson(200, [
      { id: 1, nom: "carton", archive: false },
      { id: 2, nom: "pièce", archive: false },
      { id: 3, nom: "sac", archive: false },
    ]),
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("la fiche d'un article s'ouvre par son adresse, avec ses mouvements dessous", async () => {
  const reseau = simulerReseau({
    ...UNITES,
    "GET /api/articles": () =>
      reponseJson(200, { total: 1, elements: [SUCRE] }),
    "GET /api/articles/7": () => reponseJson(200, SUCRE),
    "GET /api/stock/articles/7": () => reponseJson(200, MOUVEMENTS_VIDES),
    "GET /api/sites": () => reponseJson(200, []),
  });
  afficher(routes, "/articles");

  fireEvent.click(
    await screen.findByRole("link", { name: "Sucre en poudre 50 kg" }),
  );

  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Sucre en poudre 50 kg",
    }),
  ).toBeDefined();
  expect(screen.getByLabelText("Code")).toHaveProperty("value", "SUC-050");
  expect(
    await screen.findByRole("heading", {
      level: 2,
      name: "Mouvements et stock après",
    }),
  ).toBeDefined();
  expect(reseau.pour("GET /api/stock/articles/7").length).toBeGreaterThan(0);
});

test("une adresse d'article inconnu le dit, sans relire", async () => {
  const reseau = simulerReseau({
    ...UNITES,
    "GET /api/articles/99": () =>
      reponseJson(404, { detail: "Article inconnu." }),
  });
  afficher(routes, "/articles/99");

  expect(
    await screen.findByRole("heading", { level: 1, name: "Article inconnu" }),
  ).toBeDefined();
  expect(reseau.pour("GET /api/articles/99")).toHaveLength(1);
});

test("une adresse qui n'est pas un numéro ne questionne pas le serveur", async () => {
  const reseau = simulerReseau({
    ...UNITES,
  });
  afficher(routes, "/clients/abc");

  expect(
    await screen.findByRole("heading", { level: 1, name: "Client inconnu" }),
  ).toBeDefined();
  expect(reseau.recues).toHaveLength(0);
});

test("la fiche d'un client archivé s'ouvre par son adresse et dit son état", async () => {
  simulerReseau({
    ...UNITES,
    "GET /api/clients/12": () => reponseJson(200, SIDIBE),
  });
  afficher(routes, "/clients/12");

  expect(
    await screen.findByRole("heading", { level: 1, name: "Boutique Sidibé" }),
  ).toBeDefined();
  expect(screen.getByLabelText("Quartier (facultatif)")).toHaveProperty(
    "value",
    "Niaréla",
  );
  expect(screen.getByText(/Ce client est archivé/)).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Archiver ce client…" }),
  ).toBeNull();
});

test("après une modification, la fiche relit le client", async () => {
  let quartier = "Niaréla";
  const reseau = simulerReseau({
    ...UNITES,
    "GET /api/clients/12": () =>
      reponseJson(200, { ...SIDIBE, archive: false, quartier }),
    "PATCH /api/clients/12": () => {
      quartier = "Hippodrome";
      return reponseJson(200, { ...SIDIBE, archive: false, quartier });
    },
  });
  afficher(routes, "/clients/12");

  fireEvent.change(await screen.findByLabelText("Quartier (facultatif)"), {
    target: { value: "Hippodrome" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer le client" }),
  );

  expect(
    await screen.findByText("Client Boutique Sidibé enregistré."),
  ).toBeDefined();
  expect(reseau.pour("GET /api/clients/12").length).toBeGreaterThan(1);
});

// Relecture du 2026-11-28, point 1 : une fiche restée ouverte ne doit pas
// écraser la modification d'un collègue.

async function relireCommeAuRetourSurLOnglet() {
  focusManager.setFocused(false);
  focusManager.setFocused(true);
}

test("une fiche relue n'écrase pas le nom changé par un collègue", async () => {
  let nom = "Sucre en poudre 50 kg";
  const reseau = simulerReseau({
    ...UNITES,
    "GET /api/articles/7": () => reponseJson(200, { ...SUCRE, nom }),
    "PATCH /api/articles/7": () =>
      reponseJson(200, { ...SUCRE, nom, unite: "carton" }),
    "GET /api/stock/articles/7": () => reponseJson(200, MOUVEMENTS_VIDES),
    "GET /api/sites": () => reponseJson(200, []),
  });
  afficher(routes, "/articles/7");
  await screen.findByRole("heading", { level: 1, name: nom });

  nom = "Sucre en poudre, sac de 50 kg"; // le collègue renomme
  await act(relireCommeAuRetourSurLOnglet);
  expect(
    await screen.findByRole("heading", { level: 1, name: nom }),
  ).toBeDefined();

  fireEvent.change(screen.getByLabelText("Unité"), {
    target: { value: "carton" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  await screen.findByText("Article SUC-050 enregistré.");
  const [envoi] = reseau.pour("PATCH /api/articles/7");
  expect(await envoi.json()).toEqual({ unite: "carton" });
  expect(screen.getByLabelText("Nom")).toHaveProperty("value", nom);
});

test("une fiche client relue n'envoie rien si l'on n'a rien touché", async () => {
  let quartier = "Niaréla";
  const reseau = simulerReseau({
    ...UNITES,
    "GET /api/clients/12": () =>
      reponseJson(200, { ...SIDIBE, archive: false, quartier }),
  });
  afficher(routes, "/clients/12");
  await screen.findByRole("heading", { level: 1, name: "Boutique Sidibé" });

  quartier = "Hippodrome"; // le collègue déplace le client
  await act(relireCommeAuRetourSurLOnglet);
  await waitFor(() =>
    expect(screen.getByLabelText("Quartier (facultatif)")).toHaveProperty(
      "value",
      "Hippodrome",
    ),
  );

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer le client" }),
  );

  expect(
    await screen.findByText("Rien n'a changé : il n'y a rien à enregistrer."),
  ).toBeDefined();
  expect(reseau.pour("PATCH /api/clients/12")).toHaveLength(0);
});

// Relecture du 2026-11-28, points 2 à 5.

const LECTURES_DE_LA_FICHE = {
  "GET /api/stock/articles/7": () => reponseJson(200, MOUVEMENTS_VIDES),
  "GET /api/sites": () => reponseJson(200, []),
};

test("l'enregistrement garde les filtres de l'adresse et relit les mouvements", async () => {
  const reseau = simulerReseau({
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
    "GET /api/articles/7": () => reponseJson(200, SUCRE),
    "PATCH /api/articles/7": () =>
      reponseJson(200, { ...SUCRE, nom: "Sucre en poudre, sac de 50 kg" }),
  });
  const routeur = afficher(routes, "/articles/7?site=3&depuis=2026-10-01");
  fireEvent.change(await screen.findByLabelText("Nom"), {
    target: { value: "Sucre en poudre, sac de 50 kg" },
  });
  await waitFor(() =>
    expect(reseau.pour("GET /api/stock/articles/7").length).toBeGreaterThan(0),
  );
  const lecturesAvant = reseau.pour("GET /api/stock/articles/7").length;

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  await screen.findByText("Article SUC-050 enregistré.");
  expect(routeur.state.location.pathname).toBe("/articles/7");
  expect(routeur.state.location.search).toBe("?site=3&depuis=2026-10-01");
  await waitFor(() =>
    expect(reseau.pour("GET /api/stock/articles/7").length).toBeGreaterThan(
      lecturesAvant,
    ),
  );
});

test.each(["0x10", "1e2", "7.0", "0", "-7"])(
  "l'adresse /articles/%s ne mène à aucune fiche, sans questionner le serveur",
  async (morceau) => {
    const reseau = simulerReseau({
      ...UNITES,
    });
    afficher(routes, `/articles/${morceau}`);

    expect(
      await screen.findByRole("heading", { level: 1, name: "Article inconnu" }),
    ).toBeDefined();
    expect(reseau.recues).toHaveLength(0);
  },
);

test("pendant la lecture, la fiche le dit", async () => {
  simulerReseau({
    ...UNITES,
    "GET /api/clients/12": () => new Promise(() => {}),
  });
  afficher(routes, "/clients/12");

  expect(await screen.findByText("Lecture de la fiche…")).toBeDefined();
});

test.each([
  [403, { detail: "Vous n'êtes pas autorisé." }, "Vous n'êtes pas autorisé."],
  [500, "<h1>Server Error</h1>", /Le serveur a répondu par une erreur \(500\)/],
])(
  "une lecture refusée (%i) s'affiche, sans nouvel essai",
  async (statut, corps, message) => {
    const reseau = simulerReseau({
      ...UNITES,
      "GET /api/clients/12": () =>
        typeof corps === "string"
          ? new Response(corps, { status: statut })
          : reponseJson(statut, corps),
    });
    afficher(routes, "/clients/12");

    expect(
      await screen.findByText("La fiche n'a pas pu être lue."),
    ).toBeDefined();
    expect(screen.getByText(message)).toBeDefined();
    expect(reseau.pour("GET /api/clients/12")).toHaveLength(1);
  },
);

test("une coupure du réseau à la lecture est réessayée, puis dite", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("réseau coupé");
      }),
    );
    afficher(routes, "/clients/12");

    await act(() => vi.advanceTimersByTimeAsync(10_000));

    expect(
      await screen.findByText("La fiche n'a pas pu être lue."),
    ).toBeDefined();
    expect(
      screen.getByText(
        "Le serveur ne répond pas. Vérifiez la connexion, puis recommencez.",
      ),
    ).toBeDefined();
    expect(vi.mocked(globalThis.fetch).mock.calls).toHaveLength(4);
  } finally {
    vi.useRealTimers();
  }
});

test("l'archivage depuis la route de la fiche ramène à la liste", async () => {
  const reseau = simulerReseau({
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
    "GET /api/articles/7": () => reponseJson(200, SUCRE),
    "PATCH /api/articles/7": () =>
      reponseJson(200, { ...SUCRE, archive: true }),
    "GET /api/articles": () => reponseJson(200, { total: 0, elements: [] }),
  });
  const routeur = afficher(routes, "/articles/7");

  fireEvent.click(
    await screen.findByRole("button", { name: "Archiver l'article…" }),
  );
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Archiver l'article",
    }),
  );

  expect(await screen.findByText("Article SUC-050 archivé.")).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/articles");
  const [envoi] = reseau.pour("PATCH /api/articles/7");
  expect(await envoi.json()).toEqual({ archive: true });
});

test("la fiche d'un client s'ouvre par un clic dans la liste", async () => {
  simulerReseau({
    ...UNITES,
    "GET /api/clients": () =>
      reponseJson(200, { total: 1, elements: [{ ...SIDIBE, archive: false }] }),
    "GET /api/clients/12": () =>
      reponseJson(200, { ...SIDIBE, archive: false }),
  });
  const routeur = afficher(routes, "/clients");

  fireEvent.click(await screen.findByRole("link", { name: "Boutique Sidibé" }));

  expect(
    await screen.findByRole("heading", { level: 1, name: "Boutique Sidibé" }),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/clients/12");
  expect(screen.getByLabelText("Téléphone (facultatif)")).toHaveProperty(
    "value",
    "76 12 34 56",
  );
});
