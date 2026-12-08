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
import { chef, json, monter, simuler } from "@/coque/essais";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";
import {
  afficher,
  attendreSousLeChamp,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";
import type { Site } from "@/pages/sites/donnees";

// Critères d'E-13, sur le réseau simulé des routes d'A-14.

// E-37 : les gestes d'archivage sont cachés à l'écran ; ce fichier garde leurs
// tests, l'interrupteur forcé à vrai. Le cas caché : `archivage-cache.test.tsx`.
vi.mock("@/pages/referentiels/DialogueArchivage", async (original) => ({
  ...(await original<
    typeof import("@/pages/referentiels/DialogueArchivage")
  >()),
  ARCHIVAGE_A_L_ECRAN: true,
}));

const site = (s: Partial<Site> & Pick<Site, "id" | "code" | "nom">): Site => ({
  nature: "magasin",
  magasin: null,
  archive: false,
  ecriture: true,
  ...s,
});

const MEDINE = site({ id: 1, code: "MAG-MED", nom: "Magasin Médine" });
const KATI = site({ id: 2, code: "MAG-002", nom: "Magasin Kati" });
const DEP_KATI = site({
  id: 5,
  code: "DEP-002",
  nom: "Dépôt Kati 1",
  nature: "depot",
  magasin: 2,
});
const DEP_MEDINE = site({
  id: 3,
  code: "DEP-MED1",
  nom: "Dépôt Médine 1",
  nature: "depot",
  magasin: 1,
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** Noms des sites dans l'ordre des lignes, les dépôts marqués « ↳ ». */
function lignes() {
  const tableau = screen.getByRole("table");
  return within(tableau)
    .getAllByRole("rowheader")
    .map((cellule) => {
      const ligne = cellule.closest("tr") as HTMLElement;
      const depot = within(ligne).queryByText(/^Entrepôt de /);
      return `${depot ? "↳ " : ""}${cellule.textContent}`;
    });
}

test("un dépôt se crée sous son magasin et apparaît sous lui dans la liste", async () => {
  let sites = [DEP_MEDINE, KATI, MEDINE];
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, sites),
    "POST /api/sites": () => {
      sites = [...sites, DEP_KATI];
      return reponseJson(201, DEP_KATI);
    },
  });
  const routeur = afficher(routes, "/sites/nouveau");

  fireEvent.click(screen.getByLabelText(/^Entrepôt/));
  const choix = await screen.findByLabelText("Magasin de rattachement");
  await waitFor(() =>
    expect(within(choix).getAllByRole("option")).toHaveLength(3),
  );
  fireEvent.change(choix, { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Dépôt Kati 1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  expect(
    await screen.findByText("Site Dépôt Kati 1 enregistré, code DEP-002."),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/sites");
  const [envoi] = reseau.pour("POST /api/sites");
  expect(await envoi.json()).toEqual({
    nom: "Dépôt Kati 1",
    nature: "depot",
    magasin: 2,
  });
  await waitFor(() =>
    expect(lignes()).toEqual([
      "Magasin Kati",
      "↳ Dépôt Kati 1",
      "Magasin Médine",
      "↳ Dépôt Médine 1",
    ]),
  );
  expect(screen.getByText("Entrepôt de Magasin Kati")).toBeDefined();
  // Le code généré par le serveur s'affiche, en texte, dans la liste.
  const ligne = screen
    .getByRole("link", { name: "Dépôt Kati 1" })
    .closest("tr") as HTMLElement;
  expect(within(ligne).getByText("DEP-002")).toBeDefined();
});

// E-28 (ADR 0023) : un magasin se crée avec son réglage et son premier entrepôt.

const REGLAGE = "Ce magasin vend aussi son propre stock";
const NOM_ENTREPOT = "Nom de son premier entrepôt (facultatif)";
const OUI = /^Oui : il vend aussi/;
const NON = /^Non : tout sort de ses entrepôts/;
const ENTREPOT_KATI = site({
  id: 6,
  code: "DEP-003",
  nom: "Entrepôt Magasin Kati",
  nature: "depot",
  magasin: 2,
});

/** Les deux choix du réglage, dans l'ordre de l'écran. */
function choixDuReglage() {
  const groupe = screen.getByRole("radiogroup", { name: REGLAGE });
  return within(groupe).getAllByRole("radio") as HTMLInputElement[];
}

/** La création d'un magasin remplie : son nom, puis « Non » au réglage. */
function remplirMagasinKati() {
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Magasin Kati" },
  });
  fireEvent.click(screen.getByLabelText(NON));
}

test("E-28 : un magasin se crée en un geste avec son réglage et son premier entrepôt ; les deux sites sont annoncés", async () => {
  let sites = [MEDINE];
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, sites),
    "POST /api/sites": () => {
      const cree = { ...KATI, vend_son_stock: false };
      sites = [...sites, cree, ENTREPOT_KATI];
      return reponseJson(201, { ...cree, depot: ENTREPOT_KATI });
    },
  });
  const routeur = afficher(routes, "/sites/nouveau");

  expect(screen.queryByLabelText("Magasin de rattachement")).toBeNull();
  // Aucun champ code : le serveur le génère (ADR 0017, M-16).
  expect(screen.queryByLabelText(/code/i)).toBeNull();
  // Deux choix, aucun coché d'avance.
  expect(choixDuReglage().map((choix) => choix.checked)).toEqual([
    false,
    false,
  ]);
  expect(screen.getByLabelText(OUI)).toBe(choixDuReglage()[0]);
  expect(screen.getByLabelText(NON)).toBe(choixDuReglage()[1]);
  // Le nom du premier entrepôt est proposé d'après celui du magasin (T805).
  const entrepot = screen.getByLabelText(NOM_ENTREPOT) as HTMLInputElement;
  expect(entrepot.value).toBe("");
  remplirMagasinKati();
  expect(entrepot.value).toBe("Entrepôt Magasin Kati");
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  // Les deux sites créés sont annoncés, chacun avec son code.
  const titre = await screen.findByText(
    "Site Magasin Kati enregistré, code MAG-002.",
  );
  expect(
    within(titre.closest('[role="status"]') as HTMLElement).getByText(
      "Son premier entrepôt, Entrepôt Magasin Kati, est enregistré aussi, code DEP-003.",
    ),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/sites");
  // Un seul envoi pour les deux sites.
  const envois = reseau.pour("POST /api/sites");
  expect(envois).toHaveLength(1);
  expect(await envois[0].json()).toEqual({
    nom: "Magasin Kati",
    nature: "magasin",
    vend_son_stock: false,
    nom_depot: "Entrepôt Magasin Kati",
  });
  await waitFor(() =>
    expect(lignes()).toEqual([
      "Magasin Kati",
      "↳ Entrepôt Magasin Kati",
      "Magasin Médine",
    ]),
  );
});

