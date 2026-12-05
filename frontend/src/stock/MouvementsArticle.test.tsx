import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import {
  createMemoryRouter,
  RouterProvider,
  useParams,
  type RouteObject,
} from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { MouvementsArticle } from "./MouvementsArticle";

// Mouvements de la fiche article (E-8). La fiche est celle d'E-2
// (`/articles/:id`) : le test la remplace par un hôte minimal qui pose le
// composant, à côté des routes de l'application (détail d'une opération).
// `auteur` est l'identifiant de connexion (`username`), comme l'API le rend.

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

const LIVRAISON = {
  mouvement_id: 501,
  site_id: 3,
  quantite: "-12.000",
  en_transit: false,
  date_reelle: "2026-11-26T09:50:00.123456Z",
  operation_id: 90211,
  numero: "LIV-90211",
  nature: "livraison",
  auteur: "adiarra",
  date_saisie: "2026-11-26T09:52:00Z",
  motif: "",
  reference: "",
  stock_apres: "240.000",
  site_code: "MED",
  site_nom: "Magasin Médine",
  client_id: 8,
  client_nom: "Kiosque Coulibaly",
  client_quartier: "Hamdallaye",
  autre_site_id: null,
  autre_site_code: null,
  autre_site_nom: null,
};

const ENVOI_VU_DE_L_AUTRE_SITE = {
  ...LIVRAISON,
  mouvement_id: 502,
  site_id: 7,
  quantite: "-100.000",
  operation_id: 90031,
  numero: "ENV-90031",
  nature: "envoi",
  reference: "BL 12",
  stock_apres: null,
  site_code: "KAL",
  site_nom: "Magasin Kalaban",
  client_id: null,
  client_nom: null,
  client_quartier: null,
  autre_site_id: 4,
  autre_site_code: "DM1",
  autre_site_nom: "Dépôt Médine 1",
};

const RECEPTION_EN_TRANSIT = {
  ...LIVRAISON,
  mouvement_id: 503,
  site_id: 4,
  quantite: "100.000",
  en_transit: true,
  operation_id: 90032,
  numero: "ENV-90032",
  nature: "envoi",
  stock_apres: null,
  site_code: "DM1",
  site_nom: "Dépôt Médine 1",
  client_id: null,
  client_nom: null,
  client_quartier: null,
  autre_site_id: 7,
  autre_site_code: "KAL",
  autre_site_nom: "Magasin Kalaban",
};

type Reponse = { statut: number; corps: unknown };

function fiche(url: URL): Reponse {
  const site = url.searchParams.get("site");
  const depuis = url.searchParams.get("depuis");
  const page = url.searchParams.get("page");
  const elements =
    page === "2"
      ? // décalage : un mouvement saisi entre-temps repousse la dernière
        // ligne de la page 1 en tête de la page 2 (T272)
        [
          RECEPTION_EN_TRANSIT,
          {
            ...LIVRAISON,
            mouvement_id: 600,
            operation_id: 90300,
            numero: "LIV-90300",
          },
        ]
      : [LIVRAISON, ENVOI_VU_DE_L_AUTRE_SITE, RECEPTION_EN_TRANSIT];
  return {
    statut: 200,
    corps: {
      total: 4,
      article_id: 12,
      code: "RIZ-050",
      nom: "Riz brisé 50 kg",
      unite: "sac",
      site_id: site ? Number(site) : null,
      // le serveur pose les trois derniers mois sans site ni période (T189)
      depuis: depuis ?? (site ? null : "2026-08-27"),
      jusqua: url.searchParams.get("jusqua"),
      elements,
    },
  };
}

