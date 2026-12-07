import {
  act,
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { chef, monter, simuler } from "@/coque/essais";
import {
  afficher,
  brouillon,
  DROIT_PREPARER,
  DROIT_VALIDER,
  ENTREPOT,
  fauxServeur,
  json,
  MEDINE,
  moiAvec,
  rejete,
  SOGONIKO,
  UUID,
  valide,
} from "@/deplacements/essais";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";

// Écrans des déplacements (E-29, ADR 0024) : préparer un brouillon, le
// modifier, le valider ou le rejeter ; liste par état ; menu et accueil.

beforeEach(() => {
  vi.spyOn(window, "scrollTo").mockImplementation(() => {});
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const VALIDATION = "POST /api/deplacements/7/validation";
const REJET = "POST /api/deplacements/7/rejet";
const LECTURE = "GET /api/deplacements/7";

/** Ce que les écrans ne disent plus (ADR 0023, 0024). */
const MOTS_RETIRES = /transfert|dépôt/i;
/** Ce vers quoi plus rien ne mène : réception, transit, écarts, anciens envois. */
const ANCIENS = /transfert|r[ée]ception|transit|[ée]cart|arriv[ée]e/i;

/** Les liens à l'écran qui mènent, ou disent mener, à un écran retiré. */
function liensAnciens(avecLeTexte = true): string[] {
  return screen
    .getAllByRole("link")
    .filter(
      (lien) =>
        ANCIENS.test(lien.getAttribute("href") ?? "") ||
        (avecLeTexte && ANCIENS.test(lien.textContent ?? "")),
    )
    .map((lien) => `${lien.textContent} : ${lien.getAttribute("href")}`);
}

function actif(): HTMLElement {
  return document.activeElement as HTMLElement;
}

function quantiteDe(nom: string): HTMLInputElement {
  return screen.getByLabelText(`Quantité de ${nom}, en sac`, {
    selector: "input",
  });
}

/** Au clavier : recherche, Entrée choisit, quantité, Entrée revient à la recherche. */
async function saisirLigne(code: string, nom: string, quantite: string) {
  fireEvent.change(actif(), { target: { value: code } });
  await screen.findByRole("option", { name: new RegExp(nom) });
  fireEvent.keyDown(actif(), { key: "Enter" });
  expect(actif()).toBe(quantiteDe(nom));
  fireEvent.change(actif(), { target: { value: quantite } });
  fireEvent.keyDown(actif(), { key: "Enter" });
}

async function allerALaRecherche() {
  (await screen.findByRole("combobox", { name: "Ajouter un article" })).focus();
}

async function soumettre(bouton: string) {
  const formulaire = screen
    .getByRole("button", { name: bouton })
    .closest("form")!;
  await act(async () => {
    fireEvent.submit(formulaire);
  });
}

function destinationsProposees() {
  return screen
    .getAllByRole("radio")
    .map((radio) => radio.closest("label")?.textContent);
}

describe("« Déplacer de la marchandise » : préparer un brouillon", () => {
  test("un brouillon s'enregistre avec son origine, sa destination, ses lignes et sa clé, puis s'annonce sur sa fiche", async () => {
    const cree = brouillon(7, MEDINE, SOGONIKO);
    const serveur = fauxServeur({
      "POST /api/deplacements": () => json(201, cree),
      [LECTURE]: () => json(200, cree),
    });
    const routeur = afficher("/deplacements/nouveau");

    await screen.findByRole("heading", { name: "Déplacer de la marchandise" });
    fireEvent.click(
      await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
    );
    await allerALaRecherche();
    await saisirLigne("ART-01", "Article 01", "20");
    await saisirLigne("ART-02", "Article 02", "1 284,5");
    await soumettre("Enregistrer le brouillon");

    await screen.findByText("Brouillon DPL-7 enregistré");
    expect(routeur.state.location.pathname).toBe("/deplacements/7");
    const envois = serveur.requetes.filter((r) => r.methode === "POST");
    expect(envois).toHaveLength(1);
    expect(envois[0].chemin).toBe("/api/deplacements");
    expect(envois[0].cle).toMatch(UUID);
    expect(envois[0].corps).toEqual({
      origine: MEDINE.id,
      destination: SOGONIKO.id,
      lignes: [
        { article: 101, quantite: "20" },
        { article: 102, quantite: "1284.5" },
      ],
    });
  });

  test("un double appui n'envoie qu'un brouillon ; après une coupure, le même envoi repart sous la même clé", async () => {
    let couper: () => void = () => {};
    const cree = brouillon(7, MEDINE, SOGONIKO);
    const serveur = fauxServeur({
      "POST /api/deplacements": [
        () =>
          new Promise<Response>((_, rejeter) => {
            couper = () => rejeter(new TypeError("coupure"));
          }),
        () => json(201, cree),
      ],
      [LECTURE]: () => json(200, cree),
    });
    afficher("/deplacements/nouveau");
    fireEvent.click(
      await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
    );
    await allerALaRecherche();
    await saisirLigne("ART-01", "Article 01", "4");

    const formulaire = screen
      .getByRole("button", { name: "Enregistrer le brouillon" })
      .closest("form")!;
    fireEvent.submit(formulaire);
    fireEvent.submit(formulaire);
    await waitFor(() =>
      expect(serveur.pour("POST /api/deplacements")).toHaveLength(1),
    );
    await act(async () => couper());
    await screen.findByText("Réponse non reçue");
    expect(serveur.pour("POST /api/deplacements")).toHaveLength(1);

    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
    await screen.findByText("Brouillon DPL-7 enregistré");
    const [premier, second, ...autres] = serveur.pour("POST /api/deplacements");
    expect(autres).toEqual([]);
    expect(second.cle).toBe(premier.cle);
    expect(second.corps).toEqual(premier.corps);
  });

  test("sans destination choisie, le corps part sans elle et le refus du serveur se lit sous le champ", async () => {
    const serveur = fauxServeur({
      "POST /api/deplacements": () =>
        json(422, {
          detail: "« destination » : Ce champ est obligatoire.",
          champs: { destination: "Ce champ est obligatoire." },
        }),
    });
    afficher("/deplacements/nouveau");
    await allerALaRecherche();
    await saisirLigne("ART-01", "Article 01", "5");
    await soumettre("Enregistrer le brouillon");

    const message = await screen.findByText("Ce champ est obligatoire.");
    expect(message.id).toBe("destination-erreur");
    expect(message.closest('[role="alert"]')).toBeNull();
    expect(message.closest("fieldset")?.getAttribute("aria-describedby")).toBe(
      "destination-erreur",
    );
    const bandeau = screen.getByRole("alert");
    expect(bandeau.textContent).toContain("1 point à corriger");
    expect(
      within(bandeau)
        .getByRole("link", {
          name: "Destination : Ce champ est obligatoire.",
        })
        .getAttribute("href"),
    ).toBe("#destination-0");
    // L'écran n'a rien jugé : le corps est parti, sans destination.
    expect(serveur.pour("POST /api/deplacements")[0].corps).toEqual({
      origine: MEDINE.id,
      lignes: [{ article: 101, quantite: "5" }],
    });

    // Corrigé, le refus ne reste pas.
    fireEvent.click(screen.getByRole("radio", { name: "Magasin Sogoniko" }));
    expect(screen.queryByText("Ce champ est obligatoire.")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("le refus d'un magasin qui ne vend pas son propre stock se lit sous l'origine, puis sous la destination", async () => {
    const ORIGINE =
      "Le magasin Médine ne vend pas son propre stock : rien n'en sort.";
    const DESTINATION =
      "Le magasin Sogoniko ne vend pas son propre stock : rien n'y entre.";
    const serveur = fauxServeur({
      "POST /api/deplacements": [
        () => json(422, { detail: ORIGINE, champs: { origine: ORIGINE } }),
        () =>
          json(422, {
            detail: DESTINATION,
            champs: { destination: DESTINATION },
          }),
      ],
    });
    afficher("/deplacements/nouveau");
    fireEvent.click(
      await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
    );
    await allerALaRecherche();
    await saisirLigne("ART-01", "Article 01", "5");
    await soumettre("Enregistrer le brouillon");

    attendreSousLeChamp(await screen.findByText(ORIGINE), "origine", "Origine");
    expect(actif().id).toBe("origine");

    // L'origine changée, son refus s'efface ; le serveur juge de nouveau.
    fireEvent.change(screen.getByLabelText("Origine"), {
      target: { value: String(ENTREPOT.id) },
    });
    expect(screen.queryByText(ORIGINE)).toBeNull();
    await soumettre("Enregistrer le brouillon");

    const message = await screen.findByText(DESTINATION);
    expect(message.id).toBe("destination-erreur");
    expect(
      screen
        .getByRole("radio", { name: "Magasin Sogoniko" })
        .getAttribute("aria-invalid"),
    ).toBe("true");
    expect(serveur.pour("POST /api/deplacements")[1].corps).toMatchObject({
      origine: ENTREPOT.id,
      destination: SOGONIKO.id,
    });
  });

  test("un refus de ligne du serveur s'affiche sous la ligne, le focus sur sa quantité", async () => {
    const ARCHIVE = "L'article Article 02 est archivé.";
    fauxServeur({
      "POST /api/deplacements": () =>
        json(422, {
          detail: ARCHIVE,
          lignes: [{ rang: 2, article_id: 102, message: ARCHIVE }],
        }),
    });
    afficher("/deplacements/nouveau");
    fireEvent.click(
      await screen.findByRole("radio", { name: "Magasin Sogoniko" }),
    );
    await allerALaRecherche();
    await saisirLigne("ART-01", "Article 01", "5");
    await saisirLigne("ART-02", "Article 02", "9");
    await soumettre("Enregistrer le brouillon");

    const message = await screen.findByText(ARCHIVE);
    expect(message.id).toBe("quantite-102-erreur");
    expect(quantiteDe("Article 02").getAttribute("aria-describedby")).toBe(
      "quantite-102-erreur",
    );
    expect(quantiteDe("Article 01").getAttribute("aria-invalid")).toBe("false");
    await waitFor(() => expect(actif()).toBe(quantiteDe("Article 02")));
    expect(
      within(screen.getByRole("alert")).getByRole("link", {
        name: `Ligne 2, Article 02 : ${ARCHIVE}`,
      }),
    ).toBeTruthy();
  });

  test("les destinations disent « entrepôt » et « magasin » ; l'origine n'en est pas", async () => {
    const serveur = fauxServeur({});
    afficher("/deplacements/nouveau");

    await screen.findByRole("radio", { name: "Magasin Badalabougou" });
    expect(destinationsProposees()).toEqual([
      "Entrepôt Médine 1",
      "Magasin Sogoniko",
      "Magasin Badalabougou",
    ]);
    fireEvent.change(screen.getByLabelText("Origine"), {
      target: { value: String(ENTREPOT.id) },
    });
    expect(destinationsProposees()).toEqual([
      "Magasin Médine",
      "Magasin Sogoniko",
      "Magasin Badalabougou",
    ]);
    expect(
      serveur.requetes.some((r) => r.chemin === "/api/transferts/destinations"),
    ).toBe(true);
    expect(document.body.textContent).not.toMatch(MOTS_RETIRES);
    expect(liensAnciens()).toEqual([]);
  });
});

describe("modifier un brouillon", () => {
  test("un brouillon se modifie : sa destination et ses lignes repartent, puis la fiche l'annonce", async () => {
    let courant = brouillon();
    const modifie = {
      ...brouillon(7, ENTREPOT, SOGONIKO),
      modifie_le: "2026-12-02T09:00:00Z",
    };
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, courant),
      "PATCH /api/deplacements/7": () => {
        courant = modifie;
        return json(200, modifie);
      },
    });
    const routeur = afficher("/deplacements/7/modifier");

    await screen.findByRole("heading", {
      name: "Modifier le déplacement DPL-7",
    });
    // Rouvert avec sa destination et ses lignes ; l'origine se lit, sans liste.
    const medine = await screen.findByRole("radio", { name: "Magasin Médine" });
    expect((medine as HTMLInputElement).checked).toBe(true);
    expect(quantiteDe("Article 01").value).toBe("60");
    // Écrite comme on la lit, espace fine comprise (`quantiteLisible`).
    expect(quantiteDe("Article 02").value).toMatch(/^1\s284,5$/);
    expect(screen.queryByLabelText("Origine")).toBeNull();
    expect(screen.getByText("Médine 1")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(MOTS_RETIRES);

    fireEvent.click(screen.getByRole("radio", { name: "Magasin Sogoniko" }));
    fireEvent.change(quantiteDe("Article 01"), { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "Retirer Article 02" }));
    await allerALaRecherche();
    await saisirLigne("ART-03", "Article 03", "5");
    await soumettre("Enregistrer les modifications");

    await screen.findByText("Déplacement DPL-7 modifié");
    expect(routeur.state.location.pathname).toBe("/deplacements/7");
    const envois = serveur.pour("PATCH /api/deplacements/7");
    expect(envois).toHaveLength(1);
    expect(envois[0].corps).toEqual({
      destination: SOGONIKO.id,
      lignes: [
        { article: 101, quantite: "40" },
        { article: 103, quantite: "5" },
      ],
    });
    expect(serveur.requetes.some((r) => r.methode === "POST")).toBe(false);
  });

  test("à la modification, le refus du serveur se lit sous la ligne et le brouillon reste ouvert", async () => {
    const REFUS = "Une quantité est un nombre plus grand que zéro.";
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, brouillon()),
      "PATCH /api/deplacements/7": () =>
        json(422, {
          detail: REFUS,
          lignes: [{ rang: 2, article_id: 102, message: REFUS }],
        }),
    });
    const routeur = afficher("/deplacements/7/modifier");
    await screen.findByRole("radio", { name: "Magasin Médine" });
    await soumettre("Enregistrer les modifications");

    const message = await screen.findByText(REFUS);
    expect(message.id).toBe("quantite-102-erreur");
    expect(routeur.state.location.pathname).toBe("/deplacements/7/modifier");
    // Une quantité relue repart telle que le serveur l'attend.
    expect(serveur.pour("PATCH /api/deplacements/7")[0].corps).toEqual({
      destination: MEDINE.id,
      lignes: [
        { article: 101, quantite: "60" },
        { article: 102, quantite: "1284.5" },
      ],
    });
  });

  test("un déplacement validé ou rejeté ne se rouvre pas en modification", async () => {
    fauxServeur({ [LECTURE]: () => json(200, valide()) });
    afficher("/deplacements/7/modifier");

    await screen.findByText("Ce déplacement ne se modifie plus");
    expect(screen.getByText(/Il est validé\./)).toBeTruthy();
    expect(
      screen
        .getByRole("link", { name: "Revenir au déplacement" })
        .getAttribute("href"),
    ).toBe("/deplacements/7");
    expect(
      screen.queryByRole("button", { name: "Enregistrer les modifications" }),
    ).toBeNull();
  });
});

