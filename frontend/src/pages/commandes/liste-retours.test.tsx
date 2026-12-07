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
import { menuPermis } from "@/coque/menu";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";

// Liste des retours (E-34 ; A-29), réseau simulé. Le faux serveur rend ce que
// rend le vrai (`backend/rapports/api_retours.py`, `LigneRetourRapport`,
// `PageRapportRetours`) ; il ne filtre, ne trie ni ne calcule : l'écran doit
// envoyer chaque filtre et chaque tri, et montrer chaque valeur telle qu'elle
// arrive.

const API = "/api/rapports/retours";

const MAGASIN = {
  id: 3,
  code: "MED",
  nom: "Magasin Médine",
  nature: "magasin" as const,
  archive: false,
  ecriture: true,
};
const ENTREPOT = {
  id: 4,
  code: "EM1",
  nom: "Entrepôt Médine 1",
  nature: "depot" as const,
  archive: false,
  ecriture: true,
  magasin: 3,
};
const SITES = [MAGASIN, ENTREPOT];

const SIDIBE = {
  id: 7,
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: false,
};

const RIZ = {
  id: 12,
  code: "RIZ-50",
  nom: "Riz brisé 50 kg",
  unite: "sac",
  archive: false,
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

const AUTEURS = "/api/rapports/mouvements/auteurs";
const AWA = { id: 5, identifiant: "awa" };
/** Ce que l'écran lit à chaque affichage : les sites, et les auteurs du filtre. */
const COMMUN: Record<string, Repondeur> = {
  "/api/sites": ok(SITES),
  [AUTEURS]: ok({
    total: 2,
    elements: [AWA, { id: 6, identifiant: "moussa" }],
  }),
};

/** Un retour tel que le serveur d'A-29 le rend : trois sacs rendus par le client. */
function ligne(i: number, surcharge: Record<string, unknown> = {}) {
  return {
    operation_id: 900 + i,
    numero: `RET-${900 + i}`,
    date_reelle: "2026-12-01T09:50:00Z",
    date_saisie: "2026-12-01T09:52:00Z",
    client_id: 7,
    client_nom: "Boutique Sidibé",
    client_quartier: "Niaréla",
    commande_id: 42,
    commande_numero: "CMD-42",
    livraison_id: 90,
    livraison_numero: "LIV-90",
    site_id: 4,
    site_code: "EM1",
    site_nom: "Entrepôt Médine 1",
    articles: 2,
    quantite: "3.500",
    cause: "client",
    cause_libelle: "rendu par le client",
    motif: "Sacs percés",
    auteur: "awa",
    document_etat: null,
    remplacant_operation_id: null,
    remplacant_numero: null,
    remplace_operation_id: null,
    remplace_numero: null,
    ...surcharge,
  };
}

/** Une page telle que le serveur la rend : sans période demandée, ses 90 derniers jours. */
function page(elements: unknown[], surcharge: Record<string, unknown> = {}) {
  return {
    total: elements.length,
    tri: "date_reelle",
    sens: "desc",
    groupe: null,
    sous_totaux: null,
    depuis: "2026-09-04",
    jusqua: null,
    elements,
    ...surcharge,
  };
}

/** Le faux serveur des retours : il rend `elements` et redit le tri demandé, comme le vrai. */
function reseauDesRetours(
  elements: unknown[] = [ligne(1)],
  autres: Record<string, Repondeur> = {},
) {
  return simuler({
    ...COMMUN,
    [API]: (url) =>
      json(
        200,
        page(elements, {
          tri: url.searchParams.get("tri") ?? "date_reelle",
          sens: url.searchParams.get("sens") ?? "desc",
          depuis: url.searchParams.get("depuis") ?? "2026-09-04",
          jusqua: url.searchParams.get("jusqua"),
        }),
      ),
    ...autres,
  });
}

/** Affiche l'adresse ; `droits` absent : pas de session (tests des écrans, T265). */
function afficher(chemin: string, droits?: string[]) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] });
  const session: SessionOuverte | null = droits
    ? {
        moi: {
          identifiant: "awa",
          nom: "Awa",
          droits,
          sites: [MAGASIN],
          superutilisateur: false,
          administration: false,
        },
        site: MAGASIN,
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

afterEach(() => {
  cleanup();
  window.localStorage.removeItem("bayala.colonnes.retours.awa");
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const parametres = (url: URL | undefined) =>
  Object.fromEntries(url?.searchParams ?? []);

const adresse = (routeur: ReturnType<typeof afficher>) =>
  Object.fromEntries(new URLSearchParams(routeur.state.location.search));

const table = () => screen.getByRole("table");
const entetes = () =>
  within(table())
    .getAllByRole("columnheader")
    .map((entete) => entete.textContent);
/** Les cases d'un retour, dans l'ordre des colonnes. */
const cases = (numero: string) =>
  within(table())
    .getAllByRole("row")
    .map((rang) => within(rang).queryAllByRole("cell"))
    .find((rang) => rang[1]?.textContent === numero)!;

const COLONNES = [
  ["date_reelle", "Date"],
  ["numero", "Numéro"],
  ["client_nom", "Client"],
  ["commande_numero", "Commande"],
  ["livraison_numero", "Livraison"],
  ["site_nom", "Site"],
  ["articles", "Articles"],
  ["quantite", "Quantité rendue"],
  ["cause_libelle", "Cause"],
  ["motif", "Motif"],
  ["auteur", "Par"],
  ["document_etat", "État"],
] as const;

// La liste : colonnes, valeurs du serveur, période qu'il a appliquée.

test("/retours montre la liste : chaque colonne telle que le serveur la rend, et la période qu'il a appliquée", async () => {
  const reseau = reseauDesRetours();
  afficher("/retours");
  await screen.findByText("1 retour affiché sur 1.");

  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Retours");
  // Sans période dans l'adresse, l'écran n'en envoie pas : le serveur choisit.
  expect(parametres(reseau.vers(API)[0])).toEqual({
    page: "1",
    par_page: "50",
  });
  // La période affichée est celle de la réponse, sans calcul.
  expect(
    screen.getByText("depuis le 04/09/2026, tous mes sites"),
  ).toBeDefined();
  expect(screen.getByLabelText("Du")).toHaveProperty("value", "");
  expect(screen.getByLabelText("Au")).toHaveProperty("value", "");

  expect(entetes()).toEqual(COLONNES.map(([, libelle]) => libelle));
  expect(cases("RET-901").map((c) => c.textContent)).toEqual([
    "01/12/2026 09 h 50",
    "RET-901",
    "Boutique SidibéNiaréla",
    "CommandeCMD-42",
    "LivraisonLIV-90",
    "SiteEntrepôt Médine 1",
    "Articles2",
    "Quantité rendue3,5",
    "Causerendu par le client",
    "MotifSacs percés",
    "Parawa",
    "État",
  ]);
  // La légende dit le compte et l'ordre que le serveur a appliqué.
  expect(
    screen.getByRole("region", {
      name: "Retours, 1 retour ; tri : Date, du plus récent au plus ancien",
    }),
  ).toBeDefined();
  expect(
    screen
      .getByRole("columnheader", { name: "Date" })
      .getAttribute("aria-sort"),
  ).toBe("descending");
});

test("les paramètres masquent l'en-tête et la valeur d'une colonne, puis les réaffichent", async () => {
  reseauDesRetours();
  const routeur = afficher("/parametres/colonnes", []);
  const choix = await screen.findByRole("group", { name: "Retours" });
  expect(screen.queryByRole("group", { name: "À livrer" })).toBeNull();
  fireEvent.click(within(choix).getByRole("checkbox", { name: "Motif" }));

  await routeur.navigate("/retours");
  await screen.findByText("1 retour affiché sur 1.");
  expect(entetes()).not.toContain("Motif");
  expect(screen.queryByText("Sacs percés")).toBeNull();
  expect(screen.getByRole("link", { name: "RET-901" })).toBeTruthy();

  await routeur.navigate("/parametres/colonnes");
  expect(
    await screen.findByRole("checkbox", { name: "Motif", checked: false }),
  ).toBeTruthy();
  fireEvent.click(
    within(screen.getByRole("group", { name: "Retours" })).getByRole("button", {
      name: "Réafficher toutes les colonnes",
    }),
  );

  await routeur.navigate("/retours");
  expect(
    await screen.findByRole("columnheader", { name: "Motif" }),
  ).toBeTruthy();
  expect(screen.getByText("Sacs percés")).toBeTruthy();
});

test("une ligne ouvre la fiche du retour, et le numéro de la commande ouvre la commande", async () => {
  reseauDesRetours();
  const routeur = afficher("/retours");
  await screen.findByText("1 retour affiché sur 1.");

  expect(
    screen.getByRole("link", { name: "CMD-42" }).getAttribute("href"),
  ).toBe("/commandes/42");
  fireEvent.click(screen.getByRole("link", { name: "RET-901" }));
  expect(routeur.state.location.pathname).toBe("/operations/901");
});

test("aucun retour : l'écran le dit, sans tableau", async () => {
  reseauDesRetours([]);
  afficher("/retours");
  await screen.findByText("Aucun retour pour ces filtres.");
  expect(screen.queryByRole("table")).toBeNull();
});

// Le tri : chaque colonne, envoyée au serveur et gardée dans l'adresse.

test.each(COLONNES)(
  "trier par %s : « %s » envoie tri et sens au serveur et les garde dans l'adresse",
  async (colonne, libelle) => {
    const reseau = reseauDesRetours();
    const routeur = afficher("/retours?cause=client");
    await screen.findByText("1 retour affiché sur 1.");
    const bouton = () => within(table()).getByRole("button", { name: libelle });

    // Le serveur dit trier par date, du plus récent : la date repart du plus
    // ancien, une autre colonne commence par le croissant.
    fireEvent.click(bouton());
    await waitFor(() =>
      expect(parametres(reseau.vers(API).at(-1))).toEqual({
        cause: "client",
        tri: colonne,
        sens: "asc",
        page: "1",
        par_page: "50",
      }),
    );
    expect(adresse(routeur)).toEqual({
      cause: "client",
      tri: colonne,
      sens: "asc",
    });
    await waitFor(() =>
      expect(
        screen
          .getByRole("columnheader", { name: libelle })
          .getAttribute("aria-sort"),
      ).toBe("ascending"),
    );

    // Un second clic renverse l'ordre que le serveur vient de dire.
    fireEvent.click(bouton());
    await waitFor(() =>
      expect(parametres(reseau.vers(API).at(-1))).toMatchObject({
        tri: colonne,
        sens: "desc",
      }),
    );
    expect(adresse(routeur)).toMatchObject({ tri: colonne, sens: "desc" });
  },
);

// Les filtres : chacun part dans la requête et reste dans l'adresse.

test("filtres : ceux de l'adresse partent au serveur et se relisent dans le formulaire", async () => {
  const reseau = reseauDesRetours([ligne(1)], {
    "/api/clients/7": ok(SIDIBE),
    "/api/articles/12": ok(RIZ),
  });
  afficher(
    "/retours?client=7&site=4&magasin=3&depuis=2026-11-01&jusqua=2026-11-30&article=12&commande=CMD-4&cause=erreur_saisie&auteur=5&tri=client_nom&sens=asc",
  );
  await screen.findByText("1 retour affiché sur 1.");

  expect(parametres(reseau.vers(API)[0])).toEqual({
    client: "7",
    site: "4",
    magasin: "3",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
    article: "12",
    commande: "CMD-4",
    cause: "erreur_saisie",
    auteur: "5",
    tri: "client_nom",
    sens: "asc",
    page: "1",
    par_page: "50",
  });
  // Le formulaire dit ce que l'écran a demandé.
  expect(
    (screen.getByLabelText("Site") as HTMLSelectElement).selectedOptions[0]
      .textContent,
  ).toBe("Entrepôt Médine 1");
  expect(
    (screen.getByLabelText("Magasin et ses entrepôts") as HTMLSelectElement)
      .selectedOptions[0].textContent,
  ).toBe("Magasin Médine");
  expect(screen.getByLabelText("Du")).toHaveProperty("value", "2026-11-01");
  expect(screen.getByLabelText("Au")).toHaveProperty("value", "2026-11-30");
  expect(screen.getByLabelText("Numéro de commande")).toHaveProperty(
    "value",
    "CMD-4",
  );
  expect(
    (screen.getByLabelText("Cause") as HTMLSelectElement).selectedOptions[0]
      .textContent,
  ).toBe("Reprise pour erreur de saisie");
  await waitFor(() =>
    expect(
      (screen.getByLabelText("Auteur") as HTMLSelectElement).selectedOptions[0]
        .textContent,
    ).toBe("awa"),
  );
  await screen.findByRole("button", { name: "Changer de client" });
  await screen.findByRole("button", { name: "Tous les articles" });
  // Le sous-titre aussi, en mots, avec la période que le serveur rend.
  await waitFor(() =>
    expect(
      screen.getByText(
        "du 01/11/2026 au 30/11/2026, Entrepôt Médine 1, Magasin Médine et ses entrepôts, Boutique Sidibé, Riz brisé 50 kg, commande CMD-4, reprise pour erreur de saisie, par awa",
      ),
    ).toBeDefined(),
  );
});

test("filtres : chaque choix du formulaire part au serveur avec « Afficher » et reste dans l'adresse", async () => {
  const reseau = reseauDesRetours([ligne(1)], {
    "/api/clients": ok({ total: 1, elements: [SIDIBE] }),
    "/api/clients/7": ok(SIDIBE),
    "/api/articles": ok({ total: 1, elements: [RIZ] }),
    "/api/articles/12": ok(RIZ),
  });
  const routeur = afficher("/retours?tri=quantite&sens=desc");
  await screen.findByText("1 retour affiché sur 1.");

  fireEvent.change(screen.getByRole("combobox", { name: "Client" }), {
    target: { value: "Sidi" },
  });
  fireEvent.click(
    await screen.findByRole("option", { name: /Boutique Sidibé/ }),
  );
  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "4" } });
  fireEvent.change(screen.getByLabelText("Magasin et ses entrepôts"), {
    target: { value: "3" },
  });
  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2026-11-01" },
  });
  fireEvent.change(screen.getByLabelText("Au"), {
    target: { value: "2026-11-30" },
  });
  fireEvent.change(screen.getByRole("combobox", { name: "Article" }), {
    target: { value: "riz" },
  });
  fireEvent.click(await screen.findByRole("option", { name: /Riz brisé/ }));
  fireEvent.change(screen.getByLabelText("Numéro de commande"), {
    target: { value: " CMD-4 " },
  });
  fireEvent.change(screen.getByLabelText("Cause"), {
    target: { value: "client" },
  });
  await screen.findByRole("option", { name: "awa" });
  fireEvent.change(screen.getByLabelText("Auteur"), {
    target: { value: "5" },
  });
  // Rien ne part avant « Afficher ».
  expect(reseau.vers(API)).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  const filtres = {
    client: "7",
    site: "4",
    magasin: "3",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
    article: "12",
    commande: "CMD-4",
    cause: "client",
    auteur: "5",
    // Le tri de l'adresse reste (T744).
    tri: "quantite",
    sens: "desc",
  };
  await waitFor(() =>
    expect(parametres(reseau.vers(API).at(-1))).toEqual({
      ...filtres,
      page: "1",
      par_page: "50",
    }),
  );
  expect(adresse(routeur)).toEqual(filtres);
});

