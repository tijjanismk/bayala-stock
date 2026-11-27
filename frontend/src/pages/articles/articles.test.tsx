import {
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { FicheArticleContenu } from "@/pages/articles/FicheArticle";
import { ListeArticles } from "@/pages/articles/ListeArticles";
import {
  afficher,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";

// Critères d'E-2 pour les articles : recherche dès deux caractères, refus du
// serveur sous le champ en « alert », archivage confirmé avant l'envoi.

const SUCRE = {
  id: 7,
  code: "SUC-050",
  nom: "Sucre en poudre 50 kg",
  unite: "sac",
  archive: false,
};
const SEL = {
  id: 9,
  code: "SEL-025",
  nom: "Sel fin 25 kg",
  unite: "sac",
  archive: true,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function parametres(requete: Request) {
  return new URL(requete.url).searchParams;
}

test("la liste montre les articles, archivés compris, sans recherche sous deux caractères", async () => {
  const reseau = simulerReseau({
    "GET /api/articles": () =>
      reponseJson(200, { total: 2, elements: [SUCRE, SEL] }),
  });
  afficher(routes, "/articles");

  expect(
    await screen.findByRole("link", { name: "Sucre en poudre 50 kg" }),
  ).toHaveProperty("pathname", "/articles/7");
  const ligneSel = screen.getByRole("row", { name: /Sel fin 25 kg/ });
  expect(within(ligneSel).getByText("Archivé")).toBeDefined();
  expect(
    screen.getByText("2 articles, par code", { selector: "caption" }),
  ).toBeDefined();

  fireEvent.change(screen.getByLabelText("Chercher un article"), {
    target: { value: "s" },
  });
  await waitFor(() => expect(screen.getByDisplayValue("s")).toBeDefined());
  for (const requete of reseau.pour("GET /api/articles")) {
    expect(parametres(requete).get("recherche")).toBeNull();
    expect(parametres(requete).get("archives")).toBe("inclus");
    expect(parametres(requete).get("par_page")).toBe("50");
  }
});

test("la recherche par code ou par nom part dès deux caractères", async () => {
  const reseau = simulerReseau({
    "GET /api/articles": (requete) =>
      parametres(requete).get("recherche") === "su"
        ? reponseJson(200, { total: 1, elements: [SUCRE] })
        : reponseJson(200, { total: 2, elements: [SUCRE, SEL] }),
  });
  afficher(routes, "/articles");
  await screen.findByText("2 articles, par code", { selector: "caption" });

  fireEvent.change(screen.getByLabelText("Chercher un article"), {
    target: { value: "su" },
  });

  expect(
    await screen.findByText("1 article trouvé pour « su »", {
      selector: "caption",
    }),
  ).toBeDefined();
  expect(screen.queryByRole("link", { name: "Sel fin 25 kg" })).toBeNull();
  const recherches = reseau
    .pour("GET /api/articles")
    .map((r) => parametres(r).get("recherche"));
  expect(recherches).toEqual([null, "su"]);
});

test("la liste dit quand le serveur ne répond pas", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => {
      throw new TypeError("réseau coupé");
    }),
  );
  afficher(routes, "/articles");

  expect(
    await screen.findByText("La liste des articles n'a pas pu être lue."),
  ).toBeDefined();
  expect(
    screen.getByText(
      "Le serveur ne répond pas. Vérifiez la connexion, puis recommencez.",
    ),
  ).toBeDefined();
});