describe("fiche d'un déplacement : valider, rejeter", () => {
  test("« Valider le déplacement » et « Rejeter » sont absents sans le droit ; « Modifier » va à qui prépare", async () => {
    fauxServeur({ [LECTURE]: () => json(200, brouillon()) });

    afficher("/deplacements/7", moiAvec(DROIT_PREPARER));
    await screen.findByRole("heading", { name: "Déplacement DPL-7" });
    expect(
      screen.getByRole("link", { name: "Modifier" }).getAttribute("href"),
    ).toBe("/deplacements/7/modifier");
    expect(
      screen.queryByRole("button", { name: "Valider le déplacement" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: "Rejeter" })).toBeNull();
    expect(screen.queryByLabelText("Date du déplacement")).toBeNull();
    cleanup();

    afficher("/deplacements/7", moiAvec(DROIT_VALIDER));
    await screen.findByRole("button", { name: "Valider le déplacement" });
    expect(screen.getByRole("button", { name: "Rejeter" })).toBeTruthy();
    expect(screen.getByLabelText("Date du déplacement")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
    cleanup();

    afficher("/deplacements/7", moiAvec());
    await screen.findByRole("heading", { name: "Déplacement DPL-7" });
    expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Valider le déplacement" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: "Rejeter" })).toBeNull();
  });

  test("la fiche d'un brouillon dit ses sites, son état en mots et ses lignes", async () => {
    fauxServeur({ [LECTURE]: () => json(200, brouillon()) });
    afficher("/deplacements/7");

    await screen.findByRole("heading", { name: "Déplacement DPL-7" });
    expect(screen.getByText("Médine 1 (DEP-001)")).toBeTruthy();
    expect(screen.getByText("Médine (MAG-001)")).toBeTruthy();
    expect(screen.getByText("Brouillon")).toBeTruthy();
    expect(
      screen.getByText(/aucun stock n'a bougé, il attend sa validation/),
    ).toBeTruthy();
    const lignes = within(
      screen.getByRole("table", { name: "Articles à déplacer" }),
    );
    expect(lignes.getByText("Article 01")).toBeTruthy();
    expect(lignes.getByText("60 sacs")).toBeTruthy();
    expect(lignes.getByText(/^1\s284,5 sacs$/)).toBeTruthy();
    expect(document.body.textContent).not.toMatch(MOTS_RETIRES);
    expect(liensAnciens()).toEqual([]);
  });

  test("la validation part en un geste, avec sa clé et la date du serveur ; un double appui n'envoie qu'une fois", async () => {
    let repondre: (reponse: Response) => void = () => {};
    let courant = brouillon();
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, courant),
      [VALIDATION]: () =>
        new Promise<Response>((resolve) => {
          repondre = resolve;
        }),
    });
    afficher("/deplacements/7");

    const bouton = await screen.findByRole("button", {
      name: "Valider le déplacement",
    });
    fireEvent.click(bouton);
    fireEvent.click(bouton);
    await waitFor(() => expect(serveur.pour(VALIDATION)).toHaveLength(1));
    courant = valide();
    await act(async () => repondre(json(201, valide())));

    await screen.findByText("Déplacement validé");
    const envois = serveur.pour(VALIDATION);
    expect(envois).toHaveLength(1);
    expect(envois[0].cle).toMatch(UUID);
    expect(envois[0].corps).toEqual({ date_reelle: null });

    // Validé : l'état en mots, les mouvements écrits, plus aucun geste.
    expect(screen.getByText("Validé", { exact: true })).toBeTruthy();
    expect(
      screen
        .getByRole("link", { name: "Sortie de Médine 1, ENV-88" })
        .getAttribute("href"),
    ).toBe("/operations/88");
    expect(
      screen
        .getByRole("link", { name: "Entrée à Médine, REC-89" })
        .getAttribute("href"),
    ).toBe("/operations/89");
    expect(
      screen.queryByRole("button", { name: "Valider le déplacement" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: "Rejeter" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
    expect(document.body.textContent).not.toMatch(MOTS_RETIRES);
    expect(liensAnciens()).toEqual([]);
  });

  test("la date choisie par un superutilisateur part avec la validation", async () => {
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, brouillon()),
      [VALIDATION]: () => json(201, valide()),
    });
    afficher("/deplacements/7", {
      ...moiAvec(DROIT_VALIDER),
      superutilisateur: true,
    });

    fireEvent.change(await screen.findByLabelText("Date du déplacement"), {
      target: { value: "2026-01-05" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Valider le déplacement" }),
    );

    await screen.findByText("Déplacement validé");
    expect(serveur.pour(VALIDATION)[0].corps).toEqual({
      date_reelle: "2026-01-05T12:00:00+00:00",
    });
  });

  test("après une coupure, « Réessayer le même envoi » renvoie la validation sous la même clé", async () => {
    let courant = brouillon();
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, courant),
      [VALIDATION]: [
        () => {
          throw new TypeError("coupure");
        },
        () => {
          courant = valide();
          return json(201, courant);
        },
      ],
    });
    afficher("/deplacements/7");

    fireEvent.click(
      await screen.findByRole("button", { name: "Valider le déplacement" }),
    );
    await screen.findByText("Réponse non reçue");
    expect(
      screen.queryByRole("button", { name: "Valider le déplacement" }),
    ).toBeNull();

    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
    await screen.findByText("Déplacement validé");
    const [premier, second, ...autres] = serveur.pour(VALIDATION);
    expect(autres).toEqual([]);
    expect(second.cle).toBe(premier.cle);
    expect(second.corps).toEqual(premier.corps);
  });

  test("un refus de stock s'affiche sous la ligne concernée, et le brouillon reste", async () => {
    const MANQUE = "Stock insuffisant : disponible 3, manque 1 281,5.";
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, brouillon()),
      [VALIDATION]: () =>
        json(422, {
          detail: MANQUE,
          lignes: [
            {
              rang: 2,
              article_id: 102,
              code: "ART-02",
              site_id: ENTREPOT.id,
              message: MANQUE,
              manque: "1281.500",
            },
          ],
        }),
    });
    afficher("/deplacements/7");

    fireEvent.click(
      await screen.findByRole("button", { name: "Valider le déplacement" }),
    );

    // Le rang rendu par le serveur désigne la ligne 2 : Article 02.
    await waitFor(() =>
      expect(document.getElementById("ligne-102-erreur")).not.toBeNull(),
    );
    const message = document.getElementById("ligne-102-erreur")!;
    expect(message.textContent).toBe(MANQUE);
    expect(
      message.closest('[role="row"]')?.previousElementSibling?.textContent,
    ).toContain("Article 02");
    expect(document.getElementById("ligne-101-erreur")).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain(
      "Rien n'est enregistré",
    );

    // Le brouillon reste : relu, encore en brouillon, ses gestes toujours là.
    await waitFor(() =>
      expect(serveur.pour(LECTURE).length).toBeGreaterThan(1),
    );
    expect(screen.getByText("Brouillon")).toBeTruthy();
    expect(screen.queryByText("Déplacement validé")).toBeNull();
    expect(
      screen.getByRole("button", { name: "Valider le déplacement" }),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Modifier" })).toBeTruthy();
    expect(document.getElementById("ligne-102-erreur")).not.toBeNull();
  });

  test("un rejet part avec son motif, jugé par le serveur : vide, son refus se lit sous le champ", async () => {
    const SANS_MOTIF = "Un rejet porte un motif.";
    let courant = brouillon();
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, courant),
      [REJET]: [
        () => json(422, { detail: SANS_MOTIF, champs: { motif: SANS_MOTIF } }),
        () => {
          courant = rejete("Quantités à revoir.");
          return json(200, courant);
        },
      ],
    });
    afficher("/deplacements/7");

    fireEvent.click(await screen.findByRole("button", { name: "Rejeter" }));
    const fenetre = await screen.findByRole("dialog", {
      name: "Rejeter le déplacement DPL-7",
    });
    expect(document.body.textContent).not.toMatch(MOTS_RETIRES);
    const confirmer = within(fenetre).getByRole("button", {
      name: "Confirmer le rejet",
    });
    fireEvent.click(confirmer);

    // L'écran n'a rien jugé : le motif vide est parti, le serveur a refusé.
    const refus = await within(fenetre).findByText(SANS_MOTIF);
    const champ = within(fenetre).getByLabelText("Motif");
    expect(champ.getAttribute("aria-invalid")).toBe("true");
    expect(champ.getAttribute("aria-describedby")).toContain(refus.id);
    expect(serveur.pour(REJET)[0].corps).toEqual({ motif: "" });
    expect(screen.getByText("Brouillon")).toBeTruthy();

    fireEvent.change(champ, { target: { value: "Quantités à revoir." } });
    expect(within(fenetre).queryByText(SANS_MOTIF)).toBeNull();
    fireEvent.click(confirmer);
    fireEvent.click(confirmer);

    await screen.findByText("Déplacement rejeté");
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const envois = serveur.pour(REJET);
    expect(envois).toHaveLength(2);
    expect(envois[1].corps).toEqual({ motif: "Quantités à revoir." });
    expect(serveur.pour(VALIDATION)).toEqual([]);

    // Rejeté : l'état en mots, le motif, plus aucun geste.
    expect(screen.getByText("Rejeté", { exact: true })).toBeTruthy();
    expect(screen.getByText("Quantités à revoir.")).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Valider le déplacement" }),
    ).toBeNull();
    expect(screen.queryByRole("button", { name: "Rejeter" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
  });

  test("un rejet sans réponse du serveur le dit, et l'écran relit le déplacement", async () => {
    let courant = brouillon();
    const serveur = fauxServeur({
      [LECTURE]: () => json(200, courant),
      [REJET]: () => {
        // Le serveur a rejeté, sa réponse s'est perdue.
        courant = rejete("Doublon.");
        throw new TypeError("coupure");
      },
    });
    afficher("/deplacements/7");

    fireEvent.click(await screen.findByRole("button", { name: "Rejeter" }));
    const fenetre = await screen.findByRole("dialog");
    fireEvent.change(within(fenetre).getByLabelText("Motif"), {
      target: { value: "Doublon." },
    });
    fireEvent.click(
      within(fenetre).getByRole("button", { name: "Confirmer le rejet" }),
    );

    // Relu : il est rejeté, la fenêtre se ferme, rien n'est à refaire.
    await screen.findByText("Motif du rejet");
    expect(screen.getByText("Doublon.")).toBeTruthy();
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(serveur.pour(REJET)).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Rejeter" })).toBeNull();
  });

  test("un déplacement validé montre les liens vers ses mouvements, un rejeté son motif", async () => {
    fauxServeur({ [LECTURE]: () => json(200, valide()) });
    afficher("/deplacements/7");
    const mouvements = within(
      await screen.findByRole("list", { name: "Mouvements écrits" }),
    );
    expect(
      mouvements.getAllByRole("link").map((lien) => lien.getAttribute("href")),
    ).toEqual(["/operations/88", "/operations/89"]);
    expect(screen.queryByText("Motif du rejet")).toBeNull();
    cleanup();

    fauxServeur({
      [LECTURE]: () => json(200, rejete("Doublon du déplacement DPL-6.")),
    });
    afficher("/deplacements/7");
    await screen.findByText("Doublon du déplacement DPL-6.");
    expect(screen.getByText("Motif du rejet")).toBeTruthy();
    expect(
      screen.queryByRole("list", { name: "Mouvements écrits" }),
    ).toBeNull();
  });

  test("un déplacement inconnu, ou d'un autre site, le dit avec le message du serveur", async () => {
    fauxServeur({
      [LECTURE]: () => json(404, { detail: "Déplacement inconnu." }),
    });
    afficher("/deplacements/7");
    await screen.findByText("Déplacement inconnu.");
  });
});

