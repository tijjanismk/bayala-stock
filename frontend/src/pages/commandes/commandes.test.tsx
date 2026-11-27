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
import { afterEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";
import {
  etapesDeModification,
  quantiteComparable,
  type Commande,
} from "@/pages/commandes/commandes";

// Tests d'E-3 : saisie, fiche et modification d'une commande, réseau simulé
// (CONTEXT.md, Tests). Le faux serveur garde les commandes par clé
// d'idempotence, comme la base (ADR 0007).

const MAGASIN = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin",
  archive: false,
  ecriture: true,
};
const DEPOT = {
  ...MAGASIN,
  id: 2,
  code: "SOG",
  nom: "Sogoniko",
  nature: "depot",
};
const CLIENT = {
  id: 7,
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: false,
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

type Ligne = { article: number; quantite: string };

/** Une commande telle que le serveur la rend. */
function commande(
  id: number,
  lignes: Ligne[],
  figee_le: string | null = null,
): Commande {
  return {
    id,
    client_id: CLIENT.id,
    client_nom: CLIENT.nom,
    magasin_id: MAGASIN.id,
    magasin_code: MAGASIN.code,
    magasin_nom: MAGASIN.nom,
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    figee_le,
    soldee_le: null,
    lignes: lignes.map(({ article, quantite }) => {
      const trouve = ARTICLES.find((choix) => choix.id === article)!;
      return {
        article_id: trouve.id,
        article_code: trouve.code,
        article_nom: trouve.nom,
        unite: trouve.unite,
        quantite,
        livre: "0.000",
        annule: "0.000",
        repris: "0.000",
        reste: quantite,
      };
    }),
  };
}

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Appel = {
  methode: string;
  chemin: string;
  cle: string | null;
  corps: unknown;
};

/**
 * Faux serveur. `creations` sert les POST /api/commandes dans l'ordre ; une
 * réponse « perdue » enregistre la commande puis coupe la connexion. Une clé
 * déjà vue rend la commande déjà enregistrée, sans rien créer (ADR 0007).
 * `modifications` sert les appels de modification, dans l'ordre.
 */
function fauxServeur({
  creations = [],
  modifications = [],
  lue,
  sites = [MAGASIN],
}: {
  creations?: ("ok" | "perdue" | Response)[];
  modifications?: (() => Response)[];
  lue?: () => Commande;
  sites?: (typeof MAGASIN)[];
} = {}) {
  const appels: Appel[] = [];
  const parCle = new Map<string, Commande>();
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    const chemin = url.pathname;
    const texte = (url.searchParams.get("recherche") ?? "").toLowerCase();
    if (chemin === "/api/sites") return json(200, sites);
    if (chemin === "/api/articles") {
      const elements = ARTICLES.filter((article) =>
        `${article.code} ${article.nom}`.toLowerCase().includes(texte),
      );
      return json(200, { elements, total: elements.length });
    }
    if (chemin === "/api/clients" && requete.method === "GET") {
      const elements = [CLIENT].filter((client) =>
        `${client.nom} ${client.telephone}`.toLowerCase().includes(texte),
      );
      return json(200, { elements, total: elements.length });
    }
    if (requete.method === "GET" && /^\/api\/commandes\/\d+$/.test(chemin)) {
      const id = Number(chemin.split("/").pop());
      const creee = [...parCle.values()].find((choix) => choix.id === id);
      if (creee) return json(200, creee);
      if (!lue) return json(404, { detail: "Commande inconnue." });
      return json(200, lue());
    }
    const appel: Appel = {
      methode: requete.method,
      chemin,
      cle: requete.headers.get("Idempotency-Key"),
      corps: requete.body ? await requete.json() : null,
    };
    appels.push(appel);
    if (chemin === "/api/clients") {
      return json(201, { id: 8, archive: false, ...(appel.corps as object) });
    }
    if (chemin === "/api/commandes") {
      const deja = parCle.get(appel.cle ?? "");
      if (deja) return json(201, deja);
      const issue = creations.shift();
      if (!issue) throw new Error("POST de commande inattendu");
      if (issue instanceof Response) return issue;
      const corps = appel.corps as { lignes: Ligne[] };
      const creee = commande(40 + parCle.size + 2, corps.lignes);
      parCle.set(appel.cle ?? "", creee);
      if (issue === "perdue") throw new TypeError("Failed to fetch");
      return json(201, creee);
    }
    const reponse = modifications.shift();
    if (!reponse)
      throw new Error(`Appel inattendu : ${requete.method} ${chemin}`);
    return reponse();
  });
  vi.stubGlobal("fetch", faux);
  return {
    appels,
    creations: () =>
      appels.filter((appel) => appel.chemin === "/api/commandes"),
    enregistrees: () => parCle.size,
  };
}

