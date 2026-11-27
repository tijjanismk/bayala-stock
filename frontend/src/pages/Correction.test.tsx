import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";

// Réseau simulé (CONTEXT.md, Tests) : sites, recherche d'articles, corrections.

const SITE = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin",
  archive: false,
  ecriture: true,
};
const ARTICLES = [
  { id: 7, code: "RIZ-050", nom: "Riz brisé 50 kg", unite: "sac" },
  { id: 9, code: "SAV-048", nom: "Savon de ménage", unite: "carton" },
].map((article) => ({ ...article, archive: false }));

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Envoi = { cle: string | null; corps: Record<string, unknown> };

function fauxServeur(reponses: (() => Response)[]) {
  const envois: Envoi[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      if (url.pathname === "/api/sites") return json(200, [SITE]);
      if (url.pathname === "/api/articles") {
        const texte = (url.searchParams.get("recherche") ?? "").toLowerCase();
        const elements = ARTICLES.filter((article) =>
          `${article.code} ${article.nom}`.toLowerCase().includes(texte),
        );
        return json(200, { elements, total: elements.length });
      }
      if (
        url.pathname === "/api/stock/corrections" &&
        requete.method === "POST"
      ) {
        envois.push({
          cle: requete.headers.get("Idempotency-Key"),
          corps: (await requete.json()) as Record<string, unknown>,
        });
        const reponse = reponses.shift();
        if (!reponse) throw new Error("POST inattendu");
        return reponse();
      }
      throw new Error(`Requête inattendue : ${requete.method} ${url.pathname}`);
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
          initialEntries: ["/correction"],
        })}
      />
    </QueryClientProvider>,
  );
}

function actif(): HTMLElement {
  return document.activeElement as HTMLElement;
}

function quantite(nom: string, unite: string) {
  return screen.getByLabelText(`Quantité de ${nom}, en ${unite}`, {
    selector: "input",
  });
}

/** Deux lignes : retirer 3 sacs de riz, ajouter 1 carton de savon. */
async function saisirDeuxLignes() {
  const champ = await screen.findByRole("combobox", {
    name: "Ajouter un article",
  });
  champ.focus();
  for (const [code, nom, unite, valeur] of [
    ["RIZ", "Riz brisé 50 kg", "sac", "3"],
    ["SAV", "Savon de ménage", "carton", "1"],
  ]) {
    fireEvent.change(actif(), { target: { value: code } });
    await screen.findByRole("option", { name: new RegExp(nom) });
    fireEvent.keyDown(actif(), { key: "Enter" });
    expect(actif()).toBe(quantite(nom, unite));
    fireEvent.change(actif(), { target: { value: valeur } });
    fireEvent.keyDown(actif(), { key: "Enter" });
  }
  fireEvent.click(
    within(
      screen.getByRole("group", {
        name: "Sens de la correction de Savon de ménage",
      }),
    ).getByLabelText("Ajouter au stock"),
  );
  fireEvent.change(screen.getByLabelText("Motif"), {
    target: { value: "Comptage du matin" },
  });
}

async function demander() {
  fireEvent.submit(
    screen
      .getByRole("button", { name: "Enregistrer la correction" })
      .closest("form")!,
  );
  return screen.findByRole("dialog", { name: "Confirmer la correction" });
}

async function confirmer(dialogue: HTMLElement) {
  await act(async () => {
    fireEvent.click(
      within(dialogue).getByRole("button", { name: "Confirmer la correction" }),
    );
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("rien ne part avant la confirmation ; retirer part en négatif, avec le motif", async () => {
  const envois = fauxServeur([
    () =>
      json(201, {
        id: 51,
        nature: "correction",
        site_id: 1,
        site_code: "MED",
        site_nom: "Médine",
        auteur: "chef",
        date_reelle: "2026-11-27T10:00:00Z",
        date_saisie: "2026-11-27T10:00:00Z",
        motif: "Comptage du matin",
        reference: "",
        lignes: [],
      }),
  ]);
  afficher();
  await saisirDeuxLignes();

  const dialogue = await demander();
  expect(envois).toHaveLength(0);
  expect(within(dialogue).getByText("retirer 3 sac")).toBeDefined();
  expect(within(dialogue).getByText("ajouter 1 carton")).toBeDefined();

  // « Revenir à la saisie » ferme sans rien envoyer.
  fireEvent.click(
    within(dialogue).getByRole("button", { name: "Revenir à la saisie" }),
  );
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(envois).toHaveLength(0);

  await confirmer(await demander());

  await screen.findByText("Correction enregistrée");
  expect(envois).toHaveLength(1);
  expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
  expect(envois[0].corps).toEqual({
    site: 1,
    motif: "Comptage du matin",
    date_reelle: null,
    lignes: [
      { article: 7, quantite: "-3" },
      { article: 9, quantite: "1" },
    ],
  });
});

test("un refus de stock négatif s'affiche sous chaque ligne fautive", async () => {
  const riz = "Riz brisé 50 kg : le stock ne descend pas sous zéro : 2 sacs.";
  const savon = "Savon de ménage : le stock ne descend pas sous zéro : 0.";
  fauxServeur([
    () =>
      json(422, {
        detail: "2 lignes refusées.",
        lignes: [
          { rang: 1, article_id: 7, message: riz, disponible: "2.000" },
          { rang: 2, article_id: 9, message: savon, disponible: "0.000" },
        ],
      }),
  ]);
  afficher();
  await saisirDeuxLignes();
  await confirmer(await demander());

  expect((await screen.findByRole("alert")).textContent).toContain(
    "2 lignes refusées.",
  );
  for (const [nom, unite, message] of [
    ["Riz brisé 50 kg", "sac", riz],
    ["Savon de ménage", "carton", savon],
  ]) {
    const champ = quantite(nom, unite);
    expect(champ.getAttribute("aria-invalid")).toBe("true");
    expect(
      document.getElementById(champ.getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe(message);
  }
  // Le focus va sur la première ligne refusée.
  expect(actif()).toBe(quantite("Riz brisé 50 kg", "sac"));
});

test("sans le droit de corriger, le refus du serveur le dit", async () => {
  fauxServeur([
    () =>
      json(403, {
        detail: "Vous n'avez pas le droit de corriger le stock.",
        droit: "stock.corriger_stock",
      }),
  ]);
  afficher();
  await saisirDeuxLignes();
  await confirmer(await demander());

  const alerte = await screen.findByRole("alert");
  expect(alerte.textContent).toContain("Rien n'est enregistré");
  expect(alerte.textContent).toContain(
    "Vous n'avez pas le droit de corriger le stock.",
  );
});

test("un motif refusé s'affiche sous le motif", async () => {
  fauxServeur([
    () =>
      json(422, {
        detail: "Une correction porte un motif.",
        champs: { motif: "Une correction porte un motif." },
      }),
  ]);
  afficher();
  await saisirDeuxLignes();
  fireEvent.change(screen.getByLabelText("Motif"), { target: { value: "" } });
  await confirmer(await demander());

  await screen.findByRole("alert");
  const motif = screen.getByLabelText("Motif");
  expect(motif.getAttribute("aria-invalid")).toBe("true");
  expect(
    document.getElementById(motif.getAttribute("aria-describedby")!)
      ?.textContent,
  ).toBe("Une correction porte un motif.");
});
