import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { StrictMode } from "react";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { Coque } from "@/coque/Coque";
import { ContexteSession, type Moi } from "@/coque/moi";

// Critères d'E-43 que jsdom sait vérifier : ouverture par Ctrl+K, ⌘K et le
// bouton ; Échap qui ferme et rend le focus ; une entrée sans le droit
// absente ; chaque recherche appelle sa route ; chaque geste mène au bon
// chemin ; parcours au clavier et nombre annoncé. Largeur de 320 px et focus
// visible se vérifient dans le navigateur.

const TOUS_LES_DROITS = [
  "commandes.saisir_commande",
  "commandes.livrer",
  "commandes.recevoir_retour",
  "referentiels.gerer_clients",
  "stock.saisir_entree",
];

const SUCRE = {
  id: 3,
  code: "SUC-001",
  nom: "Sucre 50 kg",
  unite: "sac",
  archive: false,
};
const AWA = {
  id: 7,
  code: "CLI-007",
  nom: "Awa Traoré",
  telephone: "70 00 00 07",
  quartier: "Médine",
  archive: false,
};
const CMD_12 = {
  id: 12,
  numero: "CMD-12",
  client_id: 7,
  client_nom: "Awa Traoré",
  magasin_id: 1,
  magasin_code: "MAG-001",
  magasin_nom: "Magasin Médine",
  date_reelle: "2026-12-05T09:00:00Z",
  date_saisie: "2026-12-05T09:00:00Z",
  figee_le: null,
  soldee_le: null,
  reference: null,
  client_quartier: "Médine",
  nombre_lignes: 2,
  lignes_a_livrer: 1,
  livraison_commencee: true,
};

type Reponse = { statut: number; corps: unknown };
const page = (elements: unknown[], total = elements.length): Reponse => ({
  statut: 200,
  corps: { elements, total, tri: "date_reelle", sens: "desc" },
});

/** Réponses par route ; chaque appel est gardé pour les tests. */
let reponses: Record<string, Reponse>;
let appels: URL[];