const OPERATION = {
  id: 90211,
  numero: "LIV-90211",
  nature: "livraison",
  site_id: 3,
  site_code: "MED",
  site_nom: "Magasin Médine",
  auteur: "adiarra",
  date_reelle: "2026-11-26T09:50:00Z",
  date_saisie: "2026-11-26T09:52:00Z",
  motif: "",
  reference: "",
  commande_id: 18350,
  commande_numero: "CMD-18350",
  client_id: 8,
  client_nom: "Kiosque Coulibaly",
  client_quartier: "Hamdallaye",
  lignes: [
    {
      article_id: 12,
      code: "RIZ-050",
      nom: "Riz brisé 50 kg",
      site_id: 3,
      quantite: "-12.000",
      en_transit: false,
      unite: "sac",
    },
  ],
};

const json = ({ statut, corps }: Reponse) =>
  new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });

function simuler(autres: Record<string, (url: URL) => Reponse | "panne"> = {}) {
  const requetes: URL[] = [];
  const reponses: Record<string, (url: URL) => Reponse | "panne"> = {
    "/api/sites": () => ({ statut: 200, corps: SITES }),
    "/api/stock/articles/12": fiche,
    "/api/operations/90211": () => ({ statut: 200, corps: OPERATION }),
    ...autres,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      requetes.push(url);
      const reponse = reponses[url.pathname]?.(url) ?? {
        statut: 404,
        corps: { detail: "Inconnu." },
      };
      if (reponse === "panne") throw new TypeError("Failed to fetch");
      return json(reponse);
    }),
  );
  return requetes;
}

function FicheHote() {
  const { id } = useParams();
  return <MouvementsArticle articleId={Number(id)} />;
}

function afficher(chemin = "/articles/12") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const hote: RouteObject[] = [
    {
      element: routes[0].element,
      children: [
        { path: "/articles/:id", element: <FicheHote /> },
        ...routes[0].children!,
      ],
    },
  ];
  const routeur = createMemoryRouter(hote, { initialEntries: [chemin] });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={routeur} />
    </QueryClientProvider>,
  );
  return routeur;
}

const fichesDemandees = (requetes: URL[]) =>
  requetes.filter((u) => u.pathname === "/api/stock/articles/12");

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("tous sites : s'ouvre sur la période choisie par le serveur, sans en demander", async () => {
  const requetes = simuler();
  afficher();

  expect(
    await screen.findByText(
      /depuis le 27\/08\/2026 \(période choisie par le serveur ; pour une période plus longue/,
    ),
  ).toBeDefined();
  const [appel] = fichesDemandees(requetes);
  expect(appel.searchParams.get("site")).toBeNull();
  expect(appel.searchParams.get("depuis")).toBeNull();
  expect(appel.searchParams.get("jusqua")).toBeNull();
});

test("une période plus longue se demande par la date de début", async () => {
  const requetes = simuler();
  const routeur = afficher();
  await screen.findByText(/période choisie par le serveur/);

  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2025-01-01" },
  });
  const bouton = screen.getByRole("button", { name: "Afficher" });
  bouton.focus();
  fireEvent.click(bouton);

  expect(
    await screen.findByText("Période : depuis le 01/01/2025."),
  ).toBeDefined();
  expect(fichesDemandees(requetes).at(-1)!.searchParams.get("depuis")).toBe(
    "2025-01-01",
  );
  expect(routeur.state.location.search).toBe("?site=tous&depuis=2025-01-01");
  // le formulaire n'est pas remonté : le focus reste sur « Afficher »
  expect(document.activeElement).toBe(bouton);
});

test("filtre par site ; un site pour lequel le serveur n'a pas borné la période", async () => {
  const requetes = simuler();
  afficher();
  await screen.findByText(/période choisie par le serveur/);

  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  expect(
    await screen.findByText(
      /au site Magasin Médine, du plus récent au plus ancien, 4 au total/,
    ),
  ).toBeDefined();
  expect(
    screen.getByText("Période : depuis le premier mouvement."),
  ).toBeDefined();
  expect(fichesDemandees(requetes).at(-1)!.searchParams.get("site")).toBe("3");
});

