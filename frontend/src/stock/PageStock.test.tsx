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

// Écran du stock (E-8), réseau simulé : chaque requête est notée, la réponse
// vient de la table ci-dessous selon le chemin.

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
];

function pageStock(jour: string, total: number, debut = 0, nombre = total) {
  return {
    jour,
    total,
    en_stock: 1240,
    en_transit: 5,
    envois: 2,
    a_zero: 37,
    elements: Array.from({ length: nombre }, (_, i) => ({
      article_id: debut + i + 1,
      code: `ART-${String(debut + i + 1).padStart(3, "0")}`,
      nom: `Article ${debut + i + 1}`,
      disponible: "240.000",
      transit: "60.500",
      total: "300.500",
      unite: "sac",
    })),
  };
}

function simuler(reponses: Record<string, (url: URL) => unknown>) {
  const requetes: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      requetes.push(url);
      const reponse = reponses[url.pathname];
      if (!reponse) return new Response("{}", { status: 404 });
      return new Response(JSON.stringify(reponse(url)), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return requetes;
}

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
});

test("ouvre sur le premier site lu, au jour présent, avec ses quantités", async () => {
  const requetes = simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 2),
  });

  afficher("/stock");

  expect(await screen.findByText("Article 1")).toBeDefined();
  const appel = requetes.find((u) => u.pathname === "/api/stock/sites/3")!;
  expect(appel.searchParams.get("jour")).toBeNull();
  expect(screen.getByText("Magasin Médine, au 27/11/2026")).toBeDefined();
  const ligne = screen.getByText("Article 1").closest("tr")!;
  expect(
    within(ligne)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual(["Article 1", "ART-001", "240", "300,5", "sac"]);
  expect(
    within(ligne).getByRole("link", { name: "Article 1" }).getAttribute("href"),
  ).toBe("/articles/1");
});

test("tous mes sites à une date : le stock total de ce jour-là", async () => {
  const requetes = simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
    "/api/stock/total": (url) =>
      pageStock(url.searchParams.get("jour") ?? "2026-11-27", 1),
  });
  const routeur = afficher("/stock");
  await screen.findByText("Article 1");

  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: "tous" },
  });
  fireEvent.change(screen.getByLabelText("Stock à la fin du jour"), {
    target: { value: "2026-10-31" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  expect(
    await screen.findByText("Tous mes sites, au 31/10/2026"),
  ).toBeDefined();
  const appel = requetes.find((u) => u.pathname === "/api/stock/total")!;
  expect(appel.searchParams.get("jour")).toBe("2026-10-31");
  expect(routeur.state.location.search).toBe("?site=tous&jour=2026-10-31");
});

test("affiche les suivants page par page", async () => {
  const requetes = simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/4": (url) =>
      url.searchParams.get("page") === "2"
        ? pageStock("2026-11-27", 60, 50, 10)
        : pageStock("2026-11-27", 60, 0, 50),
  });
  afficher("/stock?site=4");

  expect(await screen.findByText("50 articles affichés sur 60.")).toBeDefined();
  fireEvent.click(
    screen.getByRole("button", { name: "Afficher les suivants" }),
  );

  expect(await screen.findByText("60 articles affichés sur 60.")).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Afficher les suivants" }),
  ).toBeNull();
  expect(
    requetes
      .filter((u) => u.pathname === "/api/stock/sites/4")
      .map((u) => u.searchParams.get("page")),
  ).toEqual(["1", "2"]);
});

test("dit le refus du serveur en mots", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) =>
      new URL(requete.url).pathname === "/api/sites"
        ? new Response(JSON.stringify(SITES), {
            headers: { "Content-Type": "application/json" },
          })
        : new Response(
            JSON.stringify({
              detail: "Ce site ne fait pas partie des vôtres.",
            }),
            { status: 403, headers: { "Content-Type": "application/json" } },
          ),
    ),
  );
  afficher("/stock?site=9");

  expect(
    await screen.findByText("Ce site ne fait pas partie des vôtres."),
  ).toBeDefined();
});

test("le bouton Imprimer lance l'impression du navigateur", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
  });
  const imprimer = vi.fn();
  vi.stubGlobal("print", imprimer);
  afficher("/stock");
  await screen.findByText("Article 1");

  fireEvent.click(screen.getByRole("button", { name: "Imprimer" }));
  await waitFor(() => expect(imprimer).toHaveBeenCalledOnce());
});

test("panne du réseau : un message en français, pas celui du navigateur", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );
  afficher("/stock?site=3");

  const alertes = await screen.findAllByRole("alert");
  expect(alertes.map((a) => a.textContent)).toContain(
    "Le stock n'a pas pu être lu.Le serveur n'a pas répondu. Vérifiez la connexion, puis réessayez.",
  );
  expect(screen.queryByText(/Failed to fetch/)).toBeNull();
});