test("E-28 : le nom du premier entrepôt se modifie et ne suit plus celui du magasin ; vidé, il ne part pas", async () => {
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
    "POST /api/sites": () =>
      reponseJson(201, {
        ...KATI,
        vend_son_stock: true,
        depot: { ...ENTREPOT_KATI, nom: "Entrepôt de la gare" },
      }),
  });
  afficher(routes, "/sites/nouveau");

  const entrepot = screen.getByLabelText(NOM_ENTREPOT) as HTMLInputElement;
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Magasin" },
  });
  fireEvent.change(entrepot, { target: { value: "Entrepôt de la gare" } });
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Magasin Kati" },
  });
  expect(entrepot.value).toBe("Entrepôt de la gare");
  fireEvent.click(screen.getByLabelText(OUI));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));
  expect(
    await screen.findByText(
      "Son premier entrepôt, Entrepôt de la gare, est enregistré aussi, code DEP-003.",
    ),
  ).toBeDefined();
  expect(await reseau.pour("POST /api/sites")[0].json()).toEqual({
    nom: "Magasin Kati",
    nature: "magasin",
    vend_son_stock: true,
    nom_depot: "Entrepôt de la gare",
  });
  cleanup();

  // Vidé : le champ reste vide, rien ne part pour lui, le serveur le nomme.
  afficher(routes, "/sites/nouveau");
  remplirMagasinKati();
  const vide = screen.getByLabelText(NOM_ENTREPOT) as HTMLInputElement;
  fireEvent.change(vide, { target: { value: "" } });
  expect(vide.value).toBe("");
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));
  await screen.findByText("Site Magasin Kati enregistré, code MAG-002.");
  expect(await reseau.pour("POST /api/sites")[1].json()).toEqual({
    nom: "Magasin Kati",
    nature: "magasin",
    vend_son_stock: false,
  });
});

