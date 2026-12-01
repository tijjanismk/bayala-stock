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
import { ContexteSession, type Moi } from "@/coque/moi";

// Tri et regroupements des écrans des rapports (E-26 ; A-20, T700 à T704),
// réseau simulé. Le faux serveur fait ce que fait le vrai pour ce qui compte
// ici : il rend la colonne et le sens appliqués (défauts compris) et, si on
// regroupe, `groupe`, `groupe_libelle` et `sous_totaux`. Il ne trie pas :
// les lignes sortent dans l'ordre où le test les donne, et l'écran doit les
// montrer telles quelles.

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

const adresse = (routeur: ReturnType<typeof afficher>) =>
  Object.fromEntries(new URLSearchParams(routeur.state.location.search));

/**
 * Un rapport tel que le serveur d'A-20 le rend : `tri` et `sens` appliqués
 * (la colonne par défaut sans `tri`, croissant pour une autre colonne sans
 * `sens`), et, regroupé, les champs de groupe. Aucun tri : l'ordre est celui
 * de `lignes`.
 */
function faux(
  defaut: { tri: string; sens: "asc" | "desc" },
  lignes: () => Record<string, unknown>[],
  entete: Record<string, unknown> = {},
): Repondeur {
  return (url) => {
    const tri = url.searchParams.get("tri") ?? defaut.tri;
    const sens =
      url.searchParams.get("sens") ??
      (tri === defaut.tri ? defaut.sens : "asc");
    const groupe = url.searchParams.get("groupe");
    const elements = lignes().map((ligne) =>
      groupe
        ? { ...ligne, groupe: "2026-11-26", groupe_libelle: "2026-11-26" }
        : ligne,
    );
    return json(200, {
      depuis: "2026-08-28",
      jusqua: "2026-11-26",
      ...entete,
      total: 14,
      tri,
      sens,
      groupe,
      sous_totaux: groupe
        ? [
            {
              groupe: "2026-11-26",
              libelle: "2026-11-26",
              lignes: 14,
              commandes: null,
              quantites: { quantite: "-120.000" },
            },
          ]
        : null,
      elements,
    });
  };
}

function mouvement(i: number, date = "2026-11-26T09:50:00Z") {
  return {
    mouvement_id: i,
    date_reelle: date,
    site_id: 3,
    site_code: "MED",
    site_nom: "Magasin Médine",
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
    motif: "Sac déchiré",
    reference: "",
  };
}

const JOURNAL = { tri: "date_reelle", sens: "desc" } as const;

function enteteDe(nom: string) {
  return screen.getByRole("columnheader", { name: nom });
}

test("le journal s'ouvre du plus récent au plus ancien : le serveur rend l'ordre, l'écran le dit et ne le change pas", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    // Du plus récent au plus ancien : c'est l'ordre que l'écran doit garder.
    "/api/rapports/mouvements": faux(JOURNAL, () => [
      mouvement(2, "2026-11-26T09:50:00Z"),
      mouvement(1, "2026-11-20T08:00:00Z"),
    ]),
  });
  afficher("/rapports/mouvements");

  expect((await screen.findByText(/14 mouvements/)).textContent).toBe(
    "Journal des mouvements, 14 mouvements ; tri : Date du geste, du plus récent au plus ancien",
  );
  // Rien n'est demandé de plus que ce que le serveur choisit seul.
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    page: "1",
    par_page: "50",
  });
  expect(enteteDe("Date du geste").getAttribute("aria-sort")).toBe(
    "descending",
  );
  expect(
    screen
      .getAllByRole("columnheader")
      .filter((e) => e.hasAttribute("aria-sort")),
  ).toHaveLength(1);
  const lignes = screen.getAllByRole("row").slice(1);
  expect(
    lignes.map((l) => within(l).getAllByRole("cell")[0].textContent),
  ).toEqual(["Livraison LIV-902", "Livraison LIV-901"]);
  expect(
    lignes.map((l) => within(l).getAllByRole("cell")[1].textContent),
  ).toEqual(["26/11/2026 09 h 50", "20/11/2026 08 h 00"]);
});