test("chaque ligne dit qui, quand, combien et le stock après ; rien pour un autre site", async () => {
  simuler();
  afficher();

  const livraison = (
    await screen.findByRole("link", { name: "Livraison LIV-90211" })
  ).closest("tr")!;
  expect(
    within(livraison)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual([
    "26/11/2026 09 h 50",
    "Livraison LIV-90211",
    "Magasin Médine",
    "sort 12",
    "240",
    "adiarra",
    "Kiosque Coulibaly, Hamdallaye",
    "",
  ]);

  const envoi = screen
    .getByRole("link", { name: "Envoi ENV-90031" })
    .closest("tr")!;
  const cellules = within(envoi).getAllByRole("cell");
  expect(cellules[2].textContent).toBe("Magasin Kalaban");
  expect(cellules[3].textContent).toBe("sort 100");
  expect(cellules[4].textContent).toBe(
    "—non calculé : ligne vue depuis un autre site",
  );
  expect(cellules[6].textContent).toBe("Dépôt Médine 1");
  expect(cellules[7].textContent).toBe("BL 12");

  // E-48 : la ligne que le serveur rend « en transit » reste, avec sa
  // quantité ; sa mention ne dit plus le mot (ADR 0024).
  const passage = screen
    .getByRole("link", { name: "Envoi ENV-90032" })
    .closest("tr")!;
  const cellulesDuPassage = within(passage).getAllByRole("cell");
  expect(cellulesDuPassage[2].textContent).toBe(
    "Dépôt Médine 1ne change pas le stock",
  );
  expect(cellulesDuPassage[3].textContent).toBe("entre 100");
  expect(screen.getByRole("main").textContent).not.toMatch(/transit/i);
});

test("affiche les suivants, l'annonce, et rend le focus au message à la fin", async () => {
  // 51 mouvements : deux pages de 50 (PAR_PAGE) ; le faux serveur en rend 3 puis 1
  const requetes = simuler({
    "/api/stock/articles/12": (url) => {
      const { corps } = fiche(url) as { corps: Record<string, unknown> };
      return { statut: 200, corps: { ...corps, total: 51 } };
    },
  });
  afficher();

  const message = await screen.findByText("3 mouvements affichés sur 51.");
  expect(message.getAttribute("role")).toBe("status");
  fireEvent.click(
    screen.getByRole("button", { name: "Afficher les suivants" }),
  );

  expect(await screen.findByText("4 mouvements affichés sur 51.")).toBe(
    message,
  );
  await waitFor(() => expect(document.activeElement).toBe(message));
  expect(
    screen.queryByRole("button", { name: "Afficher les suivants" }),
  ).toBeNull();
  expect(
    fichesDemandees(requetes).map((u) => u.searchParams.get("page")),
  ).toEqual(["1", "2"]);
});

test("aucun mouvement : la liste vide se dit en mots", async () => {
  simuler({
    "/api/stock/articles/12": (url) => {
      const { corps } = fiche(url) as { corps: Record<string, unknown> };
      return { statut: 200, corps: { ...corps, total: 0, elements: [] } };
    },
  });
  afficher();

  expect(
    await screen.findByText("Aucun mouvement sur cette période."),
  ).toBeDefined();
  expect(screen.queryByRole("table")).toBeNull();
});

test.each([
  [403, "Ce site ne fait pas partie des vôtres."],
  [404, "Article inconnu."],
])("refus %i du serveur dit en mots", async (statut, detail) => {
  simuler({
    "/api/stock/articles/12": () => ({ statut, corps: { detail } }),
  });
  afficher();

  expect((await screen.findByRole("alert")).textContent).toBe(
    `Les mouvements n'ont pas pu être lus.${detail}`,
  );
});

test("panne du réseau : un message en français, pas celui du navigateur", async () => {
  simuler({ "/api/stock/articles/12": () => "panne" });
  afficher();

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Les mouvements n'ont pas pu être lus.Le serveur n'a pas répondu. Vérifiez la connexion, puis réessayez.",
  );
  expect(screen.queryByText(/Failed to fetch/)).toBeNull();
});