test("E-28 : sans choix, le réglage part vide ; le refus du serveur s'affiche sous lui, compté par le bandeau", async () => {
  const REFUS = "Ce champ ne peut pas être vide.";
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
    "POST /api/sites": () =>
      reponseJson(422, {
        detail: `« vend_son_stock » : ${REFUS}`,
        champs: { vend_son_stock: REFUS },
      }),
  });
  afficher(routes, "/sites/nouveau");

  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Magasin Kati" },
  });
  // L'écran ne juge rien : aucun choix n'est fait à la place de l'utilisateur.
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  const message = await screen.findByText(REFUS);
  expect(message.id).toBe("site-vend_son_stock-erreur");
  expect(message.closest('[role="alert"]')).toBeNull();
  const groupe = screen.getByRole("radiogroup", { name: REGLAGE });
  expect(groupe.contains(message)).toBe(true);
  expect(groupe.getAttribute("aria-invalid")).toBe("true");
  expect(groupe.getAttribute("aria-describedby")).toBe(message.id);
  for (const choix of choixDuReglage()) {
    expect(choix.getAttribute("aria-describedby")).toBe(message.id);
    expect(choix.checked).toBe(false);
  }
  const bandeau = screen
    .getByText("1 point à corriger avant d'enregistrer")
    .closest('[role="alert"]') as HTMLElement;
  expect(
    within(bandeau).getByRole("link", { name: `${REGLAGE} : ${REFUS}` }),
  ).toHaveProperty("hash", "#site-vend_son_stock");
  await waitFor(() => expect(document.activeElement).toBe(choixDuReglage()[0]));
  expect(
    (await reseau.pour("POST /api/sites")[0].json()).vend_son_stock,
  ).toBeNull();
});

test("E-28 : un nom d'entrepôt refusé par le serveur s'affiche sous son champ", async () => {
  simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
    "POST /api/sites": () =>
      reponseJson(422, {
        detail: "« nom_depot » : Ce nom existe déjà.",
        champs: { nom_depot: "Ce nom existe déjà." },
      }),
  });
  afficher(routes, "/sites/nouveau");

  remplirMagasinKati();
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  const message = await screen.findByText("Ce nom existe déjà.");
  attendreSousLeChamp(message, "site-nom_depot", "Nom de son premier entrepôt");
  await waitFor(() =>
    expect(document.activeElement).toBe(screen.getByLabelText(NOM_ENTREPOT)),
  );
  // Rien n'est annoncé : le serveur n'a créé aucun des deux sites.
  expect(screen.queryByText(/enregistré/)).toBeNull();
});

test("E-28 : un dépôt n'a ni réglage ni nom de premier entrepôt", async () => {
  simulerReseau({ "GET /api/sites": () => reponseJson(200, [MEDINE]) });
  afficher(routes, "/sites/nouveau");

  expect(screen.getByRole("radiogroup", { name: REGLAGE })).toBeDefined();
  fireEvent.click(screen.getByLabelText(/^Entrepôt/));
  expect(screen.queryByRole("radiogroup", { name: REGLAGE })).toBeNull();
  expect(screen.queryByLabelText(NOM_ENTREPOT)).toBeNull();
});

// E-28 : la fiche dit le réglage en mots ; seul le superutilisateur le change.

const MEDINE_OUI = { ...MEDINE, vend_son_stock: true };
const KATI_NON = { ...KATI, vend_son_stock: false };
const VEND = "Ce magasin vend aussi son propre stock.";
const NE_VEND_PAS =
  "Ce magasin ne vend pas son propre stock : tout sort de ses entrepôts.";

/** La fiche ouverte dans une session, telle que `/api/moi` la dit. */
function afficherEnSession(adresse: string, superutilisateur: boolean) {
  const requetes = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  const session: SessionOuverte = {
    moi: {
      ...chef,
      droits: [...chef.droits, "referentiels.gerer_sites"],
      superutilisateur,
    },
    site: null,
    deconnecter: async () => null,
  };
  render(
    <QueryClientProvider client={requetes}>
      <ContexteSession.Provider value={session}>
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
    </QueryClientProvider>,
  );
  return routeur;
}