test("un clic sur l'en-tête appliqué l'inverse : tri et sens partent au serveur et dans l'adresse, le focus reste", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": faux(JOURNAL, () => [mouvement(1)]),
  });
  const routeur = afficher("/rapports/mouvements?site=3");
  const bouton = await screen.findByRole("button", { name: "Date du geste" });
  bouton.focus();
  fireEvent.click(bouton);

  await waitFor(() =>
    expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(2),
  );
  expect(parametres(reseau.vers("/api/rapports/mouvements")[1])).toEqual({
    site: "3",
    tri: "date_reelle",
    sens: "asc",
    page: "1",
    par_page: "50",
  });
  expect(adresse(routeur)).toEqual({
    site: "3",
    tri: "date_reelle",
    sens: "asc",
  });
  await waitFor(() =>
    expect(enteteDe("Date du geste").getAttribute("aria-sort")).toBe(
      "ascending",
    ),
  );
  expect(screen.getByText(/du plus ancien au plus récent/)).toBeDefined();
  // Le même bouton, resté dans la page : le focus n'est pas tombé sur le corps.
  expect(screen.getByRole("button", { name: "Date du geste" })).toBe(bouton);
  expect(document.activeElement).toBe(bouton);

  fireEvent.click(bouton);
  await waitFor(() =>
    expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(3),
  );
  expect(parametres(reseau.vers("/api/rapports/mouvements")[2]).sens).toBe(
    "desc",
  );
});

test("un clic sur une autre colonne la trie en croissant ; l'en-tête est un vrai bouton, atteint au clavier", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": faux(JOURNAL, () => [mouvement(1)]),
  });
  const routeur = afficher("/rapports/mouvements");
  const bouton = await screen.findByRole("button", { name: "Site" });
  expect(bouton.tagName).toBe("BUTTON");
  expect(bouton.getAttribute("type")).toBe("button");
  expect(bouton.tabIndex).toBe(0);
  fireEvent.click(bouton);

  await waitFor(() =>
    expect(adresse(routeur)).toEqual({ tri: "site_nom", sens: "asc" }),
  );
  await waitFor(() =>
    expect(enteteDe("Site").getAttribute("aria-sort")).toBe("ascending"),
  );
  expect(enteteDe("Date du geste").hasAttribute("aria-sort")).toBe(false);
  expect(screen.getByText(/tri : Site, de A à Z/)).toBeDefined();
  expect(parametres(reseau.vers("/api/rapports/mouvements")[1])).toMatchObject({
    tri: "site_nom",
    sens: "asc",
  });
});

test("un tri ou un regroupement inconnu de l'adresse n'est pas envoyé", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": faux(JOURNAL, () => [mouvement(1)]),
  });
  afficher("/rapports/mouvements?tri=poison&sens=up&groupe=toString");
  await screen.findByText(/14 mouvements/);
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    page: "1",
    par_page: "50",
  });
});

test("regrouper : le choix part avec « Afficher », reste dans l'adresse avec le tri, les sous-totaux du serveur s'affichent", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": faux(JOURNAL, () => [
      mouvement(2),
      mouvement(1),
    ]),
  });
  const routeur = afficher(
    "/rapports/mouvements?site=3&tri=site_nom&sens=desc",
  );
  const choix = await screen.findByLabelText("Regrouper par");
  expect(
    within(choix)
      .getAllByRole("option")
      .map((o) => o.textContent),
  ).toEqual(["Aucun regroupement", "Jour", "Site", "Geste", "Article"]);
  fireEvent.change(choix, { target: { value: "jour" } });
  // Le choix s'envoie avec « Afficher », comme les filtres.
  expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  await waitFor(() =>
    expect(reseau.vers("/api/rapports/mouvements")).toHaveLength(2),
  );
  expect(parametres(reseau.vers("/api/rapports/mouvements")[1])).toEqual({
    site: "3",
    tri: "site_nom",
    sens: "desc",
    groupe: "jour",
    page: "1",
    par_page: "50",
  });
  expect(adresse(routeur)).toEqual({
    site: "3",
    tri: "site_nom",
    sens: "desc",
    groupe: "jour",
  });
  // Un groupe, ses deux lignes ; le sous-total vient du serveur (14 lignes
  // sur tout le jeu, pas les 2 chargées) ; la somme des quantités aussi.
  const titre = await screen.findByRole("rowheader", { name: /2026-11-26/ });
  expect(titre.getAttribute("scope")).toBe("rowgroup");
  expect(titre.textContent).toContain("14 lignes en tout");
  expect(titre.textContent).toContain("Quantité : sort 120");
  expect(screen.getAllByRole("row")).toHaveLength(1 + 1 + 2);
  expect(
    screen.getByText(/tri : Site, de Z à A ; regroupement : Jour/),
  ).toBeDefined();
  expect(screen.getByLabelText("Regrouper par")).toHaveProperty(
    "value",
    "jour",
  );
});

