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

// Réseau simulé (CONTEXT.md, Tests) : sites, aperçu et import du stock
// initial (I-3). Le `FormData` de Node remplace celui de jsdom (voir
// ImportArticles.test.tsx).

async function formDataDeNode() {
  const vide = new Response("", {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  return (await vide.formData()).constructor as typeof FormData;
}

beforeEach(async () => {
  vi.stubGlobal("FormData", await formDataDeNode());
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const SITES = [
  { id: 1, code: "MED", nom: "Médine", nature: "magasin" },
  { id: 2, code: "KAL", nom: "Kalaban", nature: "depot" },
].map((site) => ({ ...site, archive: false, ecriture: true }));

const CONTROLE = {
  lignes: 3,
  articles: 1,
  zeros: 1,
  cases_vides: 1,
  total: "1284.500",
};

const APERCU = {
  nom_fichier: "inventaire.xlsx",
  empreinte: "a".repeat(64),
  site: { id: 2, nom: "Kalaban" },
  lignes: [
    {
      ligne: 2,
      code: "RIZ50",
      nom: "Riz brisé 50 kg",
      unite: "sac",
      quantite: "1284.500",
      vide: false,
    },
    {
      ligne: 3,
      code: "MIL",
      nom: "Mil 100 kg",
      unite: "sac",
      quantite: "0.000",
      vide: true,
    },
    {
      ligne: 5,
      code: "SEL",
      nom: "Sel",
      unite: "sac",
      quantite: "0.000",
      vide: false,
    },
  ],
  erreurs: [],
  colonnes_ignorees: ["nom"],
  controle: CONTROLE,
};

const RESULTAT = {
  operation_id: 40,
  site: { id: 2, nom: "Kalaban" },
  deja_enregistree: false,
  fichier: CONTROLE,
  enregistre: { articles: 1, total: "1284.500" },
  fichier_conserve: true,
};

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Envoi = { chemin: string; cle: string | null; nom: string | null };

/** Faux serveur : les sites, puis `reponses` pour les POST, dans l'ordre. */
function fauxServeur(reponses: (() => Response)[]) {
  const envois: Envoi[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      if (url.pathname === "/api/sites") return json(200, SITES);
      if (requete.method !== "POST") {
        throw new Error(
          `Requête inattendue : ${requete.method} ${url.pathname}`,
        );
      }
      const corps = await requete.text();
      envois.push({
        chemin: url.pathname,
        cle: requete.headers.get("Idempotency-Key"),
        nom: /name="fichier"; filename="([^"]+)"/.exec(corps)?.[1] ?? null,
      });
      const reponse = reponses.shift();
      if (!reponse) throw new Error("POST inattendu");
      return reponse();
    }),
  );
  return envois;
}

function afficher() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider
        router={createMemoryRouter(routes, {
          initialEntries: ["/imports/stock-initial"],
        })}
      />
    </QueryClientProvider>,
  );
}

async function choisirSiteEtFichier() {
  const site = await screen.findByLabelText("Site");
  await screen.findByRole("option", { name: "Kalaban (KAL)" });
  fireEvent.change(site, { target: { value: "2" } });
  // Le choix du fichier lance l'aperçu (E-22).
  await act(async () => {
    fireEvent.change(screen.getByLabelText("Choisir le fichier Excel"), {
      target: { files: [new FichierNode(["contenu"], "inventaire.xlsx")] },
    });
  });
}

async function cliquer(nom: string | RegExp) {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: nom }));
  });
}

function valeursDu(rapport: HTMLElement) {
  return Object.fromEntries(
    within(rapport)
      .getAllByRole("term")
      .map((terme) => [
        terme.textContent,
        terme.nextElementSibling?.textContent,
      ]),
  );
}

