import {
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
  chef,
  depot,
  json,
  monter,
  nonConnecte,
  poserCookieCsrf,
  simuler,
} from "@/coque/essais";
import type { Moi } from "@/coque/moi";
import { CLE_DERNIERS_OUVERTS } from "@/coque/palette/derniers";

// E-44, dans l'application entière (garde de session comprise) : derniers
// ouverts de la palette, gestes Entrée et Correction sur un article trouvé,
// liste vidée quand la session se ferme. Réseau simulé.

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
  lignes: [],
};

const page = (elements: unknown[]) =>
  json(200, { elements, total: elements.length });

type Repondeur = Parameters<typeof simuler>[0][string];

/** L'application avec `moi` ; chaque fiche répond par défaut. */
function reseau(moi: Moi, autres: Record<string, Repondeur> = {}) {
  return simuler({
    "GET /api/moi": () => json(200, moi),
    "GET /api/articles/3": () => json(200, SUCRE),
    "GET /api/clients/7": () => json(200, AWA),
    "GET /api/commandes/12": () => json(200, CMD_12),
    "GET /api/articles": () => page([SUCRE]),
    "GET /api/clients": () => page([]),
    "GET /api/commandes": () => page([]),
    ...autres,
  });
}

function garder(fiches: unknown) {
  window.localStorage.setItem(CLE_DERNIERS_OUVERTS, JSON.stringify(fiches));
}

const garde = () =>
  JSON.parse(window.localStorage.getItem(CLE_DERNIERS_OUVERTS) ?? "null");

const TROIS = [
  { sorte: "commande", id: 12 },
  { sorte: "client", id: 7 },
  { sorte: "article", id: 3 },
];

beforeEach(() => {
  window.localStorage.clear();
  poserCookieCsrf("jeton");
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  poserCookieCsrf(null);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  window.localStorage.clear();
});

async function ouvrirLaPalette() {
  await screen.findByRole("button", { name: "Rechercher" });
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  return screen.findByRole("dialog", { name: "Rechercher" });
}

const options = () =>
  within(screen.getByRole("listbox", { name: "Résultats" })).queryAllByRole(
    "option",
  );

/** Les options du groupe « Derniers ouverts », par leur nom. */
function derniers(): string[] {
  const groupe = screen.queryByRole("group", { name: "Derniers ouverts" });
  if (!groupe) return [];
  return within(groupe)
    .getAllByRole("option")
    .map((option) => option.getAttribute("aria-label") ?? "");
}

describe("une fiche compte comme ouverte quand le serveur l'a rendue", () => {
  test.each([
    ["/articles/3", "article", 3],
    ["/clients/7", "client", 7],
    ["/commandes/12", "commande", 12],
  ])("%s", async (adresse, sorte, id) => {
    reseau(chef);
    monter(adresse);
    await waitFor(() => expect(garde()).toEqual([{ sorte, id }]));
  });

  test("une fiche refusée ou introuvable n'entre pas dans la liste", async () => {
    reseau(chef, {
      "GET /api/commandes/12": () =>
        json(404, { detail: "Commande inconnue." }),
    });
    monter("/commandes/12");
    await screen.findByText(/inconnue/i);
    expect(garde()).toBeNull();
  });

  test("la fiche rouverte remonte en tête", async () => {
    garder([
      { sorte: "client", id: 7 },
      { sorte: "article", id: 3 },
    ]);
    reseau(chef);
    monter("/articles/3");
    await waitFor(() =>
      expect(garde()).toEqual([
        { sorte: "article", id: 3 },
        { sorte: "client", id: 7 },
      ]),
    );
  });
});

