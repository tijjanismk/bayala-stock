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
import { chef } from "@/coque/essais";
import { ContexteSession, type SiteDuPerimetre } from "@/coque/moi";

// Écran du bilan de période par article (E-31 ; A-25, T890), réseau simulé.
// Le faux serveur fait ce que fait le vrai pour ce qui compte ici : il rend le
// site, la période appliquée (les quatre-vingt-dix derniers jours sans borne),
// les colonnes des natures dans son ordre, et le tri appliqué. Il ne trie ni
// ne calcule : l'écran doit montrer les lignes et les nombres tels quels.

const ENTREPOT: SiteDuPerimetre = {
  id: 4,
  code: "EM1",
  nom: "Entrepôt Médine 1",
  nature: "depot",
  archive: false,
  ecriture: true,
};
const SITES: SiteDuPerimetre[] = [
  {
    id: 3,
    code: "MED",
    nom: "Magasin Médine",
    nature: "magasin",
    archive: false,
    ecriture: true,
  },
  ENTREPOT,
];

const RIZ = {
  id: 12,
  code: "RIZ-50",
  nom: "Riz brisé 50 kg",
  unite: "sac",
  archive: false,
};

// L'ordre et les titres sont ceux du serveur ; « don » n'existe pas dans
// l'application : l'écran ne peut l'afficher que s'il lit `colonnes`.
const COLONNES = [
  { cle: "entree", titre: "Entrées" },
  { cle: "livraison", titre: "Livraisons" },
  { cle: "don", titre: "Dons reçus" },
  { cle: "reception", titre: "Déplacements reçus" },
  { cle: "envoi", titre: "Déplacements envoyés" },
];

const LIGNE_RIZ = {
  article_id: 12,
  article_code: "RIZ-50",
  article_nom: "Riz brisé 50 kg",
  unite: "sac",
  stock_debut: "1284.000",
  natures: {
    entree: "50.000",
    livraison: "-120.500",
    don: "0.000",
    reception: "7.000",
    envoi: "-4.000",
  },
  // Volontairement faux (début + colonnes ne font pas 999) : l'écran ne
  // recalcule rien, il montre ce que le serveur rend.
  stock_fin: "999.000",
};

const LIGNE_SUCRE = {
  article_id: 15,
  article_code: "SUC-25",
  article_nom: "Sucre 25 kg",
  unite: "sac",
  stock_debut: "0.000",
  natures: {
    entree: "30.000",
    livraison: "0.000",
    don: "2.000",
    reception: "0.000",
    envoi: "0.000",
  },
  stock_fin: "32.000",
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

/** Le bilan tel que le serveur d'A-25 le rend ; l'ordre est celui de `lignes`. */
function fauxBilan(
  lignes: unknown[] = [LIGNE_RIZ, LIGNE_SUCRE],
  colonnes = COLONNES,
): Repondeur {
  return (url) => {
    const depuis = url.searchParams.get("depuis");
    const jusqua = url.searchParams.get("jusqua");
    const tri = url.searchParams.get("tri") ?? "article_code";
    const sens = url.searchParams.get("sens") ?? "asc";
    return json(200, {
      site_id: Number(url.searchParams.get("site")),
      // Sans aucune borne, le serveur choisit le début (`rapports/commun.py`).
      depuis: depuis ?? (jusqua ? null : "2026-09-03"),
      jusqua,
      colonnes,
      total: lignes.length,
      tri,
      sens,
      groupe: null,
      sous_totaux: null,
      elements: lignes,
    });
  };
}

function afficher(chemin: string, siteCourant: SiteDuPerimetre | null = null) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] });
  const session = siteCourant
    ? { moi: chef, site: siteCourant, deconnecter: async () => null }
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

const BILAN = "/api/rapports/bilan";

const parametres = (url: URL | undefined) =>
  Object.fromEntries(url?.searchParams ?? []);

const adresse = (routeur: ReturnType<typeof afficher>) =>
  Object.fromEntries(new URLSearchParams(routeur.state.location.search));

function enteteDe(nom: string) {
  return screen.getByRole("columnheader", { name: nom });
}

function cellules(ligne: HTMLElement) {
  return within(ligne)
    .getAllByRole("cell")
    .map((c) => c.textContent);
}

const FINE = String.fromCharCode(0x202f); // séparateur des milliers de `quantiteLisible`