test("« Afficher » garde le tri de l'adresse en changeant les filtres", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": faux(JOURNAL, () => [mouvement(1)]),
  });
  const routeur = afficher("/rapports/mouvements?tri=auteur&sens=desc");
  fireEvent.change(await screen.findByLabelText("Du"), {
    target: { value: "2026-11-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));
  await waitFor(() =>
    expect(adresse(routeur)).toMatchObject({
      depuis: "2026-11-01",
      tri: "auteur",
      sens: "desc",
    }),
  );
});

test("l'export suit le même ordre : tri, sens et regroupement dans la demande du .xlsx", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": faux(JOURNAL, () => [mouvement(1)]),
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
  afficher(
    "/rapports/mouvements?site=3&depuis=2026-11-01&tri=site_nom&sens=desc&groupe=site",
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  await waitFor(() => expect(clic).toHaveBeenCalledOnce());
  expect(parametres(reseau.vers("/api/rapports/mouvements.xlsx")[0])).toEqual({
    site: "3",
    depuis: "2026-11-01",
    tri: "site_nom",
    sens: "desc",
    groupe: "site",
  });
  // L'écran, lui, a demandé les mêmes réglages, paginés.
  expect(parametres(reseau.vers("/api/rapports/mouvements")[0])).toEqual({
    site: "3",
    depuis: "2026-11-01",
    tri: "site_nom",
    sens: "desc",
    groupe: "site",
    page: "1",
    par_page: "50",
  });
});

test("l'export sans réglage ne demande ni tri ni regroupement : le serveur garde son ordre", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/mouvements": faux(JOURNAL, () => [mouvement(1)]),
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
  afficher("/rapports/mouvements");
  fireEvent.click(
    await screen.findByRole("button", { name: "Exporter en Excel" }),
  );
  await waitFor(() => expect(clic).toHaveBeenCalledOnce());
  expect(parametres(reseau.vers("/api/rapports/mouvements.xlsx")[0])).toEqual(
    {},
  );
});

// Les neuf rapports : chacun envoie le tri de l'en-tête cliqué.

