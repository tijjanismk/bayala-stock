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
  const champ = await screen.findByLabelText("Choisir le fichier Excel");
  await act(async () => {
    fireEvent.change(champ, {
      target: { files: [new FichierNode(["contenu"], nom)] },
    });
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

  expect(
    await screen.findByText(/2 articles à créer, 1 code déjà connu, 0 erreur/),
  ).toBeTruthy();
  // Une seule table, dans l'ordre du fichier, avec le résultat de chaque ligne.
  const lignes = screen.getByRole("region", { name: "Lignes du fichier" });
  expect(
    within(lignes)
      .getAllByRole("row")
      .slice(1)
      .map((ligne) =>
        within(ligne)
          .getAllByRole("cell")
          .map((c) => c.textContent),
      ),
  ).toEqual([
    ["2", "RIZ50", "Riz 50 kg", "pièce", "À créer"],
    ["3", "HUI5", "Huile 5 litres", "bidon", "À créer"],
    ["4", "SEL", "", "", "Code déjà connu, ignoré"],
  ]);
  expect(screen.getByText("Fichier choisi :")).toBeTruthy();
  expect(screen.getAllByText("articles.xlsx").length).toBeGreaterThan(0);

  await cliquer("Importer 2 articles");

  expect(await screen.findByText("Import terminé")).toBeTruthy();
  // Le bouton est en bas, dans la barre : le focus va au résultat, en haut.
  expect(
    document.activeElement?.contains(screen.getByText("Import terminé")),
  ).toBe(true);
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
  expect(await screen.findByText(/le code \(facultatif/)).toBeTruthy();
  await choisir();

  const aCreer = await screen.findByRole("region", {
    name: "Lignes du fichier",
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

  const erreurs = await screen.findByRole("region", { name: "Erreurs" });
  const ligne = within(erreurs).getAllByRole("row")[1]!;
  expect(
    within(ligne)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual(["5", "B", "Cette case ne peut pas être vide."]);
  expect(screen.getByRole("button", { name: "Importer" })).toHaveProperty(
    "disabled",
    true,
  );
});

test("un fichier déjà importé est annoncé et ne s'importe pas", async () => {
  fauxServeur([
    () => json(200, { ...APERCU, deja_importe_le: "2026-11-28T14:05:00Z" }),
  ]);
  afficher();
  await choisir();

  expect(await screen.findByText("Fichier déjà importé")).toBeTruthy();
  expect(screen.getByText(/28\/11\/2026 14:05/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Importer" })).toHaveProperty(
    "disabled",
    true,
  );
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

  expect(await screen.findByText("Import refusé")).toBeTruthy();
  expect(
    screen.getByText(/Ce fichier n'est pas un classeur Excel/),
  ).toBeTruthy();
});

test("sans fichier, « Importer » est inactif et l'écran dit pourquoi", async () => {
  const envois = fauxServeur([]);
  afficher();
  await screen.findByLabelText("Choisir le fichier Excel");

  expect(screen.getAllByText("Aucun fichier choisi.").length).toBeGreaterThan(
    0,
  );
  expect(screen.getByRole("button", { name: "Importer" })).toHaveProperty(
    "disabled",
    true,
  );
  expect(envois).toEqual([]);
});

test("deux fichiers choisis à la suite : seul l'aperçu du dernier s'affiche", async () => {
  let repondrePremier: (reponse: Response) => void = () => {};
  const premier = new Promise<Response>((r) => {
    repondrePremier = r;
  });
  fauxServeur([
    () => premier as unknown as Response,
    () =>
      json(200, {
        ...APERCU,
        nom_fichier: "second.xlsx",
        a_creer: [APERCU.a_creer[0]],
      }),
  ]);
  afficher();
  await choisir("premier.xlsx");
  await choisir("second.xlsx");
  expect(
    await screen.findByRole("button", { name: "Importer 1 article" }),
  ).toBeTruthy();

  // L'aperçu du premier fichier répond après celui du second : ignoré.
  await act(async () => {
    repondrePremier(json(200, { ...APERCU, nom_fichier: "premier.xlsx" }));
  });

  expect(screen.queryAllByText(/2 articles à créer/)).toEqual([]);
  expect(
    screen.getByRole("button", { name: "Importer 1 article" }),
  ).toBeTruthy();
});

test("un import refusé par le serveur : le focus va au refus", async () => {
  fauxServeur([
    () => json(200, APERCU),
    () => json(422, { detail: "Ce fichier a déjà été importé." }),
  ]);
  afficher();
  await choisir();
  await screen.findByRole("button", { name: "Importer 2 articles" });
  await cliquer("Importer 2 articles");

  const refus = await screen.findByText("Ce fichier a déjà été importé.");
  expect(document.activeElement?.contains(refus)).toBe(true);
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
