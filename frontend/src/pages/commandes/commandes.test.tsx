import { readFileSync } from "node:fs";
import path from "node:path";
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
import { afterEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";
import {
  etapesDeModification,
  quantiteComparable,
  type Commande,
} from "@/pages/commandes/commandes";
import { jourABamako, lireRefus } from "@/pages/saisie";

// Tests d'E-3 : saisie, fiche et modification d'une commande, réseau simulé
// (CONTEXT.md, Tests). Le faux serveur garde les commandes par clé
// d'idempotence, comme la base (ADR 0007).

/** Faux droit : `afficher` en fait `moi.superutilisateur` (le serveur le dit, T561). */
const SUPER_UTILISATEUR = "essai.superutilisateur";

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

type Ligne = { article: number; quantite: string; site?: number };
const KALABAN = { ...DEPOT, id: 3, code: "KAL", nom: "Kalaban" };

/**
 * Le stock par site comme le serveur le rend (A-19, T643) : le magasin
 * toujours, même à zéro ; un dépôt seulement s'il en a.
 */
function stockParSite(
  stocks: [typeof MAGASIN, string][],
  articles: string[],
): Response {
  return json(
    200,
    articles.flatMap((article) =>
      stocks
        .filter(
          ([site, quantite]) =>
            site.nature === "magasin" || /[1-9]/.test(quantite),
        )
        .map(([site, quantite]) => ({
          site_id: site.id,
          site_code: site.code,
          site_nom: site.nom,
          nature: site.nature,
          article_id: Number(article),
          quantite,
        })),
    ),
  );
}

/** Une commande telle que le serveur la rend. */
function commande(
  id: number,
  lignes: Ligne[],
  figee_le: string | null = null,
): Commande {
  return {
    id,
    numero: `CMD-${id}`,
    client_id: CLIENT.id,
    client_nom: CLIENT.nom,
    magasin_id: MAGASIN.id,
    magasin_code: MAGASIN.code,
    magasin_nom: MAGASIN.nom,
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    figee_le,
    soldee_le: null,
    reference: null,
    lignes: lignes.map(({ article, quantite, site: site_id }, rang) => {
      const trouve = ARTICLES.find((choix) => choix.id === article)!;
      const site =
        [MAGASIN, DEPOT, KALABAN].find((choix) => choix.id === site_id) ??
        MAGASIN;
      return {
        id: trouve.id + 1000 + rang * 100,
        site_id: site.id,
        site_code: site.code,
        site_nom: site.nom,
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
  /** Ce qui suit le chemin : « ?site=2 » (E-27), ou vide. */
  requete: string;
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
  clients,
  emplacements,
}: {
  creations?: ("ok" | "perdue" | Response)[];
  modifications?: (() => Response)[];
  /** Lecture de la commande ; une exception simule une coupure du réseau. */
  lue?: () => Commande;
  sites?: (typeof MAGASIN)[];
  /** Réponse de la recherche de clients, à la place de la liste simulée. */
  clients?: () => Response;
  /** Réponse du stock par site, à la place des emplacements simulés. */
  emplacements?: (magasin: number, articles: string[]) => Response;
} = {}) {
  const appels: Appel[] = [];
  const parCle = new Map<string, Commande>();
  const lectures = { emplacements: [] as string[][] };
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    const chemin = url.pathname;
    const texte = (url.searchParams.get("recherche") ?? "").toLowerCase();
    if (chemin === "/api/sites") return json(200, sites);
    // Stock par site (A-13) : chaque article a 3 au magasin, 10 à Sogoniko,
    // 0 à Kalaban, que le serveur ne rend donc pas (T643).
    if (/^\/api\/magasins\/\d+\/emplacements$/.test(chemin)) {
      const articles = url.searchParams.getAll("article");
      lectures.emplacements.push(articles);
      if (emplacements) {
        return emplacements(Number(chemin.split("/")[3]), articles);
      }
      return stockParSite(
        [
          [MAGASIN, "3.000"],
          [DEPOT, "10.000"],
          [KALABAN, "0.000"],
        ],
        articles,
      );
    }
    if (chemin === "/api/articles") {
      const elements = ARTICLES.filter((article) =>
        `${article.code} ${article.nom}`.toLowerCase().includes(texte),
      );
      return json(200, { elements, total: elements.length });
    }
    if (chemin === "/api/clients" && requete.method === "GET") {
      if (clients) return clients();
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
    // E-35 : la fiche d'une commande figée lit ses annulations pour le superutilisateur.
    if (
      requete.method === "GET" &&
      /^\/api\/commandes\/\d+\/annulations$/.test(chemin)
    ) {
      return json(200, { elements: [], total: 0 });
    }
    const appel: Appel = {
      methode: requete.method,
      chemin,
      requete: url.search,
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
      const corps = appel.corps as {
        lignes: Ligne[];
        livrer_maintenant: boolean;
      };
      // A-16 : la réponse porte les livraisons du geste, une par site touché.
      const creee = {
        ...commande(40 + parCle.size + 2, corps.lignes),
        livraisons: corps.livrer_maintenant
          ? [...new Set(corps.lignes.map((ligne) => ligne.site))].map(
              (site, rang) => ({ numero: `LIV-${rang + 1}`, site_id: site }),
            )
          : [],
      };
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
    lectures,
    creations: () =>
      appels.filter((appel) => appel.chemin === "/api/commandes"),
    enregistrees: () => parCle.size,
  };
}

/**
 * Affiche l'adresse ; `droits` absent : pas de session (tests des écrans, T265).
 * `magasin` : le magasin tel que `/api/moi` le dit, avec son réglage (E-28).
 */
function afficher(
  adresse: string,
  droits?: string[],
  magasin: typeof MAGASIN & { vend_son_stock?: boolean } = MAGASIN,
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  const site = { ...magasin, nature: "magasin" as const };
  const session: SessionOuverte | null = droits
    ? {
        moi: {
          identifiant: "awa",
          nom: "Awa",
          droits,
          sites: [site],
          superutilisateur: droits.includes(SUPER_UTILISATEUR),
        },
        site,
        deconnecter: async () => null,
      }
    : null;
  render(
    <QueryClientProvider client={client}>
      <ContexteSession.Provider value={session}>
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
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

/** Attend que les `nombre` lignes aient leur liste de sites, site posé (E-17). */
async function attendreSites(nombre: number) {
  await waitFor(() => {
    const listes = screen.getAllByLabelText(/^Site de /, {
      selector: "select",
    }) as HTMLSelectElement[];
    expect(listes.filter((liste) => liste.value !== "")).toHaveLength(nombre);
  });
}

/** La liste des sites de la ligne de l'article (une seule ligne de l'article). */
function listeDesSites(nom: string) {
  return screen.getByLabelText(`Site de ${nom}, stock présent`, {
    selector: "select",
  }) as HTMLSelectElement;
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
    // Au pied de la table des lignes, et dans le résumé de la barre (E-21).
    expect(screen.getAllByText("10 articles")).toHaveLength(2);
    await attendreSites(10);

    await valider("Enregistrer la commande");

    // Le succès mène à la fiche de la commande enregistrée.
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()).toHaveLength(1);
    expect(serveur.creations()[0].corps).toEqual({
      client: CLIENT.id,
      // Le dépôt est masqué : le magasin courant est le seul magasin.
      magasin: MAGASIN.id,
      date_reelle: null,
      reference: null,
      livrer_maintenant: false, // la case « Livrer maintenant » reste décochée
      // Le site proposé : le premier qui a du stock, le magasin d'abord (T761).
      lignes: ARTICLES.slice(0, 10).map((article, rang) => ({
        article: article.id,
        quantite: `${rang + 1}.5`,
        site: MAGASIN.id,
      })),
    });
  }, 60_000);

  test("E-17 : la ligne propose les sites que le serveur rend pour l'article, avec leur stock présent", async () => {
    const serveur = fauxServeur({ creations: ["ok"] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "12");
    await attendreSites(1);
    const site = listeDesSites("Article 01");
    // Ce que le serveur rend, dans son ordre : l'écran ne trie rien (T777).
    expect([...site.options].map((option) => option.text)).toEqual([
      "Magasin Médine : 3 sacs",
      "Entrepôt Sogoniko : 10 sacs",
    ]);
    expect(site.value).toBe(String(MAGASIN.id));
    expect(serveur.lectures.emplacements).toEqual([["101"]]);
    fireEvent.change(site, { target: { value: String(DEPOT.id) } });
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({
      lignes: [{ article: 101, quantite: "12", site: DEPOT.id }],
    });
  });

  test("E-17 : sans stock nulle part, le magasin reste, seul ; vide au magasin, le dépôt qui en a est proposé", async () => {
    let stock = { magasin: "0.000", sogoniko: "0.000" };
    fauxServeur({
      emplacements: (_, articles) =>
        stockParSite(
          [
            [MAGASIN, stock.magasin],
            [DEPOT, stock.sogoniko],
          ],
          articles,
        ),
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "4");
    // Un seul site : écrit, sans liste ni « Autre site ».
    await screen.findByText("Magasin Médine : 0 sac");
    expect(screen.queryByLabelText(/^Site de Article 01/)).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Autre site pour Article 01" }),
    ).toBeNull();
    cleanup();

    stock = { magasin: "0.000", sogoniko: "10.000" };
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "4");
    await attendreSites(1);
    expect(listeDesSites("Article 01").value).toBe(String(DEPOT.id));
  });

  test("E-17 : le stock par site illisible n'empêche pas la saisie ; la ligne part sans site, donc du magasin", async () => {
    const serveur = fauxServeur({
      creations: ["ok"],
      emplacements: () => json(503, { detail: "Indisponible." }),
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await screen.findByText(
      "Le stock par site ne se lit pas : la ligne part du magasin Médine.",
    );
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({
      lignes: [{ article: 101, quantite: "2" }],
    });
    expect(
      (serveur.creations()[0].corps as { lignes: object[] }).lignes[0],
    ).not.toHaveProperty("site");
  });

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
    fireEvent.change(screen.getByLabelText("Téléphone (facultatif)"), {
      target: { value: "66 00 11 22" },
    });
    fireEvent.change(screen.getByLabelText("Quartier (facultatif)"), {
      target: { value: "Badalabougou" },
    });
    // Entrée dans la fenêtre garde son effet (envoyer le client) : le
    // formulaire de la commande, d'où viennent ses touches, ne la retient pas.
    expect(
      fireEvent.keyDown(screen.getByLabelText("Quartier (facultatif)"), {
        key: "Enter",
      }),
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
    await screen.findByText("Commande CMD-42 enregistrée.");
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
    await screen.findByText("Commande CMD-42 enregistrée.");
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
    await screen.findByText("Commande CMD-43 enregistrée.");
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
    await screen.findByRole("heading", { level: 1, name: "Commande CMD-42" });
    await screen.findByText("Rien n'est encore livré");
    expect(screen.getAllByText("6,5 sacs")).toHaveLength(2);
    expect(
      screen
        .getByRole("link", { name: "Modifier la commande" })
        .getAttribute("href"),
    ).toBe("/commandes/42/modifier");
  });

  test("E-24 : chaque ligne montre son site ; le même article sur deux sites fait deux lignes, comptées pour un", async () => {
    const lue = () => {
      const base = commande(42, [{ article: 101, quantite: "12.000" }]);
      const riz = base.lignes[0];
      return {
        ...base,
        lignes: [
          {
            ...riz,
            site_id: DEPOT.id,
            site_code: DEPOT.code,
            site_nom: DEPOT.nom,
          },
          {
            ...riz,
            id: riz.id + 1,
            quantite: "5.000",
            reste: "5.000",
          },
        ],
      };
    };
    fauxServeur({ lue });
    afficher("/commandes/42");
    await screen.findByRole("heading", { level: 1, name: "Commande CMD-42" });
    const table = screen.getByRole("table");
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((colonne) => colonne.textContent),
    ).toEqual(["Article", "Site", "Commandé", "Livré", "Reste à livrer"]);
    const lignes = within(table).getAllByRole("row").slice(1);
    expect(lignes).toHaveLength(2);
    expect(within(lignes[0]).getByText("Entrepôt Sogoniko")).toBeTruthy();
    expect(within(lignes[1]).getByText("Magasin Médine")).toBeTruthy();
    // Deux lignes, un seul article : « 1 article », pas « 2 articles ».
    expect(screen.getByText(/À livrer : 1 article/)).toBeTruthy();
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

  test.each(["/commandes/42", "/commandes/42/modifier"])(
    "une panne du réseau à la lecture ne dit pas « Commande inconnue » (%s)",
    async (adresse) => {
      fauxServeur({
        lue: () => {
          throw new TypeError("Failed to fetch");
        },
      });
      afficher(adresse);
      await screen.findByText("La commande ne se charge pas");
      expect(screen.queryByText("Commande inconnue.")).toBeNull();
      expect(screen.getByText(/La connexion a coupé/)).toBeDefined();
    },
  );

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

    await screen.findByText("Commande CMD-42 modifiée.");
    expect(
      serveur.appels.map(({ methode, chemin, corps }) => [
        methode,
        chemin,
        corps,
      ]),
    ).toEqual([
      // Un article ajouté ici va au magasin de la commande, dit dans l'envoi (T790).
      [
        "POST",
        "/api/commandes/42/lignes",
        { article: 103, quantite: "2", site: MAGASIN.id },
      ],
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
    await screen.findByText("Commande CMD-42 modifiée.");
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
    ).toEqual([
      { genre: "quantite", article: 101, site: MAGASIN.id, quantite: "1284.6" },
    ]);
  });
});

describe("relecture du 2026-11-28", () => {
  const DEPART = [
    { article: 101, quantite: "20.000" },
    { article: 102, quantite: "6.500" },
  ];

  async function ouvrirModification() {
    afficher("/commandes/42/modifier");
    return waitFor(() => champQuantite("Article 01"));
  }

  test.each([401, 403, 404])(
    "un %i sur la première étape s'affiche en tête et dit que rien n'est enregistré",
    async (statut) => {
      fauxServeur({
        lue: () => commande(42, DEPART),
        modifications: [() => json(statut, { detail: `Refus ${statut}.` })],
      });
      fireEvent.change(await ouvrirModification(), {
        target: { value: "21" },
      });
      await valider("Enregistrer les modifications");
      await screen.findByText("Enregistrement arrêté");
      expect(
        screen.getByText(`Refus ${statut}. Rien n'est enregistré.`),
      ).toBeDefined();
      // Pas sous la ligne : la quantité n'est pas en cause.
      expect(champQuantite("Article 01").getAttribute("aria-invalid")).toBe(
        "false",
      );
    },
  );

  test("un 403 après une étape réussie dit ce qui est déjà enregistré", async () => {
    let enregistree = commande(42, DEPART);
    fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = commande(42, [
            { article: 101, quantite: "21" },
            DEPART[1],
          ]);
          return json(200, enregistree);
        },
        () => json(403, { detail: "Vous n'avez pas le droit." }),
      ],
    });
    fireEvent.change(await ouvrirModification(), { target: { value: "21" } });
    fireEvent.change(champQuantite("Article 02"), { target: { value: "7" } });
    await valider("Enregistrer les modifications");
    await screen.findByText(
      /Vous n'avez pas le droit\. Le changement d'avant celui-ci est enregistré/,
    );
  });

  test("retirer toutes les lignes : la dernière, refusée, revient à l'écran", async () => {
    let enregistree = commande(42, DEPART);
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = commande(42, [DEPART[1]]);
          return json(200, enregistree);
        },
        () => json(422, { detail: "Une commande garde au moins une ligne." }),
      ],
    });
    await ouvrirModification();
    fireEvent.click(screen.getByRole("button", { name: "Retirer Article 01" }));
    fireEvent.click(screen.getByRole("button", { name: "Retirer Article 02" }));
    expect(screen.queryAllByLabelText(/^Quantité de/)).toHaveLength(0);
    await valider("Enregistrer les modifications");

    // La ligne encore enregistrée revient, avec sa quantité et le refus.
    const revenue = await waitFor(() => champQuantite("Article 02"));
    expect(revenue).toHaveProperty("value", "6,5");
    expect(revenue.getAttribute("aria-invalid")).toBe("true");
    expect(screen.queryByLabelText(/Quantité de Article 01/)).toBeNull();
    expect(
      screen.getByText(/Le changement d'avant celui-ci est enregistré/),
    ).toBeDefined();
    expect(serveur.appels.map(({ chemin }) => chemin)).toEqual([
      "/api/commandes/42/lignes/101/retrait",
      "/api/commandes/42/lignes/102/retrait",
    ]);
  });

  test("une coupure sans relecture possible le dit", async () => {
    let coupe = false;
    fauxServeur({
      lue: () => {
        if (coupe) throw new TypeError("Failed to fetch");
        return commande(42, DEPART);
      },
      modifications: [
        () => {
          coupe = true;
          throw new TypeError("Failed to fetch");
        },
      ],
    });
    fireEvent.change(await ouvrirModification(), { target: { value: "21" } });
    await valider("Enregistrer les modifications");
    await screen.findByText(/la commande ne se relit pas/);
  });

  test("un 5xx à la création fige la saisie ; l'abandon garde le client et dit quoi faire", async () => {
    const serveur = fauxServeur({
      creations: [json(502, { detail: "Passerelle en erreur." }), "ok"],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "5");
    await valider("Enregistrer la commande");

    await screen.findByText("Envoi en suspens");
    fireEvent.click(
      screen.getByRole("button", { name: "Abandonner cette saisie" }),
    );
    await screen.findByText("Saisie abandonnée");
    expect(screen.getByText(/demandez au chef de vérifier/)).toBeDefined();
    expect(screen.queryByText(/commandes du client/)).toBeNull();
    // Le client reste ; les lignes, peut-être enregistrées, sont vidées.
    expect(
      screen.getByRole("button", { name: "Changer de client" }),
    ).toBeDefined();
    expect(screen.queryAllByLabelText(/^Quantité de/)).toHaveLength(0);

    // Une saisie refaite part sous une nouvelle clé.
    screen.getByRole("combobox", { name: "Ajouter un article" }).focus();
    await saisirLigne("ART-02", "Article 02", "1");
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    const [premier, second] = serveur.creations();
    expect(second.cle).not.toBe(premier.cle);
  });

  test("deux magasins : la liste « Magasin » choisit celui de la commande", async () => {
    const HAMDALLAYE = { ...MAGASIN, id: 3, code: "HAM", nom: "Hamdallaye" };
    const serveur = fauxServeur({
      creations: ["ok"],
      sites: [MAGASIN, DEPOT, HAMDALLAYE],
    });
    afficher("/commandes/nouvelle");
    const liste = (await screen.findByLabelText(
      "Magasin",
    )) as HTMLSelectElement;
    expect([...liste.options].map((option) => option.text)).toEqual([
      "Médine (MED)",
      "Hamdallaye (HAM)",
    ]);
    fireEvent.change(liste, { target: { value: "3" } });
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1");
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({ magasin: 3 });
  });

  test("aucun magasin où écrire : l'écran le dit, sans formulaire", async () => {
    fauxServeur({ sites: [DEPOT] });
    afficher("/commandes/nouvelle");
    await screen.findByText("Aucun magasin où saisir");
    expect(screen.queryByRole("combobox", { name: "Client" })).toBeNull();
  });

  test("un client archivé refusé par le serveur s'affiche en tête", async () => {
    fauxServeur({
      creations: [json(422, { detail: "Boutique Sidibé est archivé." })],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1");
    await valider("Enregistrer la commande");
    await screen.findByText("Boutique Sidibé est archivé.");
    expect(screen.getByText("Rien n'est enregistré")).toBeDefined();
    // Un 422 ne fige pas : on corrige et on renvoie.
    expect(
      screen.getByRole("button", { name: "Enregistrer la commande" }),
    ).toBeDefined();
  });

  test("une recherche de client en échec le dit", async () => {
    fauxServeur({ clients: () => json(500, { detail: "Erreur." }) });
    afficher("/commandes/nouvelle");
    const champ = await screen.findByRole("combobox", { name: "Client" });
    fireEvent.change(champ, { target: { value: "sidi" } });
    await screen.findByText(/La recherche ne répond pas/);
  });
});

describe("E-21 : le formulaire de la commande refait", () => {
  test("un refus sur une ligne : message sous la ligne, bandeau qui compte et mène à elle", async () => {
    fauxServeur({
      creations: [
        json(422, {
          detail: "Une ligne est refusée.",
          lignes: [
            { rang: 2, message: "Une quantité a deux décimales au plus." },
          ],
        }),
      ],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await saisirLigne("ART-02", "Article 02", "3,555");
    await attendreSites(2);
    await valider("Enregistrer la commande");

    const bandeau = await screen.findByRole("alert");
    expect(bandeau.textContent).toContain(
      "1 point à corriger avant d'enregistrer",
    );
    const lien = within(bandeau).getByRole("link", {
      // Le point nomme le site de la ligne (T767).
      name: "Ligne 2, Article 02, Magasin Médine : Une quantité a deux décimales au plus.",
    });
    const ligne = champQuantite("Article 02");
    expect(ligne.getAttribute("aria-invalid")).toBe("true");
    expect(
      document.getElementById(ligne.getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe("Une quantité a deux décimales au plus.");
    // Le message n'est dit qu'une fois en tête : plus de rappel en bas.
    expect(screen.queryByText("Rien n'est enregistré")).toBeNull();
    champQuantite("Article 01").focus();
    fireEvent.click(lien);
    expect(actif()).toBe(ligne);
  });

  test("la ligne corrigée, le refus ne revient pas en message", async () => {
    fauxServeur({
      creations: [
        json(422, {
          detail: "Une ligne est refusée.",
          lignes: [
            { rang: 1, message: "Une quantité a deux décimales au plus." },
          ],
        }),
      ],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "3,555");
    await valider("Enregistrer la commande");
    await screen.findByText("1 point à corriger avant d'enregistrer");
    fireEvent.change(champQuantite("Article 01"), { target: { value: "3,5" } });
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByText("Une ligne est refusée.")).toBeNull();
  });

  test("modification : un refus dit sous sa ligne n'est pas répété en tête", async () => {
    fauxServeur({
      lue: () => commande(42, [{ article: 101, quantite: "20.000" }]),
      modifications: [
        () =>
          json(422, {
            detail: "Une quantité a deux décimales au plus.",
          }),
      ],
    });
    afficher("/commandes/42/modifier");
    fireEvent.change(await waitFor(() => champQuantite("Article 01")), {
      target: { value: "3,555" },
    });
    await valider("Enregistrer les modifications");
    await screen.findByText("1 point à corriger avant d'enregistrer");
    expect(screen.queryByText("Enregistrement arrêté")).toBeNull();
    expect(
      screen.getAllByText(/Une quantité a deux décimales au plus/),
    ).toHaveLength(2);
  });

  test("sans client, le bandeau mène au champ du client", async () => {
    fauxServeur();
    afficher("/commandes/nouvelle");
    const champ = await screen.findByRole("combobox", { name: "Client" });
    await valider("Enregistrer la commande");
    const lien = within(screen.getByRole("alert")).getByRole("link", {
      name: /^Client : Choisissez le client/,
    });
    expect(lien.getAttribute("href")).toBe(`#${champ.id}`);
    expect(champ.getAttribute("aria-invalid")).toBe("true");
  });

  test("client, magasin et date en tête ; la date est un champ, aujourd'hui d'avance", async () => {
    fauxServeur();
    afficher("/commandes/nouvelle");
    const date = (await screen.findByLabelText(
      "Date de la commande",
    )) as HTMLInputElement;
    expect(date.type).toBe("date");
    expect(date.value).toBe(jourABamako());
    expect(
      document.getElementById(date.getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe("aujourd'hui");
    // Un seul magasin où écrire : son nom, sans liste.
    expect(screen.queryByRole("combobox", { name: "Magasin" })).toBeNull();
    expect(screen.getByText("Magasin")).toBeDefined();
    // Le récapitulatif est retiré (règle 2, changée le 2026-11-29).
    expect(screen.queryByRole("heading", { name: "Récapitulatif" })).toBeNull();
  });

  test("« (facultatif) » suit le schéma de l'API : client, magasin et lignes y sont obligatoires", async () => {
    const schema = JSON.parse(
      readFileSync(
        path.resolve(import.meta.dirname, "../../api/openapi.json"),
        "utf8",
      ),
    ) as { components: { schemas: Record<string, { required?: string[] }> } };
    const obligatoires = schema.components.schemas.CommandeCreation.required;
    expect(obligatoires).toEqual(
      expect.arrayContaining(["client", "magasin", "lignes"]),
    );
    expect(obligatoires).not.toContain("reference");
    // La date a une valeur d'avance (aujourd'hui) : rien à marquer. Seule la
    // référence (E-18, ADR 0019) est facultative.
    fauxServeur();
    afficher("/commandes/nouvelle");
    await screen.findByRole("combobox", { name: "Client" });
    expect(screen.getAllByText(/\(facultatif\)/)).toHaveLength(1);
    expect(
      screen.getByLabelText(/Référence/, { selector: "input" }),
    ).toBeDefined();
  });
});

describe("E-18 : la référence de la commande", () => {
  const UNE_LIGNE = [{ article: 101, quantite: "20.000" }];
  const FIGEE = "2026-11-27T11:00:00Z";
  const GESTIONNAIRE = ["commandes.livrer", "commandes.saisir_commande"];
  // Le serveur dit « superutilisateur » dans /api/moi (T561) ; l'essai le marque d'un droit factice.
  const SUPER = [...GESTIONNAIRE, SUPER_UTILISATEUR];
  const TROP_LONGUE = "La référence tient en 50 caractères au plus (ici 60).";
  /** Le corps d'un refus qui nomme le champ, comme le serveur l'écrit. */
  const refusReference = {
    detail: TROP_LONGUE,
    champs: { reference: TROP_LONGUE },
  };
  const avecReference = (reference: string | null, figee_le?: string) => ({
    ...commande(42, UNE_LIGNE, figee_le ?? null),
    reference,
  });
  const champReference = () =>
    screen.getByLabelText(/Référence/, { selector: "input" });

  /** Les messages reliés au champ par `aria-describedby`. */
  const messagesDuChamp = (champ: HTMLElement) =>
    (champ.getAttribute("aria-describedby") ?? "")
      .split(" ")
      .map((id) => document.getElementById(id)?.textContent ?? "");

  test("saisie : le champ est facultatif, aidé, et part sans espaces de bord", async () => {
    const serveur = fauxServeur({ creations: ["ok"] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "3");
    const champ = champReference();
    expect(champ.closest("div")?.textContent).toContain("(facultatif)");
    expect(messagesDuChamp(champ)).toEqual([
      "n° de facture ou de commande de l'autre logiciel",
    ]);
    fireEvent.change(champ, { target: { value: "  FAC-2026-118 " } });
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({
      reference: "FAC-2026-118",
    });
  });

  test("saisie : le refus du serveur se dit sous le champ, compté par le bandeau, le focus y va", async () => {
    const serveur = fauxServeur({
      creations: [json(422, refusReference)],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "3");
    const champ = champReference();
    fireEvent.change(champ, { target: { value: "X".repeat(60) } });
    await valider("Enregistrer la commande");

    await waitFor(() =>
      expect(champ.getAttribute("aria-invalid")).toBe("true"),
    );
    expect(messagesDuChamp(champ)).toContain(TROP_LONGUE);
    expect(
      screen.getByText("1 point à corriger avant d'enregistrer"),
    ).toBeDefined();
    // Dit une fois : pas de second message en tête.
    expect(screen.queryByText("Rien n'est enregistré")).toBeNull();
    expect(actif()).toBe(champ);
    expect(serveur.creations()).toHaveLength(1);
  });

  test("fiche : la référence s'affiche, ou « Aucune »", async () => {
    fauxServeur({ lue: () => avecReference("FAC-2026-118") });
    afficher("/commandes/42", SUPER);
    await screen.findByRole("heading", { name: "Référence" });
    expect(screen.getByText("FAC-2026-118")).toBeDefined();
    cleanup();
    fauxServeur({ lue: () => avecReference(null) });
    afficher("/commandes/42", SUPER);
    await screen.findByText("Aucune");
  });

  test.each([
    ["sans session", undefined],
    ["gestionnaire", GESTIONNAIRE],
    // Les droits ne font pas le superutilisateur : le serveur le dit (T561).
    [
      "tous les droits sauf le drapeau",
      [...GESTIONNAIRE, "referentiels.gerer_sites"],
    ],
  ])(
    "fiche figée, %s : pas de « Changer la référence »",
    async (_nom, droits) => {
      fauxServeur({ lue: () => avecReference("FAC-1", FIGEE) });
      afficher("/commandes/42", droits);
      await screen.findByText("FAC-1");
      expect(
        screen.queryByRole("button", { name: "Changer la référence" }),
      ).toBeNull();
    },
  );

  test("fiche non figée : même le superutilisateur change par « Modifier la commande »", async () => {
    fauxServeur({ lue: () => avecReference("FAC-1") });
    afficher("/commandes/42", SUPER);
    await screen.findByText("FAC-1");
    expect(
      screen.queryByRole("button", { name: "Changer la référence" }),
    ).toBeNull();
  });

  test("fiche figée, superutilisateur : le changement part et la fiche le montre", async () => {
    const serveur = fauxServeur({
      lue: () => avecReference("FAC-1", FIGEE),
      modifications: [() => json(200, avecReference("FAC-2026-118", FIGEE))],
    });
    afficher("/commandes/42", SUPER);
    fireEvent.click(
      await screen.findByRole("button", { name: "Changer la référence" }),
    );
    const champ = champReference();
    expect(champ).toHaveProperty("value", "FAC-1");
    fireEvent.change(champ, { target: { value: " FAC-2026-118 " } });
    await act(async () => {
      fireEvent.submit(champ.closest("form")!);
    });
    await screen.findByText("Référence changée.");
    expect(screen.getByText("FAC-2026-118")).toBeDefined();
    expect(
      screen.queryByRole("form", { name: "Changer la référence" }),
    ).toBeNull();
    expect(serveur.appels).toEqual([
      expect.objectContaining({
        methode: "PATCH",
        chemin: "/api/commandes/42",
        corps: { reference: "FAC-2026-118" },
      }),
    ]);
  });

  test("fiche figée : effacer la référence envoie null", async () => {
    const serveur = fauxServeur({
      lue: () => avecReference("FAC-1", FIGEE),
      modifications: [() => json(200, avecReference(null, FIGEE))],
    });
    afficher("/commandes/42", SUPER);
    fireEvent.click(
      await screen.findByRole("button", { name: "Changer la référence" }),
    );
    const champ = champReference();
    fireEvent.change(champ, { target: { value: "  " } });
    await act(async () => {
      fireEvent.submit(champ.closest("form")!);
    });
    await screen.findByText("Aucune");
    expect(serveur.appels[0].corps).toEqual({ reference: null });
  });

  test.each([
    [
      403,
      "La commande CMD-42 est figée : seul un superutilisateur change sa référence (ADR 0019, 0020).",
    ],
    [422, TROP_LONGUE],
  ])(
    "fiche figée : le refus %i du serveur s'affiche sous le champ",
    async (statut, detail) => {
      fauxServeur({
        lue: () => avecReference("FAC-1", FIGEE),
        modifications: [
          () =>
            json(
              statut,
              statut === 422
                ? refusReference
                : { detail, droit: "superutilisateur" },
            ),
        ],
      });
      afficher("/commandes/42", SUPER);
      fireEvent.click(
        await screen.findByRole("button", { name: "Changer la référence" }),
      );
      const champ = champReference();
      fireEvent.change(champ, { target: { value: "AUTRE" } });
      await act(async () => {
        fireEvent.submit(champ.closest("form")!);
      });
      await waitFor(() =>
        expect(champ.getAttribute("aria-invalid")).toBe("true"),
      );
      expect(messagesDuChamp(champ)).toContain(detail);
      expect(actif()).toBe(champ);
      // La référence enregistrée n'a pas bougé.
      expect(screen.getByText("FAC-1")).toBeDefined();
    },
  );

  test("modification : le champ montre la référence et un changement part en premier", async () => {
    let enregistree = avecReference("FAC-1");
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = avecReference("FAC-2");
          return json(200, enregistree);
        },
        () => {
          enregistree = {
            ...commande(42, [{ article: 101, quantite: "25" }]),
            reference: "FAC-2",
          };
          return json(200, enregistree);
        },
      ],
    });
    afficher("/commandes/42/modifier");
    await waitFor(() => champQuantite("Article 01"));
    const champ = champReference();
    expect(champ).toHaveProperty("value", "FAC-1");
    fireEvent.change(champ, { target: { value: "FAC-2" } });
    fireEvent.change(champQuantite("Article 01"), { target: { value: "25" } });
    await valider("Enregistrer les modifications");
    await screen.findByText("Commande CMD-42 modifiée.");
    expect(
      serveur.appels.map(({ methode, chemin, corps }) => [
        methode,
        chemin,
        corps,
      ]),
    ).toEqual([
      ["PATCH", "/api/commandes/42", { reference: "FAC-2" }],
      ["PATCH", "/api/commandes/42/lignes/101", { quantite: "25" }],
    ]);
  });

  test("modification : référence inchangée, rien ne part", async () => {
    const serveur = fauxServeur({ lue: () => avecReference("FAC-1") });
    afficher("/commandes/42/modifier");
    await waitFor(() => champQuantite("Article 01"));
    await valider("Enregistrer les modifications");
    await screen.findByText("Rien n'a changé");
    expect(serveur.appels).toHaveLength(0);
  });

  test("modification : le refus de la référence se dit sous son champ, et rien d'autre ne part", async () => {
    const serveur = fauxServeur({
      lue: () => avecReference("FAC-1"),
      modifications: [() => json(422, refusReference)],
    });
    afficher("/commandes/42/modifier");
    await waitFor(() => champQuantite("Article 01"));
    const champ = champReference();
    fireEvent.change(champ, { target: { value: "X".repeat(60) } });
    fireEvent.change(champQuantite("Article 01"), { target: { value: "25" } });
    await valider("Enregistrer les modifications");
    await waitFor(() =>
      expect(champ.getAttribute("aria-invalid")).toBe("true"),
    );
    expect(messagesDuChamp(champ)).toContain(TROP_LONGUE);
    expect(
      screen.getByText("1 point à corriger avant d'enregistrer"),
    ).toBeDefined();
    expect(screen.queryByText("Enregistrement arrêté")).toBeNull();
    expect(actif()).toBe(champ);
    expect(serveur.appels).toHaveLength(1);
  });

  test("étapes : la référence change d'abord, vide devient null, absente n'est pas touchée", () => {
    const depart = avecReference("FAC-1");
    const saisie = [{ article: ARTICLES[0], quantite: "25" }];
    const quantite = {
      genre: "quantite",
      article: 101,
      site: MAGASIN.id,
      quantite: "25",
    };
    expect(etapesDeModification(depart, saisie, " FAC-2 ")).toEqual([
      { genre: "reference", reference: "FAC-2" },
      quantite,
    ]);
    expect(etapesDeModification(depart, saisie, "")).toEqual([
      { genre: "reference", reference: null },
      quantite,
    ]);
    expect(etapesDeModification(depart, saisie, "FAC-1")).toEqual([quantite]);
    expect(etapesDeModification(depart, saisie)).toEqual([quantite]);
  });

  test("lireRefus garde les messages par champ quand le serveur les nomme", () => {
    expect(
      lireRefus(422, {
        detail: "x",
        champs: { reference: "Trop longue", n: 3 },
      }).champs,
    ).toEqual({ reference: "Trop longue" });
    expect(lireRefus(422, { detail: "x" }).champs).toEqual({});
  });
});

describe("E-17 : site par ligne et livraison enchaînée", () => {
  /** Stock : 0 au magasin, 10 à Sogoniko, 4 à Kalaban. */
  const deuxDepots = (_: number, articles: string[]) =>
    stockParSite(
      [
        [MAGASIN, "0.000"],
        [DEPOT, "10.000"],
        [KALABAN, "4.000"],
      ],
      articles,
    );

  /** Les champs de quantité des lignes d'un article, dans l'ordre de la table. */
  const quantites = (nom: string) =>
    screen.getAllByLabelText(new RegExp(`^Quantité de ${nom}, en sac`), {
      selector: "input",
    }) as HTMLInputElement[];

  /** « Autre site » sur la ligne `rang` de l'article : la nouvelle ligne prend le focus. */
  async function autreSite(nom: string, quantite: string, rang?: number) {
    const avant = quantites(nom).length;
    const boutons = await screen.findAllByRole("button", {
      name: new RegExp(`^Autre site pour ${nom}`),
    });
    fireEvent.click(rang ? boutons[rang - 1] : boutons[0]);
    await waitFor(() => {
      expect(quantites(nom)).toHaveLength(avant + 1);
      expect(quantites(nom)).toContain(actif());
    });
    fireEvent.change(actif(), { target: { value: quantite } });
  }

  /** Les sites posés des lignes d'un article, dans l'ordre de la table. */
  const sitesDe = (nom: string) =>
    (
      screen.getAllByLabelText(new RegExp(`^Site de ${nom}`), {
        selector: "select",
      }) as HTMLSelectElement[]
    ).map((liste) => liste.value);

  /** Le refus de stock du serveur pour la ligne `rang`, depuis `site`. */
  const refusDeStock = (rang: number, site: number) =>
    json(422, {
      detail: "Stock insuffisant : disponible 10, manque 5.",
      lignes: [
        {
          rang,
          site_id: site,
          article_id: 101,
          message: "Stock insuffisant : disponible 10, manque 5.",
          disponible: "10.000",
          manque: "5.000",
        },
      ],
    });

  test("une commande se saisit et se livre depuis deux sites en un seul envoi", async () => {
    const serveur = fauxServeur({ creations: ["ok"] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await attendreSites(1);
    await autreSite("Article 01", "5");
    const livrer = screen.getByRole("checkbox", { name: "Livrer maintenant" });
    expect((livrer as HTMLInputElement).checked).toBe(false);
    fireEvent.click(livrer);
    await valider("Enregistrer et livrer la commande");

    await screen.findByText("Commande CMD-42 enregistrée et livrée.");
    expect(serveur.creations()).toHaveLength(1);
    expect(serveur.creations()[0].corps).toMatchObject({
      livrer_maintenant: true,
      lignes: [
        { article: 101, quantite: "2", site: MAGASIN.id },
        { article: 101, quantite: "5", site: DEPOT.id },
      ],
    });
  });

  test("un article pris dans deux dépôts fait deux lignes ; un site pris n'est pas reproposé", async () => {
    const serveur = fauxServeur({
      creations: ["ok"],
      emplacements: deuxDepots,
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "6");
    // Vide au magasin : Sogoniko, premier site qui en a, est proposé (T761).
    await attendreSites(1);
    expect(sitesDe("Article 01")).toEqual([String(DEPOT.id)]);
    await autreSite("Article 01", "3");
    expect(sitesDe("Article 01")).toEqual([
      String(DEPOT.id),
      String(KALABAN.id),
    ]);
    // Chaque ligne ne propose pas le site de l'autre.
    const premiere = screen.getByLabelText(
      "Site de Article 01, stock présent, ligne 1",
    ) as HTMLSelectElement;
    expect([...premiere.options].map((option) => option.value)).toEqual([
      String(MAGASIN.id),
      String(DEPOT.id),
    ]);
    // Le pied compte les articles, pas les lignes (T773).
    expect(screen.getAllByText("1 article sur 2 lignes")).toHaveLength(2);
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({
      livrer_maintenant: false,
      lignes: [
        { article: 101, quantite: "6", site: DEPOT.id },
        { article: 101, quantite: "3", site: KALABAN.id },
      ],
    });
  });

  test("deux lignes d'un article ont des noms distincts : site, quantité, « Autre site », « Retirer » (T774)", async () => {
    fauxServeur({ emplacements: deuxDepots });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "6");
    await attendreSites(1);
    await autreSite("Article 01", "3");
    for (const rang of [1, 2]) {
      screen.getByLabelText(`Site de Article 01, stock présent, ligne ${rang}`);
      screen.getByLabelText(`Quantité de Article 01, en sac, ligne ${rang}`);
      screen.getByRole("button", { name: `Retirer Article 01, ligne ${rang}` });
      screen.getByRole("button", {
        name: `Autre site pour Article 01, ligne ${rang}`,
      });
    }
  });

  test("une quantité au-delà du stock part telle quelle : la commande est la source", async () => {
    const serveur = fauxServeur({ creations: ["ok"] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "500");
    await attendreSites(1);
    expect(screen.queryByRole("alert")).toBeNull();
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({
      lignes: [{ article: 101, quantite: "500", site: MAGASIN.id }],
    });
  });

  test("décochée, aucune livraison n'est demandée ; sans le droit de livrer, la case n'est pas là", async () => {
    const serveur = fauxServeur({ creations: ["ok"] });
    afficher("/commandes/nouvelle", ["commandes.saisir_commande"]);
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1");
    expect(
      screen.queryByRole("checkbox", { name: "Livrer maintenant" }),
    ).toBeNull();
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({
      livrer_maintenant: false,
    });
  });

  test("un refus de stock se dit sous la ligne et son site, rien n'est enregistré ; « Enregistrer sans livrer », dans l'alerte, garde la commande sous une autre clé", async () => {
    const serveur = fauxServeur({
      creations: [refusDeStock(2, DEPOT.id), "ok"],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await attendreSites(1);
    await autreSite("Article 01", "15");
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Livrer maintenant" }),
    );
    await valider("Enregistrer et livrer la commande");

    const bandeau = await screen.findByRole("alert");
    within(bandeau).getByRole("link", {
      name: "Ligne 2, Article 01, Entrepôt Sogoniko : Stock insuffisant : disponible 10, manque 5.",
    });
    // Sous la ligne 2 (Sogoniko), pas sous la ligne 1 (le magasin).
    const champs = quantites("Article 01");
    expect(champs.map((champ) => champ.getAttribute("aria-invalid"))).toEqual([
      "false",
      "true",
    ]);
    expect(
      document.getElementById(champs[1].getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe("Stock insuffisant : disponible 10, manque 5.");
    expect(serveur.enregistrees()).toBe(0);
    // L'offre s'annonce avec le refus, et dit que la case sera décochée.
    within(bandeau).getByText(/la case « Livrer maintenant » sera décochée/);

    await act(async () => {
      fireEvent.click(
        within(bandeau).getByRole("button", {
          name: "Enregistrer sans livrer",
        }),
      );
    });
    await screen.findByText("Commande CMD-42 enregistrée.");
    const [refusee, gardee] = serveur.creations();
    expect(gardee.corps).toMatchObject({
      livrer_maintenant: false,
      lignes: [
        { article: 101, quantite: "2", site: MAGASIN.id },
        { article: 101, quantite: "15", site: DEPOT.id },
      ],
    });
    expect(gardee.cle).not.toBe(refusee.cle);
  });

  test("B3 : après un refus, la case décochée à la main, la commande part sous une clé neuve", async () => {
    const serveur = fauxServeur({
      creations: [refusDeStock(1, MAGASIN.id), "ok"],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "50");
    await attendreSites(1);
    const livrer = screen.getByRole("checkbox", { name: "Livrer maintenant" });
    fireEvent.click(livrer);
    await valider("Enregistrer et livrer la commande");
    await screen.findByRole("alert");
    fireEvent.click(livrer);
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    const [refusee, gardee] = serveur.creations();
    expect(gardee.corps).toMatchObject({ livrer_maintenant: false });
    expect(gardee.cle).not.toBe(refusee.cle);
  });

  test("B3 : « Enregistrer sans livrer », coupure, « Réessayer » : la reprise garde sa clé, une seule commande", async () => {
    const serveur = fauxServeur({
      creations: [refusDeStock(1, MAGASIN.id), "perdue"],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "50");
    await attendreSites(1);
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Livrer maintenant" }),
    );
    await valider("Enregistrer et livrer la commande");
    await act(async () => {
      fireEvent.click(
        await screen.findByRole("button", { name: "Enregistrer sans livrer" }),
      );
    });
    // La réponse est perdue : la saisie se fige ; le focus ne se perd pas.
    const reessayer = await screen.findByRole("button", {
      name: "Réessayer le même envoi",
    });
    await waitFor(() => expect(actif()).toBe(reessayer));
    await act(async () => {
      fireEvent.click(reessayer);
    });
    await screen.findByText("Commande CMD-42 enregistrée.");
    const [refusee, perdue, reprise] = serveur.creations();
    expect(perdue.cle).not.toBe(refusee.cle);
    expect(reprise.cle).toBe(perdue.cle);
    expect(reprise.corps).toEqual(perdue.corps);
    expect(serveur.enregistrees()).toBe(1);
  });

  test("un refus qui n'est pas un manque de stock ne propose pas « Enregistrer sans livrer » (T771)", async () => {
    fauxServeur({
      creations: [
        json(422, {
          detail: "Une quantité a deux décimales au plus.",
          lignes: [
            {
              rang: 1,
              site_id: MAGASIN.id,
              message: "Une quantité a deux décimales au plus.",
              manque: null,
            },
          ],
        }),
      ],
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1,555");
    await attendreSites(1);
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Livrer maintenant" }),
    );
    await valider("Enregistrer et livrer la commande");
    await screen.findByRole("alert");
    expect(
      screen.queryByRole("button", { name: "Enregistrer sans livrer" }),
    ).toBeNull();
  });

  test("« Enregistrer sans livrer » sans client : rien ne part, le champ du client le dit, la case reste cochée (T771)", async () => {
    const serveur = fauxServeur({ creations: [refusDeStock(1, MAGASIN.id)] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "50");
    await attendreSites(1);
    const livrer = screen.getByRole("checkbox", {
      name: "Livrer maintenant",
    }) as HTMLInputElement;
    fireEvent.click(livrer);
    await valider("Enregistrer et livrer la commande");
    const offre = await screen.findByRole("button", {
      name: "Enregistrer sans livrer",
    });
    fireEvent.click(screen.getByRole("button", { name: "Changer de client" }));
    await act(async () => {
      fireEvent.click(offre);
    });
    expect(actif()).toBe(screen.getByRole("combobox", { name: "Client" }));
    screen.getByRole("link", { name: /^Client : Choisissez le client/ });
    expect(livrer.checked).toBe(true);
    expect(serveur.creations()).toHaveLength(1);
  });

  test("le bandeau nomme le site du refus, même quand la ligne est partie sans site (T772)", async () => {
    fauxServeur({
      creations: [refusDeStock(1, MAGASIN.id)],
      emplacements: () => json(503, { detail: "Indisponible." }),
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "50");
    await screen.findByText(/Le stock par site ne se lit pas/);
    fireEvent.click(
      screen.getByRole("checkbox", { name: "Livrer maintenant" }),
    );
    await valider("Enregistrer et livrer la commande");
    const bandeau = await screen.findByRole("alert");
    within(bandeau).getByRole("link", {
      name: "Ligne 1, Article 01, Magasin Médine : Stock insuffisant : disponible 10, manque 5.",
    });
  });

  test("un refus dans un ordre mélangé va à la ligne envoyée à ce rang", async () => {
    fauxServeur({ creations: [refusDeStock(2, DEPOT.id)] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1");
    await saisirLigne("ART-02", "Article 02", "1");
    await attendreSites(2);
    // « Autre site » insère la ligne juste sous l'Article 01 : elle est 2e.
    await autreSite("Article 01", "15");
    await valider("Enregistrer la commande");
    await screen.findByRole("alert");
    expect(
      screen
        .getByLabelText("Quantité de Article 01, en sac, ligne 2")
        .getAttribute("aria-invalid"),
    ).toBe("true");
    expect(champQuantite("Article 02").getAttribute("aria-invalid")).toBe(
      "false",
    );
  });

  test("un double appui sur le bouton n'envoie qu'une commande", async () => {
    const serveur = fauxServeur({ creations: ["ok", "ok"] });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1");
    await attendreSites(1);
    const formulaire = screen
      .getByRole("button", { name: "Enregistrer la commande" })
      .closest("form")!;
    await act(async () => {
      fireEvent.submit(formulaire);
      fireEvent.submit(formulaire);
    });
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()).toHaveLength(1);
  });

  test("T762 : la recherche est dans la section des lignes, au-dessus de la table ; au clavier, site, « Autre site », quantité, puis la case et le bouton", async () => {
    fauxServeur();
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "1");
    await attendreSites(1);
    const section = screen.getByRole("region", { name: "Articles commandés" });
    const recherche = within(section).getByRole("combobox", {
      name: "Ajouter un article",
    });
    const table = within(section).getByRole("table");
    expect(
      recherche.compareDocumentPosition(table) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    // L'ordre du focus suit l'ordre du document (aucun tabindex positif).
    const ordre = [
      listeDesSites("Article 01"),
      screen.getByRole("button", { name: "Autre site pour Article 01" }),
      champQuantite("Article 01"),
      screen.getByRole("checkbox", { name: "Livrer maintenant" }),
      screen.getByRole("button", { name: "Enregistrer la commande" }),
    ];
    for (let rang = 1; rang < ordre.length; rang += 1) {
      expect(
        ordre[rang - 1].compareDocumentPosition(ordre[rang]) &
          Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    }
    expect(
      document.querySelector("[tabindex]:not([tabindex='-1'])"),
    ).toBeNull();
  });

  test("B1, T766 : changer de magasin repropose les sites, sans jamais donner le même à deux lignes d'un article", async () => {
    const AUTRE = { ...MAGASIN, id: 9, code: "BAC", nom: "Bacodjicoroni" };
    const DEPOT_AUTRE = { ...DEPOT, id: 10, code: "BKO", nom: "Badalabougou" };
    const TROISIEME = { ...DEPOT, id: 11, code: "SEN", nom: "Sénou" };
    // Trois sites de chaque côté : chaque ligne garde une liste à choisir.
    const serveur = fauxServeur({
      creations: ["ok"],
      sites: [MAGASIN, AUTRE],
      emplacements: (magasin, articles) =>
        magasin === AUTRE.id
          ? stockParSite(
              [
                [AUTRE, "4.000"],
                [DEPOT_AUTRE, "6.000"],
                [TROISIEME, "2.000"],
              ],
              articles,
            )
          : stockParSite(
              [
                [MAGASIN, "3.000"],
                [DEPOT, "10.000"],
                [KALABAN, "4.000"],
              ],
              articles,
            ),
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await attendreSites(1);
    await autreSite("Article 01", "5");
    expect(sitesDe("Article 01")).toEqual([
      String(MAGASIN.id),
      String(DEPOT.id),
    ]);
    fireEvent.change(screen.getByLabelText("Magasin"), {
      target: { value: String(AUTRE.id) },
    });
    await waitFor(() =>
      expect(sitesDe("Article 01")).toEqual([
        String(AUTRE.id),
        String(DEPOT_AUTRE.id),
      ]),
    );
    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    // Ce qui part est ce qui s'affiche.
    expect(serveur.creations()[0].corps).toMatchObject({
      magasin: AUTRE.id,
      lignes: [
        { article: 101, quantite: "2", site: AUTRE.id },
        { article: 101, quantite: "5", site: DEPOT_AUTRE.id },
      ],
    });
  });

  test("B1 : sans site libre pour la deuxième ligne, elle n'en reçoit pas et le dit", async () => {
    const AUTRE = { ...MAGASIN, id: 9, code: "BAC", nom: "Bacodjicoroni" };
    fauxServeur({
      sites: [MAGASIN, AUTRE],
      emplacements: (magasin, articles) =>
        magasin === AUTRE.id
          ? stockParSite([[AUTRE, "4.000"]], articles)
          : stockParSite(
              [
                [MAGASIN, "3.000"],
                [DEPOT, "10.000"],
              ],
              articles,
            ),
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await attendreSites(1);
    await autreSite("Article 01", "5");
    fireEvent.change(screen.getByLabelText("Magasin"), {
      target: { value: String(AUTRE.id) },
    });
    await screen.findByText(
      "Aucun autre site n'a cet article : retirez cette ligne.",
    );
    expect(screen.getAllByText("Magasin Bacodjicoroni : 4 sacs")).toHaveLength(
      1,
    );
  });

  test("la modification montre encore le stock par site en lecture seule (E-12)", async () => {
    const serveur = fauxServeur({
      lue: () => commande(42, [{ article: 101, quantite: "20" }]),
    });
    afficher("/commandes/42/modifier");
    const liste = await screen.findByLabelText("Stock de Article 01 par site");
    expect(liste.textContent).toBe(
      "Magasin Médine,3 sacs en stockEntrepôt Sogoniko,10 sacs en stock",
    );
    expect(serveur.lectures.emplacements).toEqual([["101"]]);
  });
});

describe("E-27 : modifier une commande, site par ligne", () => {
  // Article 01 servi par le magasin (2) et par le dépôt Sogoniko (5), puis
  // Article 02 au magasin : la commande 42 de la relecture d'E-17 (B2).
  const SUR_DEUX_SITES = [
    { article: 101, quantite: "2.000", site: MAGASIN.id },
    { article: 101, quantite: "5.000", site: DEPOT.id },
    { article: 102, quantite: "6.500", site: MAGASIN.id },
  ];
  const AU_MAGASIN = "Quantité de Article 01, en sac, ligne 1";
  const AU_DEPOT = "Quantité de Article 01, en sac, ligne 2";

  /** Les lignes de la table, sans l'en-tête, la ligne d'ajout ni le pied. */
  function lignesDeLaTable() {
    const table = screen.getByRole("table", { name: "Articles commandés" });
    return within(table)
      .getAllByRole("row")
      .filter((ligne) => within(ligne).queryByLabelText(/^Quantité de /));
  }

  async function ouvrir() {
    afficher("/commandes/42/modifier");
    return (await screen.findByLabelText(AU_DEPOT)) as HTMLInputElement;
  }

  const envois = (serveur: ReturnType<typeof fauxServeur>) =>
    serveur.appels.map(({ methode, chemin, requete, corps }) => [
      methode,
      `${chemin}${requete}`,
      corps,
    ]);

  test("un article sur deux sites montre ses deux lignes, chacune avec son site", async () => {
    fauxServeur({ lue: () => commande(42, SUR_DEUX_SITES) });
    const auDepot = await ouvrir();
    expect(auDepot.value).toBe("5");
    expect(screen.getByLabelText(AU_MAGASIN)).toHaveProperty("value", "2");
    expect(champQuantite("Article 02")).toHaveProperty("value", "6,5");

    const table = screen.getByRole("table", { name: "Articles commandés" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((colonne) => colonne.textContent),
    ).toEqual(["N°", "Article", "Site", "Quantité", "Retirer"]);
    const lignes = lignesDeLaTable();
    expect(lignes).toHaveLength(3);
    expect(within(lignes[0]).getByText("Magasin Médine")).toBeTruthy();
    expect(within(lignes[1]).getByText("Entrepôt Sogoniko")).toBeTruthy();
    expect(within(lignes[2]).getByText("Magasin Médine")).toBeTruthy();
    // Le site se lit : aucune liste pour le changer (porteur, 2026-12-02).
    expect(within(table).queryAllByRole("combobox")).toHaveLength(1);
    expect(screen.queryByLabelText(/^Site de /)).toBeNull();
    // Deux lignes du même article : deux noms, pour chaque champ et bouton.
    expect(
      screen.getByRole("button", { name: "Retirer Article 01, ligne 1" }),
    ).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Retirer Article 01, ligne 2" }),
    ).toBeTruthy();
    expect(
      await screen.findByLabelText("Stock de Article 01 par site, ligne 2"),
    ).toBeTruthy();
    // Deux articles sur trois lignes, au pied de la table et dans la barre.
    expect(screen.getAllByText("2 articles sur 3 lignes")).toHaveLength(2);
  });

  test("changer la quantité d'une seule ligne n'envoie que celle-là, avec son site", async () => {
    let enregistree = commande(42, SUR_DEUX_SITES);
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = commande(42, [
            SUR_DEUX_SITES[0],
            { article: 101, quantite: "7", site: DEPOT.id },
            SUR_DEUX_SITES[2],
          ]);
          return json(200, enregistree);
        },
      ],
    });
    fireEvent.change(await ouvrir(), { target: { value: "7" } });
    await valider("Enregistrer les modifications");
    await screen.findByText("Commande CMD-42 modifiée.");
    expect(envois(serveur)).toEqual([
      [
        "PATCH",
        `/api/commandes/42/lignes/101?site=${DEPOT.id}`,
        { quantite: "7" },
      ],
    ]);
  });

  test("retirer une seule des deux lignes ne retire que celle-là, avec son site", async () => {
    let enregistree = commande(42, SUR_DEUX_SITES);
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = commande(42, [SUR_DEUX_SITES[1], SUR_DEUX_SITES[2]]);
          return json(200, enregistree);
        },
      ],
    });
    await ouvrir();
    fireEvent.click(
      screen.getByRole("button", { name: "Retirer Article 01, ligne 1" }),
    );
    // Une seule ligne de l'article reste : son nom n'a plus besoin de « ligne ».
    expect(champQuantite("Article 01")).toHaveProperty("value", "5");
    await valider("Enregistrer les modifications");
    await screen.findByText("Commande CMD-42 modifiée.");
    expect(envois(serveur)).toEqual([
      ["POST", `/api/commandes/42/lignes/101/retrait?site=${MAGASIN.id}`, null],
    ]);
  });

  test("enregistrer sans rien toucher n'envoie rien", async () => {
    const serveur = fauxServeur({ lue: () => commande(42, SUR_DEUX_SITES) });
    await ouvrir();
    await valider("Enregistrer les modifications");
    await screen.findByText("Rien n'a changé");
    expect(serveur.appels).toHaveLength(0);
  });

  test("un refus du serveur s'affiche sous la ligne et son site, pas sous l'autre ligne de l'article", async () => {
    const DETAIL = "Une quantité a deux décimales au plus.";
    fauxServeur({
      lue: () => commande(42, SUR_DEUX_SITES),
      modifications: [() => json(422, { detail: DETAIL })],
    });
    const auDepot = await ouvrir();
    fireEvent.change(auDepot, { target: { value: "5,123" } });
    await valider("Enregistrer les modifications");

    const bandeau = await screen.findByRole("alert");
    expect(
      within(bandeau).getByRole("link", {
        name: `Ligne 2, Article 01, Entrepôt Sogoniko : ${DETAIL}`,
      }),
    ).toBeTruthy();
    expect(auDepot.getAttribute("aria-invalid")).toBe("true");
    expect(
      document.getElementById(auDepot.getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe(DETAIL);
    expect(screen.getByLabelText(AU_MAGASIN).getAttribute("aria-invalid")).toBe(
      "false",
    );
    expect(actif()).toBe(auDepot);
    // Dit sous sa ligne, rien d'enregistré avant : pas de rappel en tête.
    expect(screen.queryByText("Enregistrement arrêté")).toBeNull();
  });

  test("la dernière ligne, retirée puis refusée, revient avec son site", async () => {
    let enregistree = commande(42, SUR_DEUX_SITES.slice(0, 2));
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = commande(42, [SUR_DEUX_SITES[1]]);
          return json(200, enregistree);
        },
        () => json(422, { detail: "Une commande garde au moins une ligne." }),
      ],
    });
    await ouvrir();
    fireEvent.click(
      screen.getByRole("button", { name: "Retirer Article 01, ligne 1" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Retirer Article 01" }));
    await valider("Enregistrer les modifications");

    const revenue = await waitFor(() => champQuantite("Article 01"));
    expect(revenue).toHaveProperty("value", "5");
    expect(revenue.getAttribute("aria-invalid")).toBe("true");
    const [ligne] = lignesDeLaTable();
    expect(within(ligne).getByText("Entrepôt Sogoniko")).toBeTruthy();
    expect(envois(serveur).map(([, adresse]) => adresse)).toEqual([
      `/api/commandes/42/lignes/101/retrait?site=${MAGASIN.id}`,
      `/api/commandes/42/lignes/101/retrait?site=${DEPOT.id}`,
    ]);
  });

  test("un article ajouté ici se montre au magasin, où il part", async () => {
    fauxServeur({ lue: () => commande(42, SUR_DEUX_SITES) });
    await ouvrir();
    screen.getByRole("combobox", { name: "Ajouter un article" }).focus();
    await saisirLigne("ART-03", "Article 03", "4");
    const lignes = lignesDeLaTable();
    expect(lignes).toHaveLength(4);
    expect(within(lignes[3]).getByText("Magasin Médine")).toBeTruthy();
  });

  test("étapes : les lignes se comparent par article et par site", () => {
    const base = commande(42, SUR_DEUX_SITES);
    const ligne = (rang: number, quantite: string, site: number | null) => ({
      article: ARTICLES[rang],
      quantite,
      site,
    });
    // Rien de changé, dans un autre ordre : rien ne part.
    expect(
      etapesDeModification(base, [
        ligne(1, "6,5", MAGASIN.id),
        ligne(0, "5", DEPOT.id),
        ligne(0, "2", MAGASIN.id),
      ]),
    ).toEqual([]);
    // La ligne du dépôt change, celle du magasin part, un article arrive.
    expect(
      etapesDeModification(base, [
        ligne(0, "8", DEPOT.id),
        ligne(1, "6,5", MAGASIN.id),
        ligne(2, "1", MAGASIN.id),
      ]),
    ).toEqual([
      { genre: "ajout", article: 103, site: MAGASIN.id, quantite: "1" },
      { genre: "quantite", article: 101, site: DEPOT.id, quantite: "8" },
      { genre: "retrait", article: 101, site: MAGASIN.id },
    ]);
  });

  test("la fiche propose de nouveau « Modifier la commande » pour un article sur deux sites", async () => {
    fauxServeur({ lue: () => commande(42, SUR_DEUX_SITES) });
    afficher("/commandes/42");
    const lien = await screen.findByRole("link", {
      name: "Modifier la commande",
    });
    expect(lien.getAttribute("href")).toBe("/commandes/42/modifier");
    expect(screen.queryByText(/ne se modifie pas encore/)).toBeNull();
  });
});

describe("E-28 : commande d'un magasin qui ne vend pas son propre stock", () => {
  // Médine ne vend que depuis ses entrepôts (ADR 0023) : `/api/sites` et
  // `/api/moi` le disent, et le serveur ne le rend sur aucun article (A-22).
  const MAGASIN_NON = { ...MAGASIN, vend_son_stock: false };
  const DROITS = ["commandes.saisir_commande"];
  const SANS_SITE = "Entrepôt donné par le serveur à l'enregistrement";
  const INDIQUEZ = "Indiquez l'entrepôt de cette ligne.";
  /** La commande 42 : Article 01 à l'entrepôt Sogoniko. */
  const DEPART = [{ article: 101, quantite: "5.000", site: DEPOT.id }];
  const AJOUT = { article: 103, quantite: "4", site: DEPOT.id };

  /** Stock rendu par le serveur : 10 à Sogoniko, 4 à Kalaban, jamais le magasin. */
  const sansLeMagasin = (_: number, articles: string[]) =>
    stockParSite(
      [
        [DEPOT, "10.000"],
        [KALABAN, "4.000"],
      ],
      articles,
    );

  function lignesDeLaTable() {
    const table = screen.getByRole("table", { name: "Articles commandés" });
    return within(table)
      .getAllByRole("row")
      .filter((ligne) => within(ligne).queryByLabelText(/^Quantité de /));
  }

  const envois = (serveur: ReturnType<typeof fauxServeur>) =>
    serveur.appels.map(({ methode, chemin, requete, corps }) => [
      methode,
      `${chemin}${requete}`,
      corps,
    ]);

  async function ouvrirLaModification(
    magasin: Parameters<typeof afficher>[2] = MAGASIN_NON,
  ) {
    afficher("/commandes/42/modifier", DROITS, magasin);
    await waitFor(() => champQuantite("Article 01"));
    screen.getByRole("combobox", { name: "Ajouter un article" }).focus();
  }

  test("saisie : le magasin n'est proposé sur aucune ligne, ni d'office ni par « Autre site »", async () => {
    const serveur = fauxServeur({
      creations: ["ok"],
      sites: [MAGASIN_NON, DEPOT],
      emplacements: sansLeMagasin,
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "3");
    await attendreSites(1);
    const site = listeDesSites("Article 01");
    expect([...site.options].map((option) => option.text)).toEqual([
      "Entrepôt Sogoniko : 10 sacs",
      "Entrepôt Kalaban : 4 sacs",
    ]);
    expect(site.value).toBe(String(DEPOT.id));
    // « Autre site » prend l'autre entrepôt ; il n'en reste plus à proposer.
    fireEvent.click(
      screen.getByRole("button", { name: "Autre site pour Article 01" }),
    );
    const deuxieme = await screen.findByLabelText(
      "Quantité de Article 01, en sac, ligne 2",
    );
    await waitFor(() => expect(actif()).toBe(deuxieme));
    fireEvent.change(deuxieme, { target: { value: "2" } });
    // Chaque ligne n'a plus qu'un site : écrit, sans liste ni « Autre site ».
    const table = screen.getByRole("table", { name: "Articles commandés" });
    expect(within(table).getByText("Entrepôt Sogoniko : 10 sacs")).toBeTruthy();
    expect(within(table).getByText("Entrepôt Kalaban : 4 sacs")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^Autre site/ })).toBeNull();
    expect(within(table).queryByText(/Magasin/)).toBeNull();

    await valider("Enregistrer la commande");
    await screen.findByText("Commande CMD-42 enregistrée.");
    expect(serveur.creations()[0].corps).toMatchObject({
      magasin: MAGASIN.id,
      lignes: [
        { article: 101, quantite: "3", site: DEPOT.id },
        { article: 101, quantite: "2", site: KALABAN.id },
      ],
    });
  });

  test("saisie : stock par site illisible, la ligne part sans site et l'écran ne dit plus « du magasin » ; le refus du serveur s'affiche sous la ligne", async () => {
    const serveur = fauxServeur({
      creations: [
        json(422, {
          detail: INDIQUEZ,
          lignes: [{ rang: 1, message: INDIQUEZ }],
        }),
      ],
      sites: [MAGASIN_NON, DEPOT],
      emplacements: () => json(503, { detail: "Indisponible." }),
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await screen.findByText(
      "Le stock par site ne se lit pas : la ligne part sans site, le serveur lui donne son entrepôt ou le demande.",
    );
    expect(screen.queryByText(/part du magasin/)).toBeNull();
    await valider("Enregistrer la commande");

    const bandeau = await screen.findByRole("alert");
    within(bandeau).getByRole("link", {
      name: `Ligne 1, Article 01 : ${INDIQUEZ}`,
    });
    const fautive = champQuantite("Article 01");
    expect(fautive.getAttribute("aria-invalid")).toBe("true");
    expect(
      document.getElementById(fautive.getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe(INDIQUEZ);
    expect(
      (serveur.creations()[0].corps as { lignes: object[] }).lignes[0],
    ).not.toHaveProperty("site");
  });

  test("saisie : aucun entrepôt rendu pour l'article, l'écran le dit sans proposer le magasin", async () => {
    fauxServeur({
      sites: [MAGASIN_NON, DEPOT],
      emplacements: () => json(200, []),
    });
    afficher("/commandes/nouvelle");
    await choisirClient();
    await saisirLigne("ART-01", "Article 01", "2");
    await screen.findByText(
      "Aucun entrepôt de ce magasin n'a cet article en stock.",
    );
    expect(screen.queryByText(/Aucun autre site/)).toBeNull();
    expect(screen.queryByLabelText(/^Site de /)).toBeNull();
  });

  test("modification : un article ajouté part sans site et prend l'entrepôt que le serveur rend", async () => {
    let enregistree = commande(42, DEPART);
    const serveur = fauxServeur({
      lue: () => enregistree,
      emplacements: sansLeMagasin,
      modifications: [
        () => {
          enregistree = commande(42, [...DEPART, AJOUT]);
          return json(201, enregistree);
        },
      ],
    });
    await ouvrirLaModification();
    await saisirLigne("ART-03", "Article 03", "4");
    // Avant l'envoi : ni le magasin, ni un site deviné par l'écran.
    const ajoutee = lignesDeLaTable()[1];
    expect(within(ajoutee).getByText(SANS_SITE)).toBeTruthy();
    expect(within(ajoutee).queryByText(/Magasin/)).toBeNull();

    await valider("Enregistrer les modifications");
    await screen.findByText("Commande CMD-42 modifiée.");
    expect(envois(serveur)).toEqual([
      ["POST", "/api/commandes/42/lignes", { article: 103, quantite: "4" }],
    ]);
    // La fiche montre la ligne à l'entrepôt que le serveur lui a donné.
    const lignes = within(screen.getByRole("table")).getAllByRole("row");
    const ligne = lignes.find((choix) =>
      within(choix).queryByText(/Article 03/),
    )!;
    expect(within(ligne).getByText("Entrepôt Sogoniko")).toBeTruthy();
  });

  test("modification : l'ajout enregistré, la ligne montre le site rendu par le serveur et ne repart pas", async () => {
    const DETAIL = "Une quantité a deux décimales au plus.";
    let enregistree = commande(42, DEPART);
    const serveur = fauxServeur({
      lue: () => enregistree,
      emplacements: sansLeMagasin,
      modifications: [
        () => {
          enregistree = commande(42, [...DEPART, AJOUT]);
          return json(201, enregistree);
        },
        () => json(422, { detail: DETAIL }),
        () => {
          enregistree = commande(42, [{ ...DEPART[0], quantite: "6" }, AJOUT]);
          return json(200, enregistree);
        },
      ],
    });
    await ouvrirLaModification();
    fireEvent.change(champQuantite("Article 01"), {
      target: { value: "5,123" },
    });
    screen.getByRole("combobox", { name: "Ajouter un article" }).focus();
    await saisirLigne("ART-03", "Article 03", "4");
    await valider("Enregistrer les modifications");

    // L'ajout est fait, la quantité est refusée : l'écran reste, et la ligne
    // ajoutée dit maintenant l'entrepôt que le serveur lui a donné.
    await waitFor(() =>
      expect(champQuantite("Article 01").getAttribute("aria-invalid")).toBe(
        "true",
      ),
    );
    await waitFor(() =>
      expect(
        within(lignesDeLaTable()[1]).getByText("Entrepôt Sogoniko"),
      ).toBeTruthy(),
    );
    expect(screen.queryByText(SANS_SITE)).toBeNull();

    fireEvent.change(champQuantite("Article 01"), { target: { value: "6" } });
    await valider("Enregistrer les modifications");
    await screen.findByText("Commande CMD-42 modifiée.");
    // Ni second ajout, ni retrait de la ligne que le serveur a créée.
    expect(envois(serveur)).toEqual([
      ["POST", "/api/commandes/42/lignes", { article: 103, quantite: "4" }],
      [
        "PATCH",
        `/api/commandes/42/lignes/101?site=${DEPOT.id}`,
        { quantite: "5.123" },
      ],
      [
        "PATCH",
        `/api/commandes/42/lignes/101?site=${DEPOT.id}`,
        { quantite: "6" },
      ],
    ]);
  });

  test("modification : « Indiquez l'entrepôt de cette ligne. » s'affiche sous la ligne ajoutée", async () => {
    const serveur = fauxServeur({
      lue: () => commande(42, DEPART),
      emplacements: sansLeMagasin,
      modifications: [() => json(422, { detail: INDIQUEZ })],
    });
    await ouvrirLaModification();
    await saisirLigne("ART-03", "Article 03", "4");
    await valider("Enregistrer les modifications");

    const bandeau = await screen.findByRole("alert");
    within(bandeau).getByRole("link", {
      name: `Ligne 2, Article 03 : ${INDIQUEZ}`,
    });
    const fautive = champQuantite("Article 03");
    expect(fautive.getAttribute("aria-invalid")).toBe("true");
    expect(
      document.getElementById(fautive.getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe(INDIQUEZ);
    expect(actif()).toBe(fautive);
    expect(champQuantite("Article 01").getAttribute("aria-invalid")).toBe(
      "false",
    );
    // Dit sous sa ligne, rien d'enregistré : pas de rappel en tête.
    expect(screen.queryByText("Enregistrement arrêté")).toBeNull();
    expect(envois(serveur)).toEqual([
      ["POST", "/api/commandes/42/lignes", { article: 103, quantite: "4" }],
    ]);
  });

  test("modification : un magasin qui vend son stock garde l'article ajouté, dit dans l'envoi (T790)", async () => {
    let enregistree = commande(42, DEPART);
    const serveur = fauxServeur({
      lue: () => enregistree,
      modifications: [
        () => {
          enregistree = commande(42, [
            ...DEPART,
            { ...AJOUT, site: MAGASIN.id },
          ]);
          return json(201, enregistree);
        },
      ],
    });
    await ouvrirLaModification({ ...MAGASIN, vend_son_stock: true });
    await saisirLigne("ART-03", "Article 03", "4");
    expect(
      within(lignesDeLaTable()[1]).getByText("Magasin Médine"),
    ).toBeTruthy();
    await valider("Enregistrer les modifications");
    await screen.findByText("Commande CMD-42 modifiée.");
    expect(envois(serveur)).toEqual([
      [
        "POST",
        "/api/commandes/42/lignes",
        { article: 103, quantite: "4", site: MAGASIN.id },
      ],
    ]);
  });

  test("étapes : une ligne sans site part sans site, puis désigne la ligne que le serveur a créée", () => {
    const base = commande(42, DEPART);
    const sansSite = { article: ARTICLES[2], quantite: "4", site: null };
    const gardee = { article: ARTICLES[0], quantite: "5", site: DEPOT.id };
    expect(etapesDeModification(base, [gardee, sansSite])).toEqual([
      { genre: "ajout", article: 103, site: null, quantite: "4" },
    ]);
    // Enregistrée à Sogoniko : la même saisie ne demande plus rien.
    const apres = commande(42, [...DEPART, AJOUT]);
    expect(etapesDeModification(apres, [gardee, sansSite])).toEqual([]);
    // Sa quantité changée part avec le site que le serveur lui a donné.
    expect(
      etapesDeModification(apres, [gardee, { ...sansSite, quantite: "7" }]),
    ).toEqual([
      { genre: "quantite", article: 103, site: DEPOT.id, quantite: "7" },
    ]);
  });
});
