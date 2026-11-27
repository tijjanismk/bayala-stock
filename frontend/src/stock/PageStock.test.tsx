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
    elements: Array.from({ length: nombre }, (_, i) => ({
      article_id: debut + i + 1,
      code: `ART-${String(debut + i + 1).padStart(3, "0")}`,
      nom: `Article ${debut + i + 1}`,
      disponible: "240.000",
      transit: "60.500",
      total: "300.500",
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
  ).toEqual(["Article 1", "ART-001", "240", "60,5", "300,5"]);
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
