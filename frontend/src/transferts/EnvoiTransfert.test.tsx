import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";
import {
  afficher,
  BADALABOUGOU,
  DEPOT,
  detail,
  fauxServeur,
  json,
  MEDINE,
  resume,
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

  await screen.findByText("Envoi ENV-90 enregistré");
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

test("les destinations viennent de leur route : un site non lu en est, l'origine non", async () => {
  const requetes = fauxServeur({ "GET /api/transferts": LISTE_VIDE }, [MEDINE]);
  afficher("/transferts/envoi");

  await screen.findByRole("radio", { name: "Magasin Badalabougou" });
  expect(
    screen
      .getAllByRole("radio")
      .map((radio) => radio.closest("label")?.textContent),
  ).toEqual(["Dépôt Médine 1", "Magasin Sogoniko", "Magasin Badalabougou"]);
  expect(
    requetes.some((r) => r.chemin === "/api/transferts/destinations"),
  ).toBe(true);
});

test("un gestionnaire d'un seul site envoie vers un site qu'il ne lit pas", async () => {
  const requetes = fauxServeur(
    {
      "GET /api/transferts": LISTE_VIDE,
      "POST /api/transferts": () => json(201, detail(90, MEDINE, BADALABOUGOU)),
    },
    [MEDINE],
  );
  afficher("/transferts/envoi");
  fireEvent.click(
    await screen.findByRole("radio", { name: "Magasin Badalabougou" }),
  );
  await preparer();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();

  await screen.findByText(
    "2 articles en transit vers le magasin Badalabougou.",
  );
  expect(requetes.find((r) => r.methode === "POST")!.corps).toMatchObject({
    site: MEDINE.id,
    site_destination: BADALABOUGOU.id,
  });
});

test("sans autre site ouvert, l'écran le dit ; un refus de la route aussi", async () => {
  fauxServeur(
    { "GET /api/transferts": LISTE_VIDE },
    [MEDINE],
    [{ id: 1, code: "MED", nom: "Médine", nature: "magasin" }],
  );
  afficher("/transferts/envoi");
  expect(
    (await screen.findByText(/il n'y a nulle part où envoyer/)).closest(
      "[role=alert]",
    ),
  ).not.toBeNull();
  cleanup();

  fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "GET /api/transferts/destinations": () =>
      json(403, {
        detail: "Vous n'avez pas le droit d'envoyer un transfert.",
        droit: "stock.envoyer_transfert",
      }),
  });
  afficher("/transferts/envoi");
  await screen.findByText("Vous n'avez pas le droit d'envoyer un transfert.");
});

test("sans destination, rien ne part et l'écran le dit", async () => {
  const requetes = fauxServeur({ "GET /api/transferts": LISTE_VIDE });
  afficher("/transferts/envoi");
  await preparer();
  await saisirLigne("ART-01", "Article 01", "5");
  await valider();

  const bandeau = await screen.findByRole("alert");
  expect(bandeau.textContent).toContain("1 point à corriger");
  expect(
    within(bandeau)
      .getByRole("link", {
        name: "Destination : Choisissez la destination de l'envoi.",
      })
      .getAttribute("href"),
  ).toBe("#destination-0");
  expect(
    document.getElementById("destination-erreur")?.getAttribute("role"),
  ).toBeNull();
  expect(requetes.some((r) => r.methode === "POST")).toBe(false);
});