function afficher(adresse: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={routeur} />
    </QueryClientProvider>,
  );
  return routeur;
}

function actif(): HTMLElement {
  return document.activeElement as HTMLElement;
}

function champQuantite(nom: string) {
  return screen.getByLabelText(`Quantité de ${nom}, en sac`, {
    selector: "input",
  });
}

/** Au clavier : tape la recherche, Entrée choisit, la quantité, Entrée. */
async function saisirLigne(code: string, nom: string, quantite: string) {
  fireEvent.change(actif(), { target: { value: code } });
  await screen.findByRole("option", { name: new RegExp(nom) });
  fireEvent.keyDown(actif(), { key: "Enter" });
  expect(actif()).toBe(champQuantite(nom));
  fireEvent.change(actif(), { target: { value: quantite } });
  fireEvent.keyDown(actif(), { key: "Enter" });
}

/** Le client au clavier : nom, Entrée ; le focus passe aux articles. */
async function choisirClient() {
  const champ = await screen.findByRole("combobox", { name: "Client" });
  champ.focus();
  fireEvent.change(champ, { target: { value: "sidi" } });
  await screen.findByRole("option", { name: /Boutique Sidibé/ });
  fireEvent.keyDown(champ, { key: "Enter" });
  await waitFor(() =>
    expect(actif()).toBe(
      screen.getByRole("combobox", { name: "Ajouter un article" }),
    ),
  );
}