beforeEach(() => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  appels = [];
  reponses = {
    "/api/articles": page([SUCRE]),
    "/api/clients": page([AWA]),
    "/api/commandes": page([CMD_12]),
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const adresse = new URL(requete.url);
      appels.push(adresse);
      const reponse = reponses[adresse.pathname] ?? {
        statut: 404,
        corps: { detail: "Introuvable." },
      };
      return new Response(JSON.stringify(reponse.corps), {
        status: reponse.statut,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function Lieu() {
  const { pathname, search } = useLocation();
  return <p data-testid="lieu">{pathname + search}</p>;
}

function afficher(droits: string[] = TOUS_LES_DROITS) {
  const moi: Moi = {
    identifiant: "awa",
    nom: "Awa Diarra",
    droits,
    sites: [],
    superutilisateur: false,
    administration: false,
  };
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(
    [{ element: <Coque />, children: [{ path: "*", element: <Lieu /> }] }],
    { initialEntries: ["/stock"] },
  );
  render(
    <StrictMode>
      <QueryClientProvider client={client}>
        <ContexteSession.Provider
          value={{ moi, site: null, deconnecter: async () => null }}
        >
          <RouterProvider router={routeur} />
        </ContexteSession.Provider>
      </QueryClientProvider>
    </StrictMode>,
  );
  return routeur;
}

const bouton = () => screen.getByRole("button", { name: "Rechercher" });
const palette = () => screen.queryByRole("dialog", { name: "Rechercher" });
const champ = () => screen.getByRole("combobox", { name: "Rechercher" });
const options = () =>
  within(screen.getByRole("listbox", { name: "Résultats" })).queryAllByRole(
    "option",
  );
const noms = () =>
  options().map(
    (option) => option.getAttribute("aria-label") ?? option.textContent,
  );

function taper(texte: string) {
  fireEvent.change(champ(), { target: { value: texte } });
}

describe("ouverture et fermeture", () => {
  test("Ctrl+K ouvre la palette, le focus dans le champ", () => {
    afficher();
    expect(palette()).toBeNull();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(palette()).not.toBeNull();
    expect(document.activeElement).toBe(champ());
  });

  test("⌘K l'ouvre aussi (Mac)", () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    expect(palette()).not.toBeNull();
  });

  test("K seul, ou avec Maj, ne l'ouvre pas", () => {
    afficher();
    fireEvent.keyDown(window, { key: "k" });
    fireEvent.keyDown(window, { key: "K", ctrlKey: true, shiftKey: true });
    expect(palette()).toBeNull();
  });

  test("le bouton de la barre du haut l'ouvre et dit le raccourci ; Échap ferme et rend le focus au bouton", async () => {
    afficher();
    expect(
      within(screen.getByRole("banner")).getByRole("button", {
        name: "Rechercher",
      }),
    ).toBe(bouton());
    expect(bouton().getAttribute("aria-keyshortcuts")).toBe("Control+K Meta+K");
    fireEvent.click(bouton());
    expect(palette()).not.toBeNull();
    fireEvent.keyDown(champ(), { key: "Escape" });
    await waitFor(() => expect(palette()).toBeNull());
    expect(document.activeElement).toBe(bouton());
  });

  test("ouverte au clavier, Échap rend le focus là où il était", async () => {
    afficher();
    const evitement = screen.getByRole("link", { name: "Aller au contenu" });
    evitement.focus();
    fireEvent.keyDown(evitement, { key: "k", ctrlKey: true });
    expect(palette()).not.toBeNull();
    fireEvent.keyDown(champ(), { key: "Escape" });
    await waitFor(() => expect(palette()).toBeNull());
    expect(document.activeElement).toBe(evitement);
  });

  test("le tiroir du menu ouvert, Ctrl+K ne fait rien", () => {
    afficher();
    fireEvent.click(screen.getByRole("button", { name: "Menu" }));
    expect(screen.getByRole("dialog", { name: "Menu" })).toBeDefined();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(palette()).toBeNull();
  });

  test("fermée, la palette n'appelle aucune route", () => {
    afficher();
    expect(appels).toEqual([]);
  });
});

describe("écrans du menu", () => {
  test("palette vide : les écrans permis ; une entrée sans le droit n'apparaît pas", async () => {
    afficher(["stock.saisir_entree"]);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(noms()).toContain("Stock");
    expect(noms()).toContain("Entrée");
    expect(noms()).not.toContain("Livrer");
    expect(noms()).not.toContain("Nouvelle commande");
    expect(noms()).not.toContain("Clients");
    expect(await screen.findByRole("status")).toBeDefined();
  });

  test("un écran se trouve par son nom, sans casse ni accent", () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("e");
    expect(noms()).toContain("Entrée");
    taper("ENTREE");
    expect(noms()).toEqual(["Entrée"]);
  });

  test("choisir un écran y mène, ferme la palette et porte le focus au contenu", async () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("livrer");
    fireEvent.click(screen.getByRole("option", { name: "Livrer" }));
    await waitFor(() => expect(palette()).toBeNull());
    expect(screen.getByTestId("lieu").textContent).toBe("/livrer");
    await waitFor(() => expect(document.activeElement?.id).toBe("contenu"));
  });
});

describe("recherches", () => {
  test("deux lettres : les articles et les clients, par leur route ; pas les commandes", async () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("su");
    await screen.findByRole("option", { name: "Fiche de SUC-001 Sucre 50 kg" });
    const routes = appels.map((adresse) => adresse.pathname);
    expect(routes).toContain("/api/articles");
    expect(routes).toContain("/api/clients");
    expect(routes).not.toContain("/api/commandes");
    const articles = appels.find((a) => a.pathname === "/api/articles")!;
    expect(articles.searchParams.get("recherche")).toBe("su");
    expect(articles.searchParams.get("par_page")).toBe("5");
    const clients = appels.find((a) => a.pathname === "/api/clients")!;
    expect(clients.searchParams.get("recherche")).toBe("su");
  });

  test("un chiffre : la commande par son numéro, le serveur le lit", async () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("12");
    await screen.findByRole("option", { name: "Ouvrir la commande CMD-12" });
    const commandes = appels.find((a) => a.pathname === "/api/commandes")!;
    expect(commandes.searchParams.get("numero")).toBe("12");
    expect(commandes.searchParams.get("par_page")).toBe("5");
  });

  test("ce que le serveur renvoie s'affiche tel quel, rien n'est filtré par l'écran", async () => {
    // Le serveur répond un article dont le nom ne contient pas le texte.
    reponses["/api/articles"] = page([{ ...SUCRE, nom: "Riz parfumé" }]);
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("zz");
    expect(
      await screen.findByRole("option", {
        name: "Fiche de SUC-001 Riz parfumé",
      }),
    ).toBeDefined();
  });

  test("un numéro refusé (422) : aucune commande, sans message", async () => {
    reponses["/api/commandes"] = {
      statut: 422,
      corps: { detail: "Numéro de commande invalide." },
    };
    reponses["/api/articles"] = page([]);
    reponses["/api/clients"] = page([]);
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("12x");
    expect(
      await screen.findByText("Aucun résultat pour « 12x »."),
    ).toBeDefined();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(within(palette()!).queryByText("Commandes")).toBeNull();
  });

  test("une route refusée (403) : sa sorte n'apparaît pas, sans message", async () => {
    reponses["/api/clients"] = {
      statut: 403,
      corps: { detail: "Vous n'avez pas le droit.", droit: "x" },
    };
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("su");
    await screen.findByRole("option", { name: "Fiche de SUC-001 Sucre 50 kg" });
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe("1 résultat."),
    );
    expect(within(palette()!).queryByText("Clients")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("une recherche qui échoue le dit sous sa sorte", async () => {
    reponses["/api/articles"] = { statut: 500, corps: { detail: "Erreur." } };
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("su");
    expect((await screen.findByRole("alert")).textContent).toBe(
      "La recherche ne répond pas. Vérifiez la connexion, puis retapez.",
    );
  });

  test("plus de résultats que la page : le total du serveur", async () => {
    reponses["/api/articles"] = page([SUCRE], 37);
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("su");
    expect(
      await screen.findByText("1 sur 37, précisez la recherche"),
    ).toBeDefined();
  });

  test("le nombre de résultats est annoncé", async () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("12");
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe("3 résultats."),
    );
  });
});

