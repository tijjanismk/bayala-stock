import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import {
  afficher,
  detail,
  fauxServeur,
  json,
  MEDINE,
  SOGONIKO,
  UUID,
} from "@/transferts/essais";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LISTE_VIDE = () => json(200, { elements: [], total: 0 });

function actif(): HTMLElement {
  return document.activeElement as HTMLElement;
}

/** Au clavier : recherche, Entrée choisit, quantité, Entrée revient à la recherche. */
async function saisirLigne(code: string, nom: string, quantite: string) {
  fireEvent.change(actif(), { target: { value: code } });
  await screen.findByRole("option", { name: new RegExp(nom) });
  fireEvent.keyDown(actif(), { key: "Enter" });
  expect(actif()).toBe(
    screen.getByLabelText(`Quantité de ${nom}, en sac`, { selector: "input" }),
  );
  fireEvent.change(actif(), { target: { value: quantite } });
  fireEvent.keyDown(actif(), { key: "Enter" });
}

async function valider() {
  const bouton = screen.getByRole("button", { name: "Enregistrer l'envoi" });
  await act(async () => {
    fireEvent.submit(bouton.closest("form")!);
  });
}

async function preparer() {
  (await screen.findByRole("combobox", { name: "Ajouter un article" })).focus();
}

test("un envoi part avec sa destination, ses lignes et sa clé, puis s'annonce dans les envois", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "POST /api/transferts": () => json(201, detail(90, MEDINE, SOGONIKO)),
  });
  const routeur = afficher("/transferts/envoi");

  fireEvent.click(
    await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
  );
  await preparer();
  await saisirLigne("ART-01", "Article 01", "20");
  await saisirLigne("ART-02", "Article 02", "1 284,5");
  await valider();

  await screen.findByText("Envoi n° 90 enregistré");
  expect(
    screen.getByText("2 articles en transit vers le magasin Sogoniko."),
  ).toBeTruthy();
  expect(routeur.state.location.pathname).toBe("/transferts/envois");

  const envoi = requetes.find((r) => r.methode === "POST")!;
  expect(envoi.chemin).toBe("/api/transferts");
  expect(envoi.cle).toMatch(UUID);
  expect(envoi.corps).toEqual({
    site: 1,
    site_destination: SOGONIKO.id,
    date_reelle: null,
    lignes: [
      { article: 101, quantite: "20" },
      { article: 102, quantite: "1284.5" },
    ],
  });
});

test("les destinations : les autres sites lus, ni l'origine ni un site archivé", async () => {
  fauxServeur({ "GET /api/transferts": LISTE_VIDE }, [
    MEDINE,
    SOGONIKO,
    { ...SOGONIKO, id: 4, nom: "Fermé", archive: true },
  ]);
  afficher("/transferts/envoi");

  await screen.findByRole("radio", { name: "Magasin Sogoniko" });
  expect(
    screen
      .getAllByRole("radio")
      .map((radio) => radio.closest("label")?.textContent),
  ).toEqual(["Magasin Sogoniko"]);
});

test("sans destination, rien ne part et l'écran le dit", async () => {
  const requetes = fauxServeur({ "GET /api/transferts": LISTE_VIDE });
  afficher("/transferts/envoi");
  await preparer();
  await saisirLigne("ART-01", "Article 01", "5");
  await valider();

  expect((await screen.findByRole("alert")).textContent).toBe(
    "Choisissez la destination de l'envoi.",
  );
  expect(requetes.some((r) => r.methode === "POST")).toBe(false);
});

test("un refus de ligne du serveur s'affiche sous la ligne", async () => {
  fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "POST /api/transferts": () =>
      json(422, {
        detail: "Stock insuffisant.",
        lignes: [{ rang: 2, article_id: 102, message: "Il reste 3 sacs." }],
      }),
  });
  afficher("/transferts/envoi");
  fireEvent.click(
    await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
  );
  await preparer();
  await saisirLigne("ART-01", "Article 01", "1");
  await saisirLigne("ART-02", "Article 02", "9");
  await valider();

  const message = await screen.findByText("Il reste 3 sacs.");
  expect(message.getAttribute("role")).toBe("alert");
  expect(actif()).toBe(
    screen.getByLabelText("Quantité de Article 02, en sac", {
      selector: "input",
    }),
  );
});

test("un envoi coupé se fige ; le nouvel essai repart avec la même clé et le même corps", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "POST /api/transferts": [
      () => Promise.reject(new TypeError("coupure")),
      () => json(201, detail(90, MEDINE, SOGONIKO)),
    ],
  });
  afficher("/transferts/envoi");
  fireEvent.click(
    await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
  );
  await preparer();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();

  await screen.findByText("Réponse non reçue");
  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
  });

  await screen.findByText("Envoi n° 90 enregistré");
  const envois = requetes.filter((r) => r.methode === "POST");
  expect(envois).toHaveLength(2);
  expect(envois[1].cle).toBe(envois[0].cle);
  expect(envois[1].corps).toEqual(envois[0].corps);
});

test("le compte de mes envois en transit vient du serveur, pour le site d'origine", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": () => json(200, { elements: [], total: 3 }),
  });
  afficher("/transferts/envoi");

  await screen.findByRole("link", { name: "Mes envois en transit : 3" });
  await waitFor(() => {
    const lecture = requetes.find((r) => r.chemin === "/api/transferts")!;
    expect(lecture.query.get("sens")).toBe("envois");
    expect(lecture.query.get("site")).toBe("1");
  });
});
