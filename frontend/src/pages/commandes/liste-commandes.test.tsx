import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { components } from "@/api/schema";
import { json, magasin, monter, simuler } from "@/coque/essais";

const CLIENT = {
  id: 7,
  nom: "Awa Sidibé",
  quartier: "Médina Coura",
  telephone: "",
  archive: false,
};
const OUVERTE = {
  id: 42,
  numero: "CMD-42",
  client_id: CLIENT.id,
  client_nom: CLIENT.nom,
  client_quartier: CLIENT.quartier,
  magasin_id: 1,
  magasin_code: "MAG-MED",
  magasin_nom: "Médine",
  date_reelle: "2026-11-30T10:00:00Z",
  date_saisie: "2026-11-30T10:00:00Z",
  figee_le: null,
  soldee_le: null,
  reference: "FAC-18",
  nombre_lignes: 1,
  lignes_a_livrer: 1,
  livraison_commencee: false,
} satisfies components["schemas"]["CommandeResume"];
const SOLDEE = {
  ...OUVERTE,
  id: 41,
  numero: "CMD-41",
  magasin_id: 4,
  magasin_nom: "Faladié",
  soldee_le: OUVERTE.date_reelle,
  lignes_a_livrer: 0,
};

function serveur(
  lister: (query: URLSearchParams) => Response | Promise<Response> = () =>
    json(200, {
      elements: [OUVERTE, SOLDEE],
      total: 2,
      tri: "date_reelle",
      sens: "desc",
    }),
) {
  return simuler({
    "GET /api/moi": () => json(200, magasin),
    "GET /api/sites": () => json(200, magasin.sites),
    "GET /api/commandes": (requete) =>
      lister(new URL(requete.url).searchParams),
    "GET /api/commandes/41": () => json(200, { ...SOLDEE, lignes: [] }),
    "GET /api/clients": () => json(200, { elements: [CLIENT], total: 1 }),
    "GET /api/clients/7": () => json(200, CLIENT),
  });
}

beforeEach(() => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test("le menu ouvre la liste de tout le périmètre et chaque état mène à sa fiche", async () => {
  const reseau = serveur();
  const { routeur } = monter("/");
  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });

  const menu = within(
    screen.getByRole("navigation", { name: "Menu principal" }),
  );
  expect(menu.getByRole("link", { name: "Livrer" }).getAttribute("href")).toBe(
    "/livrer",
  );
  fireEvent.click(menu.getByRole("link", { name: "Commandes" }));
  expect(routeur.state.location.pathname).toBe("/commandes");
  const ouverte = await screen.findByRole("link", { name: "CMD-42" });
  const soldee = screen.getByRole("link", { name: "CMD-41" });
  expect(ouverte.getAttribute("href")).toBe("/commandes/42");
  expect(within(ouverte.closest("tr")!).getByText("Ouverte")).toBeTruthy();
  expect(within(soldee.closest("tr")!).getByText("Terminée")).toBeTruthy();
  expect(within(soldee.closest("tr")!).getByText("Faladié")).toBeTruthy();
  expect(
    screen
      .getByRole("columnheader", { name: "Date" })
      .getAttribute("aria-sort"),
  ).toBe("descending");
  const demandes = reseau.pour("GET /api/commandes");
  expect(Object.fromEntries(new URL(demandes[0].url).searchParams)).toEqual({
    etat: "toutes",
    page: "1",
    par_page: "50",
    tri: "date_reelle",
    sens: "desc",
  });

  fireEvent.click(soldee);
  await screen.findByRole("heading", { name: "Commande CMD-41" });
  expect(reseau.pour("GET /api/commandes/41")).toHaveLength(1);
});