describe("liste des déplacements", () => {
  test("la liste s'ouvre sur les brouillons à valider, puis filtre par état, gardé dans l'adresse", async () => {
    const serveur = fauxServeur({
      "GET /api/deplacements": (requete) => {
        const etat = requete.query.get("etat");
        const elements =
          etat === "brouillon"
            ? [brouillon(8, MEDINE, SOGONIKO), brouillon(7)]
            : etat === "valide"
              ? [valide(brouillon(5))]
              : [];
        return json(200, { elements, total: elements.length });
      },
    });
    const routeur = afficher("/deplacements");

    const brouillons = await screen.findByRole("list", {
      name: "Brouillons à valider",
    });
    expect(
      within(brouillons)
        .getAllByRole("link")
        .map((lien) => lien.getAttribute("href")),
    ).toEqual(["/deplacements/8", "/deplacements/7"]);
    expect(serveur.pour("GET /api/deplacements")[0].query.get("etat")).toBe(
      "brouillon",
    );
    expect(
      within(brouillons).getByText("De Médine 1 vers Médine"),
    ).toBeTruthy();
    expect(within(brouillons).getAllByText("Brouillon")).toHaveLength(2);
    expect(
      screen
        .getByRole("link", { name: "Brouillons à valider" })
        .getAttribute("aria-current"),
    ).toBe("page");
    expect(document.body.textContent).not.toMatch(MOTS_RETIRES);
    expect(liensAnciens()).toEqual([]);

    fireEvent.click(screen.getByRole("link", { name: "Validés" }));
    const valides = await screen.findByRole("list", { name: "Validés" });
    expect(routeur.state.location.search).toBe("?etat=valide");
    expect(
      serveur.pour("GET /api/deplacements").at(-1)?.query.get("etat"),
    ).toBe("valide");
    expect(within(valides).getByText("Validé")).toBeTruthy();
    expect(within(valides).getByText(/validé le .* par moussa/)).toBeTruthy();

    fireEvent.click(screen.getByRole("link", { name: "Rejetés" }));
    await screen.findByText("Aucun déplacement rejeté.");
    expect(
      serveur.pour("GET /api/deplacements").at(-1)?.query.get("etat"),
    ).toBe("rejete");
  });

  test("« Déplacer de la marchandise » n'y est proposé qu'à qui prépare", async () => {
    fauxServeur({
      "GET /api/deplacements": () => json(200, { elements: [], total: 0 }),
    });
    afficher("/deplacements", moiAvec(DROIT_VALIDER));
    await screen.findByText("Aucun brouillon n'attend sa validation.");
    const contenu = within(screen.getByRole("main"));
    expect(
      contenu.queryByRole("link", { name: "Déplacer de la marchandise" }),
    ).toBeNull();
    cleanup();

    afficher("/deplacements", moiAvec(DROIT_PREPARER));
    await screen.findByText("Aucun brouillon n'attend sa validation.");
    expect(
      within(screen.getByRole("main"))
        .getByRole("link", { name: "Déplacer de la marchandise" })
        .getAttribute("href"),
    ).toBe("/deplacements/nouveau");
  });
});

