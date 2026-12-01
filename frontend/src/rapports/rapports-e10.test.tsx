import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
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
import { chef, magasin } from "@/coque/essais";
import { ContexteSession, type Moi } from "@/coque/moi";
import { MESSAGE_RESEAU } from "@/stock/donnees";

// Écrans des rapports des mouvements, des transferts et de l'audit (E-10),
// réseau simulé : chaque requête est notée ; la réponse vient de la table
// selon le chemin. Le serveur filtre : les lignes rendues s'affichent toutes.

const SITES = [
  {
    id: 3,
    code: "MED",
    nom: "Magasin Médine",
    nature: "magasin",
    archive: false,
    ecriture: true,
  },
  {
    id: 4,
    code: "DM1",
    nom: "Dépôt Médine 1",
    nature: "depot",
    archive: false,
    ecriture: true,
  },
];

const RIZ = {
  id: 12,
  code: "RIZ-50",
  nom: "Riz brisé 50 kg",
  unite: "sac",
  archive: false,
};

// Le message de `backend/rapports/commun.py` (MESSAGE_PERIODE_INVERSEE).
const PERIODE_INVERSEE =
  "La période est inversée : « depuis » doit précéder « jusqua ».";

const AUDITEUR: Moi = {
  ...chef,
  droits: [...chef.droits, "audit.voir_journal_audit"].sort(),
};

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Repondeur = (url: URL) => Response | Promise<Response>;

function simuler(reponses: Record<string, Repondeur>) {
  const requetes: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request | string) => {
      const url = new URL(
        typeof requete === "string" ? requete : requete.url,
        "http://localhost",
      );
      requetes.push(url);
      const reponse = reponses[url.pathname];
      if (!reponse) return json(404, { detail: "Introuvable." });
      return reponse(url);
    }),
  );
  return {
    vers: (chemin: string) => requetes.filter((u) => u.pathname === chemin),
  };
}

const ok = (corps: unknown) => () => json(200, corps);
const panne = () => Promise.reject(new TypeError("Failed to fetch"));

function afficher(chemin: string, moi: Moi | null = null) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] });
  const session = moi
    ? { moi, site: null, deconnecter: async () => null }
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

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const parametres = (url: URL | undefined) =>
  Object.fromEntries(url?.searchParams ?? []);

function cellules(ligne: HTMLElement) {
  return within(ligne)
    .getAllByRole("cell")
    .map((c) => c.textContent);
}

function lignesDuTableau() {
  return screen.getAllByRole("row").slice(1);
}

// Page « Rapports »

function liensDeLaSection(titre: string) {
  const section = screen
    .getByRole("heading", { name: titre })
    .closest("section")!;
  return within(section)
    .getAllByRole("link")
    .map((l) => l.getAttribute("href"));
}