test("échec de la liste des sites : dit, et la fiche s'affiche quand même", async () => {
  simuler({ "/api/sites": () => "panne" });
  afficher();

  expect(
    await screen.findByText(/La liste de vos sites n'a pas pu être lue/),
  ).toBeDefined();
  expect(
    await screen.findByRole("link", { name: "Livraison LIV-90211" }),
  ).toBeDefined();
});

test("de la fiche au détail de l'opération : qui, où, quand (deux dates), pourquoi", async () => {
  simuler();
  const routeur = afficher("/articles/12?site=3&depuis=2026-01-01");

  fireEvent.click(
    await screen.findByRole("link", { name: "Livraison LIV-90211" }),
  );

  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Livraison LIV-90211",
    }),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/operations/90211");
  const details = screen.getByText("Qui").closest("dl")!;
  const paires = Array.from(details.children).map((e) => e.textContent);
  expect(paires).toEqual([
    "Qui",
    "adiarra",
    "Où",
    "Magasin Médine (MED)",
    "Quand, date du geste",
    "jeudi 26 novembre 2026 à 09 h 50",
    "Quand, date de la saisie",
    "jeudi 26 novembre 2026 à 09 h 52",
    "Pourquoi",
    "Commande CMD-18350 de Kiosque Coulibaly, Hamdallaye",
    "Motif",
    "Aucun",
    "Référence",
    "Aucune",
  ]);
  // le fil d'Ariane ramène à la fiche de l'article, filtres compris
  const fil = screen.getByRole("navigation", { name: "Fil d'Ariane" });
  expect(
    within(fil)
      .getByRole("link", { name: "Riz brisé 50 kg" })
      .getAttribute("href"),
  ).toBe("/articles/12?site=3&depuis=2026-01-01");
});

test.each([
  ["/operations/1", "Opération", "L'opération n'a pas pu être lue.Inconnu."],
  [
    "/operations/1.5",
    "Opération introuvable",
    "Cette adresse ne désigne aucune opération.",
  ],
  [
    "/operations/1e3",
    "Opération introuvable",
    "Cette adresse ne désigne aucune opération.",
  ],
])(
  "%s : refus dit en mots, sans chargement sans fin",
  async (chemin, titre, message) => {
    const requetes = simuler();
    afficher(chemin);

    expect((await screen.findByRole("alert")).textContent).toBe(message);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(titre);
    expect(screen.queryByText("Chargement de l'opération…")).toBeNull();
    expect(
      requetes
        .filter((u) => u.pathname.startsWith("/api/operations/"))
        .map((u) => u.pathname),
    ).toEqual(chemin === "/operations/1" ? ["/api/operations/1"] : []);
  },
);

test("?article= qui n'est pas un identifiant : pas de lien vers la fiche", async () => {
  simuler();
  afficher("/operations/90211?article=abc");

  await screen.findByRole("heading", { level: 1, name: "Livraison LIV-90211" });
  const fil = screen.getByRole("navigation", { name: "Fil d'Ariane" });
  expect(
    within(fil)
      .getAllByRole("link")
      .map((a) => a.getAttribute("href")),
  ).toEqual(["/", "/stock"]);
});

test("une annulation du non-livré porte son nom", async () => {
  simuler({
    "/api/operations/90211": () => ({
      statut: 200,
      corps: {
        ...OPERATION,
        numero: "ANN-90211",
        nature: "annulation",
        motif: "Rupture",
      },
    }),
  });
  afficher("/operations/90211");

  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Annulation du non-livré ANN-90211",
    }),
  ).toBeDefined();
});

test("« Afficher les suivants » écarte une ligne déjà affichée (T272)", async () => {
  simuler({
    "/api/stock/articles/12": (url) => {
      const { corps } = fiche(url) as { corps: Record<string, unknown> };
      return { statut: 200, corps: { ...corps, total: 51 } };
    },
  });
  afficher();
  await screen.findByText("3 mouvements affichés sur 51.");

  fireEvent.click(
    screen.getByRole("button", { name: "Afficher les suivants" }),
  );

  await screen.findByRole("link", { name: "Livraison LIV-90300" });
  expect(screen.getAllByRole("link", { name: "Envoi ENV-90032" })).toHaveLength(
    1,
  );
  expect(screen.getByText("4 mouvements affichés sur 51.")).toBeDefined();
});

