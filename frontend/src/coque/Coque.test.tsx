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
import { StrictMode } from "react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { Coque } from "@/coque/Coque";
import { MENU } from "@/coque/menu";

// Critères de E-1 que jsdom sait vérifier : lien d'évitement, ordre de focus,
// Échap qui ferme le tiroir, page courante, un h1 et un titre par écran.
// Largeurs, zoom et focus visible se vérifient dans le navigateur.

function afficher(chemin = "/") {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] });
  // Mode strict, comme main.tsx : il lance deux fois les effets au montage.
  render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <RouterProvider router={routeur} />
      </QueryClientProvider>
    </StrictMode>,
  );
  return routeur;
}

const FOCALISABLES =
  'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])';

beforeEach(() => {
  // jsdom ne fait pas défiler la page : on vérifie seulement l'appel.
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  // Seule la sonde répond : un écran qui lit autre chose reçoit un refus au
  // format de l'API et montre son état d'erreur, sans données inventées.
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) =>
      new URL(requete.url).pathname === "/api/sante"
        ? new Response('{"etat":"ok"}', { status: 200 })
        : new Response('{"detail":"Introuvable."}', { status: 404 }),
    ),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("le premier arrêt du clavier est le lien d'évitement, qui mène au contenu", () => {
  afficher();

  const premier = document.body.querySelector<HTMLElement>(FOCALISABLES);
  expect(premier?.textContent).toBe("Aller au contenu");
  expect(premier?.getAttribute("href")).toBe("#contenu");

  fireEvent.click(premier!);
  expect(document.activeElement).toBe(document.getElementById("contenu"));
  expect(document.activeElement?.tagName).toBe("MAIN");
});

test("au chargement, le focus reste en haut de la page", () => {
  afficher();

  expect(document.activeElement).toBe(document.body);
});

test("aucun tabindex positif : l'ordre du focus suit l'ordre de lecture", () => {
  afficher();

  const positifs = [...document.querySelectorAll("[tabindex]")].filter(
    (element) => Number(element.getAttribute("tabindex")) > 0,
  );
  expect(positifs).toEqual([]);
});

test("le tiroir s'ouvre, Échap le ferme et rend le focus au bouton du menu", async () => {
  afficher();
  const bouton = screen.getByRole("button", { name: "Menu" });

  fireEvent.click(bouton);
  const tiroir = await screen.findByRole("dialog", { name: "Menu" });
  expect(
    within(tiroir).getByRole("navigation", { name: "Menu principal" }),
  ).toBeDefined();
  expect(tiroir.contains(document.activeElement)).toBe(true);

  fireEvent.keyDown(document.activeElement!, { key: "Escape" });
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(document.activeElement).toBe(bouton);
});

test("choisir un écran dans le tiroir le ferme et met le focus sur le contenu", async () => {
  const routeur = afficher();

  fireEvent.click(screen.getByRole("button", { name: "Menu" }));
  const tiroir = await screen.findByRole("dialog", { name: "Menu" });
  fireEvent.click(within(tiroir).getByRole("link", { name: "Stock" }));

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(routeur.state.location.pathname).toBe("/stock");
  await waitFor(() =>
    expect(document.activeElement).toBe(document.getElementById("contenu")),
  );
  // Le nouvel écran repart du haut : l'en-tête reste en vue.
  expect(window.scrollTo).toHaveBeenCalledWith(0, 0);
});

test("la coque affiche l'utilisateur, le site et le menu qu'on lui donne (T228)", async () => {
  const menu = [
    { titre: null, entrees: [MENU[0].entrees[0]] },
    { titre: "Marchandise", entrees: [MENU[2].entrees[0]] },
  ];
  const routeur = createMemoryRouter([
    {
      element: (
        <Coque
          utilisateur={{
            nom: "Awa Diarra",
            detail: "awa.diarra",
          }}
          site="Magasin Médine"
          menu={menu}
        />
      ),
      children: [{ index: true, element: <p>contenu</p> }],
    },
  ]);
  render(<RouterProvider router={routeur} />);

  const entete = screen.getByRole("banner");
  expect(within(entete).getByText("Magasin Médine")).toBeDefined();
  expect(within(entete).getByText("Site courant :")).toBeDefined();
  expect(within(entete).getByText("Awa Diarra")).toBeDefined();

  const barre = screen.getByRole("navigation", { name: "Menu principal" });
  expect(
    within(barre)
      .getAllByRole("link")
      .map((lien) => lien.textContent),
  ).toEqual(["Accueil", "Stock"]);

  fireEvent.click(screen.getByRole("button", { name: "Menu" }));
  const tiroir = await screen.findByRole("dialog", { name: "Menu" });
  expect(within(tiroir).getByText("awa.diarra")).toBeDefined();
});