test("la page Rapports montre les rapports d'E-10, sans le journal d'audit pour qui n'a pas le droit", () => {
  simuler({});
  afficher("/rapports", magasin);
  expect(liensDeLaSection("Marchandise")).toEqual([
    "/stock",
    "/rapports/mouvements",
    "/rapports/transit",
    "/rapports/ecarts",
    "/rapports/corrections",
  ]);
  expect(liensDeLaSection("Commandes et clients")).toContain(
    "/rapports/ruptures",
  );
  expect(screen.queryByRole("heading", { name: "Contrôle" })).toBeNull();
  expect(screen.queryByRole("link", { name: /Journal d'audit/ })).toBeNull();
});

test("la page Rapports montre le journal d'audit à qui a le droit", () => {
  simuler({});
  afficher("/rapports", AUDITEUR);
  expect(liensDeLaSection("Contrôle")).toEqual(["/rapports/audit"]);
});

// Journal des mouvements

function mouvement(i: number, site = SITES[0]) {
  return {
    mouvement_id: i,
    date_reelle: "2026-11-26T09:50:00Z",
    site_id: site.id,
    site_code: site.code,
    site_nom: site.nom,
    article_id: 12,
    article_code: "RIZ-50",
    article_nom: "Riz brisé 50 kg",
    quantite: "-12.000",
    en_transit: false,
    nature: "livraison",
    nature_libelle: "Livraison",
    operation_id: 900 + i,
    numero: `LIV-${900 + i}`,
    auteur: "Awa Diarra",
    date_saisie: "2026-11-26T09:51:00Z",
    motif: i === 1 ? "Sac déchiré" : "",
    reference: "",
  };
}

// Le serveur rend du plus récent au plus ancien (A-20) et dit l'ordre appliqué.
function pageJournal(total: number, elements: unknown[]) {
  return {
    depuis: "2026-08-28",
    jusqua: "2026-11-26",
    total,
    tri: "date_reelle",
    sens: "desc",
    elements,
  };
}

test("journal : les filtres de l'adresse partent au serveur, et ses lignes s'affichent toutes", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    // Le faux serveur rend une ligne d'un autre site : l'écran ne trie rien.
    "/api/rapports/mouvements": ok(
      pageJournal(38, [mouvement(1), mouvement(2, SITES[1])]),
    ),
  });
  afficher(
    "/rapports/mouvements?site=3&article=12&auteur=5&nature=livraison&depuis=2026-11-01&jusqua=2026-11-26",
  );

  expect((await screen.findByText(/38 mouvements/)).textContent).toBe(
    "Journal des mouvements, 38 mouvements ; tri : Date du geste, du plus récent au plus ancien",
  );
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    site: "3",
    article: "12",
    auteur: "5",
    nature: "livraison",
    depuis: "2026-11-01",
    jusqua: "2026-11-26",
    page: "1",
    par_page: "50",
  });
  const lignes = lignesDuTableau();
  expect(lignes).toHaveLength(2);
  expect(cellules(lignes[0])).toEqual([
    "Livraison LIV-901",
    "26/11/2026 09 h 50",
    "Magasin Médine",
    "Riz brisé 50 kgRIZ-50",
    "sort 12",
    "Awa Diarra",
  ]);
  expect(cellules(lignes[1])[2]).toBe("Dépôt Médine 1");
  // Le compte vient du serveur (`total`), pas des lignes chargées.
  expect(screen.getByRole("status").textContent).toBe(
    "2 mouvements affichés sur 38.",
  );
  expect(
    screen.getByText(/^Livraison, du 28\/08\/2026 au 26\/11\/2026/),
  ).toBeDefined();
});

test("journal : l'export demande le même journal en .xlsx, sans pagination", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": ok(pageJournal(1, [mouvement(1)])),
    "/api/rapports/mouvements.xlsx": () => new Response("PK", { status: 200 }),
  });
  vi.stubGlobal(
    "URL",
    Object.assign(URL, {
      createObjectURL: vi.fn(() => "blob:fichier"),
      revokeObjectURL: vi.fn(),
    }),
  );
  const clic = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => {});
  afficher("/rapports/mouvements?site=4&nature=envoi&depuis=2026-11-01");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  await waitFor(() => expect(clic).toHaveBeenCalledOnce());
  expect(parametres(reseau.vers("/api/rapports/mouvements.xlsx")[0])).toEqual({
    site: "4",
    nature: "envoi",
    depuis: "2026-11-01",
  });
});

test("journal : changer un filtre n'envoie rien avant « Afficher »", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": ok(pageJournal(1, [mouvement(1)])),
  });
  const routeur = afficher("/rapports/mouvements");
  await screen.findByText("1 mouvement affiché sur 1.");
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    page: "1",
    par_page: "50",
  });

  fireEvent.change(screen.getByLabelText("Geste"), {
    target: { value: "retour" },
  });
  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "4" } });
  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2026-11-02" },
  });
  expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(1);

  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() =>
    expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(2),
  );
  expect(parametres(reseau.vers("/api/rapports/mouvements")[1])).toEqual({
    site: "4",
    nature: "retour",
    depuis: "2026-11-02",
    page: "1",
    par_page: "50",
  });
  expect(routeur.state.location.search).toBe(
    "?site=4&nature=retour&depuis=2026-11-02",
  );
});