test("un refus de ligne du serveur s'affiche sous la ligne", async () => {
  fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "POST /api/transferts": () =>
      json(422, {
        detail: "Stock insuffisant : disponible 3, manque 6.",
        lignes: [
          {
            rang: 2,
            article_id: 102,
            message: "Stock insuffisant : disponible 3, manque 6.",
          },
        ],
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

  await screen.findByText("1 point à corriger avant d'enregistrer");
  const fautive = screen.getByLabelText("Quantité de Article 02, en sac", {
    selector: "input",
  });
  const message = document.getElementById(
    fautive.getAttribute("aria-describedby")!,
  )!;
  expect(message.textContent).toBe(
    "Stock insuffisant : disponible 3, manque 6.",
  );
  attendreSousLeChamp(message, fautive.id, "Ligne 2, Article 02");
  expect(actif()).toBe(fautive);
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

  await screen.findByText("Envoi ENV-90 enregistré");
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

test("après un envoi depuis le deuxième site, la liste s'ouvre sur ce site ; l'annonce part quand on change de site", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": ({ query }) =>
      json(200, {
        elements: query.get("site") === "2" ? [resume(90, DEPOT, MEDINE)] : [],
        total: query.get("site") === "2" ? 1 : 0,
      }),
    "POST /api/transferts": () => json(201, detail(90, DEPOT, MEDINE)),
  });
  afficher("/transferts/envoi");
  fireEvent.change(await screen.findByLabelText("Départ"), {
    target: { value: String(DEPOT.id) },
  });
  fireEvent.click(await screen.findByRole("radio", { name: "Magasin Médine" }));
  await preparer();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();

  await screen.findByText("Envoi ENV-90 enregistré");
  expect(await screen.findByRole("link", { name: /Vers Médine/ })).toBeTruthy();
  expect(screen.getByText(/Partis du dépôt Médine 1/)).toBeTruthy();
  expect(
    requetes
      .filter(
        (r) =>
          r.chemin === "/api/transferts" && r.query.get("sens") === "envois",
      )
      .at(-1)!
      .query.get("site"),
  ).toBe("2");

  fireEvent.change(screen.getByLabelText("Site"), {
    target: { value: String(MEDINE.id) },
  });
  await screen.findByText("Aucun envoi de ce site n'attend sa réception.");
  expect(screen.queryByText("Envoi ENV-90 enregistré")).toBeNull();
});

test("un envoi sans ligne part au serveur, qui le refuse ; l'écran le dit", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "POST /api/transferts": () =>
      json(422, { detail: "Un envoi porte au moins un article." }),
  });
  afficher("/transferts/envoi");
  fireEvent.click(
    await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
  );
  await valider();

  await screen.findByText("Un envoi porte au moins un article.");
  expect(requetes.find((r) => r.methode === "POST")!.corps).toMatchObject({
    lignes: [],
  });
});

test("un double clic n'envoie qu'une fois", async () => {
  let repondre: (reponse: Response) => void = () => {};
  const requetes = fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "POST /api/transferts": () =>
      new Promise<Response>((resolve) => {
        repondre = resolve;
      }),
  });
  afficher("/transferts/envoi");
  fireEvent.click(
    await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
  );
  await preparer();
  await saisirLigne("ART-01", "Article 01", "4");
  const formulaire = screen
    .getByRole("button", { name: "Enregistrer l'envoi" })
    .closest("form")!;
  await act(async () => {
    fireEvent.submit(formulaire);
    fireEvent.submit(formulaire);
  });
  await act(async () => {
    repondre(json(201, detail(90, MEDINE, SOGONIKO)));
  });

  await screen.findByText("Envoi ENV-90 enregistré");
  expect(requetes.filter((r) => r.methode === "POST")).toHaveLength(1);
});

test("un 5xx sur l'envoi fige la saisie : l'envoi est peut-être enregistré", async () => {
  fauxServeur({
    "GET /api/transferts": LISTE_VIDE,
    "POST /api/transferts": () =>
      json(502, { detail: "Passerelle en erreur." }),
  });
  afficher("/transferts/envoi");
  fireEvent.click(
    await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
  );
  await preparer();
  await saisirLigne("ART-01", "Article 01", "4");
  await valider();

  await screen.findByText("Envoi en suspens");
  expect(
    screen.getByRole("button", { name: "Réessayer le même envoi" }),
  ).toBeTruthy();
  expect(
    screen.getByText(/L'envoi est peut-être déjà enregistré\./),
  ).toBeTruthy();
  expect(screen.queryByText(/enregistrée/)).toBeNull();

  fireEvent.click(
    screen.getByRole("button", { name: "Abandonner cette saisie" }),
  );
  expect(
    screen.getByText(
      "L'envoi est peut-être enregistré. Vérifiez dans Mes envois en transit avant de le refaire.",
    ),
  ).toBeTruthy();
});
