import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { StrictMode } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";

// E-44 : l'Entrée et la Correction arrivent avec l'article de `?article=`
// déjà en ligne, rien d'autre ; réseau simulé (CONTEXT.md, Tests).

const SITE = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin",
  archive: false,
  ecriture: true,
};
const SUCRE = {
  id: 3,
  code: "SUC-001",
  nom: "Sucre 50 kg",
  unite: "sac",
  archive: false,
};
const RIZ = {
  id: 4,
  code: "RIZ-001",
  nom: "Riz 25 kg",
  unite: "sac",
  archive: false,
};
const HUILE = {
  id: 5,
  code: "HUI-001",
  nom: "Huile 20 l",
  unite: "bidon",
  archive: true,
};
const ARTICLES = [SUCRE, RIZ, HUILE];

let appels: string[];

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  appels = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      appels.push(url.pathname + url.search);
      if (url.pathname === "/api/sites") return json(200, [SITE]);
      const lu = /^\/api\/articles\/(\d+)$/.exec(url.pathname);
      if (lu) {
        const article = ARTICLES.find((choix) => choix.id === Number(lu[1]));
        return article
          ? json(200, article)
          : json(404, { detail: "Article inconnu." });
      }
      if (url.pathname === "/api/articles")
        return json(200, { elements: [], total: 0 });
      throw new Error(`Requête inattendue : ${requete.method} ${url.pathname}`);
    }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function afficher(adresse: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <RouterProvider router={routeur} />
      </QueryClientProvider>
    </StrictMode>,
  );
  return routeur;
}

const quantites = () =>
  screen.queryAllByLabelText(/^Quantité de /, { selector: "input" });

describe.each([
  ["Entrée", "/entree"],
  ["Correction", "/correction"],
])("%s", (titre, chemin) => {
  test("arrive avec l'article de l'adresse, une seule ligne, le focus sur sa quantité", async () => {
    afficher(`${chemin}?article=3`);
    const quantite = await screen.findByLabelText(
      "Quantité de Sucre 50 kg, en sac",
      {
        selector: "input",
      },
    );
    await waitFor(() => expect(document.activeElement).toBe(quantite));
    expect(quantites()).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(titre);
    expect(appels).toContain("/api/articles/3");
  });

  test("un article archivé s'ajoute aussi : le serveur juge à l'envoi", async () => {
    afficher(`${chemin}?article=5`);
    expect(
      await screen.findByLabelText("Quantité de Huile 20 l, en bidon", {
        selector: "input",
      }),
    ).toBeDefined();
  });

  test("un identifiant illisible : aucune lecture, aucune ligne", async () => {
    afficher(`${chemin}?article=sucre`);
    await screen.findByRole("heading", { level: 1, name: titre });
    expect(appels.some((appel) => appel.startsWith("/api/articles/"))).toBe(
      false,
    );
    expect(quantites()).toHaveLength(0);
  });

  test("un article inconnu (404) : aucune ligne, aucun message", async () => {
    afficher(`${chemin}?article=99`);
    await waitFor(() => expect(appels).toContain("/api/articles/99"));
    await screen.findByRole("heading", { level: 1, name: titre });
    expect(quantites()).toHaveLength(0);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("un autre article choisi sur l'écran ouvert s'ajoute aux lignes déjà là", async () => {
    const routeur = afficher(`${chemin}?article=3`);
    await screen.findByLabelText("Quantité de Sucre 50 kg, en sac", {
      selector: "input",
    });
    await act(() => routeur.navigate(`${chemin}?article=4`));
    expect(
      await screen.findByLabelText("Quantité de Riz 25 kg, en sac", {
        selector: "input",
      }),
    ).toBeDefined();
    expect(quantites()).toHaveLength(2);
  });

  test("le même article choisi de nouveau, sa ligne retirée, revient en ligne", async () => {
    const routeur = afficher(`${chemin}?article=3`);
    await screen.findByLabelText("Quantité de Sucre 50 kg, en sac", {
      selector: "input",
    });
    fireEvent.click(screen.getByRole("button", { name: /Retirer/ }));
    expect(quantites()).toHaveLength(0);
    await act(() => routeur.navigate(`${chemin}?article=3`));
    expect(
      await screen.findByLabelText("Quantité de Sucre 50 kg, en sac", {
        selector: "input",
      }),
    ).toBeDefined();
    expect(quantites()).toHaveLength(1);
  });
});