describe("menu et accueil", () => {
  test("le menu et l'accueil mènent aux déplacements ; plus aucun lien vers une réception, le transit ou les écarts", async () => {
    const moi = { ...chef, droits: [...chef.droits, DROIT_VALIDER].sort() };
    simuler({ "GET /api/moi": () => json(200, moi) });
    const { routeur } = monter("/");
    await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });

    const menu = within(
      screen.getByRole("navigation", { name: "Menu principal" }),
    );
    expect(
      menu
        .getByRole("link", { name: "Déplacer de la marchandise" })
        .getAttribute("href"),
    ).toBe("/deplacements/nouveau");
    expect(
      menu.getByRole("link", { name: "Déplacements" }).getAttribute("href"),
    ).toBe("/deplacements");
    const gestes = within(screen.getByRole("navigation", { name: "Gestes" }));
    expect(
      gestes
        .getByRole("link", { name: /^Déplacer de la marchandise/ })
        .getAttribute("href"),
    ).toBe("/deplacements/nouveau");
    expect(
      gestes.getByRole("link", { name: /^Déplacements/ }).getAttribute("href"),
    ).toBe("/deplacements");
    expect(liensAnciens()).toEqual([]);

    // La liste des rapports ne mène plus au transit ni aux écarts.
    await act(async () => {
      await routeur.navigate("/rapports");
    });
    await screen.findByRole("heading", { name: "Rapports" });
    expect(liensAnciens()).toEqual([]); // textes compris depuis E-48

    // Les anciennes adresses ne mènent à aucun écran.
    for (const adresse of [
      "/transferts/envoi",
      "/transferts/envois",
      "/transferts/arrivees",
      "/transferts/90/reception",
      "/transferts/90/retour",
      "/rapports/transit",
      "/rapports/ecarts",
    ]) {
      await act(async () => {
        await routeur.navigate(adresse);
      });
      await screen.findByRole("heading", { name: "Page introuvable" });
      await act(async () => {
        await routeur.navigate("/");
      });
      await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
    }
  });

  test("sans le droit de préparer, le menu garde « Déplacements » et masque « Déplacer de la marchandise »", async () => {
    const moi = { ...chef, droits: ["commandes.livrer"] };
    simuler({ "GET /api/moi": () => json(200, moi) });
    monter("/");
    await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });

    expect(screen.getAllByRole("link", { name: /^Déplacements/ })).toHaveLength(
      2,
    );
    expect(
      screen.queryByRole("link", { name: /Déplacer de la marchandise/ }),
    ).toBeNull();
  });
});

