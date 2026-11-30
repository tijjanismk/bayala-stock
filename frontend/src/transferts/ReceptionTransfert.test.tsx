import { focusManager } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";
import { quantitePourEnvoi } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";
import type { TransfertDetail } from "@/transferts/donnees";
import {
  afficher,
  DEPOT,
  detail,
  fauxServeur,
  json,
  MEDINE,
  recu,
  resume,
  SOGONIKO,
  UUID,
} from "@/transferts/essais";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const MOTIF_MANQUANT = "Une réception avec un écart porte un motif (H37).";

function champ(libelle: string): HTMLInputElement {
  return screen.getByLabelText(libelle, { selector: "input" });
}

async function cliquer(nom: string) {
  const bouton = screen.getByRole("button", { name: nom });
  await act(async () => {
    fireEvent.submit(bouton.closest("form")!);
  });
}

test("la quantité envoyée proposée repart telle que le serveur l'a écrite", () => {
  for (const envoye of ["60.000", "1284.500", "0.250", "12000.000"]) {
    expect(Number(quantitePourEnvoi(quantiteLisible(envoye)))).toBe(
      Number(envoye),
    );
  }
  expect(quantitePourEnvoi(quantiteLisible("1284.500"))).toBe("1284.5");
});

test("envoi puis réception avec écart : confirmation, motif exigé par le serveur, puis enregistrée", async () => {
  // Faux serveur qui garde l'envoi fait par le dépôt pour l'arrivée au magasin.
  let envoi: TransfertDetail | null = null;
  const requetes = fauxServeur({
    "POST /api/transferts": ({ corps }) => {
      envoi = {
        ...detail(90, DEPOT, MEDINE),
        lignes: [
          {
            article_id: 101,
            code: "ART-01",
            nom: "Article 01",
            unite: "sac",
            envoye: `${String((corps!.lignes as { quantite: string }[])[0].quantite)}.000`,
            recu: null,
            ecart: null,
          },
        ],
      };
      return json(201, envoi);
    },
    "GET /api/transferts": ({ query }) =>
      json(200, {
        elements:
          envoi && query.get("sens") === "arrivees" && query.get("site") === "1"
            ? [resume(90, DEPOT, MEDINE)]
            : [],
        total: envoi ? 1 : 0,
      }),
    "GET /api/transferts/90": () => json(200, envoi),
    "POST /api/transferts/90/reception": [
      () => json(422, { detail: MOTIF_MANQUANT }),
      () => json(201, recu(envoi!)),
    ],
  });

  // Le dépôt envoie 60 sacs au magasin.
  const routeur = afficher("/transferts/envoi");
  fireEvent.change(await screen.findByLabelText("Départ"), {
    target: { value: String(DEPOT.id) },
  });
  fireEvent.click(await screen.findByRole("radio", { name: "Magasin Médine" }));
  const recherche = screen.getByRole("combobox", {
    name: "Ajouter un article",
  });
  fireEvent.change(recherche, { target: { value: "ART-01" } });
  await screen.findByRole("option", { name: /Article 01/ });
  fireEvent.keyDown(recherche, { key: "Enter" });
  fireEvent.change(
    screen.getByLabelText("Quantité de Article 01, en sac", {
      selector: "input",
    }),
    { target: { value: "60" } },
  );
  await cliquer("Enregistrer l'envoi");
  await screen.findByText("Envoi ENV-90 enregistré");

  // Le magasin le voit arriver et l'ouvre.
  await act(async () => {
    await routeur.navigate("/transferts/arrivees");
  });
  fireEvent.click(await screen.findByRole("link", { name: /Depuis Médine 1/ }));
  const recuChamp = await screen.findByLabelText("Reçu : Article 01", {
    selector: "input",
  });
  expect((recuChamp as HTMLInputElement).value).toBe("60");

  // Il en compte 58 : premier clic, confirmation, rien ne part.
  fireEvent.change(recuChamp, { target: { value: "58" } });
  await cliquer("Enregistrer la réception");
  expect(
    screen.getByText(
      /Quantité changée sur 1 article : rien n'est encore enregistré/,
    ),
  ).toBeTruthy();
  expect(requetes.filter((r) => r.chemin.endsWith("/reception"))).toHaveLength(
    0,
  );

  // Confirmé sans motif : le serveur refuse, l'écran le dit.
  await cliquer("Confirmer la réception avec écart");
  expect(
    (await screen.findByText(MOTIF_MANQUANT)).closest("[role=alert]"),
  ).not.toBeNull();
  expect(document.activeElement).toBe(
    screen.getByLabelText("Motif de l'écart"),
  );

  // Avec le motif, la même clé repart et la réception s'enregistre.
  fireEvent.change(screen.getByLabelText("Motif de l'écart"), {
    target: { value: "Deux sacs déchirés" },
  });
  await cliquer("Confirmer la réception avec écart");
  await screen.findByText("Réception enregistrée");
  expect(routeur.state.location.pathname).toBe("/transferts/arrivees");

  const receptions = requetes.filter((r) => r.chemin.endsWith("/reception"));
  expect(receptions).toHaveLength(2);
  expect(receptions[0].cle).toMatch(UUID);
  expect(receptions[1].cle).toBe(receptions[0].cle);
  expect(receptions[0].corps).toEqual({
    site: MEDINE.id,
    retour_expediteur: false,
    motif: "",
    date_reelle: null,
    lignes: [{ article: 101, quantite: "58" }],
  });
  expect(receptions[1].corps).toMatchObject({ motif: "Deux sacs déchirés" });
});

