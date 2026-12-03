import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";
import type { Commande } from "@/pages/commandes/commandes";
import {
  enGardantLeDetail,
  lignesALivrer,
  lignesEnvoyees,
  lireDetailRefus,
  manquesAProposer,
} from "@/pages/commandes/livraison";

// Tests d'E-4 : livraison et annulation du non-livré, réseau simulé
// (CONTEXT.md, Tests). Le faux serveur garde les gestes par clé
// d'idempotence, comme la base (ADR 0007) ; il ne calcule rien : chaque
// test lui dit quoi rendre.

const MAGASIN = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin" as const,
  archive: false,
  ecriture: true,
};
const RIZ = { id: 101, code: "RIZ-050", nom: "Riz brisé 50 kg", unite: "sac" };
const THE = { id: 102, code: "THE-020", nom: "Thé vert", unite: "carton" };

function ligne(
  article: typeof RIZ,
  quantite: string,
  livre = "0.000",
  reste = quantite,
  site: { id: number; code: string; nom: string } = MAGASIN,
) {
  return {
    id: article.id + 1000 + site.id * 100,
    site_id: site.id,
    site_code: site.code,
    site_nom: site.nom,
    article_id: article.id,
    article_code: article.code,
    article_nom: article.nom,
    unite: article.unite,
    quantite,
    livre,
    annule: "0.000",
    repris: "0.000",
    reste,
  };
}

function commande(changes: Partial<Commande> = {}): Commande {
  return {
    id: 42,
    numero: "CMD-42",
    client_id: 7,
    client_nom: "Boutique Sidibé",
    magasin_id: MAGASIN.id,
    magasin_code: MAGASIN.code,
    magasin_nom: MAGASIN.nom,
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    figee_le: null,
    soldee_le: null,
    reference: null,
    lignes: [ligne(RIZ, "20.000"), ligne(THE, "6.500")],
    ...changes,
  };
}

const SOLDEE = commande({
  figee_le: "2026-11-28T09:00:00Z",
  soldee_le: "2026-11-28T09:00:00Z",
  lignes: [
    ligne(RIZ, "20.000", "20.000", "0.000"),
    ligne(THE, "6.500", "6.500", "0.000"),
  ],
});

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

/** Refus de stock tel que l'écrit le serveur (M-7, `stock/services.py`). */
function refusDeStock(
  rangs: {
    rang: number;
    article: typeof RIZ;
    dispo: string;
    manque: string;
    presentSuffit?: boolean;
  }[],
  annulationPossible = false,
) {
  return json(422, {
    detail: annulationPossible
      ? "Stock insuffisant. Stock insuffisant : l'annulation du non-livré de ces lignes est possible (H5) ; rien n'a été livré ni annulé."
      : "Stock insuffisant.",
    lignes: rangs.map(({ rang, article, dispo, manque, presentSuffit }) => ({
      rang,
      article_id: article.id,
      code: article.code,
      nom: article.nom,
      message: `${article.nom} : Stock insuffisant : disponible ${dispo}, manque ${manque}.`,
      disponible: `${dispo}.000`,
      manque: `${manque}.000`,
      present_suffit: presentSuffit ?? false,
    })),
    ...(annulationPossible ? { annulation_possible: true } : {}),
  });
}

type SiteSimule = { id: number; code: string; nom: string; nature: string };
const DEPOT_SOG = { id: 2, code: "SOG", nom: "Sogoniko", nature: "depot" };
const DEPOT_KAL = { id: 3, code: "KAL", nom: "Kalaban", nature: "depot" };

/** La réponse de `GET /magasins/1/emplacements` : chaque article sur chaque site. */
function emplacements(articles: string[], sites: [SiteSimule, string][]) {
  return json(
    200,
    articles.flatMap((article) =>
      sites.map(([site, quantite]) => ({
        site_id: site.id,
        site_code: site.code,
        site_nom: site.nom,
        nature: site.nature,
        article_id: Number(article),
        quantite,
      })),
    ),
  );
}

type Appel = { chemin: string; cle: string | null; corps: unknown };
type Issue = "ok" | "perdue" | Response;

/**
 * Faux serveur. `livraisons` et `annulations` servent les POST dans l'ordre ;
 * « ok » rend le geste et passe la commande à `apres` ; « perdue » l'enregistre
 * puis coupe la connexion. Une clé déjà vue rend le geste déjà enregistré.
 */
function fauxServeur({
  lue = () => commande(),
  apres = SOLDEE,
  livraisons = [],
  annulations = [],
  liste,
  sites = [[MAGASIN, "50.000"]],
}: {
  lue?: () => Commande | Response;
  apres?: Commande;
  livraisons?: Issue[];
  annulations?: Issue[];
  liste?: () => Response;
  /** Stock par site (A-13), le même pour chaque article ; ou une réponse. */
  sites?: [SiteSimule, string][] | (() => Response);
} = {}) {
  const appels: Appel[] = [];
  const parCle = new Map<string, unknown>();
  let actuelle: () => Commande | Response = lue;
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    const chemin = url.pathname;
    if (requete.method === "GET" && chemin === "/api/commandes") {
      appels.push({
        chemin: url.pathname + url.search,
        cle: null,
        corps: null,
      });
      if (liste) return liste();
      return json(200, { elements: [], total: 0 });
    }
    if (requete.method === "GET" && chemin === "/api/commandes/42") {
      const rendu = actuelle();
      return rendu instanceof Response ? rendu : json(200, rendu);
    }
    if (requete.method === "GET" && chemin === "/api/magasins/1/emplacements")
      return typeof sites === "function"
        ? sites()
        : emplacements(url.searchParams.getAll("article"), sites);
    if (requete.method === "GET") return json(404, { detail: "Introuvable." });
    const appel: Appel = {
      chemin,
      cle: requete.headers.get("Idempotency-Key"),
      corps: await requete.json(),
    };
    appels.push(appel);
    const deja = parCle.get(appel.cle ?? "");
    if (deja) return json(201, deja);
    const file = chemin.endsWith("/livraisons/sites")
      ? livraisons
      : annulations;
    const issue = file.shift();
    if (!issue) throw new Error(`POST inattendu : ${chemin}`);
    if (issue instanceof Response) return issue;
    const corps = appel.corps as {
      lignes?: {
        article: number;
        quantite: string;
        site?: number;
        depuis?: number;
      }[];
      cause?: string;
      motif?: string;
    };
    // Une livraison par site d'où part la marchandise (ADR 0022).
    const departs = [
      ...new Set(
        (corps.lignes ?? []).map((l) => l.depuis ?? l.site ?? MAGASIN.id),
      ),
    ];
    const rendu = chemin.endsWith("/livraisons/sites")
      ? {
          livraisons: departs.map((depart, rang) => ({
            id: 90 + rang,
            commande_id: 42,
            operation_id: 500 + rang,
            site_id: depart,
            site_code: `S${depart}`,
            site_nom: `Site ${depart}`,
            date_reelle: "2026-11-28T10:00:00Z",
            lignes: (corps.lignes ?? [])
              .filter((l) => (l.depuis ?? l.site ?? MAGASIN.id) === depart)
              .map((l) => ({ article_id: l.article, quantite: l.quantite })),
          })),
        }
      : {
          id: 90,
          commande_id: 42,
          operation_id: 500,
          site_id: MAGASIN.id,
          date_reelle: "2026-11-28T10:00:00Z",
          cause: corps.cause,
          motif: corps.motif,
          lignes: (corps.lignes ?? [{ article: RIZ.id, quantite: "20" }]).map(
            (l) => ({ article_id: l.article, quantite: l.quantite }),
          ),
        };
    parCle.set(appel.cle ?? "", rendu);
    actuelle = () => apres;
    if (issue === "perdue") throw new TypeError("Failed to fetch");
    return json(201, rendu);
  });
  vi.stubGlobal("fetch", faux);
  return {
    appels,
    livraisons: () =>
      appels.filter((a) => a.chemin.endsWith("/livraisons/sites")),
    annulations: () => appels.filter((a) => a.chemin.endsWith("/annulations")),
  };
}

const GESTIONNAIRE = ["commandes.livrer", "commandes.saisir_commande"];
const CHEF = [...GESTIONNAIRE, "commandes.annuler_non_livre"];

