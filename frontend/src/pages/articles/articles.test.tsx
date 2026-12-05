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
  attendreSousLeChamp,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";

// Critères d'E-2 pour les articles : recherche dès deux caractères, refus du
// serveur sous le champ, compté par le bandeau en tête (E-22), archivage
// confirmé avant l'envoi.

// E-37 : les gestes d'archivage sont cachés à l'écran ; ce fichier garde leurs
// tests, l'interrupteur forcé à vrai. Le cas caché : `archivage-cache.test.tsx`.
vi.mock("@/pages/referentiels/DialogueArchivage", async (original) => ({
  ...(await original<
    typeof import("@/pages/referentiels/DialogueArchivage")
  >()),
  ARCHIVAGE_A_L_ECRAN: true,
}));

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

// Le formulaire d'article lit les unités du serveur (M-16, E-15).
const UNITES = {
  "GET /api/unites": () =>
    reponseJson(200, [
      { id: 1, nom: "carton", archive: false },
      { id: 2, nom: "pièce", archive: false },
      { id: 3, nom: "sac", archive: false },
    ]),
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
    ...UNITES,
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
    ...UNITES,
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

test("un nouvel article se crée sans code et l'écran affiche le code reçu", async () => {
  const reseau = simulerReseau({
    ...UNITES,
    "POST /api/articles": () =>
      reponseJson(201, { ...SEL, code: "ART-00042", archive: false }),
    "GET /api/articles": () => reponseJson(200, { total: 0, elements: [] }),
  });
  const routeur = afficher(routes, "/articles/nouveau");

  expect(screen.queryByLabelText("Code")).toBeNull();
  expect(screen.getByLabelText("Unité")).toHaveProperty("value", "pièce");
  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Sel fin 25 kg" },
  });
  await screen.findByRole("option", { name: "sac" });
  fireEvent.change(screen.getByLabelText("Unité"), {
    target: { value: "sac" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  expect(
    await screen.findByText("Article ART-00042 enregistré."),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/articles");
  const [envoi] = reseau.pour("POST /api/articles");
  expect(await envoi.json()).toEqual({
    nom: "Sel fin 25 kg",
    unite: "sac",
  });
});

test("l'unité se choisit dans la liste du serveur, sans saisie libre", async () => {
  const reseau = simulerReseau({ ...UNITES });
  afficher(routes, "/articles/nouveau");

  const champ = screen.getByLabelText("Unité");
  expect(champ.tagName).toBe("SELECT");
  await screen.findByRole("option", { name: "carton" });
  const options = within(champ).getAllByRole("option");
  expect(options.map((o) => o.textContent)).toEqual(["carton", "pièce", "sac"]);
  expect(reseau.pour("GET /api/unites")).toHaveLength(1);
});

test("à la modification, une unité archivée reste proposée", async () => {
  simulerReseau({ ...UNITES, ...LECTURES_DE_LA_FICHE });
  afficher(
    [
      {
        path: "/articles/:id",
        element: <FicheArticleContenu article={{ ...SUCRE, unite: "fût" }} />,
      },
    ],
    "/articles/7",
  );

  await screen.findByRole("option", { name: "carton" });
  expect(screen.getByLabelText("Unité")).toHaveProperty("value", "fût");
  expect(screen.getByRole("option", { name: "fût" })).toBeDefined();
});

test("le refus du serveur s'affiche sous le champ concerné, compté par le bandeau", async () => {
  simulerReseau({
    ...UNITES,
    "POST /api/articles": () =>
      reponseJson(422, {
        detail: "« nom » : Ce champ ne peut pas être vide.",
        champs: { nom: "Ce champ ne peut pas être vide." },
      }),
  });
  afficher(routes, "/articles/nouveau");

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  const message = await screen.findByText("Ce champ ne peut pas être vide.");
  attendreSousLeChamp(message, "article-nom", "Nom");
  expect(
    screen.getByText("1 point à corriger avant d'enregistrer"),
  ).toBeDefined();
  const champ = screen.getByLabelText("Nom");
  await waitFor(() => expect(document.activeElement).toBe(champ));
  expect(
    screen.getByLabelText("Unité").getAttribute("aria-invalid"),
  ).toBeNull();
});

test("à la création, un refus sur le code, non affiché, va en tête", async () => {
  simulerReseau({
    ...UNITES,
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

  const messages = await screen.findAllByText(/Ce code existe déjà/);
  expect(messages[0]!.closest("#article-refus")).not.toBeNull();
  await waitFor(() => expect(document.activeElement?.id).toBe("article-refus"));
});

test("un refus hors du format des erreurs reste lisible", async () => {
  simulerReseau({
    ...UNITES,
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
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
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

// La fiche article lit aussi ses mouvements et les sites (E-8).
const LECTURES_DE_LA_FICHE = {
  "GET /api/stock/articles/7": () =>
    reponseJson(200, {
      total: 0,
      article_id: 7,
      code: "SUC-050",
      nom: "Sucre en poudre 50 kg",
      site_id: null,
      depuis: "2026-08-27",
      jusqua: null,
      elements: [],
    }),
  "GET /api/sites": () => reponseJson(200, []),
};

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
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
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
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
    "PATCH /api/articles/7": () =>
      reponseJson(200, { ...SUCRE, archive: true }),
    "GET /api/articles": () => reponseJson(200, { total: 0, elements: [] }),
  });
  const routeur = afficherFiche();

  fireEvent.click(screen.getByRole("button", { name: "Archiver l'article…" }));
  const fenetre = await screen.findByRole("dialog", {
    name: "Archiver Sucre en poudre 50 kg ?",
  });
  expect(reseau.pour("PATCH /api/articles/7")).toHaveLength(0);

  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Garder l'article" }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(reseau.pour("PATCH /api/articles/7")).toHaveLength(0);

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
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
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

// Relecture d'E-2 (parent, 2026-11-27).

test("après un refus sans champ, le focus va au message", async () => {
  simulerReseau({
    ...UNITES,
    "POST /api/articles": () =>
      reponseJson(403, {
        detail: "Vous n'avez pas le droit de gérer les articles.",
      }),
  });
  afficher(routes, "/articles/nouveau");

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  await screen.findByText("Vous n'avez pas le droit de gérer les articles.");
  await waitFor(() => expect(document.activeElement?.id).toBe("article-refus"));
});

test("un double clic n'envoie qu'une fois", async () => {
  const reseau = simulerReseau({
    ...UNITES,
    "POST /api/articles": () => reponseJson(201, SEL),
    "GET /api/articles": () => reponseJson(200, { total: 0, elements: [] }),
  });
  afficher(routes, "/articles/nouveau");

  const bouton = screen.getByRole("button", { name: "Enregistrer l'article" });
  fireEvent.click(bouton);
  fireEvent.click(bouton);

  await screen.findByText("Article SEL-025 enregistré.");
  expect(reseau.pour("POST /api/articles")).toHaveLength(1);
});

test("un 409 affiche le message du serveur", async () => {
  simulerReseau({
    ...UNITES,
    "POST /api/articles": () =>
      reponseJson(409, { detail: "Cet envoi a déjà été reçu." }),
  });
  afficher(routes, "/articles/nouveau");

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  expect(await screen.findByText("Cet envoi a déjà été reçu.")).toBeDefined();
  expect(screen.getByText("L'article n'est pas enregistré.")).toBeDefined();
});

test("un refus de la modification va sous son champ, sans être répété en tête", async () => {
  simulerReseau({
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
    "PATCH /api/articles/7": () =>
      reponseJson(422, {
        detail: "L'unité est figée : l'article a déjà des mouvements.",
        champs: {
          unite: "L'unité est figée : l'article a déjà des mouvements.",
        },
      }),
  });
  afficherFiche();

  fireEvent.change(screen.getByLabelText("Unité"), {
    target: { value: "carton" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  const messages = await screen.findAllByText(
    "L'unité est figée : l'article a déjà des mouvements.",
  );
  expect(messages).toHaveLength(1);
  attendreSousLeChamp(messages[0], "article-unite", "Unité");
  expect(screen.queryByText("L'article n'est pas modifié.")).toBeNull();
  await waitFor(() =>
    expect(document.activeElement).toBe(screen.getByLabelText("Unité")),
  );
});

test("une fiche inchangée n'envoie rien et le dit", async () => {
  const reseau = simulerReseau({
    ...UNITES,
    ...LECTURES_DE_LA_FICHE,
  });
  afficherFiche();

  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer l'article" }),
  );

  expect(
    await screen.findByText("Rien n'a changé : il n'y a rien à enregistrer."),
  ).toBeDefined();
  expect(screen.queryByText("Article SUC-050 enregistré.")).toBeNull();
  expect(reseau.pour("PATCH /api/articles/7")).toHaveLength(0);
});

test("pendant une recherche, la légende ne donne pas l'ancien nombre", async () => {
  let repondre: (reponse: Response) => void = () => {};
  simulerReseau({
    ...UNITES,
    "GET /api/articles": (requete) =>
      parametres(requete).get("recherche") === "su"
        ? new Promise<Response>((resoudre) => {
            repondre = resoudre;
          })
        : reponseJson(200, { total: 2, elements: [SUCRE, SEL] }),
  });
  afficher(routes, "/articles");
  await screen.findByText("2 articles, par code", { selector: "caption" });

  fireEvent.change(screen.getByLabelText("Chercher un article"), {
    target: { value: "su" },
  });

  expect(
    await screen.findByText("Recherche de « su »…", { selector: "caption" }),
  ).toBeDefined();
  expect(screen.queryByText(/trouvés? pour « su »/)).toBeNull();

  repondre(reponseJson(200, { total: 1, elements: [SUCRE] }));
  expect(
    await screen.findByText("1 article trouvé pour « su »", {
      selector: "caption",
    }),
  ).toBeDefined();
});