test("E-28 : la fiche dit le réglage en mots ; sans superutilisateur, il ne se montre pas en écriture", async () => {
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE_OUI, KATI_NON, DEP_KATI]),
    "PATCH /api/sites/2": () =>
      reponseJson(200, { ...KATI_NON, nom: "Magasin de Kati" }),
  });
  afficherEnSession("/sites/1", false);
  await screen.findByRole("heading", { name: "Magasin Médine" });
  expect(screen.getByText(VEND, { selector: "dd" })).toBeDefined();
  expect(screen.queryByRole("radio")).toBeNull();
  expect(screen.queryByRole("radiogroup")).toBeNull();
  cleanup();

  afficherEnSession("/sites/2", false);
  await screen.findByRole("heading", { name: "Magasin Kati" });
  expect(screen.getByText(NE_VEND_PAS, { selector: "dd" })).toBeDefined();
  expect(screen.queryByRole("radio")).toBeNull();
  // Le nom se modifie toujours, et lui seul part.
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Magasin de Kati" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));
  await screen.findByText("Site Magasin de Kati enregistré.");
  expect(await reseau.pour("PATCH /api/sites/2")[0].json()).toEqual({
    nom: "Magasin de Kati",
  });
  cleanup();

  // Un entrepôt n'a pas ce réglage : la fiche n'en dit rien, même au superutilisateur.
  afficherEnSession("/sites/5", true);
  await screen.findByRole("heading", { name: "Dépôt Kati 1" });
  expect(screen.queryByText("Stock propre")).toBeNull();
  expect(screen.queryByRole("radio")).toBeNull();
});

test("E-28 : le superutilisateur change le réglage ; il part seul, et la fiche le redit", async () => {
  let lu = MEDINE_OUI;
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [lu, DEP_MEDINE]),
    "PATCH /api/sites/1": () => {
      lu = { ...MEDINE_OUI, vend_son_stock: false };
      return reponseJson(200, lu);
    },
  });
  afficherEnSession("/sites/1", true);

  await screen.findByRole("heading", { name: "Magasin Médine" });
  expect(screen.getByText(VEND, { selector: "dd" })).toBeDefined();
  // Le réglage enregistré est coché d'avance.
  expect(choixDuReglage().map((choix) => choix.checked)).toEqual([true, false]);
  fireEvent.click(screen.getByLabelText(NON));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  expect(
    await screen.findByText("Site Magasin Médine enregistré."),
  ).toBeDefined();
  const envois = reseau.pour("PATCH /api/sites/1");
  expect(envois).toHaveLength(1);
  expect(await envois[0].json()).toEqual({ vend_son_stock: false });
  await screen.findByText(NE_VEND_PAS, { selector: "dd" });
  expect(choixDuReglage().map((choix) => choix.checked)).toEqual([false, true]);
});

test("E-28 : le refus du serveur pour le réglage (stock restant) s'affiche sous lui", async () => {
  const REFUS =
    "« MAG-MED — Magasin Médine » a encore du stock : videz-le vers ses entrepôts avant de dire qu'il ne vend pas son propre stock.";
  simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE_OUI, DEP_MEDINE]),
    "PATCH /api/sites/1": () =>
      reponseJson(422, {
        detail: `« vend_son_stock » : ${REFUS}`,
        champs: { vend_son_stock: REFUS },
      }),
  });
  afficherEnSession("/sites/1", true);

  fireEvent.click(await screen.findByLabelText(NON));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  const message = await screen.findByText(REFUS);
  expect(message.id).toBe("site-vend_son_stock-erreur");
  expect(message.closest('[role="alert"]')).toBeNull();
  const groupe = screen.getByRole("radiogroup", { name: REGLAGE });
  expect(groupe.contains(message)).toBe(true);
  expect(groupe.getAttribute("aria-invalid")).toBe("true");
  const bandeau = screen
    .getByText("1 point à corriger avant d'enregistrer")
    .closest('[role="alert"]') as HTMLElement;
  expect(
    within(bandeau).getByRole("link", { name: `${REGLAGE} : ${REFUS}` }),
  ).toHaveProperty("hash", "#site-vend_son_stock");
  await waitFor(() => expect(document.activeElement).toBe(choixDuReglage()[0]));
  // Rien n'a changé : la fiche dit toujours le réglage enregistré.
  expect(screen.getByText(VEND, { selector: "dd" })).toBeDefined();
});