test("une réception sans écart part au premier clic, chaque article tel qu'écrit", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () => json(201, recu(detail())),
    "GET /api/transferts": () => json(200, { elements: [], total: 0 }),
  });
  afficher("/transferts/90/reception");

  expect(
    (
      (await screen.findByLabelText("Reçu : Article 02", {
        selector: "input",
      })) as HTMLInputElement
    ).value,
  ).toBe("1 284,5");
  await cliquer("Enregistrer la réception");
  await screen.findByText("Réception enregistrée");

  const reception = requetes.find((r) => r.methode === "POST")!;
  expect(reception.corps).toEqual({
    site: MEDINE.id,
    retour_expediteur: false,
    motif: "",
    date_reelle: null,
    lignes: [
      { article: 101, quantite: "60" },
      { article: 102, quantite: "1284.5" },
    ],
  });
});

test("un champ vidé part vide, jamais changé en zéro ; le refus du serveur va sous sa ligne", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () =>
      json(422, {
        detail: "Une quantité s'écrit en décimal exact.",
        lignes: [
          {
            rang: 1,
            article_id: 101,
            message: "Une quantité s'écrit en décimal exact.",
          },
        ],
      }),
  });
  afficher("/transferts/90/reception");

  fireEvent.change(
    await screen.findByLabelText("Reçu : Article 01", { selector: "input" }),
    { target: { value: "" } },
  );
  await cliquer("Enregistrer la réception");
  fireEvent.change(screen.getByLabelText("Motif de l'écart"), {
    target: { value: "Rien reçu" },
  });
  await cliquer("Confirmer la réception avec écart");

  await screen.findByText("1 point à corriger avant d'enregistrer");
  const recu01 = champ("Reçu : Article 01");
  const message = document.getElementById(
    recu01.getAttribute("aria-describedby")!,
  )!;
  expect(message.textContent).toBe("Une quantité s'écrit en décimal exact.");
  attendreSousLeChamp(message, recu01.id, "Ligne 1, Article 01");
  expect(document.activeElement).toBe(recu01);
  const corps = requetes.find((r) => r.methode === "POST")!.corps!;
  expect((corps.lignes as unknown[])[0]).toEqual({
    article: 101,
    quantite: "",
  });
});

