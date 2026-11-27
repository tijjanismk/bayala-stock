import { cleanup, fireEvent, screen } from "@testing-library/react";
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

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("la fiche d'un article s'ouvre par son adresse, avec ses mouvements dessous", async () => {
  const reseau = simulerReseau({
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
  const reseau = simulerReseau({});
  afficher(routes, "/clients/abc");

  expect(
    await screen.findByRole("heading", { level: 1, name: "Client inconnu" }),
  ).toBeDefined();
  expect(reseau.recues).toHaveLength(0);
});

test("la fiche d'un client archivé s'ouvre par son adresse et dit son état", async () => {
  simulerReseau({
    "GET /api/clients/12": () => reponseJson(200, SIDIBE),
  });
  afficher(routes, "/clients/12");

  expect(
    await screen.findByRole("heading", { level: 1, name: "Boutique Sidibé" }),
  ).toBeDefined();
  expect(screen.getByLabelText("Quartier")).toHaveProperty("value", "Niaréla");
  expect(screen.getByText(/Ce client est archivé/)).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Archiver ce client…" }),
  ).toBeNull();
});

test("après une modification, la fiche relit le client", async () => {
  let quartier = "Niaréla";
  const reseau = simulerReseau({
    "GET /api/clients/12": () =>
      reponseJson(200, { ...SIDIBE, archive: false, quartier }),
    "PATCH /api/clients/12": () => {
      quartier = "Hippodrome";
      return reponseJson(200, { ...SIDIBE, archive: false, quartier });
    },
  });
  afficher(routes, "/clients/12");

  fireEvent.change(await screen.findByLabelText("Quartier"), {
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
