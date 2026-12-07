import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";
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
    numero: "ENT-42",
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
  expect(
    within(screen.getByRole("table")).getByText("10 articles"),
  ).toBeDefined();

  await valider();

  await screen.findByText("Entrée enregistrée");
  // E-16 : le numéro rendu par le serveur, tel quel (ADR 0018).
  expect(screen.getByText(/^Opération ENT-42, 10 articles au/)).toBeDefined();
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

  fireEvent.change(screen.getByLabelText(/^Référence/), {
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
});

test("Entrée dans un champ ne valide jamais le formulaire", async () => {
  fauxServeur([]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  // Un navigateur envoie un formulaire sur Entrée dans un champ (envoi
  // implicite) ; jsdom ne le fait pas : on vérifie que l'écran l'empêche.
  for (const cible of [
    screen.getByLabelText(/^Référence/),
    screen.getByLabelText("Date de l'entrée"),
    screen.getByLabelText("Quantité de Article 01, en sac", {
      selector: "input",
    }),
    champ,
  ]) {
    expect(fireEvent.keyDown(cible, { key: "Enter" })).toBe(false);
  }
});

test("une date remise à aujourd'hui repart sans date, comme une date jamais touchée", async () => {
  const envois = fauxServeur([() => json(201, operation(1))]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  const date = screen.getByLabelText("Date de l'entrée");
  fireEvent.change(date, { target: { value: "2026-01-05" } });
  fireEvent.change(date, { target: { value: jourABamako() } });
  await valider();
  await screen.findByText("Entrée enregistrée");
  expect(envois[0].corps.date_reelle).toBeNull();
});

test("un double appui sur le bouton n'envoie qu'une fois", async () => {
  let repondre: (reponse: Response) => void = () => {};
  const envois = fauxServeur([
    () => new Promise<Response>((resolve) => (repondre = resolve)),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  const formulaire = screen
    .getByRole("button", { name: "Enregistrer l'entrée" })
    .closest("form")!;
  fireEvent.submit(formulaire);
  fireEvent.submit(formulaire);
  await waitFor(() => expect(envois).toHaveLength(1));
  await act(async () => repondre(json(201, operation(1))));
  await screen.findByText("Entrée enregistrée");
  expect(envois).toHaveLength(1);
});

test("un article choisi deux fois n'ajoute pas de ligne : le focus va à la sienne (T248)", async () => {
  fauxServeur([]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  fireEvent.change(champ, { target: { value: "ART-01" } });
  await screen.findByRole("option", { name: /Article 01/ });
  fireEvent.keyDown(champ, { key: "Enter" });
  const quantites = screen.getAllByLabelText(/^Quantité de/, {
    selector: "input",
  });
  expect(quantites).toHaveLength(1);
  expect(actif()).toBe(quantites[0]);
  expect((quantites[0] as HTMLInputElement).value).toBe("4");
});

test("Entrée avant l'arrivée des propositions choisit le premier article dès qu'il arrive (E-21)", async () => {
  let repondre: (reponse: Response) => void = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      if (url.pathname === "/api/sites") return json(200, [SITE]);
      return new Promise<Response>((resolve) => (repondre = resolve));
    }),
  );
  afficher();
  const champ = await recherche();
  champ.focus();
  fireEvent.change(champ, { target: { value: "ART-01" } });
  await screen.findByText("Recherche en cours…");
  fireEvent.keyDown(champ, { key: "Enter" });
  expect(
    await screen.findByText(
      "Recherche en cours : le premier article proposé sera choisi.",
    ),
  ).toBeDefined();
  expect(actif()).toBe(champ);
  await act(async () =>
    repondre(json(200, { elements: [ARTICLES[0]], total: 1 })),
  );
  // Porteur : « Oui, dans E-21 » ; la quantité tapée vite ne part plus dans
  // la recherche.
  const quantite = await screen.findByLabelText(/^Quantité de Article 01/);
  expect(actif()).toBe(quantite);
  expect((champ as HTMLInputElement).value).toBe("");
});

test("les chiffres tapés dans la recherche après une Entrée trop tôt deviennent la quantité (E-21)", async () => {
  let repondre: (reponse: Response) => void = () => {};
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      if (url.pathname === "/api/sites") return json(200, [SITE]);
      return new Promise<Response>((resolve) => (repondre = resolve));
    }),
  );
  afficher();
  const champ = await recherche();
  champ.focus();
  fireEvent.change(champ, { target: { value: "ART-01" } });
  await screen.findByText("Recherche en cours…");
  fireEvent.keyDown(champ, { key: "Enter" });
  // La personne tape déjà sa quantité, et Entrée de nouveau.
  fireEvent.change(champ, { target: { value: "ART-01 12" } });
  fireEvent.keyDown(champ, { key: "Enter" });
  await act(async () =>
    repondre(json(200, { elements: [ARTICLES[0]], total: 1 })),
  );
  const quantite = (await screen.findByLabelText(
    /^Quantité de Article 01/,
  )) as HTMLInputElement;
  expect(quantite.value).toBe("12");
  expect(actif()).toBe(quantite);
});