test("journal : choisir un article par la recherche le met dans les filtres", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles": ok({ total: 1, elements: [RIZ] }),
    "/api/articles/12": ok(RIZ),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  const routeur = afficher("/rapports/mouvements");
  fireEvent.change(await screen.findByRole("combobox", { name: "Article" }), {
    target: { value: "riz" },
  });
  fireEvent.click(await screen.findByRole("option", { name: /Riz brisé/ }));
  expect(
    screen.getByRole("button", { name: "Tous les articles" }),
  ).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() =>
    expect(routeur.state.location.search).toBe("?site=tous&article=12"),
  );
  await waitFor(() =>
    expect(parametres(reseau.vers("/api/rapports/mouvements").at(-1))).toEqual({
      article: "12",
      page: "1",
      par_page: "50",
    }),
  );
});

test("journal : une adresse mal formée n'envoie pas ses filtres", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  afficher(
    "/rapports/mouvements?site=abc&nature=toString&article=0&auteur=-2&depuis=26/11/2026&jusqua=demain",
  );
  expect(
    await screen.findByText("Aucun mouvement pour ces filtres."),
  ).toBeDefined();
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    page: "1",
    par_page: "50",
  });
  expect(reseau.vers("/api/articles/0")).toHaveLength(0);
});

test("journal : site hors de vos sites (403), le message du serveur, sans export", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": () =>
      json(403, { detail: "Ce site n'est pas dans vos sites." }),
  });
  afficher("/rapports/mouvements?site=9");
  expect(
    await screen.findByText("Ce site n'est pas dans vos sites."),
  ).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
});

test("journal : période inversée (422), le message du serveur", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": () => json(422, { detail: PERIODE_INVERSEE }),
  });
  afficher("/rapports/mouvements?depuis=2026-11-20&jusqua=2026-11-01");
  expect(await screen.findByText(PERIODE_INVERSEE)).toBeDefined();
});

test("journal : panne du réseau, le message de la panne, pas un autre", async () => {
  simuler({ "/api/sites": ok(SITES), "/api/rapports/mouvements": panne });
  afficher("/rapports/mouvements");
  expect(await screen.findByText(MESSAGE_RESEAU)).toBeDefined();
  expect(screen.queryByText(/Aucun mouvement/)).toBeNull();
});

test("journal : un article de l'adresse inconnu est signalé ; le journal, vide, le dit", async () => {
  // La fiche de l'article répond 404 ; le journal filtré sur lui rend une page vide.
  simuler({
    "/api/sites": ok(SITES),
    "/api/articles/77": () => json(404, { detail: "Article inconnu." }),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  afficher("/rapports/mouvements?article=77");
  expect(
    await screen.findByText(
      "L'article demandé n'a pas pu être lu. Article inconnu.",
    ),
  ).toBeDefined();
  expect(
    await screen.findByText("Aucun mouvement pour ces filtres."),
  ).toBeDefined();
});

test("corrections : la route des corrections, sans geste, avec le motif", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/corrections": ok(pageJournal(1, [mouvement(1)])),
  });
  afficher("/rapports/corrections?nature=entree&auteur=5&site=3");
  await screen.findByText("1 correction affichée sur 1.");
  expect(parametres(reseau.vers("/api/rapports/corrections")[0])).toEqual({
    site: "3",
    auteur: "5",
    page: "1",
    par_page: "50",
  });
  expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(0);
  expect(screen.queryByLabelText("Geste")).toBeNull();
  expect(cellules(lignesDuTableau()[0]).at(-1)).toBe("Sac déchiré");
  expect(screen.getByRole("button", { name: "Tout le monde" })).toBeDefined();
});

test("corrections : aucune sur la période, l'écran le dit", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/corrections": ok(pageJournal(0, [])),
  });
  afficher("/rapports/corrections");
  expect(
    await screen.findByText("Aucune correction pour ces filtres."),
  ).toBeDefined();
});

// Ruptures, transit, écarts

