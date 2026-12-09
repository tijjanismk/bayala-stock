import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import type { components } from "@/api/schema";
import { chef, monter, simuler } from "@/coque/essais";
import { MENU, menuPermis } from "@/coque/menu";
import {
  afficher,
  ENTREPOT,
  fauxServeur,
  json,
  MEDINE,
  moiAvec,
  SOGONIKO,
  UUID,
} from "@/deplacements/essais";
import { ecartLisible, refusParArticle } from "@/inventaires/donnees";
import {
  A_RECOMPTER,
  clos,
  DROIT_SAISIR,
  DROIT_VALIDER,
  inventaire,
  ligne,
  refusee,
  reponseDeValidation,
  validee,
} from "@/inventaires/essais";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";

// Écrans de l'inventaire (E-33, ADR 0025) : liste d'un site par état, ouvrir,
// compter et recompter une ligne, valider, clore ; lien de menu. Réseau simulé.

beforeEach(() => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

type CorpsComptage = components["schemas"]["Comptage"];
type CorpsOuverture = components["schemas"]["Ouverture"];

const LISTE = "GET /api/inventaires";
const OUVERTURE = "POST /api/inventaires";
const LECTURE = "GET /api/inventaires/3";
const COMPTAGE = "POST /api/inventaires/3/lignes";
const VALIDATION = "POST /api/inventaires/3/validation";
const CLOTURE = "POST /api/inventaires/3/cloture";

const SANS_DROIT_VALIDER = {
  detail: "Vous n'avez pas le droit de valider un inventaire.",
  droit: DROIT_VALIDER,
};
const SANS_DROIT_SAISIR = {
  detail: "Vous n'avez pas le droit d'ouvrir un inventaire.",
  droit: DROIT_SAISIR,
};
const CLE_PRISE = { detail: "Cette clé a déjà servi à un autre geste." };

const tous = () => moiAvec(DROIT_SAISIR, DROIT_VALIDER);

function actif(): HTMLElement {
  return document.activeElement as HTMLElement;
}

function page(elements: unknown[], total = elements.length) {
  return json(200, { elements, total });
}

/** Le résumé d'un inventaire, comme la liste le rend (sans ses lignes). */
function resume(detail: ReturnType<typeof inventaire>) {
  return Object.fromEntries(
    Object.entries(detail).filter(([cle]) => cle !== "lignes"),
  );
}

function quantiteComptee(): HTMLInputElement {
  return screen.getByRole("textbox", { name: /^Quantité comptée/ });
}

/** Au clavier : la recherche trouve l'article, Entrée le choisit. */
async function choisirArticle(code: string, nom: string) {
  const recherche = await screen.findByRole("combobox", {
    name: "Article à compter",
  });
  recherche.focus();
  fireEvent.change(recherche, { target: { value: code } });
  await screen.findByRole("option", { name: new RegExp(nom) });
  fireEvent.keyDown(recherche, { key: "Enter" });
  await waitFor(() => expect(actif()).toBe(quantiteComptee()));
}

/** Entrée dans la quantité envoie le comptage (le formulaire de la ligne). */
async function envoyerLeComptage() {
  await act(async () => {
    fireEvent.submit(quantiteComptee().closest("form")!);
  });
}

/** « Valider l'inventaire », puis sa confirmation (règle 5). */
async function validerEtConfirmer() {
  fireEvent.click(
    await screen.findByRole("button", { name: "Valider l'inventaire" }),
  );
  const fenetre = await screen.findByRole("dialog", {
    name: "Valider l'inventaire CPT-3",
  });
  await act(async () => {
    fireEvent.click(
      within(fenetre).getByRole("button", { name: "Confirmer la validation" }),
    );
  });
}

function tableDesLignes() {
  return within(screen.getByRole("table", { name: "Articles comptés" }));
}

describe("la liste des inventaires d'un site", () => {
  test("les inventaires ouverts du site courant se lisent d'abord ; le filtre par état passe au serveur", async () => {
    const ouvert = inventaire([ligne(1), validee(ligne(2))]);
    const ancien = clos(inventaire([validee(ligne(1))], 2));
    const serveur = fauxServeur({
      [LISTE]: ({ query }) =>
        query.get("etat") === "clos"
          ? page([resume(ancien)])
          : query.get("etat") === "tous"
            ? page([resume(ouvert), resume(ancien)])
            : page([resume(ouvert)]),
    });
    const routeur = afficher("/inventaires", tous());

    await screen.findByRole("heading", { name: "Inventaires", level: 1 });
    const lien = await screen.findByRole("link", {
      name: /Inventaire CPT-3, Médine/,
    });
    expect(lien.getAttribute("href")).toBe("/inventaires/3");
    expect(lien.textContent).toContain("ouvert le 03/12/2026 08 h 15 par awa");
    expect(lien.textContent).toContain("2 articles comptés, dont 1 validé");
    expect(within(lien).getByText("Ouvert")).toBeTruthy();
    const premiere = serveur.pour(LISTE)[0];
    expect(premiere.query.get("site")).toBe(String(MEDINE.id));
    expect(premiere.query.get("etat")).toBe("ouvert");
    expect(
      screen
        .getByRole("link", { name: "Ouverts" })
        .getAttribute("aria-current"),
    ).toBe("page");

    fireEvent.click(screen.getByRole("link", { name: "Clos" }));
    const closLu = await screen.findByRole("link", {
      name: /Inventaire CPT-2, Médine/,
    });
    expect(closLu.textContent).toContain("clos le 03/12/2026 11 h 00");
    expect(closLu.textContent).toContain("par moussa");
    expect(routeur.state.location.search).toBe("?etat=clos");
    expect(serveur.pour(LISTE).at(-1)!.query.get("etat")).toBe("clos");
    expect(screen.queryByRole("link", { name: /CPT-3/ })).toBeNull();

    fireEvent.click(screen.getByRole("link", { name: "Tous" }));
    await screen.findByRole("link", { name: /CPT-3/ });
    expect(screen.getByRole("link", { name: /CPT-2/ })).toBeTruthy();
    expect(serveur.pour(LISTE).at(-1)!.query.get("etat")).toBe("tous");
  });

  test("un autre site se choisit dans la liste : il passe au serveur et reste dans l'adresse ; l'écran dit « entrepôt »", async () => {
    const serveur = fauxServeur({ [LISTE]: () => page([]) });
    const routeur = afficher("/inventaires", tous());

    await screen.findByText("Aucun inventaire ouvert sur ce site.");
    const site = screen.getByLabelText("Site") as HTMLSelectElement;
    expect([...site.options].map((option) => option.textContent)).toEqual([
      "Magasin Médine",
      "Entrepôt Médine 1",
      "Magasin Sogoniko",
    ]);
    fireEvent.change(site, { target: { value: String(ENTREPOT.id) } });

    await waitFor(() =>
      expect(serveur.pour(LISTE).at(-1)!.query.get("site")).toBe(
        String(ENTREPOT.id),
      ),
    );
    expect(routeur.state.location.search).toBe(`?site=${ENTREPOT.id}`);
    expect(document.body.textContent).not.toMatch(/dép[oô]t/i);
  });

  test("une liste refusée par le serveur dit son message ; une liste longue dit combien elle en montre", async () => {
    fauxServeur({
      [LISTE]: [
        () => json(403, { detail: "Ce site n'est pas dans votre périmètre." }),
        () => page([resume(inventaire())], 120),
      ],
    });
    const routeur = afficher("/inventaires?site=9", tous());

    await screen.findByText("La liste ne se charge pas");
    expect(
      screen.getByText("Ce site n'est pas dans votre périmètre."),
    ).toBeTruthy();
    // Un site hors du périmètre ne s'ouvre pas d'ici.
    expect(
      screen.queryByRole("button", { name: "Ouvrir un inventaire" }),
    ).toBeNull();

    await act(async () => {
      await routeur.navigate("/inventaires");
    });
    await screen.findByText("Les 1 inventaires les plus récents sur 120.");
  });
});

describe("ouvrir un inventaire", () => {
  test("« Ouvrir un inventaire » envoie le site et sa clé, puis mène à la fiche, qui l'annonce", async () => {
    const ouvert = inventaire();
    const serveur = fauxServeur({
      [LISTE]: () => page([]),
      [OUVERTURE]: () => json(201, ouvert),
      [LECTURE]: () => json(200, ouvert),
    });
    const routeur = afficher("/inventaires", tous());

    fireEvent.click(
      await screen.findByRole("button", { name: "Ouvrir un inventaire" }),
    );

    await screen.findByText("Inventaire CPT-3 ouvert");
    expect(routeur.state.location.pathname).toBe("/inventaires/3");
    expect(
      screen.getByRole("heading", { name: "Inventaire CPT-3", level: 1 }),
    ).toBeTruthy();
    const envois = serveur.pour(OUVERTURE);
    expect(envois).toHaveLength(1);
    expect(envois[0].cle).toMatch(UUID);
    expect(envois[0].corps).toEqual({
      site: MEDINE.id,
    } satisfies CorpsOuverture);
  });

  test("un double appui n'ouvre qu'une fois ; après une coupure, le même envoi repart sous la même clé", async () => {
    let couper: () => void = () => {};
    const ouvert = inventaire();
    const serveur = fauxServeur({
      [LISTE]: () => page([]),
      [OUVERTURE]: [
        () =>
          new Promise<Response>((_, rejeter) => {
            couper = () => rejeter(new TypeError("coupure"));
          }),
        () => json(201, ouvert),
      ],
      [LECTURE]: () => json(200, ouvert),
    });
    afficher("/inventaires", tous());

    const bouton = await screen.findByRole("button", {
      name: "Ouvrir un inventaire",
    });
    fireEvent.click(bouton);
    fireEvent.click(bouton);
    await waitFor(() => expect(serveur.pour(OUVERTURE)).toHaveLength(1));
    await act(async () => couper());
    await screen.findByText("Réponse non reçue");
    expect(
      screen.queryByRole("button", { name: "Ouvrir un inventaire" }),
    ).toBeNull();

    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
    await screen.findByText("Inventaire CPT-3 ouvert");
    const [premier, second, ...autres] = serveur.pour(OUVERTURE);
    expect(autres).toEqual([]);
    expect(second.cle).toBe(premier.cle);
    expect(second.corps).toEqual(premier.corps);
  });

  test("le refus du serveur pour le site se lit sous « Site » ; le renvoi qui suit part sous une clé neuve", async () => {
    const REFUS =
      "Le magasin Médine ne vend pas son propre stock : il n'a pas d'inventaire.";
    const ouvert = inventaire([], 3, ENTREPOT);
    const serveur = fauxServeur({
      [LISTE]: () => page([]),
      [OUVERTURE]: [
        () => json(422, { detail: REFUS, champs: { site: REFUS } }),
        () => json(201, ouvert),
      ],
      [LECTURE]: () => json(200, ouvert),
    });
    afficher("/inventaires", tous());

    fireEvent.click(
      await screen.findByRole("button", { name: "Ouvrir un inventaire" }),
    );
    attendreSousLeChamp(
      await screen.findByText(REFUS),
      "site-inventaire",
      "Site",
    );
    await waitFor(() => expect(actif().id).toBe("site-inventaire"));

    // Un autre site : le refus du premier ne le suit pas.
    fireEvent.change(screen.getByLabelText("Site"), {
      target: { value: String(ENTREPOT.id) },
    });
    await waitFor(() => expect(screen.queryByText(REFUS)).toBeNull());
    expect(screen.queryByRole("alert")).toBeNull();

    fireEvent.click(
      screen.getByRole("button", { name: "Ouvrir un inventaire" }),
    );
    await screen.findByText("Inventaire CPT-3 ouvert");
    const [premier, second] = serveur.pour(OUVERTURE);
    expect(second.corps).toEqual({ site: ENTREPOT.id });
    expect(second.cle).toMatch(UUID);
    expect(second.cle).not.toBe(premier.cle);
  });

  test("un 403 et un 409 de l'ouverture se disent en mots", async () => {
    fauxServeur({
      [LISTE]: () => page([]),
      [OUVERTURE]: [
        () => json(403, SANS_DROIT_SAISIR),
        () => json(409, CLE_PRISE),
      ],
    });
    afficher("/inventaires", tous());

    const bouton = await screen.findByRole("button", {
      name: "Ouvrir un inventaire",
    });
    fireEvent.click(bouton);
    const refus = await screen.findByRole("alert");
    expect(refus.textContent).toContain("Rien n'est enregistré");
    expect(refus.textContent).toContain(SANS_DROIT_SAISIR.detail);

    fireEvent.click(bouton);
    await screen.findByText(/Cette clé a déjà servi à un autre geste\./);
    expect(screen.getByRole("alert").textContent).toContain(
      "Rien n'est enregistré à votre nom : vous pouvez renvoyer la saisie.",
    );
    expect(screen.getByRole("alert").textContent).not.toMatch(/40[39]/);
  });

  test("« Ouvrir un inventaire » est absent sans le droit de saisir, et sur un site où l'on n'écrit pas", async () => {
    fauxServeur({ [LISTE]: () => page([]) });
    afficher("/inventaires", moiAvec(DROIT_VALIDER));
    await screen.findByText("Aucun inventaire ouvert sur ce site.");
    expect(
      screen.queryByRole("button", { name: "Ouvrir un inventaire" }),
    ).toBeNull();
    cleanup();

    afficher(`/inventaires?site=${SOGONIKO.id}`, tous());
    await screen.findByText("Aucun inventaire ouvert sur ce site.");
    expect((screen.getByLabelText("Site") as HTMLSelectElement).value).toBe(
      String(SOGONIKO.id),
    );
    expect(
      screen.queryByRole("button", { name: "Ouvrir un inventaire" }),
    ).toBeNull();
  });
});

describe("la fiche d'un inventaire", () => {
  test("elle dit le site, l'état en mots et, par ligne, le stock lu, le compté, l'écart et l'état", async () => {
    const lu = inventaire([
      ligne(1, { etat: "a_recompter" }),
      ligne(2, {
        quantite_comptee: "1284.500",
        stock_lu: "1282.500",
        ecart: "2.000",
      }),
      validee(
        ligne(3, {
          quantite_comptee: "5.000",
          stock_lu: "5.000",
          ecart: "0.000",
        }),
        null,
      ),
    ]);
    fauxServeur({ [LECTURE]: () => json(200, lu) });
    afficher("/inventaires/3", tous());

    await screen.findByRole("heading", { name: "Inventaire CPT-3", level: 1 });
    expect(screen.getByText("Médine (MAG-001)")).toBeTruthy();
    expect(screen.getByText("Ouvert", { exact: true })).toBeTruthy();
    expect(
      screen.getByText(/le stock ne bouge qu'à la validation/),
    ).toBeTruthy();

    const rangs = tableDesLignes().getAllByRole("row").slice(1, 4);
    expect(rangs[0].textContent).toContain("Article 01");
    expect(within(rangs[0]).getByText("40 sacs")).toBeTruthy();
    expect(within(rangs[0]).getByText("37 sacs")).toBeTruthy();
    expect(within(rangs[0]).getByText("3 de moins")).toBeTruthy();
    // L'état se dit en mots (ADR 0021), « à recompter » compris.
    expect(within(rangs[0]).getByText("À recompter")).toBeTruthy();
    expect(rangs[0].textContent).toContain(
      "comptée le 03/12/2026 09 h 50 par awa",
    );
    expect(within(rangs[1]).getByText(/^1\s284,5 sacs$/)).toBeTruthy();
    expect(within(rangs[1]).getByText("2 de plus")).toBeTruthy();
    expect(within(rangs[1]).getByText("À valider")).toBeTruthy();
    expect(within(rangs[2]).getByText("aucun")).toBeTruthy();
    expect(within(rangs[2]).getByText("Validée")).toBeTruthy();
    expect(rangs[2].textContent).toContain(
      "validée le 03/12/2026 10 h 00 par moussa",
    );
    expect(
      screen.getByText(
        /^1 ligne à recompter : l'article a bougé sur le site depuis son comptage/,
      ),
    ).toBeTruthy();
    expect(
      tableDesLignes().getByText(/3 articles comptés/).parentElement!
        .textContent,
    ).toBe("3 articles comptés, dont 1 validé");
    // Ni signe dessiné ni emoji : des mots.
    expect(document.body.textContent).not.toMatch(
      /\p{Extended_Pictographic}|[✓✗]/u,
    );
  });

  test("les écarts écrits se lisent par le numéro de leur opération, avec son lien", async () => {
    const lu = inventaire([validee(ligne(1)), validee(ligne(2), 45), ligne(3)]);
    fauxServeur({ [LECTURE]: () => json(200, lu) });
    afficher("/inventaires/3", tous());

    const ecrits = within(
      await screen.findByRole("list", { name: "Écarts écrits" }),
    );
    expect(
      ecrits
        .getAllByRole("link")
        .map((lien) => [lien.textContent, lien.getAttribute("href")]),
    ).toEqual([
      ["Opération INV-42", "/operations/42"],
      ["Opération INV-45", "/operations/45"],
    ]);
    expect(
      tableDesLignes()
        .getByRole("link", { name: "INV-45" })
        .getAttribute("href"),
    ).toBe("/operations/45");
  });

  test("un inventaire inconnu, ou d'un site que je ne lis pas, dit le message du serveur", async () => {
    fauxServeur({
      [LECTURE]: () => json(404, { detail: "Inventaire inconnu." }),
    });
    afficher("/inventaires/3", tous());

    await screen.findByText("L'inventaire ne se charge pas");
    expect(screen.getByText("Inventaire inconnu.")).toBeTruthy();
    cleanup();

    afficher("/inventaires/abc", tous());
    await screen.findByText("Cette adresse ne désigne aucun inventaire.");
  });

  test("sans le droit de valider : ni « Valider » ni « Clore » ; sans le droit de saisir : ni comptage ni « Recompter »", async () => {
    fauxServeur({ [LECTURE]: () => json(200, inventaire([ligne(1)])) });

    afficher("/inventaires/3", moiAvec(DROIT_SAISIR));
    await screen.findByRole("button", { name: "Recompter Article 01" });
    expect(
      screen.getByRole("combobox", { name: "Article à compter" }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Valider l'inventaire" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Clore l'inventaire" }),
    ).toBeNull();
    cleanup();

    afficher("/inventaires/3", moiAvec(DROIT_VALIDER));
    await screen.findByRole("button", { name: "Valider l'inventaire" });
    expect(
      screen.getByRole("button", { name: "Clore l'inventaire" }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("combobox", { name: "Article à compter" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: /^Recompter/ })).toBeNull();
    cleanup();

    afficher("/inventaires/3", moiAvec());
    await screen.findByText("À valider");
    expect(
      screen.queryAllByRole("button", { name: /Recompter|Valider|Clore/ }),
    ).toEqual([]);
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  test("un inventaire clos ne propose plus aucun geste, à personne", async () => {
    fauxServeur({
      [LECTURE]: () => json(200, clos(inventaire([ligne(1)]))),
    });
    afficher("/inventaires/3", tous());

    await screen.findByText("Clos", { exact: true });
    expect(screen.getByText(/^il ne change plus/)).toBeTruthy();
    expect(screen.getByText(/, par moussa$/)).toBeTruthy();
    expect(
      screen.queryAllByRole("button", { name: /Recompter|Valider|Clore/ }),
    ).toEqual([]);
    expect(screen.queryByRole("combobox")).toBeNull();
  });
});

describe("compter et recompter une ligne", () => {
  test("au clavier : la recherche choisit l'article, la quantité s'envoie, le comptage s'annonce et la recherche reprend le focus", async () => {
    const compte = inventaire([
      ligne(1),
      ligne(3, {
        quantite_comptee: "12.500",
        stock_lu: "10.000",
        ecart: "2.500",
      }),
    ]);
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, inventaire([ligne(1)])),
      [COMPTAGE]: () => json(200, compte),
    });
    afficher("/inventaires/3", moiAvec(DROIT_SAISIR));

    await choisirArticle("ART-03", "Article 03");
    fireEvent.change(quantiteComptee(), { target: { value: "12,5" } });
    await envoyerLeComptage();

    const annonce = (await screen.findByText("Comptage enregistré")).closest(
      '[role="status"]',
    )!;
    expect(annonce.textContent).toContain(
      "Article 03 : compté 12,5 sacs ; stock lu 10 sacs ; écart 2,5 de plus.",
    );
    const envois = serveur.pour(COMPTAGE);
    expect(envois).toHaveLength(1);
    expect(envois[0].corps).toEqual({
      article: 103,
      quantite: "12.5",
    } satisfies CorpsComptage);
    // Compter n'a pas de clé : recompter remplace (T872).
    expect(envois[0].cle).toBeNull();
    expect(tableDesLignes().getByText("Article 03")).toBeTruthy();
    expect(tableDesLignes().getByText("2,5 de plus")).toBeTruthy();
    // Prêt pour l'article suivant, sans souris.
    expect(actif()).toBe(
      screen.getByRole("combobox", { name: "Article à compter" }),
    );
    expect(
      screen.queryByRole("textbox", { name: /^Quantité comptée/ }),
    ).toBeNull();
    expect(
      document.querySelector("[tabindex]:not([tabindex='-1'])"),
    ).toBeNull();
  });

  test("« Recompter » reprend la ligne : le focus va à la quantité, le nouveau comptage remplace l'ancien", async () => {
    const recompte = inventaire([
      ligne(1, {
        quantite_comptee: "41.000",
        stock_lu: "41.000",
        ecart: "0.000",
        saisi_le: "2026-12-03T10:30:00Z",
      }),
    ]);
    const serveur = fauxServeur({
      [LECTURE]: () =>
        json(200, inventaire([ligne(1, { etat: "a_recompter" })])),
      [COMPTAGE]: () => json(200, recompte),
    });
    afficher("/inventaires/3", moiAvec(DROIT_SAISIR));

    fireEvent.click(
      await screen.findByRole("button", { name: "Recompter Article 01" }),
    );
    await waitFor(() => expect(actif()).toBe(quantiteComptee()));
    expect(quantiteComptee().value).toBe("");
    expect(
      screen.getByText(/^Déjà compté : 37 sacs, état « À recompter »\./),
    ).toBeTruthy();
    fireEvent.change(quantiteComptee(), { target: { value: "41" } });
    await envoyerLeComptage();

    await screen.findByText("Comptage enregistré");
    expect(serveur.pour(COMPTAGE)[0].corps).toEqual({
      article: 101,
      quantite: "41",
    } satisfies CorpsComptage);
    expect(tableDesLignes().getByText("À valider")).toBeTruthy();
    expect(tableDesLignes().queryByText("À recompter")).toBeNull();
    expect(tableDesLignes().getByText("aucun")).toBeTruthy();
    expect(screen.queryByText(/à recompter : l'article a bougé/)).toBeNull();
  });

  test("l'écran ne juge pas la quantité : vide, elle part ; le refus du serveur se lit sous le champ, le focus dessus", async () => {
    const REFUS = "La quantité est un nombre, zéro ou plus.";
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, inventaire()),
      [COMPTAGE]: () =>
        json(422, { detail: REFUS, champs: { quantite: REFUS } }),
    });
    afficher("/inventaires/3", moiAvec(DROIT_SAISIR));

    await screen.findByText("Aucun article compté dans cet inventaire.");
    await choisirArticle("ART-02", "Article 02");
    await envoyerLeComptage();

    const message = await screen.findByText(REFUS);
    expect(message.id).toBe("quantite-comptee-erreur");
    expect(message.getAttribute("role")).toBe("alert");
    expect(quantiteComptee().getAttribute("aria-invalid")).toBe("true");
    expect(quantiteComptee().getAttribute("aria-describedby")).toContain(
      "quantite-comptee-erreur",
    );
    expect(actif()).toBe(quantiteComptee());
    expect(serveur.pour(COMPTAGE)[0].corps).toEqual({
      article: 102,
      quantite: "",
    });

    // Corrigée, le refus ne reste pas.
    fireEvent.change(quantiteComptee(), { target: { value: "4" } });
    expect(screen.queryByText(REFUS)).toBeNull();
  });

  test("un article refusé se dit sous son nom ; un 403 se dit en mots ; sans réponse, l'écran relit l'inventaire", async () => {
    let couper: () => void = () => {};
    const ARCHIVE = "L'article Article 02 est archivé.";
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, inventaire()),
      [COMPTAGE]: [
        () => json(422, { detail: ARCHIVE, champs: { article: ARCHIVE } }),
        () =>
          json(403, {
            detail: "Vous n'avez pas le droit de compter un inventaire.",
            droit: DROIT_SAISIR,
          }),
        () =>
          new Promise<Response>((_, rejeter) => {
            couper = () => rejeter(new TypeError("coupure"));
          }),
      ],
    });
    afficher("/inventaires/3", moiAvec(DROIT_SAISIR));

    await choisirArticle("ART-02", "Article 02");
    fireEvent.change(quantiteComptee(), { target: { value: "4" } });
    await envoyerLeComptage();
    const sousLArticle = await screen.findByText(ARCHIVE);
    expect(sousLArticle.id).toBe("article-a-compter-erreur");

    await envoyerLeComptage();
    const refus = await screen.findByText(
      "Vous n'avez pas le droit de compter un inventaire.",
    );
    expect(refus.closest('[role="alert"]')!.textContent).toContain(
      "Rien n'est enregistré",
    );
    expect(screen.queryByText(ARCHIVE)).toBeNull();
    await waitFor(() => expect(serveur.pour(LECTURE)).toHaveLength(2));

    fireEvent.submit(quantiteComptee().closest("form")!);
    await waitFor(() => expect(serveur.pour(COMPTAGE)).toHaveLength(3));
    await act(async () => couper());
    await screen.findByText("Réponse non reçue");
    expect(
      screen.getByText(/Vérifiez la ligne, puis renvoyez le comptage/),
    ).toBeTruthy();
    await waitFor(() => expect(serveur.pour(LECTURE)).toHaveLength(3));
    // La saisie reste : renvoyer est sans risque, recompter remplace.
    expect(quantiteComptee().value).toBe("4");
  });
});