// La liste des rapports et la route

test("la page Rapports propose le bilan de période ; son lien ouvre l'écran", async () => {
  simuler({ "/api/sites": ok(SITES) });
  afficher("/rapports");
  const lien = screen.getByRole("link", {
    name: /Bilan de période par article/,
  });
  expect(lien.getAttribute("href")).toBe("/rapports/bilan");
  expect(lien.textContent).toContain("stock au début");
  fireEvent.click(lien);
  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Bilan de période par article",
    }),
  ).toBeDefined();
});

// Le site, obligatoire

test("sans site dans l'adresse, rien n'est demandé au serveur : l'écran demande le site, sans « Tous mes sites »", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan");
  const site = await screen.findByLabelText("Site");
  await waitFor(() =>
    expect(
      within(site)
        .getAllByRole("option")
        .map((o) => o.textContent),
    ).toEqual(["Choisir un site", "Magasin Médine", "Entrepôt Médine 1"]),
  );
  expect(site).toHaveProperty("value", "");
  expect(
    screen.getByText(/Un bilan porte sur un seul site : choisissez-le/),
  ).toBeDefined();
  expect(reseau.vers(BILAN)).toHaveLength(0);
  expect(screen.queryByRole("table")).toBeNull();
  expect(screen.queryByRole("button", { name: "Imprimer" })).toBeNull();

  // « Afficher » sans site : le refus se lit sous le champ, rien ne part.
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  expect(screen.getByRole("alert").textContent).toBe("Choisissez un site.");
  expect(site.getAttribute("aria-invalid")).toBe("true");
  expect(site.getAttribute("aria-describedby")).toBe(
    screen.getByRole("alert").id,
  );
  expect(reseau.vers(BILAN)).toHaveLength(0);
});

test("le site courant de la session est proposé, et ne part qu'avec « Afficher »", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  const routeur = afficher("/rapports/bilan", ENTREPOT);
  const site = await screen.findByLabelText("Site");
  await waitFor(() => expect(site).toHaveProperty("value", "4"));
  expect(reseau.vers(BILAN)).toHaveLength(0);
  expect(adresse(routeur)).toEqual({});

  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() => expect(reseau.vers(BILAN)).toHaveLength(1));
  expect(parametres(reseau.vers(BILAN)[0])).toEqual({
    site: "4",
    page: "1",
    par_page: "50",
  });
  expect(adresse(routeur)).toEqual({ site: "4" });
});

// Les filtres

test("les filtres de l'adresse partent au serveur et se relisent dans le formulaire : site, période, article", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    [BILAN]: fauxBilan([LIGNE_RIZ]),
  });
  afficher(
    "/rapports/bilan?site=4&article=12&depuis=2026-11-01&jusqua=2026-11-30",
  );

  expect(await screen.findByText(/Bilan de période, 1 article/)).toBeDefined();
  expect(reseau.vers(BILAN)).toHaveLength(1);
  expect(parametres(reseau.vers(BILAN)[0])).toEqual({
    site: "4",
    article: "12",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
    page: "1",
    par_page: "50",
  });
  // Les réglages gardés dans l'adresse reviennent dans les champs.
  await waitFor(() =>
    expect(screen.getByLabelText("Site")).toHaveProperty("value", "4"),
  );
  expect(screen.getByLabelText("Du")).toHaveProperty("value", "2026-11-01");
  expect(screen.getByLabelText("Au")).toHaveProperty("value", "2026-11-30");
  expect(await screen.findByText("RIZ-50", { selector: "span" })).toBeDefined();
  expect(
    screen.getByRole("button", { name: "Tous les articles" }),
  ).toBeDefined();
  // Le sous-titre dit la période et le site que le serveur a appliqués.
  expect(
    screen.getByText(
      "du 01/11/2026 au 30/11/2026, Entrepôt Médine 1, Riz brisé 50 kg",
    ),
  ).toBeDefined();
});