test("« Effacer les filtres » retire tous les filtres de la requête et de l'adresse, et vide le formulaire", async () => {
  const reseau = reseauDesRetours([ligne(1)], {
    "/api/clients/7": ok(SIDIBE),
    "/api/articles/12": ok(RIZ),
  });
  const routeur = afficher(
    "/retours?client=7&site=4&magasin=3&depuis=2026-11-01&jusqua=2026-11-30&article=12&commande=CMD-4&cause=client&auteur=5",
  );
  await screen.findByRole("button", { name: "Changer de client" });
  // Un texte tapé sans « Afficher » s'efface lui aussi.
  fireEvent.change(screen.getByLabelText("Numéro de commande"), {
    target: { value: "CMD-99" },
  });

  fireEvent.click(screen.getByRole("button", { name: "Effacer les filtres" }));

  await waitFor(() =>
    expect(parametres(reseau.vers(API).at(-1))).toEqual({
      page: "1",
      par_page: "50",
    }),
  );
  expect(adresse(routeur)).toEqual({});
  expect(screen.getByRole("combobox", { name: "Client" })).toBeDefined();
  expect(screen.getByRole("combobox", { name: "Article" })).toBeDefined();
  expect(screen.getByLabelText("Site")).toHaveProperty("value", "tous");
  expect(screen.getByLabelText("Magasin et ses entrepôts")).toHaveProperty(
    "value",
    "",
  );
  expect(screen.getByLabelText("Du")).toHaveProperty("value", "");
  expect(screen.getByLabelText("Au")).toHaveProperty("value", "");
  expect(screen.getByLabelText("Numéro de commande")).toHaveProperty(
    "value",
    "",
  );
  expect(screen.getByLabelText("Cause")).toHaveProperty("value", "");
  expect(screen.getByLabelText("Auteur")).toHaveProperty("value", "");
});