test("le logo du tiroir mène à l'accueil et ferme le tiroir", async () => {
  const routeur = afficher("/stock");

  fireEvent.click(screen.getByRole("button", { name: "Menu" }));
  const tiroir = await screen.findByRole("dialog", { name: "Menu" });
  fireEvent.click(within(tiroir).getByRole("link", { name: /^Bayala Stock/ }));

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(routeur.state.location.pathname).toBe("/");
  await waitFor(() =>
    expect(document.activeElement).toBe(document.getElementById("contenu")),
  );
});

test("la fenêtre élargie au-delà de 1024 px ferme le tiroir, focus au contenu", async () => {
  // jsdom n'a pas matchMedia : une requête qu'on fait basculer à la main.
  const ecouteurs = new Set<() => void>();
  const large = {
    matches: false,
    addEventListener: (_: string, f: () => void) => ecouteurs.add(f),
    removeEventListener: (_: string, f: () => void) => ecouteurs.delete(f),
  };
  vi.stubGlobal("matchMedia", (requete: string) => {
    expect(requete).toBe("(min-width: 64rem)");
    return large;
  });
  afficher("/stock");

  fireEvent.click(screen.getByRole("button", { name: "Menu" }));
  await screen.findByRole("dialog", { name: "Menu" });
  large.matches = true;
  act(() => ecouteurs.forEach((f) => f()));

  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  await waitFor(() =>
    expect(document.activeElement).toBe(document.getElementById("contenu")),
  );
  // La page ne remonte pas : seul le focus quitte le bouton devenu invisible.
  expect(window.scrollTo).not.toHaveBeenCalled();
});

test("le menu marque la page courante, et elle seule", () => {
  afficher("/stock");

  const barre = screen.getByRole("navigation", { name: "Menu principal" });
  const courants = within(barre)
    .getAllByRole("link")
    .filter((lien) => lien.getAttribute("aria-current") === "page");
  expect(courants.map((lien) => lien.textContent)).toEqual(["Stock"]);
});

test("la coque n'appelle que la sonde : ni /api/moi ni autre route (T228)", async () => {
  afficher();

  await screen.findByText("Serveur et base en ligne");
  const appels = vi
    .mocked(fetch)
    .mock.calls.map(([requete]) => new URL((requete as Request).url).pathname);
  expect(new Set(appels)).toEqual(new Set(["/api/sante"]));
});

const ECRANS = [
  ["/", "Que voulez-vous faire ?"],
  ...MENU.flatMap((groupe) => groupe.entrees)
    .filter((entree) => entree.chemin !== "/")
    .map((entree) => [entree.chemin, entree.texte]),
  ["/nulle-part", "Page introuvable"],
];

describe("un h1 et un titre de page par écran", () => {
  test.each(ECRANS)("%s", async (chemin, titre) => {
    afficher(chemin);

    const titres = screen.getAllByRole("heading", { level: 1 });
    expect(titres.map((h1) => h1.textContent)).toEqual([titre]);
    await waitFor(() => expect(document.title).toBe(`${titre}, Bayala Stock`));
  });
});

test("la page est en français", () => {
  // index.html porte la langue ; jsdom ne le charge pas, on le lit.
  const html = readFileSync(
    path.resolve(import.meta.dirname, "../../index.html"),
    "utf8",
  );
  expect(html).toMatch(/<html lang="fr">/);
});

describe("la barre latérale se replie (E-38)", () => {
  afterEach(() => window.localStorage.clear());

  test("« Replier le menu » ne garde que les icônes, les noms restent lisibles ; « Déplier le menu » les rend", () => {
    afficher("/stock");
    const coque = document.querySelector("[data-menu]")!;
    expect(coque.getAttribute("data-menu")).toBe("deplie");

    const bouton = screen.getByRole("button", { name: "Replier le menu" });
    expect(bouton.getAttribute("aria-expanded")).toBe("true");
    fireEvent.click(bouton);

    expect(coque.getAttribute("data-menu")).toBe("replie");
    expect(bouton.getAttribute("aria-expanded")).toBe("false");
    expect(bouton.textContent).toBe("Déplier le menu");
    // Chaque lien garde son nom pour le lecteur d'écran, et une bulle au survol.
    const barre = screen.getByRole("navigation", { name: "Menu principal" });
    const stock = within(barre).getByRole("link", { name: "Stock" });
    expect(stock.getAttribute("title")).toBe("Stock");
    expect(stock.getAttribute("aria-current")).toBe("page");

    fireEvent.click(bouton);
    expect(coque.getAttribute("data-menu")).toBe("deplie");
    expect(stock.getAttribute("title")).toBeNull();
  });

  test("le choix tient après un rechargement", () => {
    afficher();
    fireEvent.click(screen.getByRole("button", { name: "Replier le menu" }));
    cleanup();

    afficher();
    expect(
      document.querySelector("[data-menu]")!.getAttribute("data-menu"),
    ).toBe("replie");
    expect(
      screen.getByRole("button", { name: "Déplier le menu" }),
    ).toBeTruthy();
  });
});