test("« Afficher » envoie les filtres choisis, les met dans l'adresse et garde le tri", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    [BILAN]: fauxBilan(),
  });
  const routeur = afficher(
    "/rapports/bilan?site=3&article=12&tri=stock_fin&sens=desc",
  );
  await screen.findByText(/Bilan de période, 2 articles/);

  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "4" } });
  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2026-11-01" },
  });
  fireEvent.change(screen.getByLabelText("Au"), {
    target: { value: "2026-11-30" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Tous les articles" }));
  // Rien ne part avant « Afficher ».
  expect(reseau.vers(BILAN)).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  await waitFor(() => expect(reseau.vers(BILAN)).toHaveLength(2));
  expect(parametres(reseau.vers(BILAN)[1])).toEqual({
    site: "4",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
    tri: "stock_fin",
    sens: "desc",
    page: "1",
    par_page: "50",
  });
  expect(adresse(routeur)).toEqual({
    site: "4",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
    tri: "stock_fin",
    sens: "desc",
  });
});

test("un site, un article ou un jour mal écrits dans l'adresse ne partent pas", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=tous&article=x&depuis=2026-02-30");
  await screen.findByText(/Un bilan porte sur un seul site/);
  expect(reseau.vers(BILAN)).toHaveLength(0);

  cleanup();
  afficher("/rapports/bilan?site=3&article=x&depuis=2026-02-30&jusqua=hier");
  await screen.findByText(/Bilan de période, 2 articles/);
  expect(parametres(reseau.vers(BILAN)[0])).toEqual({
    site: "3",
    page: "1",
    par_page: "50",
  });
});

// La table

test("les colonnes sont celles du serveur, dans son ordre et sous ses titres ; les nombres sont ceux qu'il rend, sans calcul", async () => {
  simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=3");
  await screen.findByText(/Bilan de période, 2 articles/);

  expect(screen.getAllByRole("columnheader").map((e) => e.textContent)).toEqual(
    [
      "Article",
      "Nom de l'article",
      "Unité",
      "Stock au début",
      "Entrées",
      "Livraisons",
      "Dons reçus",
      "Déplacements reçus",
      "Déplacements envoyés",
      "Stock à la fin",
    ],
  );
  // Une ligne par article, dans l'ordre rendu ; aucune ligne de total.
  const lignes = screen.getAllByRole("row").slice(1);
  expect(lignes).toHaveLength(2);
  expect(cellules(lignes[0])).toEqual([
    "RIZ-50",
    "Riz brisé 50 kg, journal des mouvements",
    "sac",
    `1${FINE}284`,
    "entre 50",
    "sort 120,5",
    "0",
    "entre 7",
    "sort 4",
    // Le stock à la fin du serveur, même quand il ne « tombe pas juste ».
    "999",
  ]);
  expect(cellules(lignes[1])).toEqual([
    "SUC-25",
    "Sucre 25 kg, journal des mouvements",
    "sac",
    "0",
    "entre 30",
    "0",
    "entre 2",
    "0",
    "0",
    "32",
  ]);
  expect(
    within(screen.getByRole("main")).queryByText(/total|différence|écart/i),
  ).toBeNull();
  // Le sous-titre : la période que le serveur a choisie, et le site.
  expect(
    screen.getByText("depuis le 03/09/2026, Magasin Médine"),
  ).toBeDefined();
});

test("un autre ordre et d'autres natures rendus par le serveur changent la table, sans rien changer à l'écran", async () => {
  simuler({
    "/api/sites": ok(SITES),
    [BILAN]: fauxBilan(
      [
        {
          ...LIGNE_SUCRE,
          natures: { inventaire: "-1.500", stock_initial: "40.000" },
        },
      ],
      [
        { cle: "inventaire", titre: "Inventaires" },
        { cle: "stock_initial", titre: "Stock initial" },
      ],
    ),
  });
  afficher("/rapports/bilan?site=3");
  await screen.findByText(/Bilan de période, 1 article/);
  expect(
    screen
      .getAllByRole("columnheader")
      .slice(3)
      .map((e) => e.textContent),
  ).toEqual([
    "Stock au début",
    "Inventaires",
    "Stock initial",
    "Stock à la fin",
  ]);
  expect(cellules(screen.getAllByRole("row")[1]).slice(3)).toEqual([
    "0",
    "sort 1,5",
    "entre 40",
    "32",
  ]);
});

test("320 px : la table vit dans un cadre qui défile seul, nommé et atteint au clavier ; les nombres ne se coupent pas", async () => {
  simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=3");
  const cadre = await screen.findByRole("region", {
    name: /Bilan de période, 2 articles/,
  });
  // Le défilement horizontal est celui du cadre, pas de la page (1.4.10).
  expect(cadre.className).toContain("overflow-x-auto");
  expect(cadre.tabIndex).toBe(0);
  expect(within(cadre).getByRole("table")).toBeDefined();
  const ligne = within(cadre).getAllByRole("row")[1];
  for (const cellule of within(ligne).getAllByRole("cell").slice(3))
    expect(cellule.className).toContain("whitespace-nowrap");
});