test("un nouvel article s'enregistre et la liste le confirme", async () => {
  const reseau = simulerReseau({
    "POST /api/articles": () => reponseJson(201, { ...SEL, archive: false }),
    "GET /api/articles": () => reponseJson(200, { total: 0, elements: [] }),
  });
  const routeur = afficher(routes, "/articles/nouveau");

  expect(screen.getByLabelText("Unité")).toHaveProperty("value", "pièce");
  fireEvent.change(screen.getByLabelText("Code"), {
    target: { value: "SEL-025" },
  });
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Sel fin 25 kg" },
  });
  fireEvent.change(screen.getByLabelText("Unité"), {
    target: { value: "sac" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  expect(await screen.findByText("Article SEL-025 enregistré.")).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/articles");
  const [envoi] = reseau.pour("POST /api/articles");
  expect(await envoi.json()).toEqual({
    code: "SEL-025",
    nom: "Sel fin 25 kg",
    unite: "sac",
  });
});

test("le refus du serveur s'affiche sous le champ concerné, en alerte", async () => {
  simulerReseau({
    "POST /api/articles": () =>
      reponseJson(422, {
        detail: "« code » : Ce code existe déjà.",
        champs: { code: "Ce code existe déjà." },
      }),
  });
  afficher(routes, "/articles/nouveau");

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  const message = await screen.findByText("Ce code existe déjà.");
  const alerte = message.closest('[role="alert"]');
  expect(alerte?.id).toBe("erreur-article-code");
  const champ = screen.getByLabelText("Code");
  expect(champ.getAttribute("aria-invalid")).toBe("true");
  expect(champ.getAttribute("aria-describedby")).toContain(
    "erreur-article-code",
  );
  expect(screen.getByText("L'article n'est pas enregistré.")).toBeDefined();
  await waitFor(() => expect(document.activeElement).toBe(champ));
  expect(screen.getByLabelText("Nom").getAttribute("aria-invalid")).toBeNull();
});

test("un refus hors du format des erreurs reste lisible", async () => {
  simulerReseau({
    "POST /api/articles": () =>
      new Response("<h1>Server Error</h1>", {
        status: 500,
        headers: { "Content-Type": "text/html" },
      }),
  });
  afficher(routes, "/articles/nouveau");

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  expect(
    await screen.findByText(/Le serveur a répondu par une erreur \(500\)/),
  ).toBeDefined();
});

test("sans le droit, le message du serveur s'affiche", async () => {
  simulerReseau({
    "POST /api/articles": () =>
      reponseJson(403, {
        detail: "Vous n'avez pas le droit de gérer les articles.",
        droit: "referentiels.gerer_articles",
      }),
  });
  afficher(routes, "/articles/nouveau");

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  expect(
    await screen.findByText("Vous n'avez pas le droit de gérer les articles."),
  ).toBeDefined();
});

function afficherFiche() {
  return afficher(
    [
      {
        path: "/articles/:id",
        element: <FicheArticleContenu article={SUCRE} />,
      },
      { path: "/articles", element: <ListeArticles /> },
    ],
    "/articles/7",
  );
}

test("la modification n'envoie que les champs changés, jamais le code", async () => {
  const reseau = simulerReseau({
    "PATCH /api/articles/7": () =>
      reponseJson(200, { ...SUCRE, nom: "Sucre en poudre, sac de 50 kg" }),
  });
  afficherFiche();

  expect(screen.getByLabelText("Code")).toHaveProperty("readOnly", true);
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Sucre en poudre, sac de 50 kg" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  expect(await screen.findByText("Article SUC-050 enregistré.")).toBeDefined();
  const [envoi] = reseau.pour("PATCH /api/articles/7");
  expect(await envoi.json()).toEqual({
    nom: "Sucre en poudre, sac de 50 kg",
  });
});

test("l'archivage se confirme avant d'être envoyé", async () => {
  const reseau = simulerReseau({
    "PATCH /api/articles/7": () =>
      reponseJson(200, { ...SUCRE, archive: true }),
    "GET /api/articles": () => reponseJson(200, { total: 0, elements: [] }),
  });
  const routeur = afficherFiche();

  fireEvent.click(screen.getByRole("button", { name: "Archiver l'article…" }));
  const fenetre = await screen.findByRole("dialog", {
    name: "Archiver Sucre en poudre 50 kg ?",
  });
  expect(reseau.recues).toHaveLength(0);

  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Garder l'article" }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(reseau.recues).toHaveLength(0);

  fireEvent.click(screen.getByRole("button", { name: "Archiver l'article…" }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Archiver l'article",
    }),
  );

  expect(await screen.findByText("Article SUC-050 archivé.")).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/articles");
  const [envoi] = reseau.pour("PATCH /api/articles/7");
  expect(await envoi.json()).toEqual({ archive: true });
});

test("un archivage refusé par le serveur s'affiche dans la fenêtre", async () => {
  simulerReseau({
    "PATCH /api/articles/7": () =>
      reponseJson(422, {
        detail:
          "Sucre en poudre 50 kg a encore du stock : 12 au magasin Médine.",
      }),
  });
  afficherFiche();

  fireEvent.click(screen.getByRole("button", { name: "Archiver l'article…" }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Archiver l'article",
    }),
  );

  const fenetre = screen.getByRole("dialog");
  expect(
    await within(fenetre).findByText(
      "Sucre en poudre 50 kg a encore du stock : 12 au magasin Médine.",
    ),
  ).toBeDefined();
  expect(within(fenetre).getByRole("alert")).toBeDefined();
});