test("échec de la liste des sites : dit, et l'écran ouvre tous mes sites", async () => {
  const requetes = simuler({
    "/api/stock/total": () => pageStock("2026-11-27", 1),
  });
  afficher("/stock");

  expect(
    await screen.findByText(/La liste de vos sites n'a pas pu être lue/),
  ).toBeDefined();
  expect(await screen.findByText("Article 1")).toBeDefined();
  expect(requetes.some((u) => u.pathname === "/api/stock/total")).toBe(true);
});

test("un site de l'adresse absent de la liste reste choisi ; la légende le nomme", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/9": () => pageStock("2026-11-27", 1),
  });
  afficher("/stock?site=9");

  await screen.findByText("Article 1");
  const liste = screen.getByLabelText("Site") as HTMLSelectElement;
  expect(liste.value).toBe("9");
  expect(liste.selectedOptions[0].textContent).toBe("Site n° 9");
  expect(
    screen.getByText(/^Stock du site Site n° 9, 1 article$/),
  ).toBeDefined();
  expect(screen.getByText("1 article affiché sur 1.")).toBeDefined();
});

test("un site illisible dans l'adresse n'est pas demandé au serveur", async () => {
  const requetes = simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
  });
  afficher("/stock?site=abc&jour=hier");

  await screen.findByText("Article 1");
  const appels = requetes.filter((u) => u.pathname.startsWith("/api/stock/"));
  expect(appels.map((u) => u.pathname)).toEqual(["/api/stock/sites/3"]);
  expect(appels[0].searchParams.get("jour")).toBeNull();
});

test("stock vide : dit en mots, sans tableau", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 0),
  });
  afficher("/stock");

  expect(await screen.findByText("Aucun article dans ce stock.")).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});

test("« Afficher » garde le focus : le formulaire n'est pas remonté", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
    "/api/stock/sites/4": () => pageStock("2026-11-27", 1),
  });
  const routeur = afficher("/stock");
  await screen.findByText("Article 1");

  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "4" } });
  const bouton = screen.getByRole("button", { name: "Afficher" });
  bouton.focus();
  fireEvent.click(bouton);

  await waitFor(() => expect(routeur.state.location.search).toBe("?site=4"));
  expect(
    await screen.findByText("Dépôt Médine 1, au 27/11/2026"),
  ).toBeDefined();
  expect(document.activeElement).toBe(bouton);
});

test("le retour arrière du navigateur remet le formulaire sur l'adresse", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
    "/api/stock/sites/4": () => pageStock("2026-11-27", 1),
  });
  const routeur = afficher("/stock?site=3");
  await screen.findByText("Article 1");
  await routeur.navigate("/stock?site=4");
  await screen.findByText("Dépôt Médine 1, au 27/11/2026");

  await routeur.navigate(-1);

  await waitFor(() =>
    expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
      "3",
    ),
  );
});

test("les cartes de chiffres disent les compteurs du serveur tels quels", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
  });
  afficher("/stock");
  await screen.findByText("Article 1");

  const cartes = screen
    .getAllByRole("listitem")
    .map((li) => li.textContent)
    .filter((texte) => texte?.startsWith("Articles "));
  expect(cartes).toEqual(["Articles en stock1\u202f240", "Articles à zéro37"]);
});

// E-48 (ADR 0024) : plus de carte, de colonne ni de mot pour le transit. Le
// serveur rend encore `transit`, `en_transit` et `envois` : l'écran ne les
// montre pas, et « Disponible » et « Total » restent ceux du serveur.
test.each([
  ["/stock", "Stock du site Magasin Médine, 1 article"],
  ["/stock?site=tous", "Stock de tous mes sites, 1 article"],
])(
  "%s : ni carte, ni colonne, ni mot « transit » ; disponible et total du serveur",
  async (adresse, legende) => {
    simuler({
      "/api/sites": () => SITES,
      "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
      "/api/stock/total": () => pageStock("2026-11-27", 1),
    });
    afficher(adresse);
    const ligne = (await screen.findByText("Article 1")).closest("tr")!;

    expect(
      screen.getAllByRole("columnheader").map((c) => c.textContent),
    ).toEqual(["Article", "Code", "Disponible", "Total", "Unité"]);
    const cellules = within(ligne).getAllByRole("cell");
    expect(cellules[2].textContent).toBe("240");
    expect(cellules[3].textContent).toBe("300,5");
    expect(document.getElementById("legende-stock")!.textContent).toBe(legende);
    expect(screen.getByRole("main").textContent).not.toMatch(/transit|envoi/i);
  },
);