test("l'export Excel reprend exactement les filtres de la requête de l'écran", async () => {
  const requetes = simuler();
  afficher("/articles/12?site=3&depuis=2026-01-01&jusqua=2026-03-31");

  const lien = await screen.findByRole("link", { name: "Exporter en Excel" });
  const excel = new URL(lien.getAttribute("href")!, "http://exemple.test");
  expect(excel.pathname).toBe("/api/stock/articles/12.xlsx");
  const json = new URLSearchParams(fichesDemandees(requetes)[0].searchParams);
  json.delete("page");
  json.delete("par_page");
  expect([...excel.searchParams].sort()).toEqual([...json].sort());
  expect(excel.searchParams.get("site")).toBe("3");
});

test("tous sites : l'export ne demande pas de période, comme l'écran", async () => {
  simuler();
  afficher();

  const lien = await screen.findByRole("link", { name: "Exporter en Excel" });
  expect(lien.getAttribute("href")).toBe("/api/stock/articles/12.xlsx");
});

test("la légende dit l'unité de l'article", async () => {
  simuler();
  afficher();

  expect(
    await screen.findByText(/Riz brisé 50 kg \(RIZ-050, compté en sac\)/),
  ).toBeDefined();
});

test("une opération sans commande le dit ; ses lignes portent l'unité", async () => {
  simuler({
    "/api/operations/90211": () => ({
      statut: 200,
      corps: {
        ...OPERATION,
        numero: "ENT-90211",
        nature: "entree",
        commande_id: null,
        commande_numero: null,
        client_id: null,
        client_nom: null,
        client_quartier: null,
        reference: "Conteneur MSKU 448 201",
      },
    }),
  });
  afficher("/operations/90211");

  await screen.findByRole("heading", { level: 1, name: "Entrée ENT-90211" });
  const details = screen.getByText("Pourquoi").closest("dl")!;
  expect(within(details).getByText("Aucune commande")).toBeDefined();
  const ligne = screen.getByText("RIZ-050").closest("tr")!;
  expect(within(ligne).getAllByRole("cell").at(-1)!.textContent).toBe("sac");
});

// E-48 (ADR 0024) : un déplacement validé écrit encore, sur la destination,
// une ligne que le serveur rend `en_transit`. La page la montre avec sa
// quantité, sans le mot « transit ».
test("une opération dont une ligne est rendue en transit : la ligne et sa quantité restent, sans le mot", async () => {
  simuler({
    "/api/operations/90211": () => ({
      statut: 200,
      corps: {
        ...OPERATION,
        numero: "ENV-90211",
        nature: "envoi",
        commande_id: null,
        commande_numero: null,
        client_id: null,
        client_nom: null,
        client_quartier: null,
        lignes: [
          { ...OPERATION.lignes[0], quantite: "-100.000" },
          {
            ...OPERATION.lignes[0],
            site_id: 4,
            quantite: "100.000",
            en_transit: true,
          },
        ],
      },
    }),
  });
  afficher("/operations/90211");

  await screen.findByRole("heading", { level: 1, name: "Envoi ENV-90211" });
  const rangs = screen.getAllByRole("row").slice(1);
  expect(
    rangs.map((rang) =>
      within(rang)
        .getAllByRole("cell")
        .map((c) => c.textContent),
    ),
  ).toEqual([
    ["Riz brisé 50 kg", "RIZ-050", "Magasin Médine", "sort 100", "sac"],
    [
      "Riz brisé 50 kg",
      "RIZ-050",
      "Dépôt Médine 1ne change pas le stock",
      "entre 100",
      "sac",
    ],
  ]);
  expect(screen.getByRole("main").textContent).not.toMatch(/transit/i);
});