/** Affiche l'adresse ; `droits` absent : pas de session (tests des écrans, T265). */
function afficher(
  adresse: string,
  droits?: string[],
  superutilisateur = false,
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  const session: SessionOuverte | null = droits
    ? {
        moi: {
          identifiant: "awa",
          nom: "Awa",
          droits,
          sites: [MAGASIN],
          superutilisateur,
        },
        site: MAGASIN,
        deconnecter: async () => null,
      }
    : null;
  render(
    <QueryClientProvider client={client}>
      <ContexteSession.Provider value={session}>
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
    </QueryClientProvider>,
  );
  return routeur;
}

/** Le champ d'un article depuis un site ; le magasin, sans site dit. */
function champ(article: typeof RIZ, site = "Magasin Médine") {
  return screen.getByLabelText(
    `À livrer depuis ${site} : ${article.nom}, en ${article.unite}`,
  );
}

async function enregistrer() {
  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Enregistrer la livraison" }),
    );
  });
}

/** Le refus d'une ligne, dit sous elle : le <p>, pas le lien du bandeau. */
async function refusSousLaLigne(texte: string | RegExp) {
  const trouves = await screen.findAllByText(texte);
  return trouves.find((element) => element.tagName === "P")!;
}

async function ouvrirAnnulation() {
  fireEvent.click(
    screen.getByRole("button", { name: "Annuler le non-livré…" }),
  );
  return screen.findByRole("dialog", { name: "Annuler le non-livré" });
}

const PORTEES = {
  lignes: "Seulement les quantités ci-dessous",
  tout: "Tout le reste de la commande",
} as const;