test("retour à l'expéditeur : depuis un envoi du site, motif demandé, reçu par l'origine", async () => {
  const envoi = detail(91, MEDINE, SOGONIKO);
  const requetes = fauxServeur({
    "GET /api/transferts/91": () => json(200, envoi),
    "POST /api/transferts/91/reception": () =>
      json(201, recu(envoi, MEDINE.id)),
    "GET /api/transferts": () => json(200, { elements: [], total: 0 }),
  });
  const routeur = afficher("/transferts/91/retour");

  await screen.findByRole("heading", { name: "Reprendre l'envoi ENV-91" });
  fireEvent.change(screen.getByLabelText("Motif du retour à l'expéditeur"), {
    target: { value: "Envoi fait par erreur" },
  });
  await cliquer("Enregistrer le retour à l'expéditeur");

  await screen.findByText("Retour à l'expéditeur enregistré");
  expect(routeur.state.location.pathname).toBe("/transferts/envois");
  expect(requetes.find((r) => r.methode === "POST")!.corps).toEqual({
    site: MEDINE.id,
    retour_expediteur: true,
    motif: "Envoi fait par erreur",
    date_reelle: null,
    lignes: [
      { article: 101, quantite: "60" },
      { article: 102, quantite: "1284.5" },
    ],
  });
});

test("un envoi déjà reçu ne se reçoit plus ; un envoi illisible dit pourquoi", async () => {
  fauxServeur({
    "GET /api/transferts/90": () => json(200, recu(detail())),
    "GET /api/transferts/92": () => json(404, { detail: "Envoi inconnu." }),
  });
  const routeur = afficher("/transferts/90/reception");
  await screen.findByText("Envoi déjà reçu");
  expect(
    screen.queryByRole("button", { name: "Enregistrer la réception" }),
  ).toBeNull();

  await act(async () => {
    await routeur.navigate("/transferts/92/reception");
  });
  expect(
    (await screen.findByText("Envoi inconnu.")).closest("[role=alert]"),
  ).not.toBeNull();
});

test("une réception coupée se fige ; le nouvel essai repart avec la même clé et le même corps", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": [
      () => Promise.reject(new TypeError("coupure")),
      () => json(201, recu(detail())),
    ],
    "GET /api/transferts": () => json(200, { elements: [], total: 0 }),
  });
  afficher("/transferts/90/reception");
  await screen.findByLabelText("Reçu : Article 01", { selector: "input" });
  await cliquer("Enregistrer la réception");

  await screen.findByText("Réponse non reçue");
  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );
  });
  await screen.findByText("Réception enregistrée");
  const envois = requetes.filter((r) => r.methode === "POST");
  expect(envois).toHaveLength(2);
  expect(envois[1].cle).toBe(envois[0].cle);
  expect(envois[1].corps).toEqual(envois[0].corps);
});

test("un motif tapé puis caché (quantité remise) ne part pas", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () => json(201, recu(detail())),
    "GET /api/transferts": () => json(200, { elements: [], total: 0 }),
  });
  afficher("/transferts/90/reception");
  const recuChamp = await screen.findByLabelText("Reçu : Article 01", {
    selector: "input",
  });
  fireEvent.change(recuChamp, { target: { value: "58" } });
  await cliquer("Enregistrer la réception");
  fireEvent.change(screen.getByLabelText("Motif de l'écart"), {
    target: { value: "Sacs déchirés" },
  });
  fireEvent.change(recuChamp, { target: { value: "60" } });
  await cliquer("Enregistrer la réception");

  await screen.findByText("Réception enregistrée");
  expect(requetes.find((r) => r.methode === "POST")!.corps).toMatchObject({
    motif: "",
  });
});