// Le tri

test("le serveur dit l'ordre : aria-sort sur sa colonne par défaut, et la légende le dit en mots", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=3");
  expect((await screen.findByText(/Bilan de période, 2/)).textContent).toBe(
    "Bilan de période, 2 articles ; tri : Article, de A à Z",
  );
  // Rien n'est demandé de plus que le site : le serveur choisit l'ordre.
  expect(parametres(reseau.vers(BILAN)[0])).toEqual({
    site: "3",
    page: "1",
    par_page: "50",
  });
  expect(enteteDe("Article").getAttribute("aria-sort")).toBe("ascending");
  expect(
    screen
      .getAllByRole("columnheader")
      .filter((e) => e.hasAttribute("aria-sort")),
  ).toHaveLength(1);
});

test("un clic sur l'en-tête d'une nature la trie : tri et sens partent au serveur et dans l'adresse, aria-sort suit la réponse, le focus reste", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  const routeur = afficher("/rapports/bilan?site=3&depuis=2026-11-01");
  const bouton = await screen.findByRole("button", { name: "Livraisons" });
  // Un vrai bouton, atteint à la touche Tab.
  expect(bouton.tagName).toBe("BUTTON");
  expect(bouton.getAttribute("type")).toBe("button");
  expect(bouton.tabIndex).toBe(0);
  bouton.focus();
  fireEvent.click(bouton);

  await waitFor(() => expect(reseau.vers(BILAN)).toHaveLength(2));
  expect(parametres(reseau.vers(BILAN)[1])).toEqual({
    site: "3",
    depuis: "2026-11-01",
    tri: "livraison",
    sens: "asc",
    page: "1",
    par_page: "50",
  });
  expect(adresse(routeur)).toEqual({
    site: "3",
    depuis: "2026-11-01",
    tri: "livraison",
    sens: "asc",
  });
  await waitFor(() =>
    expect(enteteDe("Livraisons").getAttribute("aria-sort")).toBe("ascending"),
  );
  expect(enteteDe("Article").hasAttribute("aria-sort")).toBe(false);
  expect(
    screen.getByText(/tri : Livraisons, du plus petit au plus grand/),
  ).toBeDefined();
  expect(screen.getByRole("button", { name: "Livraisons" })).toBe(bouton);
  expect(document.activeElement).toBe(bouton);

  // Un second clic sur la colonne appliquée l'inverse.
  fireEvent.click(bouton);
  await waitFor(() => expect(reseau.vers(BILAN)).toHaveLength(3));
  expect(parametres(reseau.vers(BILAN)[2])).toMatchObject({
    tri: "livraison",
    sens: "desc",
  });
  await waitFor(() =>
    expect(enteteDe("Livraisons").getAttribute("aria-sort")).toBe("descending"),
  );
});

test("chaque en-tête est triable : les cinq colonnes fixes et chaque nature rendue", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=3");
  await screen.findByText(/Bilan de période, 2 articles/);
  const attendus = [
    ["Article", "article_code"],
    ["Nom de l'article", "article_nom"],
    ["Unité", "unite"],
    ["Stock au début", "stock_debut"],
    ["Entrées", "entree"],
    ["Dons reçus", "don"],
    ["Déplacements envoyés", "envoi"],
    ["Stock à la fin", "stock_fin"],
  ];
  for (const [titre, cle] of attendus) {
    const avant = reseau.vers(BILAN).length;
    fireEvent.click(screen.getByRole("button", { name: titre }));
    await waitFor(() => expect(reseau.vers(BILAN)).toHaveLength(avant + 1));
    expect(parametres(reseau.vers(BILAN)[avant]).tri).toBe(cle);
    await waitFor(() =>
      expect(enteteDe(titre).hasAttribute("aria-sort")).toBe(true),
    );
  }
});