/** La portée de l'annulation n'est jamais cochée d'avance (E-25) : on la choisit. */
function choisirPortee(dialogue: HTMLElement, quoi: keyof typeof PORTEES) {
  fireEvent.click(within(dialogue).getByRole("radio", { name: PORTEES[quoi] }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("livrer", () => {
  test("livraison totale en deux actions depuis la fiche : tout le reste part", async () => {
    const serveur = fauxServeur({ livraisons: ["ok"] });
    const routeur = afficher("/commandes/42", GESTIONNAIRE);
    // Action 1 : le bouton principal de la fiche.
    fireEvent.click(
      await screen.findByRole("link", { name: "Livrer cette commande" }),
    );
    expect(await screen.findByDisplayValue("20")).toBeTruthy();
    expect(screen.getByDisplayValue("6,5")).toBeTruthy();
    // Action 2 : enregistrer.
    await enregistrer();
    await screen.findByText("Livraison enregistrée : 2 articles livrés.");
    expect(routeur.state.location.pathname).toBe("/commandes/42");
    expect(screen.getByText("Soldée")).toBeTruthy();
    const [appel] = serveur.livraisons();
    expect(appel.cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(appel.corps).toEqual({
      date_reelle: null,
      lignes: [
        { article: RIZ.id, site: MAGASIN.id, quantite: "20" },
        { article: THE.id, site: MAGASIN.id, quantite: "6.5" },
      ],
    });
  });

  test("E-16 : le titre et le fil disent le numéro rendu par le serveur", async () => {
    fauxServeur({ livraisons: ["ok"] });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Livrer la commande CMD-42",
      }),
    ).toBeTruthy();
    const fil = screen.getByRole("navigation", { name: "Fil d'Ariane" });
    expect(
      within(fil).getByRole("link", { name: "Commande CMD-42" }),
    ).toBeTruthy();
  });

  test("livraison partielle ligne par ligne : quantité changée, ligne vidée non envoyée", async () => {
    const serveur = fauxServeur({ livraisons: ["ok"], apres: commande() });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    fireEvent.change(champ(RIZ), { target: { value: "" } });
    fireEvent.change(champ(THE), { target: { value: "2,5" } });
    expect(
      within(screen.getByRole("table")).getByText("1 article"),
    ).toBeTruthy();
    await enregistrer();
    await screen.findByText("Livraison enregistrée : 1 article livré.");
    expect(serveur.livraisons()[0].corps).toMatchObject({
      lignes: [{ article: THE.id, site: MAGASIN.id, quantite: "2.5" }],
    });
  });

  test("double appui sur « Enregistrer la livraison » : un seul envoi", async () => {
    const serveur = fauxServeur({ livraisons: ["ok"] });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    const bouton = screen.getByRole("button", {
      name: "Enregistrer la livraison",
    });
    await act(async () => {
      fireEvent.click(bouton);
      fireEvent.click(bouton);
    });
    await screen.findByText("Livraison enregistrée : 2 articles livrés.");
    expect(serveur.livraisons()).toHaveLength(1);
  });

  test("les colonnes N°, Article, Commandé, Déjà livré, Reste, Site, À livrer ; le récapitulatif est retiré (E-23)", async () => {
    fauxServeur();
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    const tete = within(screen.getByRole("table")).getAllByRole("columnheader");
    expect(tete.map((colonne) => colonne.textContent)).toEqual([
      "N°",
      "Article",
      "Commandé",
      "Déjà livré",
      "Reste",
      "Site",
      "À livrer",
    ]);
    expect(screen.queryByText("Récapitulatif")).toBeNull();
  });

  test("« Annuler le non-livré… » est sous la table, hors de la barre, et le chef seul le voit (E-23)", async () => {
    fauxServeur();
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const annuler = screen.getByRole("button", {
      name: "Annuler le non-livré…",
    });
    const barre = document.querySelector("[data-barre-validation]")!;
    expect(barre.contains(annuler)).toBe(false);
    expect(
      screen.getByRole("table").compareDocumentPosition(annuler) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(within(barre as HTMLElement).getAllByRole("button")).toHaveLength(1);
  });

  test("commande soldée : plus rien à livrer, aucun bouton d'envoi", async () => {
    fauxServeur({ lue: () => SOLDEE });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByText("Plus rien n'est à livrer.");
    expect(
      screen.queryByRole("button", { name: "Enregistrer la livraison" }),
    ).toBeNull();
  });
});

describe("relecture après un refus", () => {
  test("422 : la commande est relue (un autre poste a livré), la saisie reste", async () => {
    // Faux serveur propre à ce test : le refus change ce que rend la lecture.
    let lecture = commande();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (requete: Request) => {
        const url = new URL(requete.url);
        if (requete.method === "GET" && url.pathname === "/api/commandes/42")
          return json(200, lecture);
        lecture = commande({
          figee_le: "2026-11-28T09:00:00Z",
          lignes: [
            ligne(RIZ, "20.000", "15.000", "5.000"),
            ligne(THE, "6.500"),
          ],
        });
        return json(422, {
          detail: "La saisie est refusée.",
          lignes: [
            {
              rang: 1,
              article_id: RIZ.id,
              message: "La livraison dépasse le reste à livrer (5).",
            },
          ],
        });
      }),
    );
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await screen.findByText("La livraison dépasse le reste à livrer (5).");
    await screen.findByText("5");
    expect((champ(RIZ) as HTMLInputElement).value).toBe("20");
  });

  test("503 : la saisie se fige et la commande n'est pas relue", async () => {
    const lecture = vi.fn(() => commande());
    fauxServeur({
      lue: lecture,
      livraisons: [json(503, { detail: "Service indisponible." })],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await screen.findByText("Envoi en suspens");
    expect(lecture).toHaveBeenCalledTimes(1);
    expect(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    ).toBeTruthy();
  });
});

describe("refus pour manque de stock", () => {
  test("gestionnaire : le manque s'affiche sous chaque ligne, aucune annulation proposée", async () => {
    fauxServeur({
      livraisons: [
        refusDeStock([
          { rang: 1, article: RIZ, dispo: "8", manque: "12" },
          { rang: 2, article: THE, dispo: "4", manque: "2.5" },
        ]),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    const message = await screen.findByText(
      "Riz brisé 50 kg : Stock insuffisant : disponible 8, manque 12.",
    );
    // Le bandeau compte les deux points, mène à chacun ; le focus va au
    // premier ; le message est sous le champ, sans alerte (E-23).
    await screen.findByText("2 points à corriger avant d'enregistrer");
    attendreSousLeChamp(
      message,
      champ(RIZ).id,
      "Ligne 1, Riz brisé 50 kg, Magasin Médine",
    );
    expect(document.activeElement).toBe(champ(RIZ));
    expect(
      screen.getByText(
        "Thé vert : Stock insuffisant : disponible 4, manque 2.5.",
      ).id,
    ).toBe(champ(THE).getAttribute("aria-describedby"));
    expect(screen.getByText(/seul le chef peut l'annuler/)).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Annuler le non-livré…" }),
    ).toBeNull();
  });

  test("le rang d'un refus se ramène à l'article envoyé, même après une ligne vidée", async () => {
    fauxServeur({
      livraisons: [
        refusDeStock([{ rang: 1, article: THE, dispo: "4", manque: "2.5" }]),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    fireEvent.change(champ(RIZ), { target: { value: "0" } });
    await enregistrer();
    const message = await refusSousLaLigne(/Thé vert : Stock insuffisant/);
    expect(champ(THE).getAttribute("aria-describedby")).toBe(message.id);
    expect(champ(RIZ).getAttribute("aria-invalid")).toBe("false");
  });

  test("gestionnaire : même si la réponse dit l'annulation possible, rien n'est proposé", async () => {
    fauxServeur({
      livraisons: [
        refusDeStock(
          [{ rang: 1, article: RIZ, dispo: "8", manque: "12" }],
          true,
        ),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await refusSousLaLigne(/disponible 8, manque 12/);
    expect(
      screen.queryByRole("button", { name: /Annuler le non-livré/ }),
    ).toBeNull();
  });

  test("sans session connue, l'annulation n'est jamais montrée", async () => {
    fauxServeur({
      livraisons: [
        refusDeStock(
          [{ rang: 1, article: RIZ, dispo: "8", manque: "12" }],
          true,
        ),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison");
    await screen.findByDisplayValue("20");
    await enregistrer();
    await refusSousLaLigne(/disponible 8, manque 12/);
    expect(
      screen.queryByRole("button", { name: /Annuler le non-livré/ }),
    ).toBeNull();
  });

  test("chef : l'annulation est proposée avec le manque du serveur ; rien ne part sans confirmation", async () => {
    const serveur = fauxServeur({
      livraisons: [
        refusDeStock(
          [{ rang: 1, article: RIZ, dispo: "8", manque: "12" }],
          true,
        ),
      ],
      annulations: ["ok"],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await refusSousLaLigne(/disponible 8, manque 12/);
    expect(
      screen.getByText(/annulez le non-livré de ces articles/),
    ).toBeTruthy();

    // Ouvrir puis « Ne rien annuler » : aucun envoi.
    let dialogue = await ouvrirAnnulation();
    fireEvent.click(
      within(dialogue).getByRole("button", { name: "Ne rien annuler" }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(serveur.annulations()).toHaveLength(0);
    expect(document.activeElement).toBe(
      screen.getByRole("button", { name: "Annuler le non-livré…" }),
    );

    // Rouvrir : ni portée ni cause cochées ; choisir la portée montre seule la
    // ligne refusée, préremplie du manque.
    dialogue = await ouvrirAnnulation();
    for (const radio of within(dialogue).getAllByRole("radio")) {
      expect((radio as HTMLInputElement).checked).toBe(false);
    }
    expect(within(dialogue).queryByLabelText(/^À annuler/)).toBeNull();
    choisirPortee(dialogue, "lignes");
    const quantite = within(dialogue).getByLabelText(
      `À annuler : ${RIZ.nom}, Magasin Médine, en ${RIZ.unite}`,
    ) as HTMLInputElement;
    expect(quantite.value).toBe("12");
    expect(
      within(dialogue).getByText("Reste 20 sacs, disponible 8"),
    ).toBeTruthy();
    expect(within(dialogue).queryByText(THE.nom)).toBeNull();
    for (const radio of within(dialogue).getAllByRole("radio", {
      name: /Rupture|Demande|Erreur de saisie/,
    })) {
      expect((radio as HTMLInputElement).checked).toBe(false);
    }
    expect(serveur.annulations()).toHaveLength(0);

    fireEvent.click(
      within(dialogue).getByRole("radio", { name: "Rupture de stock" }),
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Arrivage attendu le 2 décembre." },
    });
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    await screen.findByText(
      "Annulation enregistrée : 1 article ne sera pas livré.",
    );
    expect(serveur.annulations()[0].corps).toEqual({
      cause: "rupture",
      motif: "Arrivage attendu le 2 décembre.",
      lignes: [{ article: RIZ.id, quantite: "12", site: MAGASIN.id }],
    });
    expect(serveur.annulations()[0].cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(serveur.annulations()[0].cle).not.toBe(serveur.livraisons()[0].cle);
    // Le formulaire repart du reste relu, sans le refus d'avant.
    expect(screen.queryByText(/disponible 8, manque 12/)).toBeNull();
    expect(serveur.livraisons()).toHaveLength(1);
  });
});

describe("annuler le non-livré", () => {
  test("cause absente : la clé ne part pas, le refus du serveur s'affiche sous « Cause »", async () => {
    const serveur = fauxServeur({
      annulations: [
        json(422, {
          detail: "« cause » : Ce champ est obligatoire.",
          champs: { cause: "Ce champ est obligatoire." },
        }),
      ],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "lignes");
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${THE.nom}, Magasin Médine, en ${THE.unite}`,
      ),
      { target: { value: "6,5" } },
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Le client renonce." },
    });
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    await within(dialogue).findByText("Ce champ est obligatoire.");
    expect(
      within(dialogue).getByText("« cause » : Ce champ est obligatoire."),
    ).toBeTruthy();
    expect(serveur.annulations()[0].corps).toEqual({
      motif: "Le client renonce.",
      lignes: [{ article: THE.id, quantite: "6.5", site: MAGASIN.id }],
    });
  });

  test("motif vide refusé sous le champ ; « tout le reste » envoie toute la commande", async () => {
    const serveur = fauxServeur({
      annulations: [
        json(422, {
          detail: "« motif » : Ce champ ne peut pas être vide.",
          champs: { motif: "Ce champ ne peut pas être vide." },
        }),
        "ok",
      ],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const dialogue = await ouvrirAnnulation();
    fireEvent.click(
      within(dialogue).getByRole("radio", {
        name: "Tout le reste de la commande",
      }),
    );
    fireEvent.click(
      within(dialogue).getByRole("radio", { name: "Erreur de saisie" }),
    );
    const confirmer = () =>
      act(async () => {
        fireEvent.click(
          within(dialogue).getByRole("button", {
            name: "Confirmer l'annulation",
          }),
        );
      });
    await confirmer();
    const erreur = await within(dialogue).findByText(
      "Ce champ ne peut pas être vide.",
    );
    expect(
      within(dialogue).getByLabelText("Motif").getAttribute("aria-describedby"),
    ).toContain(erreur.id);
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Commande saisie deux fois." },
    });
    await confirmer();
    await screen.findByText(/Annulation enregistrée/);
    expect(serveur.annulations()[1].corps).toEqual({
      cause: "erreur",
      motif: "Commande saisie deux fois.",
      toute_la_commande: true,
    });
    // La commande relue est soldée : plus rien à livrer.
    expect(screen.getByText("Plus rien n'est à livrer.")).toBeTruthy();
  });

  test("double appui sur « Confirmer l'annulation » : un seul envoi", async () => {
    const serveur = fauxServeur({ annulations: ["ok"] });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const dialogue = await ouvrirAnnulation();
    fireEvent.click(
      within(dialogue).getByRole("radio", {
        name: "Tout le reste de la commande",
      }),
    );
    fireEvent.click(
      within(dialogue).getByRole("radio", { name: "Demande du client" }),
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Le client renonce." },
    });
    const bouton = within(dialogue).getByRole("button", {
      name: "Confirmer l'annulation",
    });
    await act(async () => {
      fireEvent.click(bouton);
      fireEvent.click(bouton);
    });
    await screen.findByText(/Annulation enregistrée/);
    expect(serveur.annulations()).toHaveLength(1);
  });

  test("annulation figée par une coupure : la livraison attend, la fenêtre rouverte garde sa saisie et réessaie sous la même clé", async () => {
    const serveur = fauxServeur({ annulations: ["perdue"], apres: commande() });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    let dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "lignes");
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, Magasin Médine, en ${RIZ.unite}`,
      ),
      { target: { value: "3" } },
    );
    fireEvent.click(
      within(dialogue).getByRole("radio", { name: "Demande du client" }),
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Le client en prend moins." },
    });
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    await within(dialogue).findByText("Réponse non reçue");
    fireEvent.click(within(dialogue).getByRole("button", { name: "Fermer" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(
      screen.getByText("Une annulation attend la réponse du serveur"),
    ).toBeTruthy();
    expect(
      (
        screen.getByRole("button", {
          name: "Enregistrer la livraison",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);

    dialogue = await ouvrirAnnulation();
    expect(
      (within(dialogue).getByLabelText("Motif") as HTMLTextAreaElement).value,
    ).toBe("Le client en prend moins.");
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Réessayer le même envoi",
        }),
      );
    });
    await screen.findByText(
      "Annulation enregistrée : 1 article ne sera pas livré.",
    );
    const [premier, second] = serveur.annulations();
    expect(second.cle).toBe(premier.cle);
    expect(second.corps).toEqual({
      cause: "client",
      motif: "Le client en prend moins.",
      lignes: [{ article: RIZ.id, quantite: "3", site: MAGASIN.id }],
    });
    expect(serveur.livraisons()).toHaveLength(0);
  });

  test("le bouton est absent pour le gestionnaire, même sans refus", async () => {
    fauxServeur();
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    expect(
      screen.queryByRole("button", { name: /Annuler le non-livré/ }),
    ).toBeNull();
  });
});

describe("pannes et refus du serveur", () => {
  test("réponse perdue : saisie figée, le nouvel essai garde la même clé et n'enregistre qu'une fois", async () => {
    const serveur = fauxServeur({ livraisons: ["perdue"] });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await screen.findByText("Réponse non reçue");
    expect(
      screen.getByText(/La livraison est peut-être déjà enregistrée/),
    ).toBeTruthy();
    expect(champ(RIZ).matches(":disabled")).toBe(true);
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "Réessayer le même envoi" }),
      );
    });
    await screen.findByText("Livraison enregistrée : 2 articles livrés.");
    const [premier, second] = serveur.livraisons();
    expect(second.cle).toBe(premier.cle);
    expect(second.corps).toEqual(premier.corps);
  });

  test("409 : le message dit que rien n'est enregistré au nom de l'utilisateur", async () => {
    fauxServeur({
      livraisons: [
        json(409, { detail: "Cette clé d'idempotence est déjà utilisée." }),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await screen.findByText(/Rien n'est enregistré à votre nom/);
    expect(
      screen.getByRole("button", { name: "Enregistrer la livraison" }),
    ).toBeTruthy();
  });

  test("403 en écriture : le message du serveur, la saisie n'est pas figée", async () => {
    fauxServeur({
      livraisons: [
        json(403, {
          detail: "Vous n'avez pas le droit de livrer une commande.",
          droit: "commandes.livrer",
        }),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await screen.findByText("Vous n'avez pas le droit de livrer une commande.");
    expect((champ(RIZ) as HTMLInputElement).disabled).toBe(false);
    expect(screen.queryByText("Réponse non reçue")).toBeNull();
  });

  test("404 en écriture : le message du serveur", async () => {
    fauxServeur({
      livraisons: [json(404, { detail: "Commande inconnue." })],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await screen.findByText("Commande inconnue.");
  });

  test("403 sur une annulation : message dans la fenêtre, rien n'est figé", async () => {
    fauxServeur({
      annulations: [
        json(403, {
          detail: "Vous n'avez pas le droit d'annuler le non-livré.",
        }),
      ],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "tout");
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    await within(dialogue).findByText(
      "Vous n'avez pas le droit d'annuler le non-livré.",
    );
    expect(
      within(dialogue).getByRole("button", { name: "Confirmer l'annulation" }),
    ).toBeTruthy();
  });

  test("lecture : 404 dit « Commande inconnue. », une coupure dit la connexion", async () => {
    fauxServeur({ lue: () => json(404, { detail: "Commande inconnue." }) });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByText("Commande inconnue.");
    cleanup();
    fauxServeur({
      lue: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByText(
      /La connexion a coupé : la commande ne s'est pas lue/,
    );
    expect(screen.queryByText("Commande inconnue.")).toBeNull();
  });
});

describe("liste et fiche", () => {
  test("/livrer : commandes ouvertes du magasin courant, état en mots, lien vers la livraison", async () => {
    const serveur = fauxServeur({
      liste: () =>
        json(200, {
          elements: [
            commande(),
            commande({
              id: 43,
              client_nom: "Kiosque Coulibaly",
              figee_le: "2026-11-27T12:00:00Z",
            }),
          ],
          total: 2,
        }),
    });
    const routeur = afficher("/livrer", GESTIONNAIRE);
    await screen.findByText("Commandes à livrer du magasin Médine : 2");
    expect(serveur.appels[0].chemin).toContain("etat=ouvertes");
    expect(serveur.appels[0].chemin).toContain("magasin=1");
    expect(screen.getByText("Jamais livrée")).toBeTruthy();
    expect(screen.getByText("En cours de livraison")).toBeTruthy();
    fireEvent.click(screen.getByRole("link", { name: /Boutique Sidibé/ }));
    await screen.findByDisplayValue("20");
    expect(routeur.state.location.pathname).toBe("/commandes/42/livraison");
  });

  test("E-18 /livrer : la référence s'affiche et se cherche par un morceau, côté serveur", async () => {
    let lectures = 0;
    const serveur = fauxServeur({
      liste: () => {
        lectures += 1;
        // Le serveur filtre : la deuxième lecture rend la seule commande trouvée.
        if (lectures === 2) {
          return json(200, {
            elements: [commande({ reference: "FAC-2026-118" })],
            total: 1,
          });
        }
        if (lectures === 3) return json(200, { elements: [], total: 0 });
        return json(200, {
          elements: [
            commande({ reference: "FAC-2026-118" }),
            commande({ id: 43, client_nom: "Kiosque Coulibaly" }),
          ],
          total: 2,
        });
      },
    });
    afficher("/livrer", GESTIONNAIRE);
    await screen.findByText("Commandes à livrer du magasin Médine : 2");
    // La référence est lue sous la commande qui en a une, et seulement là.
    expect(screen.getAllByText(/^Référence : /)).toHaveLength(1);
    expect(screen.getByText("Référence : FAC-2026-118")).toBeTruthy();
    expect(serveur.appels[0].chemin).not.toContain("reference=");

    const champ = screen.getByRole("searchbox", { name: "Référence" });
    expect(
      document.getElementById(champ.getAttribute("aria-describedby")!)
        ?.textContent,
    ).toBe("n° de facture ou de commande de l'autre logiciel");
    fireEvent.change(champ, { target: { value: " 2026-1 " } });
    fireEvent.click(screen.getByRole("button", { name: "Chercher" }));
    await screen.findByText("Commandes à livrer du magasin Médine : 1");
    // Le morceau part sans ses espaces de bord, avec les filtres d'avant.
    const requete = new URL(serveur.appels[1].chemin, "http://essai");
    expect(requete.searchParams.get("reference")).toBe("2026-1");
    expect(requete.searchParams.get("etat")).toBe("ouvertes");
    expect(requete.searchParams.get("magasin")).toBe("1");
    expect(screen.queryByText(/Kiosque Coulibaly/)).toBeNull();

    // Un morceau qui ne se trouve pas : le dit, avec ce qui était cherché.
    fireEvent.change(champ, { target: { value: "ZZZ" } });
    fireEvent.click(screen.getByRole("button", { name: "Chercher" }));
    await screen.findByText(/n'a une référence qui contient « ZZZ »/);
    // Tout afficher : la recherche s'efface et la liste revient entière.
    fireEvent.click(screen.getByRole("button", { name: "Tout afficher" }));
    await screen.findByText("Commandes à livrer du magasin Médine : 2");
    // La liste d'avant sort du cache : la lecture suit, sans le morceau cherché.
    await waitFor(() => expect(serveur.appels).toHaveLength(4));
    expect(serveur.appels[3].chemin).not.toContain("reference=");
    expect(champ).toHaveProperty("value", "");
  });

  test("/livrer : une coupure dit la connexion", async () => {
    fauxServeur({
      liste: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    afficher("/livrer", GESTIONNAIRE);
    await screen.findByText(/La connexion a coupé : la liste ne s'est pas lue/);
  });

  test("fiche : pas de « Livrer » pour une commande soldée ni sans le droit de livrer", async () => {
    fauxServeur({ lue: () => SOLDEE });
    afficher("/commandes/42", CHEF);
    await screen.findByText("Soldée");
    expect(
      screen.queryByRole("link", { name: "Livrer cette commande" }),
    ).toBeNull();
    cleanup();
    fauxServeur();
    afficher("/commandes/42", ["commandes.saisir_commande"]);
    await screen.findByText("Rien n'est encore livré");
    expect(
      screen.queryByRole("link", { name: "Livrer cette commande" }),
    ).toBeNull();
    expect(
      screen.getByRole("link", { name: "Modifier la commande" }),
    ).toBeTruthy();
  });
});

describe("aides", () => {
  test("lignesEnvoyees : vide et zéro ne partent pas, virgule en point", () => {
    expect(
      lignesEnvoyees([
        { article: 1, quantite: " " },
        { article: 2, quantite: "0,000" },
        { article: 3, quantite: "1 284,5" },
      ]),
    ).toEqual({ lignes: [{ article: 3, quantite: "1284.5" }], envoyes: [3] });
  });

  test("lignesALivrer : une ligne par (article, site), depuis seulement s'il diffère, vide et zéro ne partent pas", () => {
    expect(
      lignesALivrer([
        { article: 1, site: 2, depuis: 2, quantite: "7" },
        { article: 1, site: 3, depuis: 2, quantite: "5,5" },
        { article: 2, site: 1, depuis: null, quantite: " " },
        { article: 3, site: 1, depuis: 1, quantite: "0" },
      ]),
    ).toEqual({
      lignes: [
        { article: 1, site: 2, quantite: "7" },
        { article: 1, site: 3, quantite: "5.5", depuis: 2 },
      ],
      envoyes: [
        { article: 1, site: 2 },
        { article: 1, site: 3 },
      ],
      departs: 1,
    });
  });

  test("manquesAProposer : chaque refus se ramène à sa ligne par son rang, sans somme ; la date seule n'est pas un manque", () => {
    const refus = (rang: number, manque: string | null, suffit = false) => ({
      rang,
      article: 1,
      site: null,
      message: "",
      manque,
      disponible: "0.000",
      presentSuffit: suffit,
    });
    expect(
      manquesAProposer(
        [refus(1, "4.000"), refus(2, "2.000"), refus(3, "1.000", true)],
        [
          { article: 1, site: 2 },
          { article: 1, site: 3 },
          { article: 1, site: 4 },
        ],
      ),
    ).toEqual([
      { article: 1, site: 2, manque: "4.000", disponible: "0.000" },
      { article: 1, site: 3, manque: "2.000", disponible: "0.000" },
    ]);
  });

  test("manquesAProposer : un refus dont le site de départ n'est pas celui de la ligne n'est pas proposé (T642)", () => {
    const refus = (rang: number, site: number | null) => ({
      rang,
      article: 1,
      site,
      message: "",
      manque: "4.000",
      disponible: "0.000",
      presentSuffit: false,
    });
    expect(
      manquesAProposer(
        [refus(1, 2), refus(2, 9), refus(3, null)],
        [
          { article: 1, site: 2 },
          { article: 1, site: 3 },
          { article: 1, site: 4 },
        ],
      ),
    ).toEqual([
      { article: 1, site: 2, manque: "4.000", disponible: "0.000" },
      { article: 1, site: 4, manque: "4.000", disponible: "0.000" },
    ]);
  });

  test("lireDetailRefus : lit ce qui est typé, ignore le reste", () => {
    expect(lireDetailRefus("panne")).toEqual({
      annulationPossible: false,
      lignes: [],
      champs: {},
    });
    expect(
      lireDetailRefus({
        annulation_possible: true,
        champs: { motif: "Vide.", autre: 3 },
        lignes: [
          {
            rang: 1,
            article_id: 5,
            site_id: 8,
            message: "m",
            manque: "2.000",
          },
          { rang: "x" },
        ],
      }),
    ).toEqual({
      annulationPossible: true,
      champs: { motif: "Vide." },
      lignes: [
        {
          rang: 1,
          article: 5,
          site: 8,
          message: "m",
          manque: "2.000",
          disponible: null,
          presentSuffit: false,
        },
      ],
    });
  });

  test("enGardantLeDetail : une coupure efface le détail d'avant", async () => {
    const garder = vi.fn();
    const poster = enGardantLeDetail(async () => {
      throw new TypeError("Failed to fetch");
    }, garder);
    await expect(poster({}, "cle")).rejects.toThrow();
    expect(garder).toHaveBeenCalledWith(
      { annulationPossible: false, lignes: [], champs: {} },
      0,
    );
  });
});

/** Lectures successives de la commande : la première, puis la suivante à chaque appel. */
function lectures(...suite: Commande[]) {
  let rang = 0;
  return vi.fn(() => suite[Math.min(rang++, suite.length - 1)]);
}

/** Lectures de la commande reçues par le `fetch` simulé. */
function lecturesFaites(): number {
  return vi
    .mocked(fetch)
    .mock.calls.filter(([requete]) =>
      new URL((requete as Request).url).pathname.endsWith("/commandes/42"),
    ).length;
}

const APRES_8 = commande({
  figee_le: "2026-11-28T09:00:00Z",
  lignes: [ligne(RIZ, "20.000", "8.000", "12.000"), ligne(THE, "6.500")],
});

describe("relecture d'E-4 (points 1 à 5)", () => {
  test("point 1 : un second appui pendant la relecture qui suit le succès n'envoie rien", async () => {
    let libere: () => void = () => {};
    const enAttente = new Promise<void>((resolve) => {
      libere = resolve;
    });
    let posts = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (requete: Request) => {
        const url = new URL(requete.url);
        if (requete.method === "GET" && url.pathname === "/api/commandes/42") {
          if (posts > 0) await enAttente;
          return json(200, posts > 0 ? APRES_8 : commande());
        }
        if (requete.method === "GET")
          return emplacements(url.searchParams.getAll("article"), [
            [MAGASIN, "50.000"],
          ]);
        posts += 1;
        const corps = (await requete.json()) as {
          lignes: { article: number; site: number; quantite: string }[];
        };
        return json(201, {
          livraisons: [
            {
              id: 90 + posts,
              commande_id: 42,
              operation_id: 500,
              site_id: 1,
              site_code: "MED",
              site_nom: "Médine",
              date_reelle: "2026-11-28T10:00:00Z",
              lignes: corps.lignes.map((l) => ({
                article_id: l.article,
                quantite: l.quantite,
              })),
            },
          ],
        });
      }),
    );
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    fireEvent.change(champ(RIZ), { target: { value: "8" } });
    await enregistrer();
    const encore = screen.queryByRole("button", {
      name: "Enregistrer la livraison",
    });
    if (encore && !(encore as HTMLButtonElement).disabled) {
      await act(async () => {
        fireEvent.click(encore);
      });
    }
    await act(async () => {
      libere();
    });
    await screen.findByText("Livraison enregistrée : 2 articles livrés.");
    expect(posts).toBe(1);
  });

  test("point 2 : abandon après un envoi en suspens, la saisie repart du reste relu", async () => {
    const lecture = lectures(commande(), APRES_8);
    const serveur = fauxServeur({
      lue: lecture,
      livraisons: [json(503, { detail: "Service indisponible." }), "ok"],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    fireEvent.change(champ(RIZ), { target: { value: "8" } });
    await enregistrer();
    await screen.findByText("Envoi en suspens");
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "Abandonner cette saisie" }),
      );
    });
    await screen.findByText("Saisie abandonnée");
    await waitFor(() =>
      expect((champ(RIZ) as HTMLInputElement).value).toBe("12"),
    );
    await enregistrer();
    await screen.findByText(/Livraison enregistrée/);
    const [premier, second] = serveur.livraisons();
    expect(second.cle).not.toBe(premier.cle);
    expect(second.corps).toMatchObject({
      lignes: [
        { article: RIZ.id, site: MAGASIN.id, quantite: "12" },
        { article: THE.id, site: MAGASIN.id, quantite: "6.5" },
      ],
    });
  });

  test("point 2 : abandon d'une annulation figée, la fenêtre repart vide et la commande est relue", async () => {
    fauxServeur({ annulations: ["perdue"], apres: commande() });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    let dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "lignes");
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, Magasin Médine, en ${RIZ.unite}`,
      ),
      { target: { value: "3" } },
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Le client en prend moins." },
    });
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    await within(dialogue).findByText("Réponse non reçue");
    const avant = lecturesFaites();
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Abandonner cette saisie",
        }),
      );
    });
    dialogue = await screen.findByRole("dialog", {
      name: "Annuler le non-livré",
    });
    await within(dialogue).findByText("Saisie abandonnée");
    expect(
      (within(dialogue).getByLabelText("Motif") as HTMLTextAreaElement).value,
    ).toBe("");
    // Rouverte vide : la portée n'est plus choisie, la saisie d'avant a disparu.
    for (const radio of within(dialogue).getAllByRole("radio")) {
      expect((radio as HTMLInputElement).checked).toBe(false);
    }
    choisirPortee(dialogue, "lignes");
    expect(
      (
        within(dialogue).getByLabelText(
          `À annuler : ${RIZ.nom}, Magasin Médine, en ${RIZ.unite}`,
        ) as HTMLInputElement
      ).value,
    ).toBe("");
    await waitFor(() => expect(lecturesFaites()).toBeGreaterThan(avant));
  });

  test("point 3 : une ligne refusée pour sa date seulement n'est pas proposée à l'annulation", async () => {
    fauxServeur({
      livraisons: [
        refusDeStock(
          [
            { rang: 1, article: RIZ, dispo: "8", manque: "12" },
            {
              rang: 2,
              article: THE,
              dispo: "4",
              manque: "2.5",
              presentSuffit: true,
            },
          ],
          true,
        ),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await refusSousLaLigne(/disponible 8, manque 12/);
    const dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "lignes");
    expect(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, Magasin Médine, en ${RIZ.unite}`,
      ),
    ).toBeTruthy();
    expect(within(dialogue).queryByText(THE.nom)).toBeNull();
  });

  test("point 4 : un 422 d'annulation relit la commande ; rouverte, la fenêtre ne garde pas l'ancien refus", async () => {
    const lecture = lectures(commande());
    const MESSAGE = "L'annulation dépasse le reste à livrer (20).";
    fauxServeur({
      lue: lecture,
      annulations: [
        json(422, {
          detail: "La saisie est refusée.",
          lignes: [{ rang: 1, article_id: RIZ.id, message: MESSAGE }],
        }),
      ],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    let dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "lignes");
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, Magasin Médine, en ${RIZ.unite}`,
      ),
      { target: { value: "25" } },
    );
    const avant = lecture.mock.calls.length;
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    await within(dialogue).findByText(MESSAGE);
    await waitFor(() =>
      expect(lecture.mock.calls.length).toBeGreaterThan(avant),
    );
    fireEvent.click(
      within(dialogue).getByRole("button", { name: "Ne rien annuler" }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    dialogue = await ouvrirAnnulation();
    expect(within(dialogue).queryByText(MESSAGE)).toBeNull();
    expect(within(dialogue).queryByText("La saisie est refusée.")).toBeNull();
  });

  test("point 5 : le refus d'une ligne qui n'est plus affichée reste lisible", async () => {
    const MESSAGE = "Thé vert : la livraison dépasse le reste à livrer (0).";
    const lecture = lectures(
      commande(),
      commande({
        figee_le: "2026-11-28T09:00:00Z",
        lignes: [ligne(RIZ, "20.000"), ligne(THE, "6.500", "6.500", "0.000")],
      }),
    );
    fauxServeur({
      lue: lecture,
      livraisons: [
        json(422, {
          detail: "La saisie est refusée.",
          lignes: [{ rang: 2, article_id: THE.id, message: MESSAGE }],
        }),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await waitFor(() =>
      expect(screen.queryByLabelText(/À livrer : Thé vert/)).toBeNull(),
    );
    expect(screen.getByText(MESSAGE)).toBeTruthy();
  });

  test("point 5 : toutes les lignes vidées, l'envoi part sans ligne et le refus du serveur s'affiche", async () => {
    const serveur = fauxServeur({
      livraisons: [
        json(422, { detail: "Une livraison porte au moins un article." }),
      ],
      apres: commande(),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    fireEvent.change(champ(RIZ), { target: { value: "" } });
    fireEvent.change(champ(THE), { target: { value: "0" } });
    await enregistrer();
    await screen.findByText("Une livraison porte au moins un article.");
    expect(serveur.livraisons()[0].corps).toMatchObject({ lignes: [] });
  });

  test("point 5 : après une annulation réussie, le focus va au message de succès", async () => {
    fauxServeur({ annulations: ["ok"], apres: commande() });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const dialogue = await ouvrirAnnulation();
    fireEvent.click(
      within(dialogue).getByRole("radio", {
        name: "Tout le reste de la commande",
      }),
    );
    fireEvent.click(
      within(dialogue).getByRole("radio", { name: "Demande du client" }),
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Le client renonce." },
    });
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    const titre = await screen.findByText(/Annulation enregistrée/);
    await waitFor(() =>
      expect(titre.closest("[tabindex]")).toBe(document.activeElement),
    );
  });
});

describe("E-24 : livrer depuis les sites des lignes (ADR 0022)", () => {
  const TROIS_SITES: [SiteSimule, string][] = [
    [MAGASIN, "50.000"],
    [DEPOT_SOG, "20.000"],
    [DEPOT_KAL, "10.000"],
  ];
  /** Le riz sorti de deux dépôts : deux lignes du même article, une par site. */
  const LIGNES_DEPOTS = () =>
    commande({
      lignes: [
        ligne(RIZ, "12.000", "0.000", "12.000", DEPOT_SOG),
        ligne(RIZ, "5.000", "0.000", "5.000", DEPOT_KAL),
        ligne(THE, "6.500"),
      ],
    });
  const SOG = "Entrepôt Sogoniko";
  const KAL = "Entrepôt Kalaban";
  const LIVRER_DEPUIS =
    /Livrer depuis : Riz brisé 50 kg, ligne d'Entrepôt Sogoniko/;

  test("chaque ligne dit son site et son reste ; aucun choix de site, aucun motif", async () => {
    fauxServeur({ lue: LIGNES_DEPOTS, sites: TROIS_SITES });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("12");
    const lignes = within(screen.getByRole("table"))
      .getAllByRole("row")
      .slice(1, 4);
    expect(within(lignes[0]).getByText(SOG)).toBeTruthy();
    expect(await within(lignes[0]).findByText("20 sacs en stock")).toBeTruthy();
    expect(within(lignes[1]).getByText(KAL)).toBeTruthy();
    expect(within(lignes[2]).getByText("Magasin Médine")).toBeTruthy();
    // Le reste est proposé en entier, ligne par ligne.
    expect((champ(RIZ, SOG) as HTMLInputElement).value).toBe("12");
    expect((champ(RIZ, KAL) as HTMLInputElement).value).toBe("5");
    expect((champ(THE) as HTMLInputElement).value).toBe("6,5");
    // Ni choix d'un autre site ni motif : le chef n'est pas superutilisateur.
    expect(screen.queryByText(/Livrer depuis/)).toBeNull();
    expect(screen.queryByLabelText("Motif")).toBeNull();
  });

  test("livrer au clavier depuis les sites des lignes : une quantité par ligne, ni depuis ni motif", async () => {
    const serveur = fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      livraisons: ["ok"],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("12");
    // Tab parcourt les lignes dans l'ordre de la page, sans tabindex.
    const champs = [champ(RIZ, SOG), champ(RIZ, KAL), champ(THE)];
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("textbox")).toEqual(champs);
    for (const un of champs) expect(un.getAttribute("tabindex")).toBeNull();
    for (const [un, valeur] of [
      [champs[0], "7"],
      [champs[1], ""],
      [champs[2], "2,5"],
    ] as const) {
      un.focus();
      fireEvent.change(un, { target: { value: valeur } });
      fireEvent.keyDown(un, { key: "Enter" });
    }
    expect(serveur.livraisons()).toHaveLength(0);
    expect(
      within(table).getByText("2 articles").parentElement?.textContent,
    ).toBe("2 articles à livrer, depuis 2 sites");
    await enregistrer();
    await screen.findByText(
      "Livraison enregistrée : 2 articles livrés, depuis 2 sites.",
    );
    expect(serveur.livraisons()).toHaveLength(1);
    expect(serveur.livraisons()[0].corps).toEqual({
      date_reelle: null,
      lignes: [
        { article: RIZ.id, site: DEPOT_SOG.id, quantite: "7" },
        { article: THE.id, site: MAGASIN.id, quantite: "2.5" },
      ],
    });
  });

  test("le manque est dit sous la ligne et son site, le rang compté dans l'ordre saisi", async () => {
    fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      apres: LIGNES_DEPOTS(),
      livraisons: [
        refusDeStock([{ rang: 2, article: RIZ, dispo: "3", manque: "2" }]),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("12");
    await enregistrer();
    const message = await refusSousLaLigne(/disponible 3, manque 2/);
    attendreSousLeChamp(
      message,
      champ(RIZ, KAL).id,
      `Ligne 2, ${RIZ.nom}, ${KAL}`,
    );
    expect(document.activeElement).toBe(champ(RIZ, KAL));
    // La ligne du même article à l'autre site n'a rien.
    expect(champ(RIZ, SOG).getAttribute("aria-invalid")).toBe("false");
    // Le message est dans la table, sous la ligne dont le site est Kalaban.
    const rang = within(screen.getByRole("table"))
      .getAllByRole("row")
      .find((un) => un.textContent?.includes(KAL))!;
    expect(rang.nextElementSibling?.textContent).toContain(
      "disponible 3, manque 2",
    );
  });

  test("le rang d'un refus se ramène à la ligne envoyée, même après une ligne vidée", async () => {
    fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      apres: LIGNES_DEPOTS(),
      livraisons: [
        refusDeStock([{ rang: 1, article: RIZ, dispo: "3", manque: "2" }]),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("12");
    fireEvent.change(champ(RIZ, SOG), { target: { value: "0" } });
    await enregistrer();
    await refusSousLaLigne(/disponible 3, manque 2/);
    expect(champ(RIZ, KAL).getAttribute("aria-invalid")).toBe("true");
    expect(champ(RIZ, SOG).getAttribute("aria-invalid")).toBe("false");
  });

  test("seul le superutilisateur voit « Livrer depuis » ; les sites sont ceux qui ont du stock", async () => {
    fauxServeur({
      lue: LIGNES_DEPOTS,
      // Le serveur ne rend pas un dépôt sans stock (T643) : Kalaban n'y est pas.
      sites: [
        [MAGASIN, "0.000"],
        [DEPOT_SOG, "20.000"],
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE, true);
    await screen.findByDisplayValue("12");
    const choix = (await screen.findByLabelText(
      LIVRER_DEPUIS,
    )) as HTMLSelectElement;
    expect(
      within(choix)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["Entrepôt Sogoniko", "Magasin Médine (0 en stock)"]);
    expect(choix.value).toBe(String(DEPOT_SOG.id));
    // Sans motif tant que chaque ligne part de son site.
    expect(screen.queryByLabelText("Motif")).toBeNull();
  });

  test("un autre site fait apparaître le motif ; la ligne part depuis ce site, avec le motif", async () => {
    const serveur = fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      livraisons: ["ok"],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE, true);
    await screen.findByDisplayValue("12");
    const choix = (await screen.findByLabelText(
      LIVRER_DEPUIS,
    )) as HTMLSelectElement;
    // Pas Kalaban : le riz de sa propre ligne en part déjà (même article deux
    // fois dans un envoi, refusé par le serveur : voir plus bas).
    fireEvent.change(choix, { target: { value: String(MAGASIN.id) } });
    fireEvent.change(await screen.findByLabelText("Motif"), {
      target: { value: "Sogoniko est vide." },
    });
    await enregistrer();
    await screen.findByText(/Livraison enregistrée/);
    expect(serveur.livraisons()[0].corps).toEqual({
      date_reelle: null,
      lignes: [
        {
          article: RIZ.id,
          site: DEPOT_SOG.id,
          quantite: "12",
          depuis: MAGASIN.id,
        },
        { article: RIZ.id, site: DEPOT_KAL.id, quantite: "5" },
        { article: THE.id, site: MAGASIN.id, quantite: "6.5" },
      ],
      motif: "Sogoniko est vide.",
    });
  });

  test("revenir au site de la ligne retire le motif ; ni depuis ni motif ne partent", async () => {
    const serveur = fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      livraisons: ["ok"],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE, true);
    await screen.findByDisplayValue("12");
    const choix = (await screen.findByLabelText(
      LIVRER_DEPUIS,
    )) as HTMLSelectElement;
    fireEvent.change(choix, { target: { value: String(DEPOT_KAL.id) } });
    await screen.findByLabelText("Motif");
    fireEvent.change(choix, { target: { value: String(DEPOT_SOG.id) } });
    expect(screen.queryByLabelText("Motif")).toBeNull();
    await enregistrer();
    await screen.findByText(/Livraison enregistrée/);
    const corps = serveur.livraisons()[0].corps as Record<string, unknown>;
    expect(corps).not.toHaveProperty("motif");
    expect(JSON.stringify(corps)).not.toContain("depuis");
  });

  test("le serveur juge : le motif manquant, tel que le serveur le dit (detail seul), se lit en tête ; un 403 aussi", async () => {
    fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      apres: LIGNES_DEPOTS(),
      livraisons: [
        // Corps relevé au vrai serveur : `detail` seul, aucun champ nommé.
        json(422, {
          detail:
            "Livrer une ligne depuis un autre site que le sien porte un motif (ADR 0022).",
        }),
        json(403, {
          detail:
            "Une ligne se livre depuis son site : un autre site du magasin ou de ses entrepôts est réservé au superutilisateur (ADR 0022).",
          droit: "superutilisateur",
        }),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE, true);
    await screen.findByDisplayValue("12");
    const choix = (await screen.findByLabelText(
      LIVRER_DEPUIS,
    )) as HTMLSelectElement;
    fireEvent.change(choix, { target: { value: String(MAGASIN.id) } });
    await screen.findByLabelText("Motif");
    await enregistrer();
    await screen.findByText(/porte un motif/);
    // Aucun champ nommé : ni bandeau de points, ni message sous le motif.
    expect(screen.queryByText(/à corriger avant d'enregistrer/)).toBeNull();
    expect(
      screen.getByLabelText("Motif").getAttribute("aria-invalid"),
    ).not.toBe("true");
    await enregistrer();
    await screen.findByText(/réservé au superutilisateur/);
    // Rien n'est figé : la saisie se corrige et s'envoie de nouveau.
    expect(
      screen.getByRole("button", { name: "Enregistrer la livraison" }),
    ).toHaveProperty("disabled", false);
  });

  test("si le serveur nomme le champ « motif », le refus se lit sous le motif", async () => {
    fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      apres: LIGNES_DEPOTS(),
      livraisons: [
        json(422, {
          detail: "Le motif est obligatoire.",
          champs: { motif: "Le motif est obligatoire." },
        }),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE, true);
    await screen.findByDisplayValue("12");
    fireEvent.change(
      (await screen.findByLabelText(LIVRER_DEPUIS)) as HTMLSelectElement,
      { target: { value: String(MAGASIN.id) } },
    );
    await screen.findByLabelText("Motif");
    await enregistrer();
    const message = await screen.findByText("Le motif est obligatoire.", {
      selector: "p",
    });
    attendreSousLeChamp(message, screen.getByLabelText("Motif").id, "Motif");
  });

  test("un même article qui part deux fois du même site est refusé par le serveur, sous la ligne en cause", async () => {
    fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      apres: LIGNES_DEPOTS(),
      livraisons: [
        // Corps relevé au vrai serveur : rang 2 (Riz de Kalaban), site de départ Kalaban.
        json(422, {
          detail: `RIZ-050 — ${RIZ.nom} : un article ne figure qu'une fois par opération (B8).`,
          lignes: [
            {
              rang: 2,
              article_id: RIZ.id,
              code: RIZ.code,
              nom: RIZ.nom,
              site_id: DEPOT_KAL.id,
              message: `RIZ-050 — ${RIZ.nom} : un article ne figure qu'une fois par opération (B8).`,
              disponible: null,
              manque: null,
              present_suffit: null,
            },
          ],
        }),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE, true);
    await screen.findByDisplayValue("12");
    fireEvent.change(
      (await screen.findByLabelText(LIVRER_DEPUIS)) as HTMLSelectElement,
      { target: { value: String(DEPOT_KAL.id) } },
    );
    fireEvent.change(await screen.findByLabelText("Motif"), {
      target: { value: "Essai." },
    });
    await enregistrer();
    const message = await refusSousLaLigne(/ne figure qu'une fois/);
    expect(champ(RIZ, KAL).getAttribute("aria-describedby")).toBe(message.id);
    expect(champ(RIZ, SOG).getAttribute("aria-invalid")).toBe("false");
  });

  test("stock par site illisible : chaque ligne part de son site ; le superutilisateur seul est prévenu", async () => {
    const lecture = vi.fn(() => json(503, { detail: "Indisponible." }));
    const serveur = fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: lecture,
      livraisons: ["ok"],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("12");
    await waitFor(() => expect(lecture).toHaveBeenCalled());
    expect(screen.queryByText(/Le stock par site ne se lit pas/)).toBeNull();
    expect(screen.queryByText(/en stock/)).toBeNull();
    await enregistrer();
    await screen.findByText(/Livraison enregistrée/);
    expect(serveur.livraisons()).toHaveLength(1);
  });

  test("stock par site illisible : le superutilisateur est prévenu et n'a pas de choix", async () => {
    fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: () => json(503, { detail: "Indisponible." }),
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE, true);
    await screen.findByText(
      /Le stock par site ne se lit pas : chaque ligne part de son site/,
    );
    expect(screen.queryByLabelText(/Livrer depuis/)).toBeNull();
  });

  test("après un refus, le stock par site se relit avec la commande", async () => {
    let lectures = 0;
    fauxServeur({
      sites: () => {
        lectures += 1;
        return emplacements(
          [String(RIZ.id), String(THE.id)],
          [[MAGASIN, lectures > 1 ? "8.000" : "10.000"]],
        );
      },
      apres: commande(),
      livraisons: [
        refusDeStock([{ rang: 1, article: RIZ, dispo: "8", manque: "12" }]),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await waitFor(() =>
      expect(screen.getAllByText("10 sacs en stock").length).toBeGreaterThan(0),
    );
    await enregistrer();
    await refusSousLaLigne(/disponible 8, manque 12/);
    await waitFor(() =>
      expect(screen.getAllByText("8 sacs en stock").length).toBeGreaterThan(0),
    );
  });

  /** Refus de plusieurs lignes, annulation possible (A-13). */
  function refusDeLignes(lignes: [number, typeof RIZ, string][]) {
    return json(422, {
      detail: `${lignes.length} lignes refusées. Annulation possible.`,
      annulation_possible: true,
      lignes: lignes.map(([rang, article, manque]) => ({
        rang,
        article_id: article.id,
        message: `${article.nom} : manque ${manque}.`,
        disponible: "0.000",
        manque: `${manque}.000`,
        present_suffit: false,
      })),
    });
  }

  test("chef : chaque ligne refusée est proposée à l'annulation avec son site et son manque", async () => {
    const serveur = fauxServeur({
      lue: LIGNES_DEPOTS,
      sites: TROIS_SITES,
      apres: LIGNES_DEPOTS(),
      livraisons: [
        refusDeLignes([
          [1, RIZ, "4"],
          [2, RIZ, "2"],
        ]),
      ],
      annulations: ["ok"],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("12");
    await enregistrer();
    await screen.findByText("2 points à corriger avant d'enregistrer");
    const dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "lignes");
    // Deux lignes du même article : chacune a son site, son manque ; Thé n'y est pas.
    const sog = within(dialogue).getByLabelText(
      `À annuler : ${RIZ.nom}, ${SOG}, en ${RIZ.unite}`,
    ) as HTMLInputElement;
    const kal = within(dialogue).getByLabelText(
      `À annuler : ${RIZ.nom}, ${KAL}, en ${RIZ.unite}`,
    ) as HTMLInputElement;
    expect([sog.value, kal.value]).toEqual(["4", "2"]);
    expect(within(dialogue).queryByText(THE.nom)).toBeNull();
    fireEvent.click(
      within(dialogue).getByRole("radio", { name: "Rupture de stock" }),
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Arrivage attendu." },
    });
    fireEvent.change(kal, { target: { value: "" } });
    await act(async () => {
      fireEvent.click(
        within(dialogue).getByRole("button", {
          name: "Confirmer l'annulation",
        }),
      );
    });
    await screen.findByText(/Annulation enregistrée/);
    // L'annulation désigne la ligne par son article et son site.
    expect(serveur.annulations()[0].corps).toEqual({
      cause: "rupture",
      motif: "Arrivage attendu.",
      lignes: [{ article: RIZ.id, quantite: "4", site: DEPOT_SOG.id }],
    });
  });

  test("chef : sans refus de stock, toutes les lignes sont proposées, chacune avec son site, rien de prérempli", async () => {
    fauxServeur({ lue: LIGNES_DEPOTS, sites: TROIS_SITES });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("12");
    const dialogue = await ouvrirAnnulation();
    choisirPortee(dialogue, "lignes");
    for (const [article, site] of [
      [RIZ, SOG],
      [RIZ, KAL],
      [THE, "Magasin Médine"],
    ] as const) {
      const un = within(dialogue).getByLabelText(
        `À annuler : ${article.nom}, ${site}, en ${article.unite}`,
      ) as HTMLInputElement;
      expect(un.value).toBe("");
    }
  });
});

describe("E-25 : rien de coché d'avance dans la fenêtre d'annulation", () => {
  function radiosCoches(dialogue: HTMLElement) {
    return within(dialogue)
      .getAllByRole("radio")
      .filter((radio) => (radio as HTMLInputElement).checked);
  }

  test("après un refus de stock, ni portée ni cause cochées ; le manque reste prérempli", async () => {
    fauxServeur({
      livraisons: [
        refusDeStock(
          [{ rang: 1, article: RIZ, dispo: "8", manque: "12" }],
          true,
        ),
      ],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    await enregistrer();
    await refusSousLaLigne(/disponible 8, manque 12/);
    const dialogue = await ouvrirAnnulation();
    expect(radiosCoches(dialogue)).toHaveLength(0);
    expect(within(dialogue).getAllByRole("radio")).toHaveLength(5);
    choisirPortee(dialogue, "lignes");
    expect(
      (
        within(dialogue).getByLabelText(
          `À annuler : ${RIZ.nom}, Magasin Médine, en ${RIZ.unite}`,
        ) as HTMLInputElement
      ).value,
    ).toBe("12");
    expect(radiosCoches(dialogue)).toHaveLength(1);
  });

  test("sans portée, « Confirmer l'annulation » est inactif et dit pourquoi ; rien ne part", async () => {
    const serveur = fauxServeur({ annulations: ["ok"] });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const dialogue = await ouvrirAnnulation();
    const bouton = within(dialogue).getByRole("button", {
      name: "Confirmer l'annulation",
    }) as HTMLButtonElement;
    expect(bouton.disabled).toBe(true);
    const raison = within(dialogue).getByText(
      /Choisissez d'abord ce qu'il faut annuler/,
    );
    expect(bouton.getAttribute("aria-describedby")).toBe(raison.id);
    // Cause et motif remplis ne suffisent pas : la portée manque.
    fireEvent.click(
      within(dialogue).getByRole("radio", { name: "Demande du client" }),
    );
    fireEvent.change(within(dialogue).getByLabelText("Motif"), {
      target: { value: "Le client renonce." },
    });
    expect(bouton.disabled).toBe(true);
    fireEvent.click(bouton);
    expect(serveur.annulations()).toHaveLength(0);

    // Une portée choisie : le bouton s'active, la raison disparaît.
    choisirPortee(dialogue, "tout");
    expect(bouton.disabled).toBe(false);
    expect(bouton.getAttribute("aria-describedby")).toBeNull();
    expect(
      within(dialogue).queryByText(/Choisissez d'abord ce qu'il faut annuler/),
    ).toBeNull();
    await act(async () => {
      fireEvent.click(bouton);
    });
    await screen.findByText(/Annulation enregistrée/);
    expect(serveur.annulations()[0].corps).toEqual({
      cause: "client",
      motif: "Le client renonce.",
      toute_la_commande: true,
    });
  });

  test("sans refus de stock non plus, ni portée ni cause cochées à l'ouverture", async () => {
    fauxServeur();
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    const dialogue = await ouvrirAnnulation();
    expect(radiosCoches(dialogue)).toHaveLength(0);
  });
});
