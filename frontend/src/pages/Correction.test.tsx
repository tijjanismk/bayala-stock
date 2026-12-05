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
import { attendreSousLeChamp } from "@/pages/referentiels/essais";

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
  ...Array.from({ length: 10 }, (_, rang) => ({
    id: 20 + rang,
    code: `LOT-${String(rang + 1).padStart(2, "0")}`,
    nom: `Lot ${String(rang + 1).padStart(2, "0")}`,
    unite: "sac",
  })),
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

function operation(lignes: number) {
  return {
    id: 51,
    numero: "COR-51",
    nature: "correction",
    site_id: 1,
    site_code: "MED",
    site_nom: "Médine",
    auteur: "chef",
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    motif: "Comptage du matin",
    reference: "",
    lignes: Array.from({ length: lignes }, (_, rang) => ({
      article_id: rang + 1,
      quantite: "1.000",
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
        numero: "COR-51",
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
  expect(within(dialogue).getByText("retirer 3 sacs")).toBeDefined();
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

  // Le bandeau compte les deux points et mène à chacun ; le détail général
  // ne se répète pas en message (E-23).
  await screen.findByText("2 points à corriger avant d'enregistrer");
  expect(screen.queryByText("Rien n'est enregistré")).toBeNull();
  for (const [nom, unite, message, ligne] of [
    ["Riz brisé 50 kg", "sac", riz, "Ligne 1, Riz brisé 50 kg"],
    ["Savon de ménage", "carton", savon, "Ligne 2, Savon de ménage"],
  ]) {
    const champ = quantite(nom, unite);
    attendreSousLeChamp(
      document.getElementById(champ.getAttribute("aria-describedby")!)!,
      champ.id,
      ligne,
    );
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

  const alerte = (await screen.findByText("Rien n'est enregistré")).closest(
    "[role=alert]",
  )!;
  expect(alerte.textContent).toContain("Rien n'est enregistré");
  expect(alerte.textContent).toContain(
    "Vous n'avez pas le droit de corriger le stock.",
  );
});

test("un motif absent : le serveur le dit par son détail, en alerte près du bouton", async () => {
  // Forme réelle du refus (`RefusMetier`, config/erreurs.py) : `detail` seul.
  const envois = fauxServeur([
    () => json(422, { detail: "Une correction porte un motif." }),
  ]);
  afficher();
  await saisirDeuxLignes();
  fireEvent.change(screen.getByLabelText("Motif"), { target: { value: "" } });
  await confirmer(await demander());

  const titre = await screen.findByText("Rien n'est enregistré");
  expect(titre.closest("[role=alert]")?.textContent).toContain(
    "Une correction porte un motif.",
  );
  expect(envois[0].corps.motif).toBe("");
  // La saisie reste pour qu'on ajoute le motif et qu'on renvoie.
  expect(quantite("Riz brisé 50 kg", "sac")).toBeDefined();
});

test("le sens seul donne le signe : un « - » tapé dans la quantité est retiré", async () => {
  const envois = fauxServeur([() => json(422, { detail: "refus simulé" })]);
  afficher();
  await saisirDeuxLignes();
  const savon = quantite("Savon de ménage", "carton");
  fireEvent.change(savon, { target: { value: "-3" } });
  expect((savon as HTMLInputElement).value).toBe("3");
  const riz = quantite("Riz brisé 50 kg", "sac");
  fireEvent.change(riz, { target: { value: "-2" } });

  const dialogue = await demander();
  expect(within(dialogue).getByText("ajouter 3 cartons")).toBeDefined();
  expect(within(dialogue).getByText("retirer 2 sacs")).toBeDefined();
  await confirmer(dialogue);

  await screen.findByText("Rien n'est enregistré");
  expect(envois[0].corps.lignes).toEqual([
    { article: 7, quantite: "-2" },
    { article: 9, quantite: "3" },
  ]);
});

test("Entrée sur un bouton radio ou la date n'ouvre pas la confirmation", async () => {
  fauxServeur([]);
  afficher();
  await saisirDeuxLignes();
  const sens = within(
    screen.getByRole("group", {
      name: "Sens de la correction de Savon de ménage",
    }),
  ).getByLabelText("Ajouter au stock");
  expect(fireEvent.keyDown(sens, { key: "Enter" })).toBe(false);
  expect(
    fireEvent.keyDown(screen.getByLabelText("Date de la correction"), {
      key: "Enter",
    }),
  ).toBe(false);
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("après une coupure, la correction se fige et se renvoie telle quelle, sans nouvelle confirmation", async () => {
  const envois = fauxServeur([
    () => {
      throw new TypeError("réseau coupé");
    },
    () => json(422, { detail: "refus simulé" }),
  ]);
  afficher();
  await saisirDeuxLignes();
  await confirmer(await demander());

  expect(await screen.findByText("Réponse non reçue")).toBeDefined();
  for (const controle of [
    screen.getByLabelText("Motif"),
    quantite("Riz brisé 50 kg", "sac"),
    ...screen.getAllByRole("radio"),
  ]) {
    expect(controle.matches(":disabled")).toBe(true);
  }

  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
  });
  expect(screen.queryByRole("dialog")).toBeNull();
  await screen.findByText("Rien n'est enregistré");
  expect(envois).toHaveLength(2);
  expect(envois[1]).toEqual(envois[0]);
  // Le 422 dit que rien n'est enregistré : la saisie redevient corrigeable.
  expect(screen.getByLabelText("Motif").matches(":disabled")).toBe(false);
});

test("une correction de dix lignes se saisit au clavier seul, avec le sens et le motif (E-23)", async () => {
  const envois = fauxServeur([() => json(201, operation(10))]);
  afficher();
  const champ = await screen.findByRole("combobox", {
    name: "Ajouter un article",
  });
  champ.focus();
  for (let rang = 1; rang <= 10; rang += 1) {
    const nom = `Lot ${String(rang).padStart(2, "0")}`;
    fireEvent.change(actif(), {
      target: { value: `LOT-${String(rang).padStart(2, "0")}` },
    });
    await screen.findByRole("option", { name: new RegExp(nom) });
    fireEvent.keyDown(actif(), { key: "Enter" });
    expect(actif()).toBe(quantite(nom, "sac"));
    fireEvent.change(actif(), { target: { value: `${rang}` } });
    fireEvent.keyDown(actif(), { key: "Enter" });
    // Entrée dans la quantité ramène à la recherche, jamais à l'envoi.
    expect(actif()).toBe(champ);
  }
  fireEvent.change(screen.getByLabelText("Motif"), {
    target: { value: "Comptage du matin" },
  });
  await confirmer(await demander());

  expect(envois).toHaveLength(1);
  expect(envois[0].corps.lignes).toEqual(
    ARTICLES.slice(2).map((article, rang) => ({
      article: article.id,
      quantite: `-${rang + 1}`,
    })),
  );
});

test("un double appui sur « Confirmer la correction » n'envoie qu'une fois (E-23)", async () => {
  const envois = fauxServeur([() => json(201, operation(2))]);
  afficher();
  await saisirDeuxLignes();
  const dialogue = await demander();
  const confirmation = within(dialogue).getByRole("button", {
    name: "Confirmer la correction",
  });
  await act(async () => {
    fireEvent.click(confirmation);
    fireEvent.click(confirmation);
  });
  await screen.findByText("Correction enregistrée");
  expect(envois).toHaveLength(1);
});

test("les colonnes N°, Article, Sens, Quantité ; le récapitulatif est retiré (E-23)", async () => {
  fauxServeur([]);
  afficher();
  await screen.findByRole("combobox", { name: "Ajouter un article" });
  const tete = within(screen.getByRole("table")).getAllByRole("columnheader");
  expect(tete.map((colonne) => colonne.textContent)).toEqual([
    "N°",
    "Article",
    "Sens",
    "Quantité",
    "Retirer",
  ]);
  expect(screen.queryByText("Récapitulatif")).toBeNull();
});

// E-36 (ADR 0027, B2) : plus de refus faute de stock ; le serveur dit le
// stock écrit quand il est négatif, et l'écran le redit sans bloquer.

test("retirer plus que le stock : la correction est enregistrée, l'avertissement dit le stock négatif", async () => {
  const envois = fauxServeur([
    () =>
      json(201, {
        ...operation(0),
        lignes: [
          {
            article_id: 7,
            code: "RIZ-050",
            nom: "Riz brisé 50 kg",
            unite: "sac",
            site_id: 1,
            quantite: "-3.000",
            stock_negatif: "-1.000",
          },
          {
            article_id: 9,
            code: "SAV-048",
            nom: "Savon de ménage",
            unite: "carton",
            site_id: 1,
            quantite: "1.000",
            stock_negatif: null,
          },
        ],
      }),
  ]);
  afficher();
  await saisirDeuxLignes();
  await confirmer(await demander());

  await screen.findByText("Correction enregistrée");
  expect(envois).toHaveLength(1);
  // La saisie est vidée : rien n'attend une seconde confirmation.
  expect(
    screen.queryByLabelText(/^Quantité de/, { selector: "input" }),
  ).toBeNull();
  const alerte = screen.getByRole("alert");
  expect(alerte.textContent).toContain("Stock négatif");
  expect(alerte.textContent).toContain(
    "Riz brisé 50 kg : le stock écrit est de −1 sac au magasin Médine.",
  );
  // `null` vaut absent : le savon n'est pas dit.
  expect(alerte.textContent).not.toContain("Savon");
});