test("E-28 : superutilisateur, rien de changé : rien ne part", async () => {
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE_OUI, DEP_MEDINE]),
  });
  afficherEnSession("/sites/1", true);

  fireEvent.click(await screen.findByLabelText(NON));
  fireEvent.click(screen.getByLabelText(OUI));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));
  expect(
    await screen.findByText("Rien n'a changé : il n'y a rien à enregistrer."),
  ).toBeDefined();
  expect(reseau.pour("PATCH /api/sites/1")).toHaveLength(0);
});

test("le code et la nature ne sont pas modifiables à l'écran ; seul le nom part", async () => {
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE, DEP_MEDINE]),
    "PATCH /api/sites/3": () =>
      reponseJson(200, { ...DEP_MEDINE, nom: "Dépôt Médine A" }),
  });
  afficher(routes, "/sites/3");

  await screen.findByRole("heading", { name: "Dépôt Médine 1" });
  // Un seul champ : le nom. Le code, la nature et le magasin sont du texte.
  expect(screen.getAllByRole("textbox")).toHaveLength(1);
  expect(screen.queryByLabelText("Code")).toBeNull();
  expect(screen.queryByRole("radio")).toBeNull();
  expect(screen.queryByRole("combobox")).toBeNull();
  expect(screen.getByText("DEP-MED1", { selector: "dd" })).toBeDefined();
  expect(screen.getByText("Magasin Médine (MAG-MED)")).toBeDefined();

  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Dépôt Médine A" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));
  expect(
    await screen.findByText("Site Dépôt Médine A enregistré."),
  ).toBeDefined();
  expect(await reseau.pour("PATCH /api/sites/3")[0].json()).toEqual({
    nom: "Dépôt Médine A",
  });
});

test("un doublon refusé par le serveur s'affiche sous son champ, compté par le bandeau", async () => {
  simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
    "POST /api/sites": () =>
      reponseJson(422, {
        detail: "« nom » : Ce nom existe déjà.",
        champs: { nom: "Ce nom existe déjà." },
      }),
  });
  afficher(routes, "/sites/nouveau");

  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Magasin Médine" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  const message = await screen.findByText("Ce nom existe déjà.");
  attendreSousLeChamp(message, "site-nom", "Nom");
  await waitFor(() =>
    expect(document.activeElement).toBe(screen.getByLabelText("Nom")),
  );
});

test("un refus sur le code, champ que l'écran n'a pas, s'affiche en tête", async () => {
  simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
    "POST /api/sites": () =>
      reponseJson(422, {
        detail: "« code » : Ce code existe déjà.",
        champs: { code: "Ce code existe déjà." },
      }),
  });
  afficher(routes, "/sites/nouveau");

  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  const message = await screen.findByText("Ce code existe déjà.");
  expect(message.closest('[role="alert"]')?.id).toBe("site-refus");
});

test("un dépôt sans magasin part tel quel ; le refus va sous la liste des magasins", async () => {
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
    "POST /api/sites": () =>
      reponseJson(422, {
        detail: "« magasin » : Un entrepôt doit être rattaché à un magasin.",
        champs: { magasin: "Un entrepôt doit être rattaché à un magasin." },
      }),
  });
  afficher(routes, "/sites/nouveau");

  fireEvent.click(screen.getByLabelText(/^Entrepôt/));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  const message = await screen.findByText(
    "Un entrepôt doit être rattaché à un magasin.",
  );
  attendreSousLeChamp(message, "site-magasin", "Magasin de rattachement");
  expect((await reseau.pour("POST /api/sites")[0].json()).magasin).toBeNull();
  await waitFor(() =>
    expect(document.activeElement).toBe(
      screen.getByLabelText("Magasin de rattachement"),
    ),
  );
});