describe("E-36 : stock négatif après une validation (ADR 0027, B2)", () => {
  test("valider au-delà du stock passe : l'écran dit le stock négatif de l'origine et de la destination", async () => {
    const rendu = valide();
    const serveur = fauxServeur({
      // Une lecture ne dit jamais l'avertissement : seule l'écriture le porte (T1061).
      [LECTURE]: () =>
        json(200, serveur.pour(VALIDATION).length ? valide() : brouillon()),
      [VALIDATION]: () =>
        json(201, {
          ...rendu,
          lignes: [
            { ...rendu.lignes[0], stock_negatif_destination: "-2.000" },
            { ...rendu.lignes[1], stock_negatif_origine: "-1281.500" },
          ],
        }),
    });
    afficher("/deplacements/7");

    fireEvent.click(
      await screen.findByRole("button", { name: "Valider le déplacement" }),
    );

    await screen.findByText("Déplacement validé");
    expect(serveur.pour(VALIDATION)).toHaveLength(1);
    expect(screen.getByText("Validé", { exact: true })).toBeTruthy();
    const alerte = screen.getByRole("alert");
    expect(within(alerte).getByText("Stock négatif")).toBeTruthy();
    expect(
      within(alerte)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual([
      "Article 02 : le stock écrit est de −1\u202f281,5 sacs sur le site Médine 1.",
      "Article 01 : le stock écrit est de −2 sacs sur le site Médine.",
    ]);
    expect(alerte.querySelector("svg")).toBeNull();
  });

  test("sans stock négatif dans la réponse, la validation n'avertit pas", async () => {
    let courant = brouillon();
    fauxServeur({
      [LECTURE]: () => json(200, courant),
      [VALIDATION]: () => {
        courant = valide();
        return json(201, valide());
      },
    });
    afficher("/deplacements/7");

    fireEvent.click(
      await screen.findByRole("button", { name: "Valider le déplacement" }),
    );

    await screen.findByText("Déplacement validé");
    expect(screen.queryByText("Stock négatif")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