test("l'aperçu montre le rapport de contrôle, puis l'import compare l'écrit au fichier", async () => {
  const envois = fauxServeur([
    () => json(200, APERCU),
    () => json(201, RESULTAT),
  ]);
  afficher();
  await choisirSiteEtFichier();

  const rapport = await screen.findByRole("region", {
    name: "Rapport de contrôle",
  });
  expect(valeursDu(rapport)).toEqual({
    "Lignes lues": "3",
    "Articles en stock (quantité non nulle)": "1",
    "Lignes à zéro": "1",
    "Cases de quantité vides, comptées à zéro": "1",
    "Total des quantités": "1 284,5",
  });
  const lignes = screen.getByRole("region", { name: "Lignes lues" });
  expect(within(lignes).getByText("vide (0)")).toBeTruthy();
  expect(within(lignes).getByText(/^1.284,5 sac$/)).toBeTruthy();
  expect(
    screen.getByText("Colonnes ignorées, rien n'en sera gardé : nom."),
  ).toBeTruthy();

  await cliquer("Importer le stock initial");

  expect(await screen.findByText("Stock initial enregistré")).toBeTruthy();
  expect(
    screen.getByText(/Les chiffres écrits sont ceux du fichier/),
  ).toBeTruthy();
  const tableau = screen.getByRole("region", { name: "Rapport de contrôle" });
  const total = within(tableau)
    .getByRole("rowheader", { name: "Total des quantités" })
    .closest("tr")!;
  expect(
    within(total)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual(["1 284,5", "1 284,5"]);
  expect(within(tableau).getByText(/cases de quantité vides/)).toBeTruthy();
  expect(envois.map((e) => [e.chemin, e.nom])).toEqual([
    ["/api/imports/stock-initial/2/apercu", "inventaire.xlsx"],
    ["/api/imports/stock-initial/2", "inventaire.xlsx"],
  ]);
  expect(envois[1]!.cle).toMatch(/^[0-9a-f-]{36}$/);
});

test("un aperçu avec erreurs les montre par ligne, sans bouton d'import", async () => {
  fauxServeur([
    () =>
      json(200, {
        ...APERCU,
        lignes: [],
        controle: { ...CONTROLE, lignes: 0, articles: 0, total: "0.000" },
        erreurs: [
          {
            ligne: 4,
            colonne: "A",
            champ: "code",
            message: "Article inconnu : aucun article n'a le code « XX ».",
          },
        ],
      }),
  ]);
  afficher();
  await choisirSiteEtFichier();

  const erreurs = await screen.findByRole("region", { name: "Erreurs" });
  expect(
    within(within(erreurs).getAllByRole("row")[1]!)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual(["4", "A", "Article inconnu : aucun article n'a le code « XX »."]);
  expect(
    screen.getByRole("button", { name: "Importer le stock initial" }),
  ).toHaveProperty("disabled", true);
});

test("le refus du serveur s'affiche ; un nouvel essai après le réseau garde la clé", async () => {
  let essais = 0;
  const envois = fauxServeur([
    () => json(200, APERCU),
    () => {
      essais += 1;
      throw new TypeError("Failed to fetch");
    },
    () => json(422, { detail: "Ce site a déjà son stock initial (H34)." }),
  ]);
  afficher();
  await choisirSiteEtFichier();
  await screen.findByRole("region", { name: "Rapport de contrôle" });

  await cliquer("Importer le stock initial");
  expect(await screen.findByText(/Le serveur n'a pas répondu/)).toBeTruthy();
  await cliquer("Importer le stock initial");

  expect(
    await screen.findByText("Ce site a déjà son stock initial (H34)."),
  ).toBeTruthy();
  expect(essais).toBe(1);
  expect(envois[1]!.cle).toBe(envois[2]!.cle);
});

test("le rapport s'imprime par le navigateur", async () => {
  fauxServeur([() => json(200, APERCU)]);
  const imprimer = vi.fn();
  vi.stubGlobal("print", imprimer);
  afficher();
  await choisirSiteEtFichier();
  await screen.findByRole("region", { name: "Rapport de contrôle" });

  await cliquer("Imprimer");

  expect(imprimer).toHaveBeenCalledOnce();
});

test("sans fichier, « Importer » est inactif et rien ne part", async () => {
  const envois = fauxServeur([]);
  afficher();
  await screen.findByRole("option", { name: "Kalaban (KAL)" });

  expect(
    screen.getByRole("button", { name: "Importer le stock initial" }),
  ).toHaveProperty("disabled", true);
  expect(envois).toEqual([]);
});

test("un autre site, le fichier choisi : l'aperçu se refait pour lui", async () => {
  const envois = fauxServeur([
    () => json(200, APERCU),
    () => json(200, APERCU),
    () => json(201, RESULTAT),
  ]);
  afficher();
  await choisirSiteEtFichier();
  await screen.findByRole("region", { name: "Rapport de contrôle" });

  await act(async () => {
    fireEvent.change(screen.getByLabelText("Site"), { target: { value: "1" } });
  });
  await screen.findByRole("region", { name: "Rapport de contrôle" });
  await cliquer("Importer le stock initial");
  await screen.findByText("Stock initial enregistré");

  expect(envois.map((e) => e.chemin)).toEqual([
    "/api/imports/stock-initial/2/apercu",
    "/api/imports/stock-initial/1/apercu",
    "/api/imports/stock-initial/2",
  ]);
});

test("l'entrée du menu suit le droit d'importer le stock initial", () => {
  const ids = (droits: string[]) =>
    menuPermis(droits).flatMap((g) => g.entrees.map((e) => e.id));
  expect(ids([])).not.toContain("import-stock-initial");
  expect(ids(["stock.importer_stock_initial"])).toContain(
    "import-stock-initial",
  );
  expect(
    MENU.flatMap((g) => g.entrees).find((e) => e.id === "import-stock-initial")
      ?.chemin,
  ).toBe("/imports/stock-initial");
});