describe("valider un inventaire", () => {
  test("rien ne part avant la confirmation ; la validation porte sa clé, sans corps ; le succès s'annonce avec l'opération des écarts", async () => {
    const avant = inventaire([ligne(1), ligne(2)]);
    const apres = inventaire([validee(ligne(1)), validee(ligne(2))]);
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, avant),
      [VALIDATION]: () => json(200, reponseDeValidation(apres)),
    });
    afficher("/inventaires/3", tous());

    const bouton = await screen.findByRole("button", {
      name: "Valider l'inventaire",
    });
    fireEvent.click(bouton);
    const fenetre = await screen.findByRole("dialog", {
      name: "Valider l'inventaire CPT-3",
    });
    expect(fenetre.textContent).toContain(
      "Le stock de chaque article validé devient sa quantité comptée",
    );
    expect(serveur.pour(VALIDATION)).toHaveLength(0);
    fireEvent.click(
      within(fenetre).getByRole("button", { name: "Ne pas valider" }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(serveur.pour(VALIDATION)).toHaveLength(0);

    await validerEtConfirmer();

    const annonce = (await screen.findByText("Inventaire validé")).closest(
      '[role="status"]',
    )!;
    expect(annonce.textContent).toContain("2 lignes validées.");
    expect(
      within(annonce as HTMLElement)
        .getByRole("link", { name: "INV-42" })
        .getAttribute("href"),
    ).toBe("/operations/42");
    const envois = serveur.pour(VALIDATION);
    expect(envois).toHaveLength(1);
    expect(envois[0].cle).toMatch(UUID);
    expect(envois[0].corps).toBeNull();
    expect(tableDesLignes().getAllByText("Validée")).toHaveLength(2);
    expect(screen.queryByRole("alert")).toBeNull();
    // Validé en plusieurs fois (T841) : l'inventaire reste ouvert, et le
    // bouton a repris le focus à la fermeture de la fenêtre.
    await waitFor(() =>
      expect(actif()).toBe(
        screen.getByRole("button", { name: "Valider l'inventaire" }),
      ),
    );
  });

  test("une ligne à recompter est refusée sous sa ligne ; les autres passent ; recomptée, son refus s'efface", async () => {
    const avant = inventaire([ligne(1, { etat: "a_recompter" }), ligne(2)]);
    const apres = inventaire([
      ligne(1, { etat: "a_recompter" }),
      validee(ligne(2)),
    ]);
    const recompte = inventaire([
      ligne(1, { saisi_le: "2026-12-03T10:30:00Z" }),
      validee(ligne(2)),
    ]);
    fauxServeur({
      [LECTURE]: () => json(200, avant),
      [VALIDATION]: () =>
        json(
          200,
          reponseDeValidation(apres, { refusees: [refusee(1, A_RECOMPTER)] }),
        ),
      [COMPTAGE]: () => json(200, recompte),
    });
    afficher("/inventaires/3", tous());

    await validerEtConfirmer();

    await screen.findByText("Inventaire validé en partie");
    expect(screen.getByText("1 ligne validée.", { exact: false })).toBeTruthy();
    const refus = screen.getByText(A_RECOMPTER);
    expect(refus.id).toBe("ligne-101-erreur");
    expect(
      refus.closest('[role="row"]')!.previousElementSibling!.textContent,
    ).toContain("Article 01");
    expect(
      screen
        .getByRole("button", { name: "Recompter Article 01" })
        .getAttribute("aria-describedby"),
    ).toBe("ligne-101-erreur");
    const alerte = screen.getByRole("alert");
    expect(alerte.textContent).toContain("1 ligne refusée");
    expect(alerte.textContent).toContain("Le motif est dit sous chaque ligne.");
    expect(tableDesLignes().getByText("Validée")).toBeTruthy();
    expect(tableDesLignes().getByText("À recompter")).toBeTruthy();

    fireEvent.click(
      screen.getByRole("button", { name: "Recompter Article 01" }),
    );
    await waitFor(() => expect(actif()).toBe(quantiteComptee()));
    fireEvent.change(quantiteComptee(), { target: { value: "37" } });
    await envoyerLeComptage();
    await screen.findByText("Comptage enregistré");
    expect(screen.queryByText(A_RECOMPTER)).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("toutes les lignes à recompter : rien n'est validé, chaque refus sous sa ligne ; le renvoi part sous une clé neuve", async () => {
    const AUTRE = A_RECOMPTER.replaceAll("01", "02");
    const avant = inventaire([
      ligne(1, { etat: "a_recompter" }),
      ligne(2, { etat: "a_recompter" }),
    ]);
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, avant),
      [VALIDATION]: () =>
        json(422, {
          detail: "2 lignes à recompter : rien n'est validé.",
          lignes: [refusee(1, A_RECOMPTER), refusee(2, AUTRE)],
        }),
    });
    afficher("/inventaires/3", tous());

    await validerEtConfirmer();

    const bandeau = await screen.findByRole("alert");
    expect(bandeau.textContent).toContain("Rien n'est enregistré");
    expect(bandeau.textContent).toContain(
      "2 lignes à recompter : rien n'est validé.",
    );
    expect(screen.getByText(A_RECOMPTER).id).toBe("ligne-101-erreur");
    expect(screen.getByText(AUTRE).id).toBe("ligne-102-erreur");
    // Refusé : l'état a pu changer, l'écran relit.
    await waitFor(() => expect(serveur.pour(LECTURE)).toHaveLength(2));

    await validerEtConfirmer();
    await waitFor(() => expect(serveur.pour(VALIDATION)).toHaveLength(2));
    const [premier, second] = serveur.pour(VALIDATION);
    expect(second.cle).toMatch(UUID);
    expect(second.cle).not.toBe(premier.cle);
  });

  test("un 403 et un 409 de la validation se disent en mots", async () => {
    fauxServeur({
      [LECTURE]: () => json(200, inventaire([ligne(1)])),
      [VALIDATION]: [
        () => json(403, SANS_DROIT_VALIDER),
        () => json(409, CLE_PRISE),
      ],
    });
    afficher("/inventaires/3", tous());

    await validerEtConfirmer();
    const refus = await screen.findByRole("alert");
    expect(refus.textContent).toContain("Rien n'est enregistré");
    expect(refus.textContent).toContain(SANS_DROIT_VALIDER.detail);

    await validerEtConfirmer();
    await screen.findByText(/Cette clé a déjà servi à un autre geste\./);
    expect(screen.getByRole("alert").textContent).toContain(
      "Rien n'est enregistré à votre nom : vous pouvez renvoyer la saisie.",
    );
    expect(screen.getByRole("alert").textContent).not.toMatch(/40[39]/);
  });

  test("sans réponse, la validation se fige : « Réessayer le même envoi » repart sous la même clé, et la validation déjà faite s'annonce", async () => {
    let couper: () => void = () => {};
    const apres = inventaire([validee(ligne(1), null)]);
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, inventaire([ligne(1)])),
      [VALIDATION]: [
        () =>
          new Promise<Response>((_, rejeter) => {
            couper = () => rejeter(new TypeError("coupure"));
          }),
        () =>
          json(
            200,
            reponseDeValidation(apres, {
              operation_id: null,
              operation_numero: null,
              deja_enregistree: true,
            }),
          ),
      ],
    });
    afficher("/inventaires/3", tous());

    await validerEtConfirmer();
    await waitFor(() => expect(serveur.pour(VALIDATION)).toHaveLength(1));
    // Pendant l'envoi, le bouton ne rouvre pas la fenêtre : un seul envoi.
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "Validation…" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(serveur.pour(VALIDATION)).toHaveLength(1);
    await act(async () => couper());
    await screen.findByText("Réponse non reçue");
    expect(
      screen.queryByRole("button", { name: "Valider l'inventaire" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Clore l'inventaire" }),
    ).toBeNull();

    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
    const annonce = (
      await screen.findByText("Validation déjà enregistrée")
    ).closest('[role="status"]')!;
    expect(annonce.textContent).toContain("1 ligne validée.");
    expect(annonce.textContent).toContain("Aucun mouvement écrit.");
    const [premier, second, ...autres] = serveur.pour(VALIDATION);
    expect(autres).toEqual([]);
    expect(second.cle).toBe(premier.cle);
  });
});

