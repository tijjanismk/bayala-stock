import { readFileSync } from "node:fs";
import path from "node:path";
import {
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { FicheClientContenu } from "@/pages/clients/FicheClient";
import {
  afficher,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";

// Critères d'E-22 communs aux fiches d'article, de client et de site, refaites
// sur les pièces d'E-21 (`docs/maquettes/formulaires/`).

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const UNITES: Record<string, () => Response> = {
  "GET /api/unites": () =>
    reponseJson(200, [{ id: 2, nom: "pièce", archive: false }]),
};
const MEDINE = {
  id: 1,
  code: "MAG-001",
  nom: "Médine",
  nature: "magasin",
  magasin: null,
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

type Reseau = Record<string, () => Response>;
type Cas = {
  schema: string;
  adresse: string;
  prefixe: string;
  hors: string[];
  reseau: Reseau;
};
type Envoi = { adresse: string; bouton: string; envoi: string; reseau: Reseau };

type Schema = {
  properties: Record<string, unknown>;
  required?: string[];
};
const SCHEMAS = (
  JSON.parse(
    readFileSync(
      path.resolve(import.meta.dirname, "../../api/openapi.json"),
      "utf8",
    ),
  ) as { components: { schemas: Record<string, Schema> } }
).components.schemas;

/** Le libellé du contrôle `id`, tel qu'il s'affiche. */
function libelle(id: string) {
  return document.querySelector(`label[for="${id}"]`)?.textContent ?? "";
}

/** Le libellé du contrôle `id`, ou la légende de son groupe de boutons. */
function libelleOuLegende(id: string) {
  const legende = document
    .getElementById(id)
    ?.closest("fieldset")
    ?.querySelector("legend");
  return libelle(id) || (legende?.textContent ?? "");
}

describe("« (facultatif) » suit le schéma de l'API", () => {
  // Hors comparaison, chacun pour sa raison : l'unité est une liste toujours
  // remplie (« pièce » d'avance) ; le magasin est exigé pour un dépôt, ce que
  // le serveur juge ; la nature est en boutons, l'un toujours coché ; le réglage
  // du magasin (A-22, E-28) est exigé pour un magasin, ce que le serveur juge.
  // Le nom du premier entrepôt, lui, se compare : il est facultatif (E-28).
  test.each<Cas>([
    {
      schema: "ArticleCreation",
      adresse: "/articles/nouveau",
      prefixe: "article",
      hors: ["unite"],
      reseau: UNITES,
    },
    {
      schema: "ClientCreation",
      adresse: "/clients/nouveau",
      prefixe: "client",
      hors: [],
      reseau: {},
    },
    {
      schema: "SiteCreation",
      adresse: "/sites/nouveau",
      prefixe: "site",
      hors: ["nature", "magasin", "vend_son_stock"],
      reseau: { "GET /api/sites": () => reponseJson(200, [MEDINE]) },
    },
  ])("$schema", async ({ schema, adresse, prefixe, hors, reseau }) => {
    simulerReseau(reseau);
    afficher(routes, adresse);
    await screen.findByRole("button", { name: /^Enregistrer/ });
    const { properties, required = [] } = SCHEMAS[schema];
    const compares = Object.keys(properties).filter(
      (nom) => !hors.includes(nom),
    );
    expect(compares.length).toBeGreaterThan(0);
    for (const nom of compares) {
      expect(libelle(`${prefixe}-${nom}`), nom).toMatch(
        required.includes(nom) ? /^[^(]+$/ : /\(facultatif\)$/,
      );
    }
    // Hors comparaison, un champ ne porte pas la mention pour autant : ni son
    // libellé, ni la légende de son groupe de boutons.
    for (const nom of hors) {
      expect(libelleOuLegende(`${prefixe}-${nom}`), nom).not.toMatch(
        /\(facultatif\)/,
      );
    }
  });

  test("E-28 : le réglage du magasin ne porte pas la mention, le nom de son premier entrepôt la porte", async () => {
    simulerReseau({ "GET /api/sites": () => reponseJson(200, [MEDINE]) });
    afficher(routes, "/sites/nouveau");
    await screen.findByRole("button", { name: "Enregistrer le site" });
    expect(libelleOuLegende("site-vend_son_stock")).toBe(
      "Ce magasin vend aussi son propre stock",
    );
    expect(libelle("site-nom_depot")).toBe(
      "Nom de son premier entrepôt (facultatif)",
    );
  });

  test("ni la nature ni le magasin de rattachement ne portent la mention", async () => {
    simulerReseau({ "GET /api/sites": () => reponseJson(200, [MEDINE]) });
    afficher(routes, "/sites/nouveau");
    fireEvent.click(await screen.findByLabelText(/^Entrepôt/));
    expect(libelle("site-magasin")).toBe("Magasin de rattachement");
    expect(screen.queryByText(/\(facultatif\)/)).toBeNull();
  });
});

describe("pendant l'envoi, le bouton dit « Enregistrement… »", () => {
  test.each<Envoi>([
    {
      adresse: "/articles/nouveau",
      bouton: "Enregistrer l'article",
      envoi: "POST /api/articles",
      reseau: UNITES,
    },
    {
      adresse: "/clients/nouveau",
      bouton: "Enregistrer le client",
      envoi: "POST /api/clients",
      reseau: {},
    },
    {
      adresse: "/sites/nouveau",
      bouton: "Enregistrer le site",
      envoi: "POST /api/sites",
      reseau: { "GET /api/sites": () => reponseJson(200, [MEDINE]) },
    },
  ])("$adresse", async ({ adresse, bouton, envoi, reseau }) => {
    simulerReseau({ ...reseau, [envoi]: () => new Promise(() => {}) });
    afficher(routes, adresse);
    fireEvent.click(await screen.findByRole("button", { name: bouton }));
    const attente = await screen.findByRole("button", {
      name: "Enregistrement…",
    });
    expect(attente).toHaveProperty("disabled", true);
  });
});

test("le bandeau compte les points et chaque lien mène à son champ", async () => {
  simulerReseau({
    "POST /api/clients": () =>
      reponseJson(422, {
        detail: "Deux champs sont refusés.",
        champs: {
          nom: "Ce champ ne peut pas être vide.",
          quartier: "Ce champ a 100 caractères au plus.",
        },
      }),
  });
  afficher(routes, "/clients/nouveau");
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer le client" }),
  );

  const titre = await screen.findByText(
    "2 points à corriger avant d'enregistrer",
  );
  const bandeau = titre.closest('[role="alert"]') as HTMLElement;
  expect(screen.getAllByRole("alert")).toEqual([bandeau]);
  // Dans l'ordre de l'écran ; le message général n'est pas répété.
  const liens = within(bandeau).getAllByRole("link");
  expect(liens.map((lien) => lien.textContent)).toEqual([
    "Nom : Ce champ ne peut pas être vide.",
    "Quartier : Ce champ a 100 caractères au plus.",
  ]);
  expect(screen.queryByText("Deux champs sont refusés.")).toBeNull();
  await waitFor(() =>
    expect(document.activeElement).toBe(screen.getByLabelText("Nom")),
  );
  fireEvent.click(liens[1]);
  expect(document.activeElement).toBe(
    screen.getByLabelText("Quartier (facultatif)"),
  );
});

describe("la barre de validation", () => {
  test("est collée au bas de la fenêtre sur une page de création", async () => {
    simulerReseau(UNITES);
    afficher(routes, "/articles/nouveau");
    const barre = document.querySelector("[data-barre-validation]")!;
    expect(barre.className).toContain("fixed");
  });

  test("suit le formulaire sur la fiche d'un client", async () => {
    simulerReseau({
      "GET /api/clients": () => reponseJson(200, { total: 0, elements: [] }),
    });
    afficher(
      [
        {
          path: "/clients/:id",
          element: <FicheClientContenu client={SIDIBE} />,
        },
      ],
      "/clients/12",
    );
    const barre = document.querySelector("[data-barre-validation]")!;
    expect(barre.className).not.toContain("fixed");
    expect(
      within(barre as HTMLElement).getByRole("button", {
        name: "Enregistrer le client",
      }),
    ).toBeDefined();
  });

  test("suit le formulaire sur la fiche d'un site", async () => {
    simulerReseau({ "GET /api/sites": () => reponseJson(200, [MEDINE]) });
    afficher(routes, "/sites/1");
    await screen.findByRole("button", { name: "Enregistrer le site" });
    const barre = document.querySelector("[data-barre-validation]")!;
    expect(barre.className).not.toContain("fixed");
  });
});