test("une recherche qui échoue le dit", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      if (url.pathname === "/api/sites") return json(200, [SITE]);
      throw new TypeError("réseau coupé");
    }),
  );
  afficher();
  const champ = await recherche();
  fireEvent.change(champ, { target: { value: "riz" } });
  expect(
    await screen.findByText(
      "La recherche ne répond pas. Vérifiez la connexion, puis retapez.",
    ),
  ).toBeDefined();
});

function coupure(): Response {
  throw new TypeError("réseau coupé");
}

/** Tous les contrôles de la saisie (hors barre de validation). */
function controlesDeSaisie() {
  return [
    screen.getByLabelText(/^Référence/),
    screen.getByLabelText("Date de l'entrée"),
    screen.getByRole("combobox", { name: "Ajouter un article" }),
    ...screen.getAllByLabelText(/^Quantité de/, { selector: "input" }),
    ...screen.getAllByRole("button", { name: /^Retirer / }),
  ] as (HTMLInputElement | HTMLButtonElement)[];
}

async function reessayer() {
  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
  });
}

test("après une coupure, la saisie se fige ; le nouvel essai renvoie le même corps sous la même clé", async () => {
  const envois = fauxServeur([
    coupure,
    coupure,
    () => json(201, operation(1)),
    () => json(201, operation(1)),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  fireEvent.change(screen.getByLabelText(/^Référence/), {
    target: { value: "Bon 12" },
  });

  await valider();
  expect(await screen.findByText("Réponse non reçue")).toBeDefined();
  // Figée : plus rien ne se modifie, le seul envoi possible est le même.
  for (const controle of controlesDeSaisie()) {
    expect(controle.matches(":disabled")).toBe(true);
  }
  expect(
    screen.queryByRole("button", { name: "Enregistrer l'entrée" }),
  ).toBeNull();

  await reessayer();
  expect(await screen.findByText("Réponse non reçue")).toBeDefined();
  await reessayer();
  await screen.findByText("Entrée enregistrée");

  expect(envois).toHaveLength(3);
  expect(envois[1]).toEqual(envois[0]);
  expect(envois[2]).toEqual(envois[0]);
  expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
  expect(envois[0].corps).toMatchObject({
    reference: "Bon 12",
    lignes: [{ article: 101, quantite: "4" }],
  });

  // Après le succès : saisie libre et vide, nouvelle clé au geste suivant.
  expect(screen.getByLabelText(/^Référence/).matches(":disabled")).toBe(false);
  champ.focus();
  await saisirLigne("ART-02", "Article 02", "1");
  await valider();
  await waitFor(() => expect(envois).toHaveLength(4));
  expect(envois[3].cle).not.toBe(envois[0].cle);
});

test("un 504 au premier envoi fige la saisie comme une coupure", async () => {
  const envois = fauxServeur([
    () => new Response("Gateway Timeout", { status: 504 }),
    () => json(201, operation(1)),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();

  expect(await screen.findByText("Envoi en suspens")).toBeDefined();
  const quantite = screen.getByLabelText("Quantité de Article 01, en sac", {
    selector: "input",
  });
  for (const controle of controlesDeSaisie()) {
    expect(controle.matches(":disabled")).toBe(true);
  }
  // 4 ne devient pas 40 : le nouvel essai renvoie le corps du premier.
  fireEvent.change(quantite, { target: { value: "40" } });
  await reessayer();
  await screen.findByText("Entrée enregistrée");
  expect(envois[1]).toEqual(envois[0]);
  expect(envois[1].corps.lignes).toEqual([{ article: 101, quantite: "4" }]);
});

test("un 403 au premier envoi ne fige pas : refusé avant le geste", async () => {
  fauxServeur([
    () =>
      json(403, {
        detail: "Vous n'avez pas le droit : « enregistrer une entrée ».",
        droit: "stock.saisir_entree",
      }),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();

  await screen.findByText("Rien n'est enregistré");
  expect(
    screen
      .getByLabelText("Quantité de Article 01, en sac", { selector: "input" })
      .matches(":disabled"),
  ).toBe(false);
  expect(
    screen.getByRole("button", { name: "Enregistrer l'entrée" }),
  ).toBeDefined();
});

test("un 422 au nouvel essai rend la saisie corrigeable, sous la même clé", async () => {
  const message = "Article 01 : une quantité doit être strictement positive.";
  const envois = fauxServeur([
    coupure,
    () => json(422, { detail: message, lignes: [{ rang: 1, message }] }),
    () => json(201, operation(1)),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "0");
  await valider();
  await screen.findByText("Réponse non reçue");

  await reessayer();
  await screen.findByText("1 point à corriger avant d'enregistrer");
  const quantiteRefusee = screen.getByLabelText(
    "Quantité de Article 01, en sac",
    { selector: "input" },
  ) as HTMLInputElement;
  expect(quantiteRefusee.matches(":disabled")).toBe(false);
  expect(quantiteRefusee.getAttribute("aria-invalid")).toBe("true");

  fireEvent.change(quantiteRefusee, { target: { value: "2" } });
  await valider();
  await screen.findByText("Entrée enregistrée");
  // Rien n'était enregistré sous cette clé : elle sert encore.
  expect(envois[2].cle).toBe(envois[0].cle);
  expect(envois[2].corps.lignes).toEqual([{ article: 101, quantite: "2" }]);
});

test("un 409 au nouvel essai : rien à notre nom, nouvelle clé, saisie libre", async () => {
  const envois = fauxServeur([
    coupure,
    () => json(409, { detail: "Cette clé est déjà utilisée." }),
    () => json(201, operation(1)),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();
  await screen.findByText("Réponse non reçue");

  await reessayer();
  const titre = await screen.findByText("Rien n'est enregistré");
  expect(titre.closest("[role=alert]")?.textContent).toContain(
    "Rien n'est enregistré à votre nom : vous pouvez renvoyer la saisie.",
  );
  await valider();
  await screen.findByText("Entrée enregistrée");
  expect(envois[1].cle).toBe(envois[0].cle);
  expect(envois[2].cle).not.toBe(envois[0].cle);
});

test("un refus sans preuve (401, 500) garde la saisie figée", async () => {
  fauxServeur([coupure, () => json(401, { detail: "Connectez-vous." })]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();
  await screen.findByText("Réponse non reçue");

  await reessayer();
  expect(await screen.findByText("Envoi en suspens")).toBeDefined();
  expect(
    screen.getByRole("button", { name: "Réessayer le même envoi" }),
  ).toBeDefined();
  for (const controle of controlesDeSaisie()) {
    expect(controle.matches(":disabled")).toBe(true);
  }
});

test("abandonner une saisie figée la vide et prend une nouvelle clé", async () => {
  const envois = fauxServeur([coupure, () => json(201, operation(1))]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();
  await screen.findByText("Réponse non reçue");

  fireEvent.click(
    screen.getByRole("button", { name: "Abandonner cette saisie" }),
  );
  expect(await screen.findByText("Saisie abandonnée")).toBeDefined();
  expect(
    screen.queryByLabelText(/^Quantité de/, { selector: "input" }),
  ).toBeNull();
  champ.focus();
  await saisirLigne("ART-02", "Article 02", "1");
  await valider();
  await screen.findByText("Entrée enregistrée");
  expect(envois[1].cle).not.toBe(envois[0].cle);
});

test("une ligne refusée parmi d'autres : son refus sous elle, le détail en alerte", async () => {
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
  await saisirLigne("ART-03", "Article 03", "5");

  await valider();

  await screen.findByText("1 point à corriger avant d'enregistrer");
  const fautive = screen.getByLabelText("Quantité de Article 02, en sac", {
    selector: "input",
  });
  expect(fautive.getAttribute("aria-invalid")).toBe("true");
  const sousLaLigne = document.getElementById(
    fautive.getAttribute("aria-describedby")!,
  );
  expect(sousLaLigne?.textContent).toBe(message);
  attendreSousLeChamp(sousLaLigne!, fautive.id, "Ligne 2, Article 02");
  expect(actif()).toBe(fautive);
  for (const nom of ["Article 01", "Article 03"]) {
    const bonne = screen.getByLabelText(`Quantité de ${nom}, en sac`, {
      selector: "input",
    });
    expect(bonne.getAttribute("aria-invalid")).toBe("false");
    expect(bonne.getAttribute("aria-describedby")).toBeNull();
  }

  // Corriger la quantité efface le refus de la ligne.
  fireEvent.change(fautive, { target: { value: "2" } });
  expect(fautive.getAttribute("aria-invalid")).toBe("false");
  expect(fautive.getAttribute("aria-describedby")).toBeNull();
});

test("une ligne laissée vide part telle quelle ; le serveur dit pourquoi, sous elle", async () => {
  const message = "Article 01 : une quantité s'écrit avec des chiffres.";
  const envois = fauxServeur([
    () =>
      json(422, {
        detail: message,
        lignes: [{ rang: 1, article_id: 101, message }],
      }),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "");
  await valider();

  await screen.findByText("1 point à corriger avant d'enregistrer");
  expect(envois[0].corps.lignes).toEqual([{ article: 101, quantite: "" }]);
  const ligne = screen.getByLabelText("Quantité de Article 01, en sac", {
    selector: "input",
  });
  expect(
    document.getElementById(ligne.getAttribute("aria-describedby")!)
      ?.textContent,
  ).toBe(message);
});

test("trois décimales partent telles quelles ; le refus du serveur s'affiche sous la quantité (E-15)", async () => {
  // L'écran ne juge pas la quantité (ADR 0017) : le serveur la refuse.
  const message = "Article 01 : Une quantité a deux décimales au plus.";
  const envois = fauxServeur([
    () =>
      json(422, {
        detail: message,
        lignes: [{ rang: 1, article_id: 101, message }],
      }),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "2,255");
  await valider();

  await screen.findByText("1 point à corriger avant d'enregistrer");
  expect(envois[0].corps.lignes).toEqual([{ article: 101, quantite: "2.255" }]);
  const quantite = screen.getByLabelText("Quantité de Article 01, en sac", {
    selector: "input",
  });
  expect(quantite.getAttribute("aria-invalid")).toBe("true");
  const sousLaLigne = document.getElementById(
    quantite.getAttribute("aria-describedby")!,
  );
  expect(sousLaLigne?.textContent).toBe(message);
  attendreSousLeChamp(sousLaLigne!, quantite.id, "Ligne 1, Article 01");
});

test("une ligne retirée puis remise ne garde pas son ancien refus", async () => {
  const message = "Article 01 : une quantité doit être strictement positive.";
  fauxServeur([
    () =>
      json(422, {
        detail: message,
        lignes: [{ rang: 1, article_id: 101, message }],
      }),
  ]);
  afficher();
  const champ = await recherche();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "0");
  await valider();
  await screen.findByText("1 point à corriger avant d'enregistrer");

  fireEvent.click(screen.getByRole("button", { name: "Retirer Article 01" }));
  await saisirLigne("ART-01", "Article 01", "3");
  expect(
    screen
      .getByLabelText("Quantité de Article 01, en sac", { selector: "input" })
      .getAttribute("aria-invalid"),
  ).toBe("false");
});

test("un utilisateur sans site où écrire le lit, sans formulaire", async () => {
  fauxServeur([], [{ ...SITE, ecriture: false }]);
  afficher();
  expect(await screen.findByText("Aucun site où saisir")).toBeDefined();
  expect(screen.queryByRole("combobox")).toBeNull();
});

test("avec plusieurs sites, on choisit celui de l'entrée", async () => {
  const envois = fauxServeur(
    [() => json(201, { ...operation(1), site_id: 2, site_nom: "Sogoniko" })],
    [SITE, { ...SITE, id: 2, code: "SOG", nom: "Sogoniko", nature: "depot" }],
  );
  afficher();
  const champ = await recherche();
  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "2" } });
  expect(
    screen.getByText("Marchandise qui arrive à l'entrepôt Sogoniko"),
  ).toBeDefined();
  champ.focus();
  await saisirLigne("ART-01", "Article 01", "1");
  await valider();
  const titre = await screen.findByText("Entrée enregistrée");
  expect(titre.closest("[role=status]")?.textContent).toContain(
    "à l'entrepôt Sogoniko.",
  );
  expect(envois[0].corps.site).toBe(2);
});

// E-36 (ADR 0027, B2) : le serveur dit le stock écrit quand il est négatif.

test("stock encore négatif après l'entrée : enregistrée, et l'avertissement le dit en mots", async () => {
  const rendue = operation(2);
  const envois = fauxServeur([
    () =>
      json(201, {
        ...rendue,
        lignes: [
          { ...rendue.lignes[0], unite: "sac", stock_negatif: "-3.000" },
          { ...rendue.lignes[1], unite: "sac" },
        ],
      }),
  ]);
  afficher();
  (await recherche()).focus();
  await saisirLigne("ART-01", "Article 01", "2");
  await saisirLigne("ART-02", "Article 02", "5");

  await valider();

  const notification = screen.getByRole("region", { name: /^Notifications/ });
  await within(notification).findByText("Entrée enregistrée");
  fireEvent.click(
    within(notification).getByRole("button", {
      name: "Fermer la notification",
    }),
  );
  await waitFor(() =>
    expect(within(notification).queryByText("Entrée enregistrée")).toBeNull(),
  );
  expect(envois).toHaveLength(1);
  expect(
    screen.queryByLabelText(/^Quantité de/, { selector: "input" }),
  ).toBeNull();
  const alerte = screen.getByRole("alert");
  expect(within(alerte).getByText("Stock négatif")).toBeDefined();
  expect(
    within(alerte).getByText(
      "Article 01 : le stock écrit est de −3 sacs au magasin Médine.",
    ),
  ).toBeDefined();
  expect(within(alerte).queryByText(/Article 02/)).toBeNull();
  expect(alerte.querySelector("svg")).toBeNull();
});

test("sans stock négatif dans la réponse, aucun avertissement", async () => {
  fauxServeur([() => json(201, operation(1))]);
  afficher();
  (await recherche()).focus();
  await saisirLigne("ART-01", "Article 01", "2");

  await valider();

  await screen.findByText("Entrée enregistrée");
  expect(screen.queryByText("Stock négatif")).toBeNull();
  expect(screen.queryByRole("alert")).toBeNull();
});