test("la recherche envoie les cinq filtres au serveur et « Tout afficher » les efface", async () => {
  const lectures: Record<string, string>[] = [];
  serveur((query) => {
    lectures.push(Object.fromEntries(query));
    return json(200, {
      elements: [],
      total: 0,
      tri: "date_reelle",
      sens: "desc",
    });
  });
  monter("/commandes");
  await screen.findByText("Aucune commande à afficher.");

  fireEvent.change(screen.getByRole("combobox", { name: "Client" }), {
    target: { value: "Sidibé" },
  });
  fireEvent.click(await screen.findByRole("option", { name: /Awa Sidibé/ }));
  fireEvent.change(screen.getByLabelText("Numéro"), {
    target: { value: " CMD-42 " },
  });
  fireEvent.change(screen.getByLabelText("Référence"), {
    target: { value: " FAC " },
  });
  fireEvent.change(screen.getByLabelText("Du"), {
    target: { value: "2026-11-01" },
  });
  fireEvent.change(screen.getByLabelText("Au"), {
    target: { value: "2026-11-30" },
  });
  fireEvent.change(screen.getByLabelText("État"), {
    target: { value: "ouvertes" },
  });
  expect(lectures).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Chercher" }));
  await waitFor(() =>
    expect(lectures.at(-1)).toMatchObject({
      client: "7",
      numero: "CMD-42",
      reference: "FAC",
      depuis: "2026-11-01",
      jusqua: "2026-11-30",
      etat: "ouvertes",
      page: "1",
      sens: "desc",
    }),
  );
  await screen.findByText("Aucune commande pour ces filtres.");

  fireEvent.change(screen.getByLabelText("État"), {
    target: { value: "soldees" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Chercher" }));
  await waitFor(() => expect(lectures.at(-1)?.etat).toBe("soldees"));
  fireEvent.click(screen.getByRole("button", { name: "Tout afficher" }));
  expect(
    screen.getByRole<HTMLInputElement>("combobox", { name: "Client" }).value,
  ).toBe("");
  await waitFor(() => expect(lectures.at(-1)).toEqual(lectures[0]));
});

test("la pagination lit le total serveur et changer le tri revient en première page", async () => {
  const lectures: Record<string, string>[] = [];
  serveur((query) => {
    lectures.push(Object.fromEntries(query));
    return json(200, {
      elements: [query.get("page") === "2" ? SOLDEE : OUVERTE],
      total: 51,
      tri: query.get("tri"),
      sens: query.get("sens"),
    });
  });
  monter("/commandes");
  await screen.findByRole("link", { name: "CMD-42" });
  fireEvent.click(screen.getByRole("button", { name: "Suivante" }));
  await screen.findByRole("link", { name: "CMD-41" });
  expect(screen.getByText("Page 2 sur 2")).toBeTruthy();
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Suivante" })
      .disabled,
  ).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Précédente" }));
  await screen.findByRole("link", { name: "CMD-42" });
  fireEvent.click(screen.getByRole("button", { name: "Suivante" }));
  await screen.findByRole("link", { name: "CMD-41" });
  const client = screen.getByRole("button", { name: "Client" });
  fireEvent.click(client);
  await waitFor(() =>
    expect(
      screen
        .getByRole("columnheader", { name: "Client" })
        .getAttribute("aria-sort"),
    ).toBe("ascending"),
  );
  expect(lectures.at(-1)).toMatchObject({
    page: "1",
    tri: "client_nom",
    sens: "asc",
  });
  expect(screen.getByText("Page 1 sur 2")).toBeTruthy();
  fireEvent.click(client);
  await waitFor(() =>
    expect(
      screen
        .getByRole("columnheader", { name: "Client" })
        .getAttribute("aria-sort"),
    ).toBe("descending"),
  );
  expect(lectures.at(-1)).toMatchObject({
    page: "1",
    tri: "client_nom",
    sens: "desc",
  });
});

test("le chargement, le refus d'un filtre et la reprise après une erreur sont affichés", async () => {
  let repondre!: (reponse: Response) => void;
  serveur((query) =>
    query.has("numero")
      ? json(422, {
          detail: "Numéro invalide.",
          champs: { numero: "Saisissez un numéro de commande." },
        })
      : new Promise((resolve) => {
          repondre = resolve;
        }),
  );
  monter("/commandes");
  await screen.findByText("Chargement des commandes…");
  await act(async () =>
    repondre(json(503, { detail: "Service indisponible." })),
  );
  await screen.findByText("Service indisponible.");
  fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
  await screen.findByText("Chargement des commandes…");
  await act(async () =>
    repondre(
      json(200, { elements: [], total: 0, tri: "date_reelle", sens: "desc" }),
    ),
  );
  await screen.findByText("Aucune commande à afficher.");
  fireEvent.change(screen.getByLabelText("Numéro"), {
    target: { value: "invalide" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Chercher" }));
  await screen.findByText("Saisissez un numéro de commande.");
  expect(screen.getByLabelText("Numéro").getAttribute("aria-invalid")).toBe(
    "true",
  );
  expect(screen.getByRole("alert").textContent).toContain("Numéro invalide.");
});

test.each(["", "?client=7"])(
  "le lien de Nouvelle commande est direct sans saisie (%s)",
  async (parametres) => {
    serveur();
    const { routeur } = monter(`/commandes/nouvelle${parametres}`);
    await screen.findByLabelText(/^Référence/);
    if (parametres)
      await screen.findByRole("button", { name: "Changer de client" });
    fireEvent.click(screen.getByRole("link", { name: "Liste des commandes" }));
    await screen.findByRole("heading", { name: "Commandes" });
    expect(routeur.state.location.pathname).toBe("/commandes");
    expect(screen.queryByRole("dialog")).toBeNull();
  },
);

test("une saisie en cours est conservée après annulation et perdue seulement après confirmation", async () => {
  serveur();
  const { routeur } = monter("/commandes/nouvelle");
  const reference = await screen.findByLabelText(/^Référence/);
  const lien = screen.getByRole("link", { name: "Liste des commandes" });
  const avantFermeture = () =>
    window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
  expect(avantFermeture()).toBe(true);
  fireEvent.change(reference, { target: { value: "FAC-72" } });
  expect(avantFermeture()).toBe(false);
  lien.focus();
  fireEvent.click(lien);
  let dialogue = within(
    await screen.findByRole("dialog", { name: "Quitter la saisie ?" }),
  );
  fireEvent.click(
    dialogue.getByRole("button", { name: "Continuer la saisie" }),
  );
  await waitFor(() => expect(document.activeElement).toBe(lien));
  expect((reference as HTMLInputElement).value).toBe("FAC-72");
  expect(routeur.state.location.pathname).toBe("/commandes/nouvelle");

  const menu = within(
    screen.getByRole("navigation", { name: "Menu principal" }),
  );
  fireEvent.click(menu.getByRole("link", { name: "Commandes" }));
  dialogue = within(
    await screen.findByRole("dialog", { name: "Quitter la saisie ?" }),
  );
  fireEvent.click(dialogue.getByRole("button", { name: "Quitter la saisie" }));
  await screen.findByRole("heading", { name: "Commandes" });
  expect(avantFermeture()).toBe(true);
});