test("« Effacer les filtres » garde le tri de l'adresse et vide le texte tapé dans une recherche", async () => {
  const reseau = reseauDesRetours([ligne(1)], {
    "/api/clients": ok({ total: 1, elements: [SIDIBE] }),
  });
  const routeur = afficher("/retours?cause=client&tri=quantite&sens=desc");
  await screen.findByText("1 retour affiché sur 1.");
  // Un nom tapé sans choisir de client : il reste dans le champ de recherche.
  fireEvent.change(screen.getByRole("combobox", { name: "Client" }), {
    target: { value: "Sidi" },
  });
  await screen.findByRole("option", { name: /Boutique Sidibé/ });

  fireEvent.click(screen.getByRole("button", { name: "Effacer les filtres" }));

  await waitFor(() =>
    expect(parametres(reseau.vers(API).at(-1))).toEqual({
      tri: "quantite",
      sens: "desc",
      page: "1",
      par_page: "50",
    }),
  );
  expect(adresse(routeur)).toEqual({ tri: "quantite", sens: "desc" });
  expect(screen.getByRole("combobox", { name: "Client" })).toHaveProperty(
    "value",
    "",
  );
  expect(screen.getByLabelText("Cause")).toHaveProperty("value", "");
});

test("une adresse mal formée n'envoie pas ses filtres : le serveur ne reçoit que ce que l'écran sait écrire", async () => {
  const reseau = reseauDesRetours();
  afficher(
    "/retours?client=abc&site=x&magasin=-1&depuis=2026-02-30&article=0&cause=perdu&auteur=moi&tri=prix&sens=haut",
  );
  await screen.findByText("1 retour affiché sur 1.");
  expect(parametres(reseau.vers(API)[0])).toEqual({
    page: "1",
    par_page: "50",
  });
});

