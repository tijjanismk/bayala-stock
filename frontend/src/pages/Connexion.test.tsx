import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
  magasin,
  json,
  monter,
  nonConnecte,
  poserCookieCsrf,
  simuler,
} from "@/coque/essais";

// Écran de connexion (E-1b) : critères de la ligne E-1b de docs/plan/taches.md.

beforeEach(() => poserCookieCsrf("jeton"));

afterEach(() => {
  cleanup();
  poserCookieCsrf(null);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function remplir(identifiant = "awa.diarra", motDePasse = "secret-essai") {
  fireEvent.change(screen.getByLabelText("Identifiant"), {
    target: { value: identifiant },
  });
  fireEvent.change(screen.getByLabelText("Mot de passe"), {
    target: { value: motDePasse },
  });
  fireEvent.click(screen.getByRole("button", { name: "Se connecter" }));
}

test("les champs se remplissent par le gestionnaire de mots de passe, et le collage est permis", async () => {
  simuler({ "GET /api/moi": nonConnecte });
  monter("/connexion");

  const identifiant = await screen.findByLabelText("Identifiant");
  const motDePasse = screen.getByLabelText("Mot de passe");
  expect(identifiant.getAttribute("autocomplete")).toBe("username");
  expect(identifiant.getAttribute("autocapitalize")).toBe("none");
  expect(motDePasse.getAttribute("autocomplete")).toBe("current-password");
  expect(motDePasse.getAttribute("type")).toBe("password");
  // fireEvent rend faux si l'écran a empêché l'événement.
  expect(fireEvent.paste(identifiant)).toBe(true);
  expect(fireEvent.paste(motDePasse)).toBe(true);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "Connexion",
  );
  await waitFor(() => expect(document.title).toBe("Connexion, Bayala Stock"));
});

test.each([
  ["gestionnaire", magasin],
  [
    "administrateur",
    { ...magasin, superutilisateur: true, administration: true },
  ],
])(
  "la connexion d’un %s envoie le jeton CSRF et ouvre l’accueil",
  async (_, compte) => {
    let connecte = false;
    const reseau = simuler({
      "GET /api/moi": () => (connecte ? json(200, compte) : nonConnecte()),
      "POST /api/connexion": () => {
        connecte = true;
        return json(200, compte);
      },
    });
    const { routeur } = monter("/rapports");

    await screen.findByRole("heading", { name: "Connexion" });
    expect(routeur.state.location.pathname).toBe("/connexion");
    remplir();

    await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
    expect(routeur.state.location.pathname).toBe("/");
    const envoi = reseau.pour("POST /api/connexion")[0];
    expect(envoi.headers.get("X-CSRFToken")).toBe("jeton");
    expect(await envoi.json()).toEqual({
      identifiant: "awa.diarra",
      mot_de_passe: "secret-essai",
    });
    // La réponse de la connexion tient lieu de /api/moi : pas de second appel.
    expect(reseau.pour("GET /api/moi")).toHaveLength(1);
  },
);

describe("un refus s'affiche en toutes lettres, en role=alert", () => {
  test.each([
    [
      "401, message du serveur",
      () => json(401, { detail: "Identifiant ou mot de passe incorrect." }),
      "Identifiant ou mot de passe incorrect.",
    ],
    [
      "429, message du serveur",
      () =>
        json(429, {
          detail: "Trop d'essais. Réessayez dans quelques minutes.",
        }),
      "Trop d'essais. Réessayez dans quelques minutes.",
    ],
    [
      "422 de ninja, hors du format Erreur",
      () =>
        json(422, {
          detail: [{ type: "missing", loc: ["body"], msg: "Field required" }],
        }),
      "Le serveur n'a pas pu traiter la demande. Réessayez dans un instant.",
    ],
    [
      "500 en HTML",
      () =>
        new Response("<h1>Server Error (500)</h1>", {
          status: 500,
          headers: { "Content-Type": "text/html" },
        }),
      "Le serveur n'a pas pu traiter la demande. Réessayez dans un instant.",
    ],
    [
      "réseau coupé",
      () => {
        throw new TypeError("Failed to fetch");
      },
      "Serveur injoignable. Vérifiez la connexion, puis réessayez.",
    ],
  ])("%s", async (_, reponse, message) => {
    simuler({ "GET /api/moi": nonConnecte, "POST /api/connexion": reponse });
    monter("/connexion");
    await screen.findByLabelText("Identifiant");

    remplir();

    const alerte = await screen.findByRole("alert");
    // Le titre dit l'échec, le texte du serveur dit pourquoi (ADR 0021).
    expect(alerte.textContent).toBe(`La connexion a échoué.${message}`);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Connexion",
    );
    // Le bouton revient : on peut corriger et réessayer.
    expect(
      screen
        .getByRole("button", { name: "Se connecter" })
        .hasAttribute("disabled"),
    ).toBe(false);
  });
});

test("un jeton refusé (403) est relu et l'écran invite à réessayer", async () => {
  const reseau = simuler({
    "GET /api/moi": nonConnecte,
    "POST /api/connexion": () =>
      json(403, { detail: "Jeton CSRF absent ou invalide." }),
  });
  monter("/connexion");
  await screen.findByLabelText("Identifiant");
  await waitFor(() => expect(reseau.pour("GET /api/moi")).toHaveLength(1));

  remplir();

  expect((await screen.findByRole("alert")).textContent).toBe(
    "La connexion a échoué.La page a expiré. Réessayez : elle vient d'être renouvelée.",
  );
  expect(reseau.pour("GET /api/moi")).toHaveLength(2);
});

test("sans cookie CSRF, l'écran le demande à /api/moi avant d'envoyer", async () => {
  poserCookieCsrf(null);
  const reseau = simuler({
    "GET /api/moi": () => {
      poserCookieCsrf("neuf");
      return nonConnecte();
    },
    "POST /api/connexion": () => json(200, magasin),
  });
  monter("/connexion");
  await screen.findByLabelText("Identifiant");
  poserCookieCsrf(null);

  remplir();

  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
  expect(reseau.pour("POST /api/connexion")[0].headers.get("X-CSRFToken")).toBe(
    "neuf",
  );
});

test("déjà connecté, l'écran de connexion ramène à l'accueil", async () => {
  simuler({ "GET /api/moi": () => json(200, magasin) });
  const { routeur } = monter("/connexion");

  await screen.findByRole("heading", { name: "Que voulez-vous faire ?" });
  expect(routeur.state.location.pathname).toBe("/");
});
