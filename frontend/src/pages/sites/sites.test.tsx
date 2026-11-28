import {
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { chef, json, monter, simuler } from "@/coque/essais";
import {
  afficher,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";
import type { Site } from "@/pages/sites/donnees";

// Critères d'E-13, sur le réseau simulé des routes d'A-14.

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
      const depot = within(ligne).queryByText(/^Dépôt de /);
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

  fireEvent.click(screen.getByLabelText(/^Dépôt/));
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
  expect(screen.getByText("Dépôt de Magasin Kati")).toBeDefined();
  // Le code généré par le serveur s'affiche, en texte, dans la liste.
  const ligne = screen
    .getByRole("link", { name: "Dépôt Kati 1" })
    .closest("tr") as HTMLElement;
  expect(within(ligne).getByText("DEP-002")).toBeDefined();
});

test("un magasin se crée sans rattachement ni code ; le serveur rend le code", async () => {
  const reseau = simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
    "POST /api/sites": () => reponseJson(201, KATI),
  });
  afficher(routes, "/sites/nouveau");

  expect(screen.queryByLabelText("Magasin de rattachement")).toBeNull();
  // Aucun champ code : le serveur le génère (ADR 0017, M-16).
  expect(screen.queryByLabelText(/code/i)).toBeNull();
  expect(screen.getAllByRole("textbox")).toHaveLength(1);
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Magasin Kati" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  expect(
    await screen.findByText("Site Magasin Kati enregistré, code MAG-002."),
  ).toBeDefined();
  expect(await reseau.pour("POST /api/sites")[0].json()).toEqual({
    nom: "Magasin Kati",
    nature: "magasin",
  });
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

test("un doublon refusé par le serveur s'affiche sous son champ, en alert", async () => {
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
  expect(message.closest('[role="alert"]')?.id).toBe("erreur-site-nom");
  expect(screen.getByLabelText("Nom").getAttribute("aria-invalid")).toBe(
    "true",
  );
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
        detail: "« magasin » : Un dépôt doit être rattaché à un magasin.",
        champs: { magasin: "Un dépôt doit être rattaché à un magasin." },
      }),
  });
  afficher(routes, "/sites/nouveau");

  fireEvent.click(screen.getByLabelText(/^Dépôt/));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer le site" }));

  const message = await screen.findByText(
    "Un dépôt doit être rattaché à un magasin.",
  );
  expect(message.closest('[role="alert"]')?.id).toBe("erreur-site-magasin");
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
  const groupes = [...barre.children].map((groupe) => [
    groupe.querySelector("p")?.textContent ?? null,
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

test("« Paramètres » vient en dernier : les sites et les trois imports", async () => {
  const groupes = await groupesDuMenu([
    ...chef.droits,
    ...DROITS_DES_PARAMETRES,
  ]);
  expect(groupes.at(-1)).toEqual([
    "Paramètres",
    "Sites",
    "Import des articles",
    "Import des clients",
    "Import du stock initial",
  ]);
  // Les imports ont quitté leurs anciens groupes.
  const ailleurs = groupes.slice(0, -1).flat();
  expect(ailleurs.filter((t) => t?.startsWith("Import"))).toEqual([]);
});

test("« Paramètres » disparaît sans aucun de ses droits ; chaque entrée garde le sien", async () => {
  const sans = (await groupesDuMenu(chef.droits)).flat();
  expect(sans).not.toContain("Paramètres");
  const seulImport = await groupesDuMenu([
    ...chef.droits,
    "stock.importer_stock_initial",
  ]);
  expect(seulImport.at(-1)).toEqual(["Paramètres", "Import du stock initial"]);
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
  expect(screen.getByText("1 magasin et 1 dépôt")).toBeDefined();
});