/** Valide comme le clavier : Entrée ou Espace sur le bouton d'envoi. */
async function valider(nom: string) {
  const bouton = screen.getByRole("button", { name: nom });
  expect(bouton.getAttribute("type")).toBe("submit");
  await act(async () => {
    fireEvent.submit(bouton.closest("form")!);
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("nouvelle commande", () => {
  // Délai large : le poste est chargé et dix lignes font plus de cent touches.
  test("une commande de 10 lignes se saisit au clavier seul", async () => {
    const serveur = fauxServeur({ creations: ["ok"], sites: [DEPOT, MAGASIN] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    const recherche = actif();

    for (let rang = 1; rang <= 10; rang += 1) {
      const numero = String(rang).padStart(2, "0");
      await saisirLigne(`ART-${numero}`, `Article ${numero}`, `${rang},5`);
      // Entrée dans la quantité ramène à la recherche, jamais à l'envoi.
      expect(actif()).toBe(recherche);
    }
    expect(screen.getByText("10 articles")).toBeDefined();

    await valider("Enregistrer la commande");

    // Le succès mène à la fiche de la commande enregistrée.
    await screen.findByText("Commande n° 42 enregistrée.");
    expect(serveur.creations()).toHaveLength(1);
    expect(serveur.creations()[0].corps).toEqual({
      client: CLIENT.id,
      // Le dépôt est masqué : le magasin courant est le seul magasin.
      magasin: MAGASIN.id,
      date_reelle: null,
      lignes: ARTICLES.slice(0, 10).map((article, rang) => ({
        article: article.id,
        quantite: `${rang + 1}.5`,
      })),
    });
  }, 60_000);

  test("un article choisi deux fois ramène à sa ligne (T248)", async () => {
    fauxServeur();
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "3");
    fireEvent.change(actif(), { target: { value: "ART-01" } });
    await screen.findByRole("option", { name: /Article 01/ });
    fireEvent.keyDown(actif(), { key: "Enter" });
    expect(actif()).toBe(champQuantite("Article 01"));
    expect(screen.getAllByLabelText(/^Quantité de/)).toHaveLength(1);
  });

  test("un client nouveau se crée sans quitter la commande", async () => {
    const serveur = fauxServeur({ creations: ["ok"] });
    afficher("/commandes/nouvelle");
    await screen.findByRole("combobox", { name: "Client" });
    screen.getByRole("combobox", { name: "Ajouter un article" }).focus();
    await saisirLigne("ART-02", "Article 02", "4");

    fireEvent.click(screen.getByRole("button", { name: "Nouveau client" }));
    const fenetre = await screen.findByRole("dialog");
    fireEvent.change(screen.getByLabelText("Nom"), {
      target: { value: "Quincaillerie Traoré" },
    });
    fireEvent.change(screen.getByLabelText("Téléphone"), {
      target: { value: "66 00 11 22" },
    });
    fireEvent.change(screen.getByLabelText("Quartier"), {
      target: { value: "Badalabougou" },
    });
    // Entrée dans la fenêtre garde son effet (envoyer le client) : le
    // formulaire de la commande, d'où viennent ses touches, ne la retient pas.
    expect(
      fireEvent.keyDown(screen.getByLabelText("Quartier"), { key: "Enter" }),
    ).toBe(true);
    expect(
      fireEvent.keyDown(screen.getByLabelText("Date de la commande"), {
        key: "Enter",
      }),
    ).toBe(false);
    await act(async () => {
      fireEvent.submit(fenetre.querySelector("form")!);
    });

    // Le client créé est celui de la commande ; la ligne saisie est restée.
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(
      screen.getByRole("button", { name: "Changer de client" }),
    ).toBeDefined();
    expect(screen.getAllByText("Quincaillerie Traoré").length).toBeGreaterThan(
      0,
    );
    expect(champQuantite("Article 02")).toHaveProperty("value", "4");

    await valider("Enregistrer la commande");
    await screen.findByText("Commande n° 42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({ client: 8 });
  });

  test("sans client, rien ne part et le champ le dit", async () => {
    const serveur = fauxServeur();
    afficher("/commandes/nouvelle");
    await screen.findByRole("combobox", { name: "Client" });
    await valider("Enregistrer la commande");
    expect(screen.getByRole("alert").textContent).toMatch(
      /Choisissez le client/,
    );
    expect(actif()).toBe(screen.getByRole("combobox", { name: "Client" }));
    expect(serveur.appels).toHaveLength(0);
  });

  test("un refus de ligne du serveur s'affiche sous sa ligne", async () => {
    fauxServeur({
      creations: [
        json(422, {
          detail: "Article 02 est archivé.",
          lignes: [{ rang: 2, message: "Article 02 est archivé." }],
        }),
      ],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1");
    await saisirLigne("ART-02", "Article 02", "2");
    await valider("Enregistrer la commande");

    const fautive = champQuantite("Article 02");
    await waitFor(() => expect(actif()).toBe(fautive));
    expect(fautive.getAttribute("aria-invalid")).toBe("true");
    expect(champQuantite("Article 01").getAttribute("aria-invalid")).toBe(
      "false",
    );
  });

  test("valider deux fois, ou réessayer après une coupure, crée une seule commande (B6)", async () => {
    const serveur = fauxServeur({ creations: ["perdue", "ok"] });
    const routeur = afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "5");

    // Double appui : un seul envoi.
    const formulaire = screen
      .getByRole("button", { name: "Enregistrer la commande" })
      .closest("form")!;
    await act(async () => {
      fireEvent.submit(formulaire);
      fireEvent.submit(formulaire);
    });
    expect(serveur.creations()).toHaveLength(1);

    // La réponse est perdue : la saisie se fige, le même envoi repart.
    await screen.findByText("Réponse non reçue");
    expect(
      screen.queryByRole("button", { name: "Enregistrer la commande" }),
    ).toBeNull();
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "Réessayer le même envoi" }),
      );
    });
    await screen.findByText("Commande n° 42 enregistrée.");
    const [premier, second] = serveur.creations();
    expect(second.cle).toBe(premier.cle);
    expect(second.corps).toEqual(premier.corps);
    expect(serveur.enregistrees()).toBe(1);

    // Après le succès, une nouvelle commande a une nouvelle clé.
    await act(async () => {
      await routeur.navigate("/commandes/nouvelle");
    });
    await choisirClient();
    await saisirLigne("ART-03", "Article 03", "1");
    await valider("Enregistrer la commande");
    await screen.findByText("Commande n° 43 enregistrée.");
    const troisieme = serveur.creations()[2];
    expect(troisieme.cle).not.toBe(premier.cle);
    expect(serveur.enregistrees()).toBe(2);
  }, 30_000);
});

describe("fiche de la commande", () => {
  test("montre le reste à livrer et permet de modifier tant que rien n'est livré", async () => {
    fauxServeur({
      lue: () =>
        commande(42, [
          { article: 101, quantite: "20.000" },
          { article: 102, quantite: "6.500" },
        ]),
    });
    afficher("/commandes/42");
    await screen.findByRole("heading", { level: 1, name: "Commande n° 42" });
    await screen.findByText("Rien n'est encore livré");
    expect(screen.getAllByText("6,5 sacs")).toHaveLength(2);
    expect(
      screen
        .getByRole("link", { name: "Modifier la commande" })
        .getAttribute("href"),
    ).toBe("/commandes/42/modifier");
  });

  test("une commande figée ne propose plus la modification", async () => {
    fauxServeur({
      lue: () =>
        commande(
          42,
          [{ article: 101, quantite: "20.000" }],
          "2026-11-27T11:00:00Z",
        ),
    });
    afficher("/commandes/42");
    await screen.findByText("En cours de livraison");
    expect(
      screen.queryByRole("link", { name: "Modifier la commande" }),
    ).toBeNull();
  });

  test("une commande inconnue le dit", async () => {
    fauxServeur();
    afficher("/commandes/99");
    await screen.findByText("Commande inconnue.");
  });
});

describe("modification de la commande", () => {
  const DEPART = [
    { article: 101, quantite: "20.000" },
    { article: 102, quantite: "6.500" },
  ];

  test("ajoute, change et retire, dans cet ordre, puis revient à la fiche", async () => {
    let enregistree = commande(42, DEPART);
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = commande(42, [
            ...DEPART,
            { article: 103, quantite: "2" },
          ]);
          return json(201, enregistree);
        },
        () => {
          enregistree = commande(42, [
            { article: 101, quantite: "25" },
            DEPART[1],
            { article: 103, quantite: "2" },
          ]);
          return json(200, enregistree);
        },
        () => {
          enregistree = commande(42, [
            { article: 101, quantite: "25" },
            { article: 103, quantite: "2" },
          ]);
          return json(200, enregistree);
        },
      ],
    });
    afficher("/commandes/42/modifier");
    const quantite = await waitFor(() => champQuantite("Article 01"));
    expect(quantite).toHaveProperty("value", "20");
    expect(champQuantite("Article 02")).toHaveProperty("value", "6,5");

    fireEvent.change(quantite, { target: { value: "25" } });
    fireEvent.click(screen.getByRole("button", { name: "Retirer Article 02" }));
    expect(actif()).toBe(
      screen.getByRole("combobox", { name: "Ajouter un article" }),
    );
    await saisirLigne("ART-03", "Article 03", "2");
    await valider("Enregistrer les modifications");

    await screen.findByText("Commande n° 42 modifiée.");
    expect(
      serveur.appels.map(({ methode, chemin, corps }) => [
        methode,
        chemin,
        corps,
      ]),
    ).toEqual([
      ["POST", "/api/commandes/42/lignes", { article: 103, quantite: "2" }],
      ["PATCH", "/api/commandes/42/lignes/101", { quantite: "25" }],
      ["POST", "/api/commandes/42/lignes/102/retrait", null],
    ]);
  });

  test("un article en double est signalé sur sa ligne par le serveur", async () => {
    fauxServeur({
      lue: () => commande(42, DEPART),
      modifications: [
        () =>
          json(422, {
            detail:
              "« Article 03 » est déjà dans la commande : changez la quantité de sa ligne (H36).",
          }),
      ],
    });
    afficher("/commandes/42/modifier");
    await waitFor(() => champQuantite("Article 01"));
    screen.getByRole("combobox", { name: "Ajouter un article" }).focus();
    await saisirLigne("ART-03", "Article 03", "2");
    await valider("Enregistrer les modifications");

    const ligne = champQuantite("Article 03");
    await waitFor(() =>
      expect(ligne.getAttribute("aria-invalid")).toBe("true"),
    );
    const message = document.getElementById(
      ligne.getAttribute("aria-describedby")!,
    );
    expect(message?.textContent).toMatch(/déjà dans la commande/);
    expect(actif()).toBe(ligne);
  });

  test("une commande figée entre-temps n'est plus modifiable (409)", async () => {
    fauxServeur({
      lue: () => commande(42, DEPART),
      modifications: [
        () =>
          json(409, {
            detail: "La commande a une livraison : elle ne se modifie plus.",
          }),
      ],
    });
    afficher("/commandes/42/modifier");
    fireEvent.change(await waitFor(() => champQuantite("Article 01")), {
      target: { value: "21" },
    });
    await valider("Enregistrer les modifications");
    await screen.findByText("Cette commande ne se modifie plus");
    expect(screen.getByText(/a une livraison/)).toBeDefined();
    expect(
      screen.queryByRole("button", { name: "Enregistrer les modifications" }),
    ).toBeNull();
  });

  test("après une coupure, la commande est relue et seul ce qui manque repart", async () => {
    let enregistree = commande(42, DEPART);
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          // L'ajout est fait, mais la réponse se perd.
          enregistree = commande(42, [
            ...DEPART,
            { article: 103, quantite: "2" },
          ]);
          throw new TypeError("Failed to fetch");
        },
        () => {
          enregistree = commande(42, [
            { article: 101, quantite: "21" },
            DEPART[1],
            { article: 103, quantite: "2" },
          ]);
          return json(200, enregistree);
        },
      ],
    });
    afficher("/commandes/42/modifier");
    fireEvent.change(await waitFor(() => champQuantite("Article 01")), {
      target: { value: "21" },
    });
    screen.getByRole("combobox", { name: "Ajouter un article" }).focus();
    await saisirLigne("ART-03", "Article 03", "2");
    await valider("Enregistrer les modifications");
    await screen.findByText("Réponse non reçue");

    await valider("Enregistrer les modifications");
    await screen.findByText("Commande n° 42 modifiée.");
    expect(
      serveur.appels.map(({ methode, chemin }) => `${methode} ${chemin}`),
    ).toEqual([
      "POST /api/commandes/42/lignes",
      "PATCH /api/commandes/42/lignes/101",
    ]);
  });

  test("rien de changé : rien ne part", async () => {
    const serveur = fauxServeur({ lue: () => commande(42, DEPART) });
    afficher("/commandes/42/modifier");
    await waitFor(() => champQuantite("Article 01"));
    await valider("Enregistrer les modifications");
    await screen.findByText("Rien n'a changé");
    expect(serveur.appels).toHaveLength(0);
  });
});

describe("étapes d'une modification", () => {
  test("les quantités se comparent en chaînes, sans flottant", () => {
    expect(quantiteComparable("20.000")).toBe("20");
    expect(quantiteComparable("20,0")).toBe("20");
    expect(quantiteComparable("6.500")).toBe("6.5");
    expect(quantiteComparable("0.100")).toBe("0.1");
    expect(quantiteComparable("1.000")).toBe("1");
    expect(quantiteComparable("abc")).toBe("abc");
  });

  test("une quantité réécrite à l'identique ne part pas", () => {
    const base = commande(42, [{ article: 101, quantite: "1284.500" }]);
    const article = {
      id: 101,
      code: "ART-01",
      nom: "Article 01",
      unite: "sac",
      archive: false,
    };
    expect(
      etapesDeModification(base, [{ article, quantite: "1 284,5" }]),
    ).toEqual([]);
    expect(
      etapesDeModification(base, [{ article, quantite: "1284,6" }]),
    ).toEqual([{ genre: "quantite", article: 101, quantite: "1284.6" }]);
  });
});