// Les pages et l'export.

test("pages : « Afficher les suivants » demande la page 2 avec les mêmes filtres", async () => {
  const cinquante = Array.from({ length: 50 }, (_, i) => ligne(i + 1));
  const reseau = simuler({
    ...COMMUN,
    [API]: (url) =>
      json(
        200,
        url.searchParams.get("page") === "2"
          ? page(
              Array.from({ length: 10 }, (_, i) => ligne(51 + i)),
              { total: 60 },
            )
          : page(cinquante, { total: 60 }),
      ),
  });
  afficher("/retours?cause=client");
  await screen.findByText("50 retours affichés sur 60.");

  fireEvent.click(
    screen.getByRole("button", { name: "Afficher les suivants" }),
  );
  await screen.findByText("60 retours affichés sur 60.");
  expect(parametres(reseau.vers(API).at(-1))).toEqual({
    cause: "client",
    page: "2",
    par_page: "50",
  });
  expect(screen.getByRole("link", { name: "RET-960" })).toBeDefined();
  expect(
    screen.queryByRole("button", { name: "Afficher les suivants" }),
  ).toBeNull();
});

test("les PDF A4 et A5 reprennent les colonnes masquées ainsi que les filtres", async () => {
  window.localStorage.setItem(
    "bayala.colonnes.retours.awa",
    "motif,client_nom",
  );
  const reseau = reseauDesRetours([ligne(1)], {
    [`${API}.pdf`]: () =>
      new Response("%PDF-1.4", {
        headers: { "Content-Type": "application/pdf" },
      }),
  });
  vi.stubGlobal(
    "URL",
    class extends URL {
      static createObjectURL = vi.fn(() => "blob:retours");
      static revokeObjectURL = vi.fn();
    },
  );
  afficher("/retours?commande=CMD-2", []);
  fireEvent.click(await screen.findByRole("button", { name: "Imprimer" }));
  for (const format of ["a4", "a5"]) {
    fireEvent.click(screen.getByRole("button", { name: format.toUpperCase() }));
    await screen.findByTitle(`Aperçu PDF ${format.toUpperCase()}`);
  }
  expect(reseau.vers(`${API}.pdf`).map(parametres)).toEqual([
    { commande: "CMD-2", format: "a4", colonnes_masquees: "client_nom,motif" },
    { commande: "CMD-2", format: "a5", colonnes_masquees: "client_nom,motif" },
  ]);
});