describe("clore un inventaire", () => {
  test("la clôture se confirme, part sans clé ni corps, puis l'inventaire clos ne propose plus rien", async () => {
    const avant = inventaire([ligne(1)]);
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, avant),
      [CLOTURE]: () => json(200, clos(avant)),
    });
    afficher("/inventaires/3", tous());

    fireEvent.click(
      await screen.findByRole("button", { name: "Clore l'inventaire" }),
    );
    const fenetre = await screen.findByRole("dialog", {
      name: "Clore l'inventaire CPT-3",
    });
    expect(fenetre.textContent).toContain(
      "Un inventaire clos ne change plus : ni comptage, ni validation.",
    );
    expect(serveur.pour(CLOTURE)).toHaveLength(0);
    const confirmer = within(fenetre).getByRole("button", {
      name: "Confirmer la clôture",
    });
    fireEvent.click(confirmer);
    fireEvent.click(confirmer);

    await screen.findByText("Inventaire clos");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const envois = serveur.pour(CLOTURE);
    expect(envois).toHaveLength(1);
    expect(envois[0].cle).toBeNull();
    expect(envois[0].corps).toBeNull();
    expect(screen.getByText("Clos", { exact: true })).toBeTruthy();
    expect(
      screen.queryAllByRole("button", { name: /Recompter|Valider|Clore/ }),
    ).toEqual([]);
    expect(screen.queryByRole("combobox")).toBeNull();
  });

  test("« Ne pas clore » n'envoie rien ; un refus du serveur se dit dans la fenêtre et l'écran relit", async () => {
    const REFUS = "L'inventaire CPT-3 est clos : il ne change plus.";
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, inventaire([ligne(1)])),
      [CLOTURE]: () => json(422, { detail: REFUS }),
    });
    afficher("/inventaires/3", tous());

    const bouton = await screen.findByRole("button", {
      name: "Clore l'inventaire",
    });
    fireEvent.click(bouton);
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", {
        name: "Ne pas clore",
      }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(serveur.pour(CLOTURE)).toHaveLength(0);

    fireEvent.click(bouton);
    const fenetre = await screen.findByRole("dialog");
    fireEvent.click(
      within(fenetre).getByRole("button", { name: "Confirmer la clôture" }),
    );
    const refus = await within(fenetre).findByRole("alert");
    expect(refus.textContent).toContain("L'inventaire n'est pas clos");
    expect(refus.textContent).toContain(REFUS);
    await waitFor(() => expect(serveur.pour(LECTURE)).toHaveLength(2));
  });
});