describe("la palette vide", () => {
  test("montre les derniers ouverts en tête, dans l'ordre, noms relus au serveur", async () => {
    garder(TROIS);
    const appels = reseau(chef);
    monter("/");
    await ouvrirLaPalette();

    await waitFor(() =>
      expect(derniers()).toEqual([
        "Ouvrir la commande CMD-12",
        "Fiche de Awa Traoré",
        "Fiche de SUC-001 Sucre 50 kg",
      ]),
    );
    // Avant les écrans.
    expect(options()[0].getAttribute("aria-label")).toBe(
      "Ouvrir la commande CMD-12",
    );
    expect(options()[3].getAttribute("aria-label")).toBe("Accueil");
    for (const route of [
      "GET /api/commandes/12",
      "GET /api/clients/7",
      "GET /api/articles/3",
    ]) {
      expect(appels.pour(route)).toHaveLength(1);
    }
    // Le compte annoncé les inclut.
    const ecrans = options().length - 3;
    expect(screen.getByRole("status").textContent).toBe(
      `${ecrans + 3} résultats.`,
    );
  });

  test("rien de gardé : pas de groupe, aucun appel", async () => {
    const appels = reseau(chef);
    monter("/");
    await ouvrirLaPalette();
    expect(derniers()).toEqual([]);
    expect(appels.recues.some((requete) => /\/\d+$/.test(requete.url))).toBe(
      false,
    );
  });

  test.each([403, 404])(
    "une fiche que le serveur refuse (%i) disparaît de la palette et du poste",
    async (statut) => {
      garder(TROIS);
      reseau(chef, {
        "GET /api/commandes/12": () =>
          json(statut, { detail: "Commande inconnue." }),
      });
      monter("/");
      await ouvrirLaPalette();

      await waitFor(() =>
        expect(derniers()).toEqual([
          "Fiche de Awa Traoré",
          "Fiche de SUC-001 Sucre 50 kg",
        ]),
      );
      expect(garde()).toEqual([
        { sorte: "client", id: 7 },
        { sorte: "article", id: 3 },
      ]);
    },
  );

  test("une panne (500) cache la fiche cette fois, sans l'oublier", async () => {
    garder(TROIS);
    reseau(chef, {
      "GET /api/clients/7": () => new Response("<h1>500</h1>", { status: 500 }),
    });
    monter("/");
    await ouvrirLaPalette();

    await waitFor(() =>
      expect(derniers()).toEqual([
        "Ouvrir la commande CMD-12",
        "Fiche de SUC-001 Sucre 50 kg",
      ]),
    );
    expect(garde()).toEqual(TROIS);
  });

  test("rouverte, une fiche dont la relecture échoue se cache, même déjà lue", async () => {
    garder(TROIS);
    let enPanne = false;
    reseau(chef, {
      "GET /api/clients/7": () =>
        enPanne
          ? new Response("<h1>500</h1>", { status: 500 })
          : json(200, AWA),
    });
    monter("/");
    await ouvrirLaPalette();
    await waitFor(() => expect(derniers()).toHaveLength(3));
    fireEvent.keyDown(screen.getByRole("combobox", { name: "Rechercher" }), {
      key: "Escape",
    });
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Rechercher" })).toBeNull(),
    );

    enPanne = true;
    await ouvrirLaPalette();
    await waitFor(() =>
      expect(derniers()).toEqual([
        "Ouvrir la commande CMD-12",
        "Fiche de SUC-001 Sucre 50 kg",
      ]),
    );
    expect(garde()).toEqual(TROIS);
  });

  test("une fiche qui arrive après une flèche ne déplace pas l'option active", async () => {
    garder([{ sorte: "article", id: 3 }]);
    let repondre: (reponse: Response) => void = () => {};
    reseau(chef, {
      "GET /api/articles/3": () =>
        new Promise<Response>((resoudre) => {
          repondre = resoudre;
        }),
    });
    monter("/");
    await ouvrirLaPalette();
    const champ = screen.getByRole("combobox", { name: "Rechercher" });
    const active = () =>
      document
        .getElementById(champ.getAttribute("aria-activedescendant") ?? "")
        ?.getAttribute("aria-label");

    fireEvent.keyDown(champ, { key: "ArrowDown" });
    const choisie = active();
    expect(choisie).toBe(options()[1].getAttribute("aria-label"));

    repondre(json(200, SUCRE));
    await waitFor(() =>
      expect(derniers()).toEqual(["Fiche de SUC-001 Sucre 50 kg"]),
    );
    expect(active()).toBe(choisie);
  });

  test("dès qu'on tape, les derniers ouverts s'effacent", async () => {
    garder(TROIS);
    reseau(chef);
    monter("/");
    await ouvrirLaPalette();
    await waitFor(() => expect(derniers()).toHaveLength(3));

    fireEvent.change(screen.getByRole("combobox", { name: "Rechercher" }), {
      target: { value: "st" },
    });
    expect(derniers()).toEqual([]);
  });

  test("choisir une fiche des derniers ouverts y mène", async () => {
    garder(TROIS);
    reseau(chef);
    const { routeur } = monter("/");
    await ouvrirLaPalette();

    fireEvent.click(
      await screen.findByRole("option", { name: "Ouvrir la commande CMD-12" }),
    );
    await waitFor(() =>
      expect(routeur.state.location.pathname).toBe("/commandes/12"),
    );
  });

  test("sans le droit des clients, le client des derniers ouverts mène à son rapport", async () => {
    garder([{ sorte: "client", id: 7 }]);
    reseau(depot);
    monter("/");
    await ouvrirLaPalette();
    await waitFor(() =>
      expect(derniers()).toEqual(["Rapport du client Awa Traoré"]),
    );
  });
});

