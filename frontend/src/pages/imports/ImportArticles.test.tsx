import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { File as FichierNode } from "node:buffer";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { MENU, menuPermis } from "@/coque/menu";

// Réseau simulé (CONTEXT.md, Tests) : aperçu et import des articles (I-1).
// Le `Request` de Node ne lit pas le `FormData` de jsdom : celui de Node le
// remplace le temps des tests, avec des fichiers de Node.

async function formDataDeNode() {
  const vide = new Response("", {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  return (await vide.formData()).constructor as typeof FormData;
}

beforeEach(async () => {
  vi.stubGlobal("FormData", await formDataDeNode());
});

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

const APERCU = {
  nom_fichier: "articles.xlsx",
  empreinte: "a".repeat(64),
  deja_importe_le: null,
  a_creer: [
    { ligne: 2, code: "RIZ50", nom: "Riz 50 kg", unite: "pièce" },
    { ligne: 3, code: "HUI5", nom: "Huile 5 litres", unite: "bidon" },
  ],
  deja_connus: [{ ligne: 4, code: "SEL" }],
  erreurs: [],
  colonnes_ignorees: [],
};

type Envoi = { chemin: string; type: string | null; nom: string | null };

/** Faux serveur : `reponses` sert les POST, dans l'ordre. */
function fauxServeur(reponses: (() => Response)[]) {
  const envois: Envoi[] = [];
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    if (requete.method !== "POST") {
      throw new Error(`Requête inattendue : ${requete.method} ${url.pathname}`);
    }
    // Corps lu en texte : le lecteur de `formData()` de Node bute sur jsdom.
    const corps = await requete.text();
    envois.push({
      chemin: url.pathname,
      type: requete.headers.get("Content-Type"),
      nom: /name="fichier"; filename="([^"]+)"/.exec(corps)?.[1] ?? null,
    });
    const reponse = reponses.shift();
    if (!reponse) throw new Error("POST inattendu");
    return reponse();
  });
  vi.stubGlobal("fetch", faux);
  return envois;
}

function afficher() {
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <RouterProvider
        router={createMemoryRouter(routes, {
          initialEntries: ["/imports/articles"],
        })}
      />
    </QueryClientProvider>,
  );
}

async function choisir(nom = "articles.xlsx") {
  const champ = await screen.findByLabelText("Fichier Excel (.xlsx)");
  fireEvent.change(champ, {
    target: { files: [new FichierNode(["contenu"], nom)] },
  });
}

async function cliquer(nom: string) {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: nom }));
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("l'aperçu montre les articles à créer, puis l'import renvoie le même fichier", async () => {
  const envois = fauxServeur([
    () => json(200, APERCU),
    () => json(201, { crees: 2, deja_connus: 1, fichier_conserve: true }),
  ]);
  afficher();
  await choisir();

  await cliquer("Voir l'aperçu");

  expect(
    await screen.findByText(/2 articles à créer, 1 code déjà connu, 0 erreur/),
  ).toBeTruthy();
  const aCreer = screen.getByRole("region", { name: "Articles à créer" });
  expect(within(aCreer).getAllByRole("row")).toHaveLength(3);
  expect(within(aCreer).getByText("Huile 5 litres")).toBeTruthy();

  await cliquer("Importer 2 articles");

  expect(await screen.findByText("Import terminé")).toBeTruthy();
  expect(
    screen.getByText(/2 articles créés, 1 code déjà connu ignoré/),
  ).toBeTruthy();
  expect(envois.map((e) => [e.chemin, e.nom])).toEqual([
    ["/api/imports/articles/apercu", "articles.xlsx"],
    ["/api/imports/articles", "articles.xlsx"],
  ]);
  expect(envois[0]!.type).toMatch(/^multipart\/form-data; boundary=/);
});

test("le code est dit facultatif, et une ligne sans code l'annonce donné à l'import", async () => {
  fauxServeur([
    () =>
      json(200, {
        ...APERCU,
        a_creer: [{ ligne: 2, code: "", nom: "Riz 50 kg", unite: "pièce" }],
      }),
  ]);
  afficher();
  expect(await screen.findByText(/Le code est facultatif/)).toBeTruthy();
  await choisir();

  await cliquer("Voir l'aperçu");

  const aCreer = await screen.findByRole("region", {
    name: "Articles à créer",
  });
  const [, ligne] = within(aCreer).getAllByRole("row");
  expect(within(ligne!).getByText("Donné à l'import")).toBeTruthy();
});

test("un aperçu avec erreurs les montre par ligne et colonne, sans bouton d'import", async () => {
  fauxServeur([
    () =>
      json(200, {
        ...APERCU,
        a_creer: [],
        erreurs: [
          {
            ligne: 5,
            colonne: "B",
            champ: "nom",
            message: "Cette case ne peut pas être vide.",
          },
        ],
      }),
  ]);
  afficher();
  await choisir();

  await cliquer("Voir l'aperçu");

  const erreurs = await screen.findByRole("region", { name: "Erreurs" });
  const ligne = within(erreurs).getAllByRole("row")[1]!;
  expect(
    within(ligne)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual(["5", "B", "Cette case ne peut pas être vide."]);
  expect(screen.queryByRole("button", { name: /^Importer/ })).toBeNull();
});

test("un fichier déjà importé est annoncé et ne s'importe pas", async () => {
  fauxServeur([
    () => json(200, { ...APERCU, deja_importe_le: "2026-11-28T14:05:00Z" }),
  ]);
  afficher();
  await choisir();

  await cliquer("Voir l'aperçu");

  expect(await screen.findByText("Fichier déjà importé")).toBeTruthy();
  expect(screen.getByText(/28\/11\/2026 14:05/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Importer/ })).toBeNull();
});

test("le refus du serveur s'affiche avec ses lignes", async () => {
  fauxServeur([
    () =>
      json(422, {
        detail:
          "Ce fichier n'est pas un classeur Excel (.xlsx) : enregistrez-le en .xlsx.",
      }),
  ]);
  afficher();
  await choisir("articles.csv");

  await cliquer("Voir l'aperçu");

  expect(await screen.findByText("Import refusé")).toBeTruthy();
  expect(
    screen.getByText(/Ce fichier n'est pas un classeur Excel/),
  ).toBeTruthy();
});

test("sans fichier, l'aperçu le demande sans appeler le serveur", async () => {
  const envois = fauxServeur([]);
  afficher();
  await screen.findByLabelText("Fichier Excel (.xlsx)");

  await cliquer("Voir l'aperçu");

  expect(screen.getByText("Choisissez d'abord un fichier.")).toBeTruthy();
  expect(envois).toEqual([]);
});

test("serveur injoignable : message réseau", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );
  afficher();
  await choisir();

  await cliquer("Voir l'aperçu");

  expect(await screen.findByText(/Le serveur n'a pas répondu/)).toBeTruthy();
});

test("l'entrée du menu suit le droit d'importer", () => {
  const ids = (droits: string[]) =>
    menuPermis(droits).flatMap((g) => g.entrees.map((e) => e.id));
  expect(ids([])).not.toContain("import-articles");
  expect(ids(["referentiels.importer_referentiels"])).toContain(
    "import-articles",
  );
  expect(
    MENU.flatMap((g) => g.entrees).find((e) => e.id === "import-articles")
      ?.chemin,
  ).toBe("/imports/articles");
});