describe("le focus après un geste réussi", () => {
  /** L'annonce qui reçoit le focus : le cadre, hors de l'ordre de Tab, autour du bandeau. */
  function annonceDe(titre: string): HTMLElement {
    return screen.getByText(titre).closest<HTMLElement>('[tabindex="-1"]')!;
  }

  test("après une clôture, les boutons ont disparu : le focus va à l'annonce « Inventaire clos », pas en haut de page", async () => {
    const avant = inventaire([ligne(1)]);
    fauxServeur({
      [LECTURE]: () => json(200, avant),
      [CLOTURE]: () => json(200, clos(avant)),
    });
    afficher("/inventaires/3", tous());

    const bouton = await screen.findByRole("button", {
      name: "Clore l'inventaire",
    });
    bouton.focus();
    fireEvent.click(bouton);
    const confirmer = within(await screen.findByRole("dialog")).getByRole(
      "button",
      { name: "Confirmer la clôture" },
    );
    confirmer.focus();
    fireEvent.click(confirmer);

    await screen.findByText("Inventaire clos");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(actif()).toBe(annonceDe("Inventaire clos")));
    // La fenêtre fermée ne reprend pas le focus un instant plus tard.
    await act(async () => {
      await new Promise((suite) => setTimeout(suite, 20));
    });
    expect(actif()).toBe(annonceDe("Inventaire clos"));
    expect(actif()).not.toBe(document.body);
    expect(annonceDe("Inventaire clos").getAttribute("role")).toBeNull();
    expect(
      within(annonceDe("Inventaire clos")).getByRole("status"),
    ).toBeTruthy();
  });

  test("après une validation reprise par « Réessayer le même envoi », ce bouton a disparu : le focus va à l'annonce", async () => {
    let couper: () => void = () => {};
    const apres = inventaire([validee(ligne(1))]);
    fauxServeur({
      [LECTURE]: () => json(200, inventaire([ligne(1)])),
      [VALIDATION]: [
        () =>
          new Promise<Response>((_, rejeter) => {
            couper = () => rejeter(new TypeError("coupure"));
          }),
        () => json(200, reponseDeValidation(apres)),
      ],
    });
    afficher("/inventaires/3", tous());

    await validerEtConfirmer();
    await act(async () => couper());
    const reessayer = await screen.findByRole("button", {
      name: "Réessayer le même envoi",
    });
    reessayer.focus();
    fireEvent.click(reessayer);

    await screen.findByText("Inventaire validé");
    await waitFor(() => expect(actif()).toBe(annonceDe("Inventaire validé")));
    expect(screen.queryByRole("button", { name: /Réessayer/ })).toBeNull();
  });
});

