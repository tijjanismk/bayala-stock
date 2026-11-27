import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { jourABamako } from "@/pages/saisie";

// Réseau simulé (CONTEXT.md, Tests) : sites, recherche d'articles, entrées.

const SITE = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin",
  archive: false,
  ecriture: true,
};
const ARTICLES = Array.from({ length: 12 }, (_, rang) => {
  const numero = String(rang + 1).padStart(2, "0");
  return {
    id: 100 + rang + 1,
    code: `ART-${numero}`,
    nom: `Article ${numero}`,
    unite: "sac",
    archive: false,
  };
});

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Envoi = { cle: string | null; corps: Record<string, unknown> };

/** Faux serveur : `reponses` sert les POST d'entrée, dans l'ordre. */
function fauxServeur(
  reponses: (() => Response | Promise<Response>)[],
  sites = [SITE],
) {
  const envois: Envoi[] = [];
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    if (url.pathname === "/api/sites") return json(200, sites);
    if (url.pathname === "/api/articles") {
      const texte = (url.searchParams.get("recherche") ?? "").toLowerCase();
      const elements = ARTICLES.filter((article) =>
        `${article.code} ${article.nom}`.toLowerCase().includes(texte),
      );
      return json(200, { elements, total: elements.length });
    }
    if (url.pathname === "/api/stock/entrees" && requete.method === "POST") {
      envois.push({
        cle: requete.headers.get("Idempotency-Key"),
        corps: (await requete.json()) as Record<string, unknown>,
      });
      const reponse = reponses.shift();
      if (!reponse) throw new Error("POST inattendu");
      return reponse();
    }
    throw new Error(`Requête inattendue : ${requete.method} ${url.pathname}`);
  });
  vi.stubGlobal("fetch", faux);
  return envois;
}

function operation(lignes: number) {
  return {
    id: 42,
    nature: "entree",
    site_id: 1,
    site_code: "MED",
    site_nom: "Médine",
    auteur: "awa",
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    motif: "",
    reference: "",
    lignes: ARTICLES.slice(0, lignes).map((article) => ({
      article_id: article.id,
      code: article.code,
      nom: article.nom,
      site_id: 1,
      quantite: "1.000",
      en_transit: false,
    })),
  };
}

function afficher() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider
        router={createMemoryRouter(routes, { initialEntries: ["/entree"] })}
      />
    </QueryClientProvider>,
  );
}

function actif(): HTMLElement {
  return document.activeElement as HTMLElement;
}

/** Au clavier : tape la recherche, Entrée choisit, tape la quantité, Entrée. */
async function saisirLigne(code: string, nom: string, quantite: string) {
  fireEvent.change(actif(), { target: { value: code } });
  await screen.findByRole("option", { name: new RegExp(nom) });
  fireEvent.keyDown(actif(), { key: "Enter" });
  expect(actif()).toBe(
    screen.getByLabelText(`Quantité de ${nom}, en sac`, { selector: "input" }),
  );
  fireEvent.change(actif(), { target: { value: quantite } });
  fireEvent.keyDown(actif(), { key: "Enter" });
}

async function recherche() {
  return screen.findByRole("combobox", { name: "Ajouter un article" });
}

