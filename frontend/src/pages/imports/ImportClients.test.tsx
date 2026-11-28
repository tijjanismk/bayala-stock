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

// Réseau simulé (CONTEXT.md, Tests) : aperçu et import des clients (I-2).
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
  nom_fichier: "clients.xlsx",
  empreinte: "a".repeat(64),
  deja_importe_le: null,
  a_creer: [
    {
      ligne: 2,
      nom: "Awa Traoré",
      telephone: "76123456",
      quartier: "Hamdallaye",
    },
    { ligne: 3, nom: "Moussa Keïta", telephone: "", quartier: "" },
  ],
  doublons: [
    { ligne: 4, nom: "Bah", telephone: "66 12", deja_ligne: null },
    { ligne: 5, nom: "awa traoré", telephone: "76 12 34 56", deja_ligne: 2 },
  ],
  erreurs: [],
  colonnes_ignorees: ["courriel"],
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
          initialEntries: ["/imports/clients"],
        })}
      />
    </QueryClientProvider>,
  );
}

async function choisir(nom = "clients.xlsx") {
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

test("l'aperçu montre clients à créer, doublons et colonnes ignorées, puis l'import renvoie le même fichier", async () => {
  const envois = fauxServeur([
    () => json(200, APERCU),
    () => json(201, { crees: 2, doublons: 2, fichier_conserve: true }),
  ]);
  afficher();
  await choisir();

  await cliquer("Voir l'aperçu");

  expect(
    await screen.findByText(/2 clients à créer, 2 doublons, 0 erreur/),
  ).toBeTruthy();
  expect(
    screen.getByText(/Colonnes ignorées, rien n'en sera gardé : courriel\./),
  ).toBeTruthy();
  const aCreer = screen.getByRole("region", { name: "Clients à créer" });
  expect(within(aCreer).getAllByRole("row")).toHaveLength(3);
  expect(within(aCreer).getByText("Hamdallaye")).toBeTruthy();
  const doublons = screen.getByRole("region", { name: "Doublons, non créés" });
  const cellules = within(doublons)
    .getAllByRole("row")
    .slice(1)
    .map((ligne) =>
      within(ligne)
        .getAllByRole("cell")
        .map((c) => c.textContent),
    );
  expect(cellules).toEqual([
    ["4", "Bah", "66 12", "Client déjà connu"],
    ["5", "awa traoré", "76 12 34 56", "Déjà ligne 2"],
  ]);

  await cliquer("Importer 2 clients");

  expect(await screen.findByText("Import terminé")).toBeTruthy();
  expect(
    screen.getByText(/2 clients créés, 2 doublons non créés/),
  ).toBeTruthy();
  expect(envois.map((e) => [e.chemin, e.nom])).toEqual([
    ["/api/imports/clients/apercu", "clients.xlsx"],
    ["/api/imports/clients", "clients.xlsx"],
  ]);
  expect(envois[0]!.type).toMatch(/^multipart\/form-data; boundary=/);
});

test("un fichier de doublons seulement n'offre pas d'import", async () => {
  fauxServeur([() => json(200, { ...APERCU, a_creer: [] })]);
  afficher();
  await choisir();

  await cliquer("Voir l'aperçu");

  expect(await screen.findByText(/0 client à créer, 2 doublons/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Importer/ })).toBeNull();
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
            champ: "telephone",
            message: "Cette case a 30 caractères au plus.",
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
  ).toEqual(["5", "B", "Cette case a 30 caractères au plus."]);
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
  await choisir("clients.csv");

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
  expect(ids([])).not.toContain("import-clients");
  expect(ids(["referentiels.importer_referentiels"])).toContain(
    "import-clients",
  );
  expect(
    MENU.flatMap((g) => g.entrees).find((e) => e.id === "import-clients")
      ?.chemin,
  ).toBe("/imports/clients");
});