const COMMANDE = {
  commande_id: 42,
  commande_numero: "CMD-42",
  commande_reference: "FAC-2026-118",
  date_reelle: "2026-11-26T09:50:00Z",
  magasin_id: 3,
  magasin_code: "MED",
  magasin_nom: "Magasin Médine",
  client_id: 7,
  client_nom: "Boutique Sidibé",
  client_quartier: "Niaréla",
  article_id: 1,
  article_code: "RIZ-50",
  article_nom: "Riz brisé 50 kg",
  unite: "sac",
  commandee: "26.500",
  livre: "17.500",
  annule: "2.500",
  retourne: "0.000",
  reste: "6.500",
  soldee: false,
};
const LIGNE_CLIENT = {
  magasin_id: 3,
  magasin_code: "MED",
  magasin_nom: "Magasin Médine",
  article_id: 1,
  article_code: "RIZ-50",
  article_nom: "Riz brisé 50 kg",
  unite: "sac",
  commandee: "220.000",
  livre: "188.000",
  annule: "12.000",
  retourne: "2.000",
  reste: "20.000",
  commandes: 14,
};
const LIGNE_CLIENTS = {
  client_id: 7,
  client_nom: "Boutique Sidibé",
  client_quartier: "Niaréla",
  magasins: "MED, SOG",
  commandes: 14,
  commandes_ouvertes: 3,
  lignes_a_livrer: 1284,
  derniere_commande: "2026-11-26T09:50:00Z",
};
const RUPTURE = {
  site_id: 3,
  site_code: "MED",
  site_nom: "Magasin Médine",
  article_id: 1,
  article_code: "RIZ-50",
  article_nom: "Riz brisé 50 kg",
  quantite: "4.000",
  annulations: 2,
};
const ENVOI = {
  transfert_id: 41,
  transfert_numero: "ENV-41",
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
const ECART = {
  ...ENVOI,
  recu: "18.000",
  ecart: "-2.000",
  reception_numero: "REC-7",
  date_reception: "2026-11-27T08:00:00Z",
  site_reception_code: "DM1",
  retour_expediteur: false,
  auteur_reception: "Moussa Keïta",
  motif_reception: "Sacs abîmés",
};
const CHANGEMENT = {
  id: 501,
  quand: "2026-11-26T10:00:00Z",
  table_suivie: "referentiels_article",
  table_libelle: "articles",
  objet_id: 12,
  action: "modification",
  action_libelle: "Modification",
  auteur_id: 5,
  auteur_nom: "Moussa Keïta",
  avant_lisible: { nom: "Riz 50 kg" },
  apres_lisible: { nom: "Riz brisé 50 kg" },
};

const RAPPORTS = [
  {
    nom: "journal",
    adresse: "/rapports/mouvements",
    api: "/api/rapports/mouvements",
    defaut: { tri: "date_reelle", sens: "desc" },
    ligne: mouvement(1),
    entete: "Par",
    tri: "auteur",
    groupes: ["Jour", "Site", "Geste", "Article"],
  },
  {
    nom: "corrections",
    adresse: "/rapports/corrections",
    api: "/api/rapports/corrections",
    defaut: { tri: "date_reelle", sens: "desc" },
    ligne: mouvement(1),
    entete: "Motif",
    tri: "motif",
    groupes: ["Jour", "Site", "Article"],
  },
  {
    nom: "commandes",
    adresse: "/rapports/commandes",
    api: "/api/rapports/commandes",
    defaut: { tri: "date_reelle", sens: "desc" },
    ligne: COMMANDE,
    entete: "Reste à livrer",
    tri: "reste",
    groupes: ["Jour", "Magasin", "Client", "Article"],
    pageEntete: { etat: "ouvertes" },
  },
  {
    nom: "rapport d'un client",
    adresse: "/rapports/client?client=7",
    api: "/api/rapports/client",
    defaut: { tri: "magasin_code", sens: "asc" },
    ligne: LIGNE_CLIENT,
    entete: "Commandé",
    tri: "commandee",
    groupes: [],
    pageEntete: {
      client: { id: 7, nom: "Boutique Sidibé", quartier: "Niaréla" },
    },
  },
  {
    nom: "clients par magasin",
    adresse: "/rapports/clients",
    api: "/api/rapports/clients",
    defaut: { tri: "client_nom", sens: "asc" },
    ligne: LIGNE_CLIENTS,
    entete: "Lignes à livrer",
    tri: "lignes_a_livrer",
    groupes: [],
  },
  {
    nom: "ruptures",
    adresse: "/rapports/ruptures",
    api: "/api/rapports/ruptures",
    defaut: { tri: "site_code", sens: "asc" },
    ligne: RUPTURE,
    entete: "Annulations",
    tri: "annulations",
    groupes: [],
  },
  {
    nom: "transit",
    adresse: "/rapports/transit",
    api: "/api/rapports/transit",
    defaut: { tri: "date_envoi", sens: "desc" },
    ligne: ENVOI,
    entete: "Vers",
    tri: "destination_nom",
    groupes: ["Jour", "Site d'origine", "Site de destination", "Article"],
  },
  {
    nom: "écarts",
    adresse: "/rapports/ecarts",
    api: "/api/rapports/ecarts",
    defaut: { tri: "date_reception", sens: "desc" },
    ligne: ECART,
    entete: "Reçu par",
    tri: "auteur_reception",
    groupes: ["Jour", "Site d'origine", "Site de destination", "Article"],
  },
  {
    nom: "journal d'audit",
    adresse: "/rapports/audit",
    api: "/api/rapports/audit",
    defaut: { tri: "quand", sens: "desc" },
    ligne: CHANGEMENT,
    entete: "Par",
    tri: "auteur_nom",
    groupes: [],
    moi: AUDITEUR,
  },
] as const;

test.each(RAPPORTS)(
  "$nom : un clic sur « $entete » envoie tri=$tri, le met dans l'adresse et le serveur le rend appliqué",
  async (rapport) => {
    const reseau = simuler({
      "/api/sites": ok(SITES),
      "/api/clients/7": ok({
        id: 7,
        nom: "Boutique Sidibé",
        quartier: "Niaréla",
        telephone: "",
        archive: false,
      }),
      [rapport.api]: faux(
        rapport.defaut,
        () => [rapport.ligne],
        "pageEntete" in rapport ? rapport.pageEntete : {},
      ),
    });
    const routeur = afficher(
      rapport.adresse,
      "moi" in rapport ? rapport.moi : null,
    );
    const bouton = await screen.findByRole("button", { name: rapport.entete });
    // Le serveur a dit la colonne par défaut : c'est elle qui porte aria-sort.
    expect(
      screen
        .getAllByRole("columnheader")
        .filter((e) => e.hasAttribute("aria-sort")),
    ).toHaveLength(1);
    fireEvent.click(bouton);

    await waitFor(() => expect(reseau.vers(rapport.api)).toHaveLength(2));
    expect(parametres(reseau.vers(rapport.api)[1])).toMatchObject({
      tri: rapport.tri,
      sens: "asc",
    });
    expect(adresse(routeur)).toMatchObject({ tri: rapport.tri, sens: "asc" });
    await waitFor(() =>
      expect(enteteDe(rapport.entete).getAttribute("aria-sort")).toBe(
        "ascending",
      ),
    );
    // Le regroupement n'est offert que là où le serveur l'a prévu.
    const champ = screen.queryByLabelText("Regrouper par");
    if (rapport.groupes.length === 0) expect(champ).toBeNull();
    else
      expect(
        within(champ as HTMLElement)
          .getAllByRole("option")
          .slice(1)
          .map((o) => o.textContent),
      ).toEqual([...rapport.groupes]);
  },
);

test("les écrans regroupés envoient `groupe` au serveur, jusqu'aux transferts", async () => {
  const reseau = simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/transit": faux({ tri: "date_envoi", sens: "desc" }, () => [
      ENVOI,
    ]),
  });
  const routeur = afficher("/rapports/transit?groupe=origine");
  const titre = await screen.findByRole("rowheader", { name: /2026-11-26/ });
  expect(titre.textContent).toContain("14 lignes en tout");
  expect(parametres(reseau.vers("/api/rapports/transit")[0])).toMatchObject({
    groupe: "origine",
  });
  expect(adresse(routeur)).toEqual({ groupe: "origine" });
  expect(screen.getByLabelText("Regrouper par")).toHaveProperty(
    "value",
    "origine",
  );
});