/** Valide comme le clavier le fait : Entrée ou Espace sur le bouton d'envoi. */
async function valider() {
  const bouton = screen.getByRole("button", { name: "Enregistrer l'entrée" });
  expect(bouton.getAttribute("type")).toBe("submit");
  await act(async () => {
    fireEvent.submit(bouton.closest("form")!);
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("une entrée de 10 lignes se saisit au clavier seul", async () => {
  const envois = fauxServeur([() => json(201, operation(10))]);
  afficher();
  const champ = await recherche();
  champ.focus();

  for (let rang = 1; rang <= 10; rang += 1) {
    const numero = String(rang).padStart(2, "0");
    await saisirLigne(`ART-${numero}`, `Article ${numero}`, `${rang}`);
    // Entrée dans la quantité ramène à la recherche, jamais à l'envoi.
    expect(actif()).toBe(champ);
  }
  expect(envois).toHaveLength(0);
  expect(screen.getByText("10 articles")).toBeDefined();

  await valider();

  await screen.findByText("Entrée enregistrée");
  expect(envois).toHaveLength(1);
  expect(envois[0].corps).toEqual({
    site: 1,
    reference: "",
    date_reelle: null,
    lignes: ARTICLES.slice(0, 10).map((article, rang) => ({
      article: article.id,
      quantite: `${rang + 1}`,
    })),
  });
  // Après le succès, la saisie est vide et le focus revient à la recherche.
  expect(actif()).toBe(champ);
  expect(
    screen.queryByLabelText(/^Quantité de/, { selector: "input" }),
  ).toBeNull();
});

test("Échap ferme les propositions et les flèches choisissent un autre article", async () => {
  fauxServeur([]);
  afficher();
  const champ = await recherche();
  champ.focus();
  fireEvent.change(champ, { target: { value: "Article 0" } });
  await screen.findByRole("option", { name: /Article 01/ });

  fireEvent.keyDown(champ, { key: "ArrowDown" });
  expect(champ.getAttribute("aria-activedescendant")).toBe(
    screen.getByRole("option", { name: /Article 02/ }).id,
  );
  fireEvent.keyDown(champ, { key: "Escape" });
  expect(champ.getAttribute("aria-expanded")).toBe("false");

  fireEvent.keyDown(champ, { key: "ArrowDown" });
  fireEvent.keyDown(champ, { key: "Enter" });
  expect(actif()).toBe(
    screen.getByLabelText("Quantité de Article 03, en sac", {
      selector: "input",
    }),
  );
});

test("la référence, la date et la virgule partent comme le serveur les attend", async () => {
  const envois = fauxServeur([() => json(201, operation(1))]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "12,5");

  fireEvent.change(screen.getByLabelText("Référence"), {
    target: { value: "Conteneur MSKU 448 201" },
  });
  fireEvent.change(screen.getByLabelText("Date de l'entrée"), {
    target: { value: "2026-01-05" },
  });
  await valider();

  await screen.findByText("Entrée enregistrée");
  expect(envois[0].corps).toMatchObject({
    reference: "Conteneur MSKU 448 201",
    date_reelle: "2026-01-05T12:00:00+00:00",
    lignes: [{ article: 101, quantite: "12.5" }],
  });
  expect(jourABamako()).toMatch(/^\d{4}-\d{2}-\d{2}$/);
});

test("la même clé repart après une coupure, une nouvelle après un succès", async () => {
  const envois = fauxServeur([
    () => {
      throw new TypeError("réseau coupé");
    },
    () => json(201, operation(1)),
    () => json(201, operation(1)),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");

  await valider();
  expect(await screen.findByText("Réponse non reçue")).toBeDefined();
  // La saisie reste : on réessaie le même geste.
  expect(
    screen.getByLabelText("Quantité de Article 01, en sac", {
      selector: "input",
    }),
  ).toBeDefined();

  await valider();
  await screen.findByText("Entrée enregistrée");

  champ.focus();
  await saisirLigne("ART-02", "Article 02", "1");
  await valider();
  await waitFor(() => expect(envois).toHaveLength(3));

  const [premier, second, troisieme] = envois.map((envoi) => envoi.cle);
  expect(premier).toMatch(/^[0-9a-f-]{36}$/);
  expect(second).toBe(premier);
  expect(troisieme).not.toBe(premier);
});

test("un refus d'une ligne s'affiche sous elle, le détail en alerte", async () => {
  const message = "Article 02 : une quantité doit être strictement positive.";
  fauxServeur([
    () =>
      json(422, {
        detail: message,
        lignes: [{ rang: 2, article_id: 102, message }],
      }),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "3");
  await saisirLigne("ART-02", "Article 02", "0");

  await valider();

  const alerte = await screen.findByRole("alert");
  expect(alerte.textContent).toContain(message);
  const fautive = screen.getByLabelText("Quantité de Article 02, en sac", {
    selector: "input",
  });
  expect(fautive.getAttribute("aria-invalid")).toBe("true");
  expect(
    document.getElementById(fautive.getAttribute("aria-describedby")!)
      ?.textContent,
  ).toBe(message);
  expect(actif()).toBe(fautive);
  const bonne = screen.getByLabelText("Quantité de Article 01, en sac", {
    selector: "input",
  });
  expect(bonne.getAttribute("aria-invalid")).toBe("false");
});

test("un utilisateur sans site où écrire le lit, sans formulaire", async () => {
  fauxServeur([], [{ ...SITE, ecriture: false }]);
  afficher();
  expect(await screen.findByText("Aucun site où saisir")).toBeDefined();
  expect(screen.queryByRole("combobox")).toBeNull();
});

test("avec plusieurs sites, on choisit celui de l'entrée", async () => {
  const envois = fauxServeur(
    [() => json(201, operation(1))],
    [SITE, { ...SITE, id: 2, code: "SOG", nom: "Sogoniko", nature: "depot" }],
  );
  afficher();
  const champ = await recherche();
  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "2" } });
  expect(
    screen.getByText("Marchandise qui arrive au dépôt Sogoniko"),
  ).toBeDefined();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "1");
  await valider();
  await screen.findByText("Entrée enregistrée");
  expect(envois[0].corps.site).toBe(2);
});