describe("le lien de menu", () => {
  test("« Inventaires » est sous « Marchandise », pour qui compte ou pour qui valide, et mène à la liste", async () => {
    const marchandise = (droits: string[]) =>
      menuPermis(droits)
        .find((groupe) => groupe.titre === "Marchandise")
        ?.entrees.map((entree) => entree.texte) ?? [];
    expect(marchandise([DROIT_SAISIR])).toContain("Inventaires");
    expect(marchandise([DROIT_VALIDER])).toContain("Inventaires");
    expect(marchandise(["stock.corriger_stock"])).not.toContain("Inventaires");
    expect(marchandise([])).not.toContain("Inventaires");
    expect(
      MENU.flatMap((groupe) => groupe.entrees).filter(
        (entree) => entree.chemin === "/inventaires",
      ),
    ).toHaveLength(1);

    const moi = { ...chef, droits: [...chef.droits, DROIT_VALIDER].sort() };
    simuler({
      "GET /api/moi": () => json(200, moi),
      [LISTE]: () => page([]),
    });
    monter("/");
    await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
    const lien = within(
      screen.getByRole("navigation", { name: "Menu principal" }),
    ).getByRole("link", { name: "Inventaires" });
    expect(lien.getAttribute("href")).toBe("/inventaires");

    fireEvent.click(lien);
    await screen.findByRole("heading", { name: "Inventaires", level: 1 });
    await screen.findByText("Aucun inventaire ouvert sur ce site.");
  });

  test("sans aucun des deux droits, le menu ne montre pas « Inventaires »", async () => {
    simuler({ "GET /api/moi": () => json(200, chef) });
    monter("/");
    await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });

    expect(screen.queryByRole("link", { name: /Inventaires/ })).toBeNull();
  });
});

describe("ce que l'écran écrit sans rien juger", () => {
  test("l'écart du serveur se dit en mots, son signe compris", () => {
    expect(ecartLisible("-8.500")).toBe("8,5 de moins");
    expect(ecartLisible("2.000")).toBe("2 de plus");
    expect(ecartLisible("0.000")).toBe("aucun");
    expect(ecartLisible("-0.000")).toBe("aucun");
  });

  test("un refus de ligne se relie à son article, ou à défaut à son rang ; le reste est ignoré", () => {
    expect([
      ...refusParArticle(
        [
          { rang: 1, article_id: 101, message: "un" },
          { rang: 2, message: "deux" },
          { rang: 9, message: "hors des lignes" },
          { article_id: 103 },
          "texte",
          null,
        ],
        [101, 102],
      ),
    ]).toEqual([
      [101, "un"],
      [102, "deux"],
    ]);
  });
});