test("l'export Excel demande la même liste en .xlsx : mêmes filtres, même tri, sans pagination", async () => {
  const reseau = reseauDesRetours([ligne(1)], {
    [`${API}.xlsx`]: () =>
      new Response("PK", {
        status: 200,
        headers: {
          "Content-Disposition":
            'attachment; filename="retours_2026-11-01_au_2026-11-30.xlsx"',
        },
      }),
    "/api/clients/7": ok(SIDIBE),
    "/api/articles/12": ok(RIZ),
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
    .mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe("retours_2026-11-01_au_2026-11-30.xlsx");
    });
  afficher(
    "/retours?client=7&site=4&magasin=3&depuis=2026-11-01&jusqua=2026-11-30&article=12&commande=CMD-4&cause=client&auteur=5&tri=auteur&sens=asc",
  );

  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  await waitFor(() => expect(clic).toHaveBeenCalledOnce());
  expect(parametres(reseau.vers(`${API}.xlsx`)[0])).toEqual({
    client: "7",
    site: "4",
    magasin: "3",
    depuis: "2026-11-01",
    jusqua: "2026-11-30",
    article: "12",
    commande: "CMD-4",
    cause: "client",
    auteur: "5",
    tri: "auteur",
    sens: "asc",
  });
});

test("un export refusé par le serveur dit pourquoi, sous le bouton", async () => {
  reseauDesRetours([ligne(1)], {
    [`${API}.xlsx`]: () =>
      json(422, { detail: "Trop de lignes pour un fichier : resserrez." }),
  });
  afficher("/retours");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  expect(
    await screen.findByText(
      "L'export a échoué. Trop de lignes pour un fichier : resserrez.",
    ),
  ).toBeDefined();
});

