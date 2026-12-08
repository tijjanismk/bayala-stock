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
  magasin,
  json,
  monter,
  nonConnecte,
  poserCookieCsrf,
  simuler,
} from "@/coque/essais";
import type { Moi } from "@/coque/moi";

// Garde de session, en-tête et menu selon les droits (E-1b ; T244, T265 à T269).

beforeEach(() => {
  poserCookieCsrf("jeton");
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  poserCookieCsrf(null);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function accueilDe(moi: Moi) {
  simuler({ "GET /api/moi": () => json(200, moi) });
  const monte = monter("/");
  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
  return monte;
}

function entreesDuMenu() {
  const barre = screen.getByRole("navigation", { name: "Menu principal" });
  return within(barre)
    .getAllByRole("link")
    .map((lien) => lien.textContent);
}

function tuiles() {
  const gestes = screen.getByRole("navigation", { name: "Gestes" });
  return within(gestes)
    .getAllByRole("link")
    .map((lien) => lien.querySelector(".font-bold")?.textContent);
}

test("le chargement reste visible jusqu'à la réponse de session", async () => {
  let repondre: (reponse: Response) => void = () => {};
  const reseau = simuler({
    "GET /api/moi": () =>
      new Promise<Response>((resolve) => {
        repondre = resolve;
      }),
  });
  monter("/");

  expect(screen.getByRole("status").textContent).toBe("Chargement…");
  expect(
    screen.queryByRole("navigation", { name: "Menu principal" }),
  ).toBeNull();

  await waitFor(() => expect(reseau.pour("GET /api/moi")).toHaveLength(1));
  repondre(json(200, magasin));
  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
  expect(screen.queryByText("Chargement…")).toBeNull();
});

test("sans session, l'application renvoie à l'écran de connexion", async () => {
  simuler({ "GET /api/moi": nonConnecte });
  const { routeur } = monter("/stock");

  await screen.findByRole("heading", { name: "Connexion" });
  expect(routeur.state.location.pathname).toBe("/connexion");
  expect(
    screen.queryByRole("navigation", { name: "Menu principal" }),
  ).toBeNull();
});

test("un serveur qui ne répond pas comme prévu se dit, et se réessaie", async () => {
  let essais = 0;
  simuler({
    "GET /api/moi": () =>
      ++essais === 1
        ? new Response("<h1>Server Error (500)</h1>", { status: 500 })
        : json(200, magasin),
  });
  monter("/");

  expect((await screen.findByRole("alert")).textContent).toMatch(
    /serveur ne répond pas comme prévu/,
  );
  // Aucune session inventée : ni menu ni tuiles.
  expect(
    screen.queryByRole("navigation", { name: "Menu principal" }),
  ).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
});

test("l'en-tête montre la personne connectée et le site courant", async () => {
  await accueilDe(magasin);

  const entete = screen.getByRole("banner");
  expect(within(entete).getByText("Awa Diarra")).toBeDefined();
  expect(within(entete).getByText("awa.diarra")).toBeDefined();
  // Le premier site écrivable non archivé, pas le premier lu (T267).
  expect(within(entete).getByText("Magasin Médine")).toBeDefined();
  expect(within(entete).getByText("Site courant :")).toBeDefined();
});

test("changer de magasin depuis l'en-tête prend le choix renvoyé par le serveur", async () => {
  const actuel: Moi = {
    ...magasin,
    magasin_courant: 1,
    magasins_autorises: [
      { id: 1, nom: "Magasin Médine" },
      { id: 4, nom: "Magasin du Centre" },
    ],
  };
  const reseau = simuler({
    "GET /api/moi": () => json(200, actuel),
    "POST /api/magasin-courant": () =>
      json(200, {
        ...actuel,
        magasin_courant: 4,
        sites: [{ ...actuel.sites[0], id: 4, nom: "Magasin du Centre" }],
      }),
  });
  monter("/");
  const choix: HTMLSelectElement = await screen.findByRole("combobox", {
    name: "Magasin courant",
  });
  expect(choix.value).toBe("1");
  fireEvent.change(choix, { target: { value: "4" } });
  await waitFor(() => expect(choix.value).toBe("4"));
  expect(reseau.pour("POST /api/magasin-courant")).toHaveLength(1);
});

describe("le menu et les tuiles n'affichent pas les gestes non permis", () => {
  test("gestionnaire de magasin : ni Correction (T244)", async () => {
    await accueilDe(magasin);

    expect(entreesDuMenu()).toEqual([
      "Accueil",
      "Commandes",
      "Nouvelle commande",
      "Livrer",
      "Retours",
      "Stock",
      "Entrée",
      "Déplacer de la marchandise",
      "Déplacements",
      "Articles",
      "Clients",
      "Rapports",
      "Bilan journalier du stock",
    ]);
    expect(tuiles()).toEqual([
      "Nouvelle commande",
      "Livrer",
      "Entrée",
      "Déplacer de la marchandise",
      "Déplacements",
      "Retour",
      "Stock",
      "Rapports",
    ]);
    expect(screen.queryByRole("link", { name: /Correction/ })).toBeNull();
  });

  test("gestionnaire de dépôt : ni saisie de commande ou de retour, ni clients ; Entrée en tête", async () => {
    await accueilDe(depot);

    // « Retours » est une liste lue sans droit (E-34), comme « Déplacements ».
    expect(entreesDuMenu()).toEqual([
      "Accueil",
      "Commandes",
      "Retours",
      "Stock",
      "Entrée",
      "Déplacer de la marchandise",
      "Déplacements",
      "Articles",
      "Rapports",
      "Bilan journalier du stock",
    ]);
    expect(
      screen.queryByRole("link", { name: "Nouvelle commande" }),
    ).toBeNull();
    expect(screen.queryByRole("link", { name: "Livrer" })).toBeNull();
    // Les colonnes des retours se règlent même sans droit d'administration.
    const parametres = screen.getByRole("button", { name: "Paramètres" });
    expect(parametres.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(parametres);
    expect(
      screen.getByRole("link", { name: "Colonnes des listes" }),
    ).toBeTruthy();
    expect(tuiles()).toEqual([
      "Entrée",
      "Déplacer de la marchandise",
      "Déplacements",
      "Stock",
      "Rapports",
    ]);
    const principale = screen
      .getByRole("navigation", { name: "Gestes" })
      .querySelector("li");
    expect(principale?.className).toContain("col-span-2");
    expect(principale?.textContent).toMatch(/^Entrée/);
  });

  test("un chef ne peut pas saisir de correction même avec l'ancien droit", async () => {
    await accueilDe(chef);
    expect(entreesDuMenu()).not.toContain("Correction");
    expect(tuiles()).not.toContain("Correction");
    expect(screen.queryByRole("link", { name: "Administration" })).toBeNull();
  });

  test("un superutilisateur peut ouvrir l'administration et saisir une correction", async () => {
    await accueilDe({ ...chef, superutilisateur: true, administration: true });
    expect(
      screen.getByRole("link", { name: "Administration" }).getAttribute("href"),
    ).toBe("/admin/");

    expect(entreesDuMenu()).toContain("Correction");
    expect(tuiles()).toEqual([
      "Nouvelle commande",
      "Livrer",
      "Entrée",
      "Déplacer de la marchandise",
      "Déplacements",
      "Retour",
      "Correction",
      "Stock",
      "Rapports",
    ]);
  });

  test("un superutilisateur sans statut équipe peut corriger le stock", async () => {
    await accueilDe({ ...chef, superutilisateur: true });
    expect(tuiles()).toContain("Correction");
    expect(screen.queryByRole("link", { name: "Administration" })).toBeNull();
  });
});

test("une correction appelée directement reste réservée au superutilisateur", async () => {
  const reseau = simuler({ "GET /api/moi": () => json(200, chef) });
  monter("/correction");
  expect((await screen.findByRole("alert")).textContent).toMatch(
    /réservée aux superutilisateurs/,
  );
  expect(reseau.pour("GET /api/sites")).toHaveLength(0);
});

test("la déconnexion ferme la session, vide le cache et ramène à l'écran de connexion", async () => {
  let connecte = true;
  const reseau = simuler({
    "GET /api/moi": () => (connecte ? json(200, chef) : nonConnecte()),
    "POST /api/deconnexion": () => {
      connecte = false;
      return new Response(null, { status: 204 });
    },
  });
  const { routeur, requetes } = monter("/");
  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
  await screen.findByText("Serveur et base en ligne");

  fireEvent.click(screen.getByRole("button", { name: "Se déconnecter" }));

  await screen.findByRole("heading", { name: "Connexion" });
  expect(routeur.state.location.pathname).toBe("/connexion");
  expect(
    reseau.pour("POST /api/deconnexion")[0].headers.get("X-CSRFToken"),
  ).toBe("jeton");
  // Plus rien de la personne précédente : la sonde n'est plus en cache,
  // /api/moi a été relu.
  expect(requetes.getQueryData(["sante"])).toBeUndefined();
  await waitFor(() => expect(reseau.pour("GET /api/moi")).toHaveLength(2));
  expect(screen.queryByText("Moussa Keïta")).toBeNull();
});

test("le tiroir du téléphone porte aussi « Se déconnecter »", async () => {
  await accueilDe(magasin);

  fireEvent.click(screen.getByRole("button", { name: "Menu" }));
  const tiroir = await screen.findByRole("dialog", { name: "Menu" });

  expect(within(tiroir).getByText("Awa Diarra")).toBeDefined();
  expect(
    within(tiroir).getByRole("button", { name: "Se déconnecter" }),
  ).toBeDefined();
});

test("une déconnexion qui échoue le dit, et la session reste ouverte", async () => {
  simuler({
    "GET /api/moi": () => json(200, magasin),
    "POST /api/deconnexion": () =>
      new Response("<h1>Server Error (500)</h1>", { status: 500 }),
  });
  const { routeur } = monter("/");
  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });

  fireEvent.click(screen.getByRole("button", { name: "Se déconnecter" }));

  expect((await screen.findByRole("alert")).textContent).toBe(
    "La déconnexion n'a pas abouti. Réessayez.",
  );
  expect(routeur.state.location.pathname).toBe("/");
});