test("ruptures : filtres envoyés, magasins seuls au choix, nombre d'annulations du serveur", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/ruptures": ok({
      depuis: "2026-11-01",
      jusqua: "2026-11-26",
      total: 1,
      elements: [
        {
          site_id: 3,
          site_code: "MED",
          site_nom: "Magasin Médine",
          article_id: 12,
          article_code: "RIZ-50",
          article_nom: "Riz brisé 50 kg",
          quantite: "1284.500",
          annulations: 3,
        },
      ],
    }),
  });
  afficher("/rapports/ruptures?site=3&depuis=2026-11-01&jusqua=2026-11-26");
  await screen.findByText(/Quantités annulées pour rupture/);
  expect(parametres(reseau.vers("/api/rapports/ruptures")[0])).toEqual({
    site: "3",
    depuis: "2026-11-01",
    jusqua: "2026-11-26",
    page: "1",
    par_page: "50",
  });
  expect(cellules(lignesDuTableau()[0])).toEqual([
    "Magasin Médine",
    "Riz brisé 50 kgRIZ-50",
    "1 284,5",
    "3",
  ]);
  const options = within(screen.getByLabelText("Magasin"))
    .getAllByRole("option")
    .map((o) => o.textContent);
  expect(options).toEqual(["Magasin Médine", "Tous mes sites"]);
});

function envoi(i: number) {
  return {
    transfert_id: 40 + i,
    transfert_numero: `ENV-${40 + i}`,
    date_envoi: "2026-11-26T11:20:00Z",
    origine_id: 3,
    origine_code: "MED",
    origine_nom: "Magasin Médine",
    destination_id: 4,
    destination_code: "DM1",
    destination_nom: "Dépôt Médine 1",
    article_id: 12,
    article_code: "RIZ-50",
    article_nom: "Riz brisé 50 kg",
    envoye: "20.000",
    auteur_envoi: "Awa Diarra",
    reference: "BL-17",
  };
}

test("transit : sans période, le serveur n'en met pas et l'écran le dit", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/transit": ok({
      depuis: null,
      jusqua: null,
      total: 1,
      elements: [envoi(1)],
    }),
  });
  afficher("/rapports/transit?site=4&article=12");
  await screen.findByText(/Envois pas encore reçus/);
  expect(parametres(reseau.vers("/api/rapports/transit")[0])).toEqual({
    site: "4",
    article: "12",
    page: "1",
    par_page: "50",
  });
  expect(screen.getByText(/^de toute date, Dépôt Médine 1/)).toBeDefined();
  expect(cellules(lignesDuTableau()[0])).toEqual([
    "ENV-41",
    "26/11/2026 11 h 20",
    "Magasin Médine",
    "Dépôt Médine 1",
    "Riz brisé 50 kgRIZ-50",
    "20",
    "Awa Diarra",
    "BL-17",
  ]);
});

test("transit : rien en route, l'écran le dit", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/transit": ok({
      depuis: null,
      jusqua: null,
      total: 0,
      elements: [],
    }),
  });
  afficher("/rapports/transit");
  expect(
    await screen.findByText("Aucun envoi en transit pour ces filtres."),
  ).toBeDefined();
});

test("écarts : envoyé, reçu et écart tels que le serveur les rend, retour à l'expéditeur dit", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/ecarts": ok({
      depuis: "2026-08-28",
      jusqua: "2026-11-26",
      total: 1,
      elements: [
        {
          ...envoi(1),
          recu: "18.000",
          ecart: "2.000",
          reception_id: 77,
          reception_numero: "REC-77",
          date_reception: "2026-11-27T08:00:00Z",
          site_reception_code: "MED",
          retour_expediteur: true,
          auteur_reception: "Ibrahim Coulibaly",
          motif_reception: "Deux sacs mouillés",
        },
      ],
    }),
  });
  afficher("/rapports/ecarts?depuis=2026-08-28");
  await screen.findByText(/Écarts à la réception/);
  expect(parametres(reseau.vers("/api/rapports/ecarts")[0])).toEqual({
    depuis: "2026-08-28",
    page: "1",
    par_page: "50",
  });
  expect(cellules(lignesDuTableau()[0]).slice(5)).toEqual([
    "20",
    "18",
    "2",
    "27/11/2026 08 h 00retour à l'expéditeur",
    "Ibrahim Coulibaly",
    "Deux sacs mouillés",
  ]);
});

test("écarts : site hors de vos sites (403), le message du serveur", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/ecarts": () =>
      json(403, { detail: "Ce site n'est pas dans vos sites." }),
  });
  afficher("/rapports/ecarts?site=9");
  expect(
    await screen.findByText("Ce site n'est pas dans vos sites."),
  ).toBeDefined();
});