describe("gestes Entrée et Correction sur un article trouvé", () => {
  test.each([
    ["Entrée de SUC-001 Sucre 50 kg", "/entree?article=3"],
    ["Correction de SUC-001 Sucre 50 kg", "/correction?article=3"],
  ])("« %s » mène à %s", async (nom, chemin) => {
    reseau(
      { ...chef, superutilisateur: true },
      { "GET /api/sites": () => json(200, []) },
    );
    const { routeur } = monter("/");
    await ouvrirLaPalette();
    fireEvent.change(screen.getByRole("combobox", { name: "Rechercher" }), {
      target: { value: "su" },
    });
    fireEvent.click(await screen.findByRole("option", { name: nom }));
    await waitFor(() =>
      expect(
        routeur.state.location.pathname + routeur.state.location.search,
      ).toBe(chemin),
    );
  });

  test("le chef peut saisir une entrée, la correction requiert un superutilisateur", async () => {
    reseau(chef);
    monter("/");
    await ouvrirLaPalette();
    fireEvent.change(screen.getByRole("combobox", { name: "Rechercher" }), {
      target: { value: "su" },
    });
    await screen.findByRole("option", {
      name: "Entrée de SUC-001 Sucre 50 kg",
    });
    expect(
      screen.queryByRole("option", {
        name: "Correction de SUC-001 Sucre 50 kg",
      }),
    ).toBeNull();
  });
});

describe("la liste se vide quand la session se ferme", () => {
  test("à la déconnexion", async () => {
    garder(TROIS);
    let connecte = true;
    reseau(chef, {
      "GET /api/moi": () => (connecte ? json(200, chef) : nonConnecte()),
      "POST /api/deconnexion": () => {
        connecte = false;
        return new Response(null, { status: 204 });
      },
    });
    monter("/");
    fireEvent.click(
      await screen.findByRole("button", { name: "Se déconnecter" }),
    );
    await screen.findByRole("heading", { name: "Connexion" });
    expect(window.localStorage.getItem(CLE_DERNIERS_OUVERTS)).toBeNull();
  });

  test("quand le serveur ne connaît plus la session (expirée, fermée ailleurs)", async () => {
    garder(TROIS);
    simuler({ "GET /api/moi": nonConnecte });
    monter("/");
    await screen.findByRole("heading", { name: "Connexion" });
    expect(window.localStorage.getItem(CLE_DERNIERS_OUVERTS)).toBeNull();
  });

  test("à la connexion, même arrivée tout droit sur la page de connexion", async () => {
    garder(TROIS);
    let connecte = false;
    reseau(chef, {
      "GET /api/moi": () => (connecte ? json(200, chef) : nonConnecte()),
      "POST /api/connexion": () => {
        connecte = true;
        return json(200, chef);
      },
    });
    monter("/connexion");
    await screen.findByRole("heading", { name: "Connexion" });
    // Pas de garde de session sur cette page : la liste est encore là.
    expect(garde()).toEqual(TROIS);
    fireEvent.change(screen.getByLabelText("Identifiant"), {
      target: { value: "moussa.keita" },
    });
    fireEvent.change(screen.getByLabelText("Mot de passe"), {
      target: { value: "secret-d-essai" },
    });
    fireEvent.click(screen.getByRole("button", { name: /connecter/i }));
    await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
    expect(window.localStorage.getItem(CLE_DERNIERS_OUVERTS)).toBeNull();
  });

  test("une déconnexion qui échoue garde la liste : la session reste ouverte", async () => {
    garder(TROIS);
    reseau(chef, {
      "POST /api/deconnexion": () =>
        new Response("<h1>Server Error (500)</h1>", { status: 500 }),
    });
    monter("/");
    fireEvent.click(
      await screen.findByRole("button", { name: "Se déconnecter" }),
    );
    await screen.findByRole("alert");
    expect(garde()).toEqual(TROIS);
  });
});