test("le sous-total d'un groupe dit les commandes et les quantités de l'article", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/commandes": () =>
      json(200, {
        depuis: null,
        jusqua: null,
        etat: "ouvertes",
        total: 3,
        tri: "date_reelle",
        sens: "desc",
        groupe: "article",
        sous_totaux: [
          {
            groupe: "RIZ-50",
            libelle: "RIZ-50 — Riz brisé 50 kg",
            lignes: 3,
            commandes: 2,
            quantites: { commandee: "40.000", reste: "9.500" },
          },
        ],
        elements: [
          {
            ...COMMANDE,
            groupe: "RIZ-50",
            groupe_libelle: "RIZ-50 — Riz brisé 50 kg",
          },
        ],
      }),
  });
  afficher("/rapports/commandes?groupe=article");
  const titre = await screen.findByRole("rowheader", {
    name: /RIZ-50 — Riz brisé 50 kg/,
  });
  expect(titre.textContent).toContain("3 lignes en tout");
  expect(titre.textContent).toContain("2 commandes");
  expect(titre.textContent).toContain("Commandé : 40");
  expect(titre.textContent).toContain("Reste à livrer : 9,5");
});

test("un tri par numéro se dit « par numéro », pas comme une date", async () => {
  simuler({
    "/api/sites": ok(SITES),
    "/api/rapports/commandes": faux(
      { tri: "date_reelle", sens: "desc" },
      () => [COMMANDE],
      { etat: "ouvertes" },
    ),
  });
  afficher("/rapports/commandes?tri=commande_numero&sens=desc");
  expect(
    await screen.findByText(/tri : Commande, par numéro décroissant/),
  ).toBeDefined();
});