test("l'annonce de réception compte ce que le serveur a reçu, pas les lignes envoyées", async () => {
  const rendu = {
    ...recu(detail()),
    lignes: detail().lignes.map((ligne, rang) => ({
      ...ligne,
      recu: rang === 0 ? "60.000" : "0.000",
      ecart: rang === 0 ? "0.000" : ligne.envoye,
    })),
  };
  fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () => json(201, rendu),
    "GET /api/transferts": () => json(200, { elements: [], total: 0 }),
  });
  afficher("/transferts/90/reception");
  fireEvent.change(
    await screen.findByLabelText("Reçu : Article 02", { selector: "input" }),
    { target: { value: "0" } },
  );
  await cliquer("Enregistrer la réception");
  fireEvent.change(screen.getByLabelText("Motif de l'écart"), {
    target: { value: "Rien reçu de l'article 2" },
  });
  await cliquer("Confirmer la réception avec écart");

  await screen.findByText("Réception enregistrée");
  expect(
    screen.getByText(
      /Envoi ENV-90 du site Médine 1 : 1 article reçu au site Médine/,
    ),
  ).toBeTruthy();
});

test("une réception déjà faite par un autre poste : l'envoi est relu et le formulaire se ferme", async () => {
  fauxServeur({
    "GET /api/transferts/90": [
      () => json(200, detail()),
      () => json(200, recu(detail())),
    ],
    "POST /api/transferts/90/reception": () =>
      json(422, { detail: "L'envoi n° 90 a déjà sa réception (H11)." }),
  });
  afficher("/transferts/90/reception");
  await screen.findByLabelText("Reçu : Article 01", { selector: "input" });
  await cliquer("Enregistrer la réception");

  await screen.findByText("Envoi déjà reçu");
  expect(
    screen.queryByRole("button", { name: "Enregistrer la réception" }),
  ).toBeNull();
});

test("saisie figée par un 5xx : revenir sur l'onglet ne relit pas l'envoi, « Réessayer » reste", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () =>
      json(503, { detail: "Service indisponible." }),
  });
  afficher("/transferts/90/reception");
  await screen.findByLabelText("Reçu : Article 01", { selector: "input" });
  await cliquer("Enregistrer la réception");
  await screen.findByText("Envoi en suspens");

  await act(async () => {
    focusManager.setFocused(false);
    focusManager.setFocused(true);
  });
  expect(
    screen.getByRole("button", { name: "Réessayer le même envoi" }),
  ).toBeTruthy();
  expect(
    requetes.filter((r) => r.chemin === "/api/transferts/90"),
  ).toHaveLength(1);
  focusManager.setFocused(undefined);
});

test("une virgule dans une quantité reçue part en point", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () =>
      json(422, {
        detail: "Une réception avec un écart porte un motif (H37).",
      }),
  });
  afficher("/transferts/90/reception");
  fireEvent.change(
    await screen.findByLabelText("Reçu : Article 01", { selector: "input" }),
    { target: { value: "58,5" } },
  );
  await cliquer("Enregistrer la réception");
  await cliquer("Confirmer la réception avec écart");

  await screen.findByText("Une réception avec un écart porte un motif (H37).");
  const corps = requetes.find((r) => r.methode === "POST")!.corps!;
  expect((corps.lignes as unknown[])[0]).toEqual({
    article: 101,
    quantite: "58.5",
  });
});

test("403 et 409 sur la réception : message du serveur, saisie non figée", async () => {
  fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": [
      () =>
        json(403, {
          detail: "Vous n'avez pas le droit de recevoir un transfert.",
          droit: "stock.recevoir_transfert",
        }),
      () =>
        json(409, {
          detail:
            "Cette clé désigne déjà un autre geste : rien n'a été enregistré.",
        }),
    ],
  });
  afficher("/transferts/90/reception");
  await screen.findByLabelText("Reçu : Article 01", { selector: "input" });
  await cliquer("Enregistrer la réception");
  await screen.findByText("Vous n'avez pas le droit de recevoir un transfert.");
  expect(screen.queryByText("Réessayer le même envoi")).toBeNull();

  await cliquer("Enregistrer la réception");
  await screen.findByText(/Rien n'est enregistré à votre nom/);
  expect(
    screen.getByRole("button", { name: "Enregistrer la réception" }),
  ).toBeTruthy();
});