test("un tri de l'adresse sur une nature part dès que le serveur a rendu sa colonne ; une valeur inconnue ne part jamais", async () => {
  const reseau = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  const routeur = afficher("/rapports/bilan?site=3&tri=livraison&sens=desc");
  await waitFor(() => expect(reseau.vers(BILAN)).toHaveLength(2));
  // La première lecture ne connaît pas encore les natures : pas de `tri`.
  expect(parametres(reseau.vers(BILAN)[0]).tri).toBeUndefined();
  expect(parametres(reseau.vers(BILAN)[1])).toEqual({
    site: "3",
    tri: "livraison",
    sens: "desc",
    page: "1",
    par_page: "50",
  });
  await waitFor(() =>
    expect(enteteDe("Livraisons").getAttribute("aria-sort")).toBe("descending"),
  );
  expect(adresse(routeur)).toEqual({
    site: "3",
    tri: "livraison",
    sens: "desc",
  });

  cleanup();
  const autre = simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=3&tri=poison&sens=up&groupe=toString");
  await screen.findByText(/2 articles ; tri : Article, de A à Z/);
  await waitFor(() =>
    expect(screen.getByText("2 articles affichés sur 2.")).toBeDefined(),
  );
  expect(autre.vers(BILAN)).toHaveLength(1);
  expect(parametres(autre.vers(BILAN)[0])).toEqual({
    site: "3",
    page: "1",
    par_page: "50",
  });
});

// Impression et export

test("l'export Excel demande le fichier avec les mêmes réglages que l'écran : site, article, période, tri et sens", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    [BILAN]: fauxBilan([LIGNE_RIZ]),
    [`${BILAN}.xlsx`]: () => new Response("PK", { status: 200 }),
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
  afficher(
    "/rapports/bilan?site=4&article=12&depuis=2026-11-01&jusqua=2026-11-30&tri=stock_fin&sens=desc",
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  await waitFor(() => expect(clic).toHaveBeenCalledOnce());
  const reglages = {
    site: "4",
    article: "12",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
    tri: "stock_fin",
    sens: "desc",
  };
  expect(parametres(reseau.vers(`${BILAN}.xlsx`)[0])).toEqual(reglages);
  // L'écran, lui, a demandé les mêmes réglages, paginés.
  expect(parametres(reseau.vers(BILAN)[0])).toEqual({
    ...reglages,
    page: "1",
    par_page: "50",
  });
});