// Le document remplacé (ADR 0020), en mots (ADR 0021).

test("un retour remplacé se dit en mots avec le lien de son remplaçant, et le corrigé dit ce qu'il remplace", async () => {
  reseauDesRetours([
    ligne(2, { remplace_operation_id: 901, remplace_numero: "RET-901" }),
    ligne(1, {
      document_etat: "remplacé",
      remplacant_operation_id: 902,
      remplacant_numero: "RET-902",
    }),
    ligne(3),
  ]);
  afficher("/retours");
  await screen.findByText("3 retours affichés sur 3.");

  const remplace = cases("RET-901").at(-1)!;
  expect(remplace.textContent).toBe("ÉtatDocument remplacé par RET-902");
  expect(
    within(remplace)
      .getByRole("link", { name: "RET-902" })
      .getAttribute("href"),
  ).toBe("/operations/902");
  const corrige = cases("RET-902").at(-1)!;
  expect(corrige.textContent).toBe("ÉtatRemplace RET-901");
  expect(
    within(corrige).getByRole("link", { name: "RET-901" }).getAttribute("href"),
  ).toBe("/operations/901");
  // Un retour ni remplacé ni corrigé ne dit rien.
  expect(cases("RET-903").at(-1)!.textContent).toBe("État");
  // Aucun signe dessiné ni emoji : des mots seulement (ADR 0021).
  expect(remplace.querySelector("svg")).toBeNull();
});

// « Enregistrer un retour » : selon le droit, vers la saisie déplacée.