test("écarts : panne du réseau, le message de la panne", async () => {
  simuler({ "/api/sites": ok(SITES), "/api/rapports/ecarts": panne });
  afficher("/rapports/ecarts");
  expect(await screen.findByText(MESSAGE_RESEAU)).toBeDefined();
});

// Journal d'audit

function changement() {
  return {
    id: 501,
    quand: "2026-11-26T10:00:00Z",
    table_suivie: "referentiels_article",
    table_libelle: "articles",
    objet_id: 12,
    action: "modification",
    action_libelle: "Modification",
    auteur_id: 5,
    auteur_nom: "Moussa Keïta",
    avant_lisible: { nom: "Riz 50 kg", archive: false },
    apres_lisible: { nom: "Riz brisé 50 kg", archive: false },
  };
}

function pageAudit(total: number, elements: unknown[]) {
  return { depuis: "2026-08-28", jusqua: "2026-11-26", total, elements };
}

test("audit : sans le droit, l'écran le dit et ne demande rien au serveur", async () => {
  const reseau = simuler({ "/api/rapports/audit": ok(pageAudit(0, [])) });
  afficher("/rapports/audit?table=auth_group", magasin);
  expect(
    await screen.findByText(
      /Vous n'avez pas le droit de lire le journal d'audit/,
    ),
  ).toBeDefined();
  expect(reseau.vers("/api/rapports/audit")).toHaveLength(0);
  expect(screen.queryByRole("button", { name: "Afficher" })).toBeNull();
});

test("audit : filtres envoyés, avant et après lisibles, liens qui filtrent", async () => {
  const reseau = simuler({
    "/api/rapports/audit": ok(pageAudit(9, [changement()])),
  });
  const routeur = afficher(
    "/rapports/audit?table=referentiels_article&objet=12&auteur=5&depuis=2026-11-01",
    AUDITEUR,
  );
  await screen.findByText(/9 changements/);
  expect(parametres(reseau.vers("/api/rapports/audit")[0])).toEqual({
    table: "referentiels_article",
    objet: "12",
    auteur: "5",
    depuis: "2026-11-01",
    page: "1",
    par_page: "50",
  });
  expect(cellules(lignesDuTableau()[0])).toEqual([
    "26/11/2026 10 h 00",
    "articles, n° 12",
    "Modification",
    "Moussa Keïta",
    "nom : Riz 50 kgarchive : non",
    "nom : Riz brisé 50 kgarchive : non",
  ]);

  expect(routeur.state.location.search).toBe(
    "?table=referentiels_article&objet=12&auteur=5&depuis=2026-11-01",
  );
});

test("audit : un clic sur l'auteur ou l'objet garde la période et la table", async () => {
  const reseau = simuler({
    "/api/rapports/audit": ok(pageAudit(1, [changement()])),
  });
  const routeur = afficher(
    "/rapports/audit?depuis=2026-11-01&jusqua=2026-11-26&table=referentiels_article",
    AUDITEUR,
  );
  fireEvent.click(await screen.findByRole("link", { name: "Moussa Keïta" }));
  await waitFor(() =>
    expect(routeur.state.location.search).toBe(
      "?depuis=2026-11-01&jusqua=2026-11-26&table=referentiels_article&auteur=5",
    ),
  );
  await waitFor(() =>
    expect(parametres(reseau.vers("/api/rapports/audit").at(-1))).toEqual({
      table: "referentiels_article",
      auteur: "5",
      depuis: "2026-11-01",
      jusqua: "2026-11-26",
      page: "1",
      par_page: "50",
    }),
  );
  fireEvent.click(screen.getByRole("link", { name: "articles, n° 12" }));
  await waitFor(() =>
    expect(routeur.state.location.search).toBe(
      "?depuis=2026-11-01&jusqua=2026-11-26&table=referentiels_article&auteur=5&objet=12",
    ),
  );
});

test("audit : table inconnue et objet sans table ne partent pas", async () => {
  const reseau = simuler({ "/api/rapports/audit": ok(pageAudit(0, [])) });
  afficher("/rapports/audit?table=constructor&objet=12", AUDITEUR);
  expect(
    await screen.findByText("Aucun changement pour ces filtres."),
  ).toBeDefined();
  expect(parametres(reseau.vers("/api/rapports/audit")[0])).toEqual({
    page: "1",
    par_page: "50",
  });
});