test("le bilan propose les deux formats PDF et conserve ses styles d'impression", async () => {
  simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=3");
  const bouton = await screen.findByRole("button", { name: "Imprimer" });
  fireEvent.click(bouton);
  const choix = within(screen.getByRole("dialog", { name: "Imprimer" }));
  expect(choix.getByRole("button", { name: "A4" })).toBeTruthy();
  expect(choix.getByRole("button", { name: "A5" })).toBeTruthy();
  fireEvent.click(choix.getByRole("button", { name: "Fermer" }));
  expect(bouton.parentElement!.className).toContain("pas-a-l-impression");
  expect(
    screen.getByRole("button", { name: "Afficher" }).closest("form")!.className,
  ).toContain("pas-a-l-impression");
  expect(
    screen.getByRole("button", { name: "Exporter en Excel" }).parentElement!
      .className,
  ).toContain("pas-a-l-impression");
  expect(
    screen.getByText(/Le nom d'un article ouvre son journal/).className,
  ).toContain("pas-a-l-impression");
  // La table, elle, s'imprime avec les réglages de l'écran : c'est la même.
  const table = screen.getByRole("table");
  expect(table.closest(".pas-a-l-impression")).toBeNull();
  expect(table.closest(".impression-bilan")).not.toBeNull();
  const enLargeur = () =>
    [...document.querySelectorAll("style")].some((feuille) =>
      /@media print\s*\{\s*@page\s*\{[^}]*landscape/.test(
        feuille.textContent ?? "",
      ),
    );
  expect(enLargeur()).toBe(true);
  // La règle ne déborde pas sur les autres écrans : elle part avec celui-ci.
  cleanup();
  expect(enLargeur()).toBe(false);
});

// Le lien vers le journal

test("chaque article mène à son journal filtré : même site, même article, même période", async () => {
  simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher(
    "/rapports/bilan?site=4&depuis=2026-11-01&jusqua=2026-11-30&tri=stock_fin&sens=desc",
  );
  const riz = await screen.findByRole("link", { name: /Riz brisé 50 kg/ });
  expect(riz.getAttribute("href")).toBe(
    "/rapports/mouvements?site=4&article=12&depuis=2026-11-01&jusqua=2026-11-30",
  );
  expect(
    screen.getByRole("link", { name: /Sucre 25 kg/ }).getAttribute("href"),
  ).toBe(
    "/rapports/mouvements?site=4&article=15&depuis=2026-11-01&jusqua=2026-11-30",
  );
  // Le nom du lien dit où il mène.
  expect(riz.textContent).toBe("Riz brisé 50 kg, journal des mouvements");
});

test("sans période dans l'adresse, le lien porte celle que le serveur a appliquée", async () => {
  simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=3");
  const riz = await screen.findByRole("link", { name: /Riz brisé 50 kg/ });
  expect(riz.getAttribute("href")).toBe(
    "/rapports/mouvements?site=3&article=12&depuis=2026-09-03",
  );

  cleanup();
  afficher("/rapports/bilan?site=3&jusqua=2026-11-30");
  expect(
    (await screen.findByRole("link", { name: /Riz brisé 50 kg/ })).getAttribute(
      "href",
    ),
  ).toBe("/rapports/mouvements?site=3&article=12&jusqua=2026-11-30");
});

test("le lien ouvre le journal des mouvements, qui demande ce site, cet article et cette période", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/articles/12": ok(RIZ),
    [BILAN]: fauxBilan(),
    "/api/rapports/mouvements": (url) =>
      json(200, {
        depuis: url.searchParams.get("depuis"),
        jusqua: url.searchParams.get("jusqua"),
        total: 0,
        tri: "date_reelle",
        sens: "desc",
        groupe: null,
        sous_totaux: null,
        elements: [],
      }),
  });
  const routeur = afficher(
    "/rapports/bilan?site=4&depuis=2026-11-01&jusqua=2026-11-30",
  );
  fireEvent.click(await screen.findByRole("link", { name: /Riz brisé 50 kg/ }));

  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Journal des mouvements",
    }),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/rapports/mouvements");
  await waitFor(() =>
    expect(reseau.vers("/api/rapports/mouvements")).not.toHaveLength(0),
  );
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toMatchObject({
    site: "4",
    article: "12",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
  });
});

// Les mots, les signes, les refus

test("l'écran dit « entrepôt » et « déplacement », jamais « dépôt » ni « transfert » ; aucun signe dessiné ni emoji dans la table et les messages", async () => {
  simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan() });
  afficher("/rapports/bilan?site=4");
  await screen.findByText(/Bilan de période, 2 articles/);
  const ecran = screen.getByRole("main");
  const texte = ecran.textContent ?? "";
  expect(texte).toContain("Entrepôt Médine 1");
  expect(texte).toContain("Déplacements reçus");
  expect(texte).not.toMatch(/d[ée]p[oô]t/i);
  expect(texte).not.toMatch(/transfert/i);
  expect(texte).not.toMatch(/\p{Extended_Pictographic}/u);
  expect(
    ecran.querySelector(
      "tbody svg, tbody img, form svg, [role=status] svg, [role=alert] svg",
    ),
  ).toBeNull();
});

test("le refus du serveur (site hors lecture) se lit en mots ; ni table, ni export, ni compte", async () => {
  simuler({
    "/api/sites": ok(SITES),
    [BILAN]: () => json(403, { detail: "Vous n'avez pas accès à ce site." }),
  });
  afficher("/rapports/bilan?site=99");
  const refus = await screen.findByRole("alert");
  expect(refus.textContent).toContain("Le rapport n'a pas pu être lu.");
  expect(refus.textContent).toContain("Vous n'avez pas accès à ce site.");
  expect(refus.querySelector("svg")).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
  expect(
    screen.queryByRole("button", { name: "Exporter en Excel" }),
  ).toBeNull();
  // Le site demandé reste dit dans la liste, sous son numéro.
  expect(screen.getByLabelText("Site")).toHaveProperty("value", "99");
  expect(screen.getByRole("option", { name: "Site n° 99" })).toBeDefined();
});

test("aucun article : l'écran le dit, sans table", async () => {
  simuler({ "/api/sites": ok(SITES), [BILAN]: fauxBilan([]) });
  afficher("/rapports/bilan?site=3");
  expect(
    await screen.findByText(
      "Aucun article n'a de stock ni de mouvement pour ces filtres.",
    ),
  ).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});