test("« Enregistrer un retour » se montre avec le droit et mène à la saisie, à /retours/nouveau", async () => {
  reseauDesRetours();
  const routeur = afficher("/retours", ["commandes.recevoir_retour"]);
  await screen.findByText("1 retour affiché sur 1.");

  const lien = screen.getByRole("link", { name: "Enregistrer un retour" });
  expect(lien.getAttribute("href")).toBe("/retours/nouveau");
  fireEvent.click(lien);
  expect(routeur.state.location.pathname).toBe("/retours/nouveau");
  // La saisie d'E-5, inchangée : le numéro de la commande, puis ses livraisons.
  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Enregistrer un retour",
    }),
  ).toBeDefined();
  expect(screen.getByLabelText("Numéro de la commande")).toBeDefined();
  expect(
    screen.getByRole("button", { name: "Voir les livraisons" }),
  ).toBeDefined();
  // Le fil d'Ariane ramène à la liste.
  expect(
    within(screen.getByRole("navigation", { name: "Fil d'Ariane" }))
      .getByRole("link", { name: "Retours" })
      .getAttribute("href"),
  ).toBe("/retours");
});

test("sans le droit de recevoir un retour : la liste se lit, le bouton de saisie est absent", async () => {
  reseauDesRetours();
  afficher("/retours", ["commandes.livrer"]);
  await screen.findByText("1 retour affiché sur 1.");
  expect(screen.getByRole("link", { name: "RET-901" })).toBeDefined();
  expect(
    screen.queryByRole("link", { name: "Enregistrer un retour" }),
  ).toBeNull();
});

test("menu et accueil : « Retours » se montre à qui lit sans saisir ; la tuile « Retour » reste la saisie, avec son droit", async () => {
  const entrees = (droits: string[]) =>
    menuPermis(droits).flatMap((groupe) =>
      groupe.entrees.map((entree) => `${entree.texte} ${entree.chemin}`),
    );
  expect(entrees([])).toContain("Retours /retours");
  expect(entrees(["commandes.recevoir_retour"])).toContain("Retours /retours");

  simuler({});
  afficher("/", ["commandes.recevoir_retour"]);
  const gestes = () => screen.getByRole("navigation", { name: "Gestes" });
  expect(
    within(gestes())
      .getByRole("link", { name: /^Retour/ })
      .getAttribute("href"),
  ).toBe("/retours/nouveau");
  cleanup();
  afficher("/", ["commandes.livrer"]);
  expect(within(gestes()).queryByRole("link", { name: /^Retour/ })).toBeNull();
});

// Les refus du serveur, en mots.

test("403 sur un site non lu : le refus du serveur se dit en mots, sans tableau", async () => {
  simuler({
    ...COMMUN,
    [API]: () =>
      json(403, { detail: "Ce site n'est pas dans votre périmètre." }),
  });
  afficher("/retours?site=99");
  const alerte = await screen.findByRole("alert");
  expect(alerte.textContent).toContain("Le rapport n'a pas pu être lu.");
  expect(alerte.textContent).toContain(
    "Ce site n'est pas dans votre périmètre.",
  );
  expect(screen.queryByRole("table")).toBeNull();
  // Le formulaire reste, avec ce que l'écran a demandé.
  expect(
    (screen.getByLabelText("Site") as HTMLSelectElement).selectedOptions[0]
      .textContent,
  ).toBe("Site n° 99");
});