describe("gestes", () => {
  test.each([
    ["Fiche de SUC-001 Sucre 50 kg", "/articles/3"],
    ["Mouvements de SUC-001 Sucre 50 kg", "/rapports/mouvements?article=3"],
    ["Fiche de Awa Traoré", "/clients/7"],
    ["Rapport du client Awa Traoré", "/rapports/client?client=7"],
    ["Nouvelle commande pour Awa Traoré", "/commandes/nouvelle?client=7"],
    ["Ouvrir la commande CMD-12", "/commandes/12"],
    ["Livrer la commande CMD-12", "/commandes/12/livraison"],
    ["Retour sur la commande CMD-12", "/commandes/12/retours"],
  ])("« %s » mène à %s", async (nom, chemin) => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("12");
    fireEvent.click(await screen.findByRole("option", { name: nom }));
    await waitFor(() => expect(palette()).toBeNull());
    expect(screen.getByTestId("lieu").textContent).toBe(chemin);
  });

  test("sans les droits : ni fiche du client, ni commande pour lui, ni livrer, ni retour", async () => {
    afficher([]);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("12");
    await screen.findByRole("option", { name: "Ouvrir la commande CMD-12" });
    expect(noms()).toEqual(
      expect.arrayContaining([
        "Fiche de SUC-001 Sucre 50 kg",
        "Rapport du client Awa Traoré",
      ]),
    );
    for (const absent of [
      "Fiche de Awa Traoré",
      "Nouvelle commande pour Awa Traoré",
      "Livrer la commande CMD-12",
      "Retour sur la commande CMD-12",
    ]) {
      expect(noms()).not.toContain(absent);
    }
  });
});

describe("clavier", () => {
  test("↓ et ↑ parcourent les options, Entrée ouvre l'active", async () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    taper("12");
    await screen.findByRole("option", {
      name: "Retour sur la commande CMD-12",
    });
    const active = () =>
      document.getElementById(champ().getAttribute("aria-activedescendant")!);

    expect(active()?.getAttribute("aria-label")).toBe(
      "Fiche de SUC-001 Sucre 50 kg",
    );
    expect(active()?.getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(champ(), { key: "ArrowDown" });
    expect(active()?.getAttribute("aria-label")).toBe(
      "Mouvements de SUC-001 Sucre 50 kg",
    );
    fireEvent.keyDown(champ(), { key: "ArrowUp" });
    fireEvent.keyDown(champ(), { key: "ArrowUp" });
    // Au-dessus de la première, la dernière.
    expect(active()?.getAttribute("aria-label")).toBe(
      "Retour sur la commande CMD-12",
    );
    fireEvent.keyDown(champ(), { key: "Enter" });
    await waitFor(() => expect(palette()).toBeNull());
    expect(screen.getByTestId("lieu").textContent).toBe(
      "/commandes/12/retours",
    );
  });

  test("le champ est une combobox liée à sa liste", () => {
    afficher();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const liste = screen.getByRole("listbox", { name: "Résultats" });
    expect(champ().getAttribute("aria-controls")).toBe(liste.id);
    expect(champ().getAttribute("aria-expanded")).toBe("true");
  });
});