test("audit : choisir une table n'envoie rien avant « Afficher »", async () => {
  const reseau = simuler({ "/api/rapports/audit": ok(pageAudit(0, [])) });
  afficher("/rapports/audit", AUDITEUR);
  await screen.findByText("Aucun changement pour ces filtres.");
  fireEvent.change(screen.getByLabelText("Table"), {
    target: { value: "auth_group" },
  });
  expect(reseau.vers("/api/rapports/audit")).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() =>
    expect(parametres(reseau.vers("/api/rapports/audit").at(-1))).toEqual({
      table: "auth_group",
      page: "1",
      par_page: "50",
    }),
  );
});

test("audit : le serveur refuse (403), son message s'affiche", async () => {
  simuler({
    "/api/rapports/audit": () =>
      json(403, { detail: "Vous n'avez pas le droit de faire ce geste." }),
  });
  afficher("/rapports/audit", AUDITEUR);
  expect(
    await screen.findByText("Vous n'avez pas le droit de faire ce geste."),
  ).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
});

test("audit : panne du réseau, le message de la panne", async () => {
  simuler({ "/api/rapports/audit": panne });
  afficher("/rapports/audit", AUDITEUR);
  expect(await screen.findByText(MESSAGE_RESEAU)).toBeDefined();
});

// Les mêmes cas sur chaque écran

const ECRANS_E10 = [
  {
    chemin: "/rapports/mouvements",
    api: "/api/rapports/mouvements",
    vide: "Aucun mouvement pour ces filtres.",
  },
  {
    chemin: "/rapports/corrections",
    api: "/api/rapports/corrections",
    vide: "Aucune correction pour ces filtres.",
  },
  {
    chemin: "/rapports/ruptures",
    api: "/api/rapports/ruptures",
    vide: "Aucune rupture pour ces filtres.",
  },
  {
    chemin: "/rapports/transit",
    api: "/api/rapports/transit",
    vide: "Aucun envoi en transit pour ces filtres.",
  },
  {
    chemin: "/rapports/ecarts",
    api: "/api/rapports/ecarts",
    vide: "Aucun écart pour ces filtres.",
  },
  {
    chemin: "/rapports/audit",
    api: "/api/rapports/audit",
    vide: "Aucun changement pour ces filtres.",
  },
];

test.each(ECRANS_E10)(
  "$chemin : liste vide, l'écran le dit",
  async ({ chemin, api, vide }) => {
    simuler({ "/api/sites": ok(SITES), [api]: ok(pageAudit(0, [])) });
    afficher(chemin, AUDITEUR);
    expect(await screen.findByText(vide)).toBeDefined();
  },
);

test.each(ECRANS_E10)(
  "$chemin : refus du serveur (403), son message, sans export",
  async ({ chemin, api }) => {
    simuler({
      "/api/sites": ok(SITES),
      [api]: () => json(403, { detail: "Ce site n'est pas dans vos sites." }),
    });
    afficher(`${chemin}?site=9`, AUDITEUR);
    expect(
      await screen.findByText("Ce site n'est pas dans vos sites."),
    ).toBeDefined();
    expect(
      screen.queryByRole("button", { name: "Exporter en Excel" }),
    ).toBeNull();
  },
);

test.each(ECRANS_E10)(
  "$chemin : panne du réseau, le message de la panne",
  async ({ chemin, api, vide }) => {
    simuler({ "/api/sites": ok(SITES), [api]: panne });
    afficher(chemin, AUDITEUR);
    expect(await screen.findByText(MESSAGE_RESEAU)).toBeDefined();
    expect(screen.queryByText(vide)).toBeNull();
  },
);