test("l'archivage se confirme avant d'être envoyé ; un refus s'affiche dans la fenêtre", async () => {
  let essai = 0;
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE, DEP_MEDINE]),
    "PATCH /api/sites/1": () =>
      ++essai === 1
        ? reponseJson(422, {
            detail:
              "« MAG-MED — Magasin Médine » a encore du stock : on ne l'archive pas.",
          })
        : reponseJson(200, { ...MEDINE, archive: true }),
  });
  const routeur = afficher(routes, "/sites/1");

  fireEvent.click(
    await screen.findByRole("button", { name: "Archiver ce site…" }),
  );
  let fenetre = await screen.findByRole("dialog", {
    name: "Archiver Magasin Médine ?",
  });
  expect(reseau.pour("PATCH /api/sites/1")).toHaveLength(0);
  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Garder le site" }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(reseau.pour("PATCH /api/sites/1")).toHaveLength(0);

  fireEvent.click(screen.getByRole("button", { name: "Archiver ce site…" }));
  fenetre = await screen.findByRole("dialog");
  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Archiver le site" }),
  );
  const refus = await within(fenetre).findByText(
    "« MAG-MED — Magasin Médine » a encore du stock : on ne l'archive pas.",
  );
  expect(refus.closest('[role="alert"]')).not.toBeNull();
  expect(screen.getByRole("dialog")).toBeDefined();

  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Archiver le site" }),
  );
  expect(await screen.findByText("Site Magasin Médine archivé.")).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/sites");
  const envois = reseau.pour("PATCH /api/sites/1");
  expect(envois).toHaveLength(2);
  expect(await envois[1].json()).toEqual({ archive: true });
});

/** Les groupes du menu affiché pour ces droits : titre, puis ses entrées. */
async function groupesDuMenu(droits: string[]) {
  simuler({ "GET /api/moi": () => json(200, { ...chef, droits }) });
  monter("/");
  const barre = await screen.findByRole("navigation", {
    name: "Menu principal",
  });
  const parametres = within(barre).queryByRole("button", {
    name: "Paramètres",
  });
  if (parametres?.getAttribute("aria-expanded") === "false") {
    fireEvent.click(parametres);
  }
  const groupes = [...barre.children].map((groupe) => [
    groupe.querySelector("p, button")?.textContent ?? null,
    ...within(groupe as HTMLElement)
      .getAllByRole("link")
      .map((lien) => lien.textContent),
  ]);
  cleanup();
  return groupes;
}

const DROITS_DES_PARAMETRES = [
  "referentiels.gerer_sites",
  "referentiels.importer_referentiels",
  "stock.importer_stock_initial",
];

test("l'entrée « Sites » est absente du menu sans le droit", async () => {
  const sans = (await groupesDuMenu(chef.droits)).flat();
  expect(sans).not.toContain("Sites");
  const avec = (
    await groupesDuMenu([...chef.droits, "referentiels.gerer_sites"])
  ).flat();
  expect(avec).toContain("Sites");
});

test("« Paramètres » vient en dernier : colonnes, sites et imports", async () => {
  const groupes = await groupesDuMenu([
    ...chef.droits,
    ...DROITS_DES_PARAMETRES,
  ]);
  expect(groupes.at(-1)).toEqual([
    "Paramètres",
    "Colonnes des listes",
    "Sites",
    "Import des articles",
    "Import des clients",
    "Import du stock initial",
  ]);
  // Les imports ont quitté leurs anciens groupes.
  const ailleurs = groupes.slice(0, -1).flat();
  expect(ailleurs.filter((t) => t?.startsWith("Import"))).toEqual([]);
});

test("« Paramètres » garde les préférences de colonnes et filtre les autres entrées", async () => {
  const sans = await groupesDuMenu(chef.droits);
  expect(sans.at(-1)).toEqual(["Paramètres", "Colonnes des listes"]);
  const seulImport = await groupesDuMenu([
    ...chef.droits,
    "stock.importer_stock_initial",
  ]);
  expect(seulImport.at(-1)).toEqual([
    "Paramètres",
    "Colonnes des listes",
    "Import du stock initial",
  ]);
});

test("un site archivé reste dans la liste, avec son état en mots", async () => {
  simulerReseau({
    "GET /api/sites": () =>
      reponseJson(200, [MEDINE, { ...DEP_MEDINE, archive: true }]),
  });
  afficher(routes, "/sites");
  await waitFor(() =>
    expect(lignes()).toEqual(["Magasin Médine", "↳ Dépôt Médine 1"]),
  );
  const ligne = screen
    .getByRole("link", { name: "Dépôt Médine 1" })
    .closest("tr") as HTMLElement;
  expect(within(ligne).getByText("Archivé")).toBeDefined();
  expect(screen.getByText("1 magasin et 1 entrepôt")).toBeDefined();
});
