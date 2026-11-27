import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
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
  date_reelle: "2026-11-26T09:50:00Z",
  operation_id: 90211,
  nature: "livraison",
  auteur: "Awa Diarra",
  date_saisie: "2026-11-26T09:52:00Z",
  motif: "",
  reference: "",
  stock_apres: "240.000",
};

const ENVOI_VU_DE_L_AUTRE_SITE = {
  ...LIVRAISON,
  mouvement_id: 502,
  site_id: 7,
  quantite: "-100.000",
  operation_id: 90031,
  nature: "envoi",
  motif: "",
  reference: "BL 12",
  stock_apres: null,
};

function fiche(url: URL) {
  const site = url.searchParams.get("site");
  const depuis = url.searchParams.get("depuis");
  return {
    total: 2,
    article_id: 12,
    code: "RIZ-050",
    nom: "Riz brisé 50 kg",
    site_id: site ? Number(site) : null,
    // le serveur pose les trois derniers mois sans site ni période (T189)
    depuis: depuis ?? (site ? null : "2026-08-27"),
    jusqua: url.searchParams.get("jusqua"),
    elements: [LIVRAISON, ENVOI_VU_DE_L_AUTRE_SITE],
  };
}

const OPERATION = {
  id: 90211,
  nature: "livraison",
  site_id: 3,
  site_code: "MED",
  site_nom: "Magasin Médine",
  auteur: "Awa Diarra",
  date_reelle: "2026-11-26T09:50:00Z",
  date_saisie: "2026-11-26T09:52:00Z",
  motif: "",
  reference: "",
  lignes: [
    {
      article_id: 12,
      code: "RIZ-050",
      nom: "Riz brisé 50 kg",
      site_id: 3,
      quantite: "-12.000",
      en_transit: false,
    },
  ],
};

function simuler() {
  const requetes: URL[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      requetes.push(url);
      const corps =
        url.pathname === "/api/sites"
          ? SITES
          : url.pathname === "/api/stock/articles/12"
            ? fiche(url)
            : url.pathname === "/api/operations/90211"
              ? OPERATION
              : null;
      return new Response(JSON.stringify(corps ?? { detail: "Inconnu." }), {
        status: corps ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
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

test("tous sites : s'ouvre sur les trois derniers mois choisis par le serveur", async () => {
  const requetes = simuler();
  afficher();

  expect(
    await screen.findByText(/depuis le 27\/08\/2026 \(les trois derniers mois/),
  ).toBeDefined();
  const [appel] = fichesDemandees(requetes);
  expect(appel.searchParams.get("site")).toBeNull();
  expect(appel.searchParams.get("depuis")).toBeNull();
  expect(appel.searchParams.get("jusqua")).toBeNull();
});

test("une période plus longue se demande par la date de début", async () => {
  const requetes = simuler();
  const routeur = afficher();
  await screen.findByText(/les trois derniers mois/);

  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2025-01-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  expect(
    await screen.findByText(/Période : depuis le 01\/01\/2025\./),
  ).toBeDefined();
  expect(screen.queryByText(/les trois derniers mois/)).toBeNull();
  expect(fichesDemandees(requetes).at(-1)!.searchParams.get("depuis")).toBe(
    "2025-01-01",
  );
  expect(routeur.state.location.search).toBe("?site=tous&depuis=2025-01-01");
});

test("filtre par site", async () => {
  const requetes = simuler();
  afficher();
  await screen.findByText(/les trois derniers mois/);

  fireEvent.change(screen.getByLabelText("Site"), { target: { value: "3" } });
  fireEvent.click(screen.getByRole("button", { name: "Afficher" }));

  expect(
    await screen.findByText(/au site Magasin Médine, 2 au total/),
  ).toBeDefined();
  expect(fichesDemandees(requetes).at(-1)!.searchParams.get("site")).toBe("3");
});

test("chaque ligne dit qui, quand, combien et le stock après ; rien pour un autre site", async () => {
  simuler();
  afficher();

  const livraison = (
    await screen.findByRole("link", { name: "Livraison n° 90211" })
  ).closest("tr")!;
  expect(
    within(livraison)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual([
    "26/11/2026 09 h 50",
    "Livraison n° 90211",
    "Magasin Médine",
    "sort 12",
    "240",
    "Awa Diarra",
    "",
  ]);

  const envoi = screen
    .getByRole("link", { name: "Envoi n° 90031" })
    .closest("tr")!;
  const cellules = within(envoi).getAllByRole("cell");
  expect(cellules[2].textContent).toBe("Site n° 7");
  expect(cellules[3].textContent).toBe("sort 100");
  expect(cellules[4].textContent).toBe(
    "—non calculé : ligne vue depuis un autre site",
  );
  expect(cellules[6].textContent).toBe("BL 12");
});

test("de la fiche au détail de l'opération : qui, où, quand (deux dates), pourquoi", async () => {
  simuler();
  const routeur = afficher();

  fireEvent.click(
    await screen.findByRole("link", { name: "Livraison n° 90211" }),
  );

  expect(
    await screen.findByRole("heading", {
      level: 1,
      name: "Livraison n° 90211",
    }),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/operations/90211");
  const details = screen.getByText("Qui").closest("dl")!;
  const paires = Array.from(details.children).map((e) => e.textContent);
  expect(paires).toEqual([
    "Qui",
    "Awa Diarra",
    "Où",
    "Magasin Médine (MED)",
    "Quand, date du geste",
    "jeudi 26 novembre 2026 à 09 h 50",
    "Quand, date de la saisie",
    "jeudi 26 novembre 2026 à 09 h 52",
    "Motif",
    "Aucun",
    "Référence",
    "Aucune",
  ]);
  // le fil d'Ariane ramène à la fiche de l'article
  const fil = screen.getByRole("navigation", { name: "Fil d'Ariane" });
  expect(
    within(fil)
      .getByRole("link", { name: "Riz brisé 50 kg" })
      .getAttribute("href"),
  ).toBe("/articles/12");
});

test("une opération inconnue ou hors des sites se dit en mots", async () => {
  simuler();
  afficher("/operations/1");

  expect(await screen.findByText("Inconnu.")).toBeDefined();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Opération n° 1",
  );
});