test("recherche, jour et site : l'export Excel reprend les filtres de la requête", async () => {
  const requetes = simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
    "/api/stock/total": () => pageStock("2026-10-31", 1),
  });
  afficher("/stock");
  await screen.findByText("Article 1");

  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: "tous" },
  });
  fireEvent.change(screen.getByLabelText("Stock à la fin du jour"), {
    target: { value: "2026-10-31" },
  });
  fireEvent.change(screen.getByLabelText("Chercher un article"), {
    target: { value: " riz " },
  });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  await screen.findByText("Tous mes sites, au 31/10/2026");
  const json = requetes
    .filter((u) => u.pathname === "/api/stock/total")
    .at(-1)!;
  expect(json.searchParams.get("recherche")).toBe("riz");
  const lien = screen.getByRole("link", { name: "Exporter en Excel" });
  const excel = new URL(lien.getAttribute("href")!, "http://exemple.test");
  expect(excel.pathname).toBe("/api/stock/total.xlsx");
  const attendu = new URLSearchParams(json.searchParams);
  attendu.delete("page");
  attendu.delete("par_page");
  expect([...excel.searchParams].sort()).toEqual([...attendu].sort());
});

test("l'export du stock d'un site sans filtre est le fichier du site", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": () => pageStock("2026-11-27", 1),
  });
  afficher("/stock");
  await screen.findByText("Article 1");

  expect(
    screen
      .getByRole("link", { name: "Exporter en Excel" })
      .getAttribute("href"),
  ).toBe("/api/stock/sites/3.xlsx");
});

// E-36 (ADR 0027, C2) : le filtre des stocks négatifs, tenu par le serveur.

function pageNegative(total = 1) {
  const page = pageStock("2026-12-04", total);
  return {
    ...page,
    elements: page.elements.map((ligne) => ({
      ...ligne,
      disponible: "-12.000",
      transit: "0.000",
      total: "-12.000",
    })),
  };
}

test("« Stocks négatifs seulement » : la case envoie negatifs=true, l'adresse et l'Excel le gardent, la légende le dit", async () => {
  const requetes = simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": (url) =>
      url.searchParams.get("negatifs") === "true"
        ? pageNegative()
        : pageStock("2026-12-04", 2),
  });
  const routeur = afficher("/stock");
  await screen.findByText("Article 2");
  // Sans le filtre, rien n'est demandé de plus.
  expect(
    requetes
      .find((u) => u.pathname === "/api/stock/sites/3")!
      .searchParams.has("negatifs"),
  ).toBe(false);

  const caseNegatifs = screen.getByRole("checkbox", {
    name: "Stocks négatifs seulement",
  }) as HTMLInputElement;
  expect(caseNegatifs.checked).toBe(false);
  // Au clavier : Espace coche, « Afficher » envoie.
  caseNegatifs.focus();
  fireEvent.click(caseNegatifs);
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  expect(
    await screen.findByText(
      "Stock du site Magasin Médine, stocks négatifs seulement, 1 article",
    ),
  ).toBeDefined();
  expect(routeur.state.location.search).toBe("?site=3&negatifs=true");
  const appel = requetes
    .filter((u) => u.pathname === "/api/stock/sites/3")
    .pop()!;
  expect(appel.searchParams.get("negatifs")).toBe("true");
  expect(screen.getByRole("link", { name: /Excel/ }).getAttribute("href")).toBe(
    "/api/stock/sites/3.xlsx?negatifs=true",
  );
  expect(screen.queryByText("Article 2")).toBeNull();
});

test("un stock négatif se lit avec le signe moins et son mot, sans signe dessiné", async () => {
  simuler({
    "/api/sites": () => SITES,
    "/api/stock/total": () => pageNegative(),
  });
  afficher("/stock?site=tous&negatifs=true");

  const ligne = (await screen.findByText("Article 1")).closest("tr")!;
  expect(
    within(ligne)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual(["Article 1", "ART-001", "−12négatif", "−12", "sac"]);
  expect(ligne.querySelector("svg")).toBeNull();
  // L'adresse ouvre l'écran filtre coché.
  expect(
    (
      screen.getByRole("checkbox", {
        name: "Stocks négatifs seulement",
      }) as HTMLInputElement
    ).checked,
  ).toBe(true);
  expect(screen.getByRole("link", { name: /Excel/ }).getAttribute("href")).toBe(
    "/api/stock/total.xlsx?negatifs=true",
  );
});

test("aucun stock négatif : l'écran le dit, et décocher revient à tout le stock", async () => {
  const requetes = simuler({
    "/api/sites": () => SITES,
    "/api/stock/sites/3": (url) =>
      url.searchParams.get("negatifs") === "true"
        ? { ...pageStock("2026-12-04", 0), elements: [] }
        : pageStock("2026-12-04", 1),
  });
  const routeur = afficher("/stock?site=3&negatifs=true");

  expect(await screen.findByText("Aucun stock négatif.")).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();

  fireEvent.click(
    screen.getByRole("checkbox", { name: "Stocks négatifs seulement" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  await screen.findByText("Article 1");
  expect(routeur.state.location.search).toBe("?site=3");
  expect(
    requetes
      .filter((u) => u.pathname === "/api/stock/sites/3")
      .pop()!
      .searchParams.has("negatifs"),
  ).toBe(false);
});