describe("« Paramètres » se plie (E-40)", () => {
  afterEach(() => window.localStorage.clear());

  const titre = () => screen.getByRole("button", { name: "Paramètres" });
  const liens = () =>
    within(screen.getByRole("navigation", { name: "Menu principal" }))
      .getAllByRole("link")
      .map((lien) => lien.textContent);

  test("plié au départ ; son titre montre puis cache ses entrées", () => {
    afficher("/stock");
    expect(titre().getAttribute("aria-expanded")).toBe("false");
    expect(liens()).not.toContain("Sites");
    expect(liens()).toContain("Rapports");

    fireEvent.click(titre());
    expect(titre().getAttribute("aria-expanded")).toBe("true");
    expect(liens().slice(-5)).toEqual([
      "Colonnes des listes",
      "Sites",
      "Import des articles",
      "Import des clients",
      "Import du stock initial",
    ]);
    // Le bouton désigne la liste qu'il montre.
    const liste = document.getElementById(
      titre().getAttribute("aria-controls")!,
    )!;
    expect(within(liste).getAllByRole("link")).toHaveLength(5);

    fireEvent.click(titre());
    expect(titre().getAttribute("aria-expanded")).toBe("false");
    expect(liens()).not.toContain("Sites");
  });

  test("ouvert de lui-même sur l'un de ses écrans, qui reste marqué", () => {
    afficher("/imports/articles");
    expect(titre().getAttribute("aria-expanded")).toBe("true");
    const barre = screen.getByRole("navigation", { name: "Menu principal" });
    expect(
      within(barre)
        .getByRole("link", { name: "Import des articles" })
        .getAttribute("aria-current"),
    ).toBe("page");
  });

  test("les autres groupes ne se plient pas", () => {
    afficher("/stock");
    const barre = screen.getByRole("navigation", { name: "Menu principal" });
    expect(
      within(barre)
        .getAllByRole("button")
        .map((bouton) => bouton.textContent),
    ).toEqual(["Paramètres"]);
  });

  test("menu replié sur ses icônes : le titre garde son nom et se déplie encore", () => {
    afficher("/stock");
    fireEvent.click(screen.getByRole("button", { name: "Replier le menu" }));
    expect(titre().getAttribute("title")).toBe("Paramètres");
    expect(liens()).not.toContain("Sites");

    fireEvent.click(titre());
    expect(liens()).toContain("Sites");
  });

  test("dans le tiroir du téléphone aussi", async () => {
    afficher("/stock");
    fireEvent.click(screen.getByRole("button", { name: "Menu" }));
    const tiroir = await screen.findByRole("dialog", { name: "Menu" });
    const bouton = within(tiroir).getByRole("button", { name: "Paramètres" });
    expect(bouton.getAttribute("aria-expanded")).toBe("false");
    expect(within(tiroir).queryByRole("link", { name: "Sites" })).toBeNull();

    fireEvent.click(bouton);
    expect(within(tiroir).getByRole("link", { name: "Sites" })).toBeTruthy();
  });
});

test("le compte montre l'initiale de la personne, en haut et dans le menu (E-40)", () => {
  const routeur = createMemoryRouter([
    {
      element: (
        <Coque utilisateur={{ nom: "awa Diarra", detail: "awa.diarra" }} />
      ),
      children: [{ index: true, element: <p>contenu</p> }],
    },
  ]);
  render(<RouterProvider router={routeur} />);

  const entete = screen.getByRole("banner");
  const barre = document.getElementById("barre-laterale")!;
  for (const zone of [entete, barre]) {
    const pastille = within(zone).getByText("A");
    // Décorative : le nom est écrit à côté.
    expect(pastille.getAttribute("aria-hidden")).toBe("true");
    expect(within(zone).getByText("awa Diarra")).toBeDefined();
    expect(within(zone).getByText("awa.diarra")).toBeDefined();
  }
});