test.each(ECRANS_E10)(
  "$chemin : l'export reprend les filtres de l'écran, sans pagination",
  async ({ chemin, api }) => {
    const reseau = simuler({
      "/api/sites": ok(SITES),
      [api]: ok(pageAudit(0, [])),
      [`${api}.xlsx`]: () => new Response("PK", { status: 200 }),
    });
    vi.stubGlobal(
      "URL",
      Object.assign(URL, {
        createObjectURL: vi.fn(() => "blob:f"),
        revokeObjectURL: vi.fn(),
      }),
    );
    const clic = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});
    afficher(`${chemin}?depuis=2026-11-01&jusqua=2026-11-26`, AUDITEUR);
    fireEvent.click(
      await screen.findByRole("button", { name: "Exporter en Excel" }),
    );
    await waitFor(() => expect(clic).toHaveBeenCalledOnce());
    const { page, par_page, ...filtres } = parametres(reseau.vers(api)[0]);
    expect([page, par_page]).toEqual(["1", "50"]);
    expect(parametres(reseau.vers(`${api}.xlsx`)[0])).toEqual(filtres);
    expect(filtres).toEqual({ depuis: "2026-11-01", jusqua: "2026-11-26" });
  },
);

test("journal : la page 2 en panne garde les lignes, le compte et « Afficher les suivants »", async () => {
  let appels = 0;
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": () =>
      ++appels === 1 ? json(200, pageJournal(60, [mouvement(1)])) : panne(),
  });
  afficher("/rapports/mouvements");
  fireEvent.click(
    await screen.findByRole("button", { name: "Afficher les suivants" }),
  );
  expect(
    await screen.findByText("La suite du rapport n'a pas pu être lue."),
  ).toBeDefined();
  expect(lignesDuTableau()).toHaveLength(1);
  expect(
    screen.getByRole("button", { name: "Afficher les suivants" }),
  ).toBeDefined();
  expect(screen.getByText("1 mouvement affiché sur 60.")).toBeDefined();
});

test("journal : choisir un article, puis le retirer, laisse le focus sur « Afficher »", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/articles": ok({ total: 1, elements: [RIZ] }),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  afficher("/rapports/mouvements?auteur=5");
  const champ = await screen.findByRole("combobox", { name: "Article" });
  champ.focus();
  fireEvent.change(champ, { target: { value: "riz" } });
  await screen.findByRole("option", { name: /Riz brisé/ });
  fireEvent.keyDown(champ, { key: "Enter" });
  const afficherBouton = screen.getByRole("button", { name: "Afficher" });
  await waitFor(() => expect(document.activeElement).toBe(afficherBouton));

  const tous = screen.getByRole("button", { name: "Tous les articles" });
  tous.focus();
  fireEvent.click(tous);
  expect(document.activeElement).toBe(afficherBouton);

  const toutLeMonde = screen.getByRole("button", { name: "Tout le monde" });
  toutLeMonde.focus();
  fireEvent.click(toutLeMonde);
  expect(document.activeElement).toBe(afficherBouton);
  expect(screen.queryByRole("button", { name: "Tout le monde" })).toBeNull();
});

test("audit : retirer l'objet laisse le focus sur « Afficher » et ne garde que la table", async () => {
  const reseau = simuler({ "/api/rapports/audit": ok(pageAudit(0, [])) });
  afficher("/rapports/audit?table=auth_group&objet=3", AUDITEUR);
  const retirer = await screen.findByRole("button", {
    name: "Tous les objets",
  });
  retirer.focus();
  fireEvent.click(retirer);
  const afficherBouton = screen.getByRole("button", { name: "Afficher" });
  expect(document.activeElement).toBe(afficherBouton);
  fireEvent.click(afficherBouton);
  await waitFor(() =>
    expect(parametres(reseau.vers("/api/rapports/audit").at(-1))).toEqual({
      table: "auth_group",
      page: "1",
      par_page: "50",
    }),
  );
});

// Relecture du 28 : points 3 à 6

test("journal : « Tous les articles » cliqué avant le nom de l'article n'est pas effacé quand il arrive", async () => {
  let repondre: (r: Response) => void = () => {};
  simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": () => new Promise<Response>((r) => (repondre = r)),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  const routeur = afficher("/rapports/mouvements?article=12");
  fireEvent.click(
    await screen.findByRole("button", { name: "Tous les articles" }),
  );
  repondre(json(200, RIZ));
  await new Promise((r) => setTimeout(r, 100));
  expect(screen.queryByText("Riz brisé 50 kg")).toBeNull();
  expect(screen.getByRole("combobox", { name: "Article" })).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() => expect(routeur.state.location.search).toBe("?site=tous"));
});