test("422 qui nomme un filtre : le message du serveur s'écrit sous ce champ, et dans l'alerte", async () => {
  const messages: Record<string, string> = {
    magasin: "Ce site n'est pas un magasin.",
    commande: "Ce champ a 30 caractères au plus.",
  };
  simuler({
    ...COMMUN,
    [API]: (url) => {
      const refuse = url.searchParams.has("magasin") ? "magasin" : "commande";
      return json(422, {
        detail: messages[refuse],
        champs: { [refuse]: messages[refuse] },
      });
    },
  });
  afficher("/retours?magasin=4");
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Ce site n'est pas un magasin.",
  );
  const magasin = screen.getByLabelText("Magasin et ses entrepôts");
  expect(magasin.getAttribute("aria-invalid")).toBe("true");
  expect(
    document.getElementById(magasin.getAttribute("aria-describedby")!)
      ?.textContent,
  ).toBe("Ce site n'est pas un magasin.");

  // Un numéro trop long : l'écran l'envoie tel quel, le serveur juge.
  fireEvent.change(magasin, { target: { value: "" } });
  const long = "CMD-".padEnd(31, "9");
  fireEvent.change(screen.getByLabelText("Numéro de commande"), {
    target: { value: long },
  });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  const commande = screen.getByLabelText("Numéro de commande");
  await waitFor(() =>
    expect(commande.getAttribute("aria-invalid")).toBe("true"),
  );
  expect(document.getElementById("retours-commande-erreur")?.textContent).toBe(
    "Ce champ a 30 caractères au plus.",
  );
  expect(commande.getAttribute("aria-describedby")).toContain(
    "retours-commande-erreur",
  );
  expect(commande).toHaveProperty("value", long);
  expect(magasin.getAttribute("aria-invalid")).toBeNull();
});

test("422 qui nomme une date : le message du serveur s'écrit sous « Du »", async () => {
  const message = "Cette date est hors de ce que le serveur sait lire.";
  simuler({
    ...COMMUN,
    [API]: () => json(422, { detail: message, champs: { depuis: message } }),
  });
  afficher("/retours?depuis=2026-11-01&jusqua=2026-11-30");
  expect((await screen.findByRole("alert")).textContent).toContain(message);
  const du = screen.getByLabelText("Du");
  expect(du.getAttribute("aria-invalid")).toBe("true");
  expect(
    document.getElementById(du.getAttribute("aria-describedby")!)?.textContent,
  ).toBe(message);
  // L'autre date, que le serveur ne nomme pas, reste sans message.
  expect(screen.getByLabelText("Au").getAttribute("aria-invalid")).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
});

test("422 qui nomme l'auteur : le message du serveur s'écrit sous « Auteur »", async () => {
  const message = "Cet auteur est inconnu.";
  simuler({
    ...COMMUN,
    [API]: () => json(422, { detail: message, champs: { auteur: message } }),
  });
  afficher("/retours?auteur=999");
  const auteur = screen.getByLabelText("Auteur");
  await waitFor(() => expect(auteur.getAttribute("aria-invalid")).toBe("true"));
  expect(
    document.getElementById(auteur.getAttribute("aria-describedby")!)
      ?.textContent,
  ).toBe(message);
  // L'auteur demandé, absent de la liste lue, garde son option.
  await screen.findByRole("option", { name: "awa" });
  expect((auteur as HTMLSelectElement).selectedOptions[0].textContent).toBe(
    "Auteur n° 999",
  );
});

test("la liste des auteurs ne se lit pas : l'écran le dit sous le filtre, la liste des retours reste", async () => {
  const reseau = reseauDesRetours([ligne(1)], {
    [AUTEURS]: () => json(403, { detail: "Vous ne lisez aucun site." }),
  });
  afficher("/retours?auteur=5");
  await screen.findByText("1 retour affiché sur 1.");
  expect((await screen.findByRole("alert")).textContent).toBe(
    "La liste des auteurs n'a pas pu être lue. Vous ne lisez aucun site.",
  );
  // Le filtre de l'adresse part quand même, et se dit sans le nom de l'auteur.
  expect(parametres(reseau.vers(API)[0])).toMatchObject({ auteur: "5" });
  expect(
    (screen.getByLabelText("Auteur") as HTMLSelectElement).selectedOptions[0]
      .textContent,
  ).toBe("Auteur n° 5");
  expect(
    screen.getByText("depuis le 04/09/2026, tous mes sites, par l'auteur n° 5"),
  ).toBeDefined();
});

test("le serveur ne répond pas : l'écran le dit et garde le formulaire", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    }),
  );
  afficher("/retours");
  await waitFor(
    () =>
      expect(
        screen.getAllByRole("alert").map((alerte) => alerte.textContent),
      ).toContainEqual(
        expect.stringContaining(
          "Le rapport n'a pas pu être lu.Le serveur n'a pas répondu.",
        ),
      ),
    { timeout: 5_000 },
  );
  expect(screen.getByRole("button", { name: "Afficher" })).toBeDefined();
});