test("une panne en lecture de l'envoi se dit en clair", async () => {
  fauxServeur({
    "GET /api/transferts/90": () => Promise.reject(new TypeError("coupure")),
  });
  afficher("/transferts/90/reception");
  expect(
    (await screen.findByText(/Le serveur n'a pas répondu/)).closest(
      "[role=alert]",
    ),
  ).not.toBeNull();
});

test("l'unité de chaque article s'affiche avec l'envoyé et à côté du reçu", async () => {
  fauxServeur({ "GET /api/transferts/90": () => json(200, detail()) });
  afficher("/transferts/90/reception");

  const champ = await screen.findByLabelText("Reçu : Article 02", {
    selector: "input",
  });
  const ligne = champ.closest("tr")!;
  expect(ligne.textContent).toContain("1 284,5 sacs");
  expect(champ.nextElementSibling?.textContent).toBe("sac");
});

test("un retour figé s'accorde au masculin, une réception au féminin", async () => {
  fauxServeur({
    "GET /api/transferts/91": () => json(200, detail(91, MEDINE, SOGONIKO)),
    "POST /api/transferts/91/reception": () =>
      Promise.reject(new TypeError("coupure")),
  });
  afficher("/transferts/91/retour");
  fireEvent.change(
    await screen.findByLabelText("Motif du retour à l'expéditeur"),
    { target: { value: "Erreur d'envoi" } },
  );
  await cliquer("Enregistrer le retour à l'expéditeur");
  expect(
    await screen.findByText(/Le retour est peut-être déjà enregistré\./),
  ).toBeTruthy();
  cleanup();

  fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () =>
      Promise.reject(new TypeError("coupure")),
  });
  afficher("/transferts/90/reception");
  await screen.findByLabelText("Reçu : Article 01", { selector: "input" });
  await cliquer("Enregistrer la réception");
  expect(
    await screen.findByText(/La réception est peut-être déjà enregistrée\./),
  ).toBeTruthy();
});

test("un double appui sur « Enregistrer la réception » n'envoie qu'une fois (E-23)", async () => {
  let repondre: (reponse: Response) => void = () => {};
  const requetes = fauxServeur({
    "GET /api/transferts/90": () => json(200, detail()),
    "POST /api/transferts/90/reception": () =>
      new Promise<Response>((resolve) => {
        repondre = resolve;
      }),
    "GET /api/transferts": () => json(200, { elements: [], total: 0 }),
  });
  afficher("/transferts/90/reception");
  await screen.findByLabelText("Reçu : Article 01", { selector: "input" });
  const formulaire = screen
    .getByRole("button", { name: "Enregistrer la réception" })
    .closest("form")!;
  await act(async () => {
    fireEvent.submit(formulaire);
    fireEvent.submit(formulaire);
  });
  await act(async () => {
    repondre(json(201, recu(detail())));
  });
  await screen.findByText("Réception enregistrée");
  expect(requetes.filter((r) => r.methode === "POST")).toHaveLength(1);
});

test("les colonnes N°, Article, Envoyé, Reçu ; le récapitulatif est retiré (E-23)", async () => {
  fauxServeur({ "GET /api/transferts/90": () => json(200, detail()) });
  afficher("/transferts/90/reception");
  await screen.findByLabelText("Reçu : Article 01", { selector: "input" });
  const tete = within(screen.getByRole("table")).getAllByRole("columnheader");
  expect(tete.map((colonne) => colonne.textContent)).toEqual([
    "N°",
    "Article",
    "Envoyé",
    "Reçu",
  ]);
  expect(screen.queryByText("Récapitulatif")).toBeNull();
});