test("journal : l'article de l'adresse s'affiche sous son nom quand il arrive", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  afficher("/rapports/mouvements?article=12");
  expect(await screen.findByText("Riz brisé 50 kg")).toBeDefined();
});

test("journal : un texte tapé sans choisir d'article bloque « Afficher » et le dit", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles": ok({ total: 0, elements: [] }),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  const routeur = afficher("/rapports/mouvements");
  const champ = await screen.findByRole("combobox", { name: "Article" });
  fireEvent.input(champ, { target: { value: "rix" } });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  const alerte = await screen.findByText(
    "Choisissez un article dans la liste, ou videz le champ.",
  );
  expect(alerte.getAttribute("role")).toBe("alert");
  expect(document.activeElement).toBe(champ);
  expect(routeur.state.location.search).toBe("");
  expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(1);

  fireEvent.input(champ, { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() => expect(routeur.state.location.search).toBe("?site=tous"));
});

test("ruptures : un dépôt passé par l'adresse se montre sous son nom", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/ruptures": ok(pageAudit(0, [])),
  });
  afficher("/rapports/ruptures?site=4");
  await screen.findByText("Aucune rupture pour ces filtres.");
  const choix = screen.getByLabelText("Magasin") as HTMLSelectElement;
  await waitFor(() =>
    expect(choix.selectedOptions[0].textContent).toBe("Dépôt Médine 1"),
  );
  expect(screen.queryByText(/Site n° 4/)).toBeNull();
});

test.each([
  ["/rapports/mouvements", "/api/rapports/mouvements"],
  ["/rapports/transit", "/api/rapports/transit"],
  ["/rapports/audit", "/api/rapports/audit"],
])(
  "%s : « Imprimer » ouvre l'impression du navigateur",
  async (chemin, api) => {
    simuler({ "/api/sites": ok(SITES), [api]: ok(pageAudit(0, [])) });
    const imprimer = vi.fn();
    vi.stubGlobal("print", imprimer);
    afficher(chemin, AUDITEUR);
    fireEvent.click(await screen.findByRole("button", { name: "Imprimer" }));
    expect(imprimer).toHaveBeenCalledOnce();
  },
);

test.each([
  [401, "Votre session a expiré. Reconnectez-vous."],
  [403, "Ce site n'est pas dans vos sites."],
])(
  "journal : un export refusé (%i) dit le message du serveur",
  async (statut, detail) => {
    simuler({
      "/api/sites": ok(SITES),
      "/api/rapports/mouvements": ok(pageJournal(0, [])),
      "/api/rapports/mouvements.xlsx": () => json(statut, { detail }),
    });
    afficher("/rapports/mouvements");
    fireEvent.click(
      await screen.findByRole("button", { name: "Exporter en Excel" }),
    );
    expect((await screen.findByText(/L'export a échoué/)).textContent).toBe(
      `L'export a échoué. ${detail}`,
    );
  },
);

test("journal : changer de filtre après la page 2 repart de la page 1", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": (url) =>
      json(
        200,
        pageJournal(
          60,
          url.searchParams.get("page") === "2"
            ? [mouvement(2)]
            : [mouvement(1)],
        ),
      ),
  });
  afficher("/rapports/mouvements");
  fireEvent.click(
    await screen.findByRole("button", { name: "Afficher les suivants" }),
  );
  await screen.findByText("2 mouvements affichés sur 60.");
  fireEvent.change(screen.getByLabelText("Geste"), {
    target: { value: "entree" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() =>
    expect(parametres(reseau.vers("/api/rapports/mouvements").at(-1))).toEqual({
      nature: "entree",
      page: "1",
      par_page: "50",
    }),
  );
  expect(await screen.findByText("1 mouvement affiché sur 60.")).toBeDefined();
});

test("journal : une date impossible de l'adresse ne part pas", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": ok(pageJournal(0, [])),
  });
  afficher("/rapports/mouvements?depuis=2026-02-30&jusqua=2026-11-26");
  await screen.findByText("Aucun mouvement pour ces filtres.");
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    jusqua: "2026-11-26",
    page: "1",
    par_page: "50",
  });
});
