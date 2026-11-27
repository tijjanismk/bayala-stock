import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";

// La sonde du squelette, désormais en bas de l'accueil (T230).
function afficher() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createMemoryRouter(routes)} />
    </QueryClientProvider>,
  );
}

function reponseJson(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("interroge la sonde et affiche le serveur en ligne", async () => {
  const faux = vi.fn<(requete: Request) => Promise<Response>>(async () =>
    reponseJson(200, { etat: "ok" }),
  );
  vi.stubGlobal("fetch", faux);

  afficher();

  expect(await screen.findByText("Serveur et base en ligne")).toBeDefined();
  expect(new URL(faux.mock.calls[0][0].url).pathname).toBe("/api/sante");
});

test("dit que la base ne répond pas quand la sonde répond 503", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => reponseJson(503, { etat: "base injoignable" })),
  );

  afficher();

  expect(
    await screen.findByText("Le serveur répond, mais pas la base de données"),
  ).toBeDefined();
});

test("dit que le serveur est injoignable quand la requête échoue", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("réseau coupé");
    }),
  );

  afficher();

  expect(await screen.findByText("Serveur injoignable")).toBeDefined();
});
