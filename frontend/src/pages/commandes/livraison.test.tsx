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
  lignesEnvoyees,
  lireDetailRefus,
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
) {
  return {
    id: article.id + 1000,
    site_id: MAGASIN.id,
    site_code: MAGASIN.code,
    site_nom: MAGASIN.nom,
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
      lignes?: { article: number; quantite: string }[];
      envois?: {
        site: number;
        lignes: { article: number; quantite: string }[];
      }[];
      cause?: string;
      motif?: string;
    };
    const rendu = corps.envois
      ? {
          livraisons: corps.envois.map((envoi, rang) => ({
            id: 90 + rang,
            commande_id: 42,
            operation_id: 500 + rang,
            site_id: envoi.site,
            site_code: `S${envoi.site}`,
            site_nom: `Site ${envoi.site}`,
            date_reelle: "2026-11-28T10:00:00Z",
            lignes: envoi.lignes.map((l) => ({
              article_id: l.article,
              quantite: l.quantite,
            })),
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
function afficher(adresse: string, droits?: string[]) {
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
          superutilisateur: false,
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
      envois: [
        {
          site: MAGASIN.id,
          lignes: [
            { article: RIZ.id, quantite: "20" },
            { article: THE.id, quantite: "6.5" },
          ],
        },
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
      envois: [
        { site: MAGASIN.id, lignes: [{ article: THE.id, quantite: "2.5" }] },
      ],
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
    attendreSousLeChamp(message, champ(RIZ).id, "Ligne 1, Riz brisé 50 kg");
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

    // Rouvrir : seule la ligne refusée, préremplie du manque ; aucune cause cochée.
    dialogue = await ouvrirAnnulation();
    const quantite = within(dialogue).getByLabelText(
      `À annuler : ${RIZ.nom}, en ${RIZ.unite}`,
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
      lignes: [{ article: RIZ.id, quantite: "12" }],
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
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${THE.nom}, en ${THE.unite}`,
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
      lignes: [{ article: THE.id, quantite: "6.5" }],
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
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, en ${RIZ.unite}`,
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
      lignes: [{ article: RIZ.id, quantite: "3" }],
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
          envois: {
            site: number;
            lignes: { article: number; quantite: string }[];
          }[];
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
              lignes: corps.envois[0].lignes.map((l) => ({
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
      envois: [
        {
          site: MAGASIN.id,
          lignes: [
            { article: RIZ.id, quantite: "12" },
            { article: THE.id, quantite: "6.5" },
          ],
        },
      ],
    });
  });

  test("point 2 : abandon d'une annulation figée, la fenêtre repart vide et la commande est relue", async () => {
    fauxServeur({ annulations: ["perdue"], apres: commande() });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByDisplayValue("20");
    let dialogue = await ouvrirAnnulation();
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, en ${RIZ.unite}`,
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
    expect(
      (
        within(dialogue).getByLabelText(
          `À annuler : ${RIZ.nom}, en ${RIZ.unite}`,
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
    expect(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, en ${RIZ.unite}`,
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
    fireEvent.change(
      within(dialogue).getByLabelText(
        `À annuler : ${RIZ.nom}, en ${RIZ.unite}`,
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
    expect(serveur.livraisons()[0].corps).toMatchObject({ envois: [] });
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

describe("E-12 : livrer depuis le magasin et ses dépôts (ADR 0015)", () => {
  const TROIS_SITES: [SiteSimule, string][] = [
    [MAGASIN, "0.000"],
    [DEPOT_SOG, "10.000"],
    [DEPOT_KAL, "5.000"],
  ];
  const RIZ_SEUL = () => commande({ lignes: [ligne(RIZ, "12.000")] });

  /** Les champs d'une ligne, dans l'ordre où la touche Tab les parcourt. */
  function champsDeLaLigne(article: typeof RIZ) {
    const liste = screen.getByRole("list", {
      name: `Quantités à livrer de ${article.nom}`,
    });
    return within(liste).getAllByRole("textbox") as HTMLInputElement[];
  }

  test("une ligne servie par deux dépôts se saisit au clavier : deux envois, un par dépôt", async () => {
    const serveur = fauxServeur({
      lue: RIZ_SEUL,
      sites: TROIS_SITES,
      livraisons: ["ok"],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("12");
    await screen.findByLabelText(
      `À livrer depuis Dépôt Kalaban : ${RIZ.nom}, en ${RIZ.unite}`,
    );
    // Le stock de chaque site vient du serveur ; le magasin d'abord.
    const liste = screen.getByRole("list", { name: `Sites de ${RIZ.nom}` });
    expect(
      within(liste)
        .getAllByText(/en stock$/)
        .map((stock) => stock.textContent),
    ).toEqual(["0 sac en stock", "10 sacs en stock", "5 sacs en stock"]);
    expect(liste.textContent?.indexOf("Magasin Médine")).toBeLessThan(
      liste.textContent?.indexOf("Dépôt Sogoniko") ?? 0,
    );
    // Tab parcourt le magasin puis les dépôts, dans l'ordre de la page,
    // sans tabindex qui le change.
    const champs = champsDeLaLigne(RIZ);
    expect(champs).toEqual([
      champ(RIZ),
      champ(RIZ, "Dépôt Sogoniko"),
      champ(RIZ, "Dépôt Kalaban"),
    ]);
    for (const un of champs) expect(un.getAttribute("tabindex")).toBeNull();
    // Au clavier : vider le magasin, 7 à Sogoniko, 5 à Kalaban ; Entrée
    // dans un champ n'envoie rien (retenirEntree), le bouton envoie.
    for (const [un, valeur] of [
      [champs[0], ""],
      [champs[1], "7"],
      [champs[2], "5"],
    ] as const) {
      un.focus();
      fireEvent.change(un, { target: { value: valeur } });
      fireEvent.keyDown(un, { key: "Enter" });
    }
    expect(serveur.livraisons()).toHaveLength(0);
    expect(
      within(screen.getByRole("table")).getByText("1 article").parentElement
        ?.textContent,
    ).toBe("1 article à livrer, depuis 2 sites");
    await enregistrer();
    await screen.findByText(
      "Livraison enregistrée : 1 article livré, depuis 2 sites.",
    );
    expect(serveur.livraisons()).toHaveLength(1);
    expect(serveur.livraisons()[0].corps).toEqual({
      date_reelle: null,
      envois: [
        { site: DEPOT_SOG.id, lignes: [{ article: RIZ.id, quantite: "7" }] },
        { site: DEPOT_KAL.id, lignes: [{ article: RIZ.id, quantite: "5" }] },
      ],
    });
  });

  test("un dépôt sans stock ne s'affiche pas ; le magasin reste, même à zéro (E-23)", async () => {
    fauxServeur({
      lue: RIZ_SEUL,
      sites: [
        [MAGASIN, "0.000"],
        [DEPOT_SOG, "10.000"],
        [DEPOT_KAL, "0.000"],
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByLabelText(
      `À livrer depuis Dépôt Sogoniko : ${RIZ.nom}, en ${RIZ.unite}`,
    );
    expect(champsDeLaLigne(RIZ)).toEqual([
      champ(RIZ),
      champ(RIZ, "Dépôt Sogoniko"),
    ]);
    expect(
      screen.queryByLabelText(
        `À livrer depuis Dépôt Kalaban : ${RIZ.nom}, en ${RIZ.unite}`,
      ),
    ).toBeNull();
  });

  test("le manque s'affiche sous le site en cause, d'après le rang du geste", async () => {
    fauxServeur({
      sites: TROIS_SITES,
      apres: commande(),
      livraisons: [
        json(422, {
          detail: "2 lignes refusées, sur 2 sites.",
          lignes: [
            {
              rang: 2,
              site_id: DEPOT_SOG.id,
              article_id: RIZ.id,
              message: `${RIZ.nom} : Stock insuffisant : disponible 10, manque 2.`,
              disponible: "10.000",
              manque: "2.000",
              present_suffit: false,
            },
            {
              rang: 3,
              site_id: DEPOT_KAL.id,
              article_id: THE.id,
              message: `${THE.nom} : Stock insuffisant : disponible 0, manque 1.`,
              disponible: "0.000",
              manque: "1.000",
              present_suffit: false,
            },
          ],
        }),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByLabelText(
      `À livrer depuis Dépôt Kalaban : ${THE.nom}, en ${THE.unite}`,
    );
    // Envoi : magasin (Riz 20, Thé 6,5) — on y met Riz 8 —, Sogoniko (Riz 12),
    // Kalaban (Thé 1, au lieu du magasin). Rangs : 1 Riz@MED, 2 Riz@SOG, 3 Thé@KAL.
    fireEvent.change(champ(RIZ), { target: { value: "8" } });
    fireEvent.change(champ(RIZ, "Dépôt Sogoniko"), {
      target: { value: "12" },
    });
    fireEvent.change(champ(THE), { target: { value: "" } });
    fireEvent.change(champ(THE, "Dépôt Kalaban"), { target: { value: "1" } });
    await enregistrer();
    await screen.findByText("2 points à corriger avant d'enregistrer");
    const sous = (un: HTMLElement) =>
      document.getElementById(un.getAttribute("aria-describedby") ?? "")
        ?.textContent;
    expect(sous(champ(RIZ, "Dépôt Sogoniko"))).toBe(
      `${RIZ.nom} : Stock insuffisant : disponible 10, manque 2.`,
    );
    expect(sous(champ(THE, "Dépôt Kalaban"))).toBe(
      `${THE.nom} : Stock insuffisant : disponible 0, manque 1.`,
    );
    // Les autres champs n'ont pas d'erreur, la saisie reste.
    expect(champ(RIZ).getAttribute("aria-invalid")).toBe("false");
    expect(champ(THE, "Dépôt Sogoniko").getAttribute("aria-invalid")).toBe(
      "false",
    );
    expect((champ(RIZ, "Dépôt Sogoniko") as HTMLInputElement).value).toBe("12");
  });

  /** Refus réuni de plusieurs sites, annulation possible (A-13). */
  function refusSurSites(lignes: [number, number, typeof RIZ, string][]) {
    return json(422, {
      detail: `${lignes.length} lignes refusées. Annulation possible.`,
      annulation_possible: true,
      lignes: lignes.map(([rang, site, article, manque]) => ({
        rang,
        site_id: site,
        article_id: article.id,
        message: `${article.nom} : manque ${manque}.`,
        disponible: "0.000",
        manque: `${manque}.000`,
        present_suffit: false,
      })),
    });
  }

  test("chef : seul l'article refusé sur un seul site est proposé à l'annulation, avec son manque", async () => {
    fauxServeur({
      sites: TROIS_SITES,
      apres: commande(),
      livraisons: [
        refusSurSites([
          [1, MAGASIN.id, RIZ, "4"],
          [2, MAGASIN.id, THE, "1"],
          [3, DEPOT_SOG.id, RIZ, "2"],
        ]),
      ],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByLabelText(
      `À livrer depuis Dépôt Sogoniko : ${RIZ.nom}, en ${RIZ.unite}`,
    );
    fireEvent.change(champ(RIZ, "Dépôt Sogoniko"), { target: { value: "2" } });
    await enregistrer();
    await screen.findByText("3 points à corriger avant d'enregistrer");
    const dialogue = await ouvrirAnnulation();
    // L'écran n'additionne pas les manques de deux sites (T381).
    expect(
      within(dialogue).queryByLabelText(
        `À annuler : ${RIZ.nom}, en ${RIZ.unite}`,
      ),
    ).toBeNull();
    const the = within(dialogue).getByLabelText(
      `À annuler : ${THE.nom}, en ${THE.unite}`,
    ) as HTMLInputElement;
    expect(the.value).toBe("1");
  });

  test("chef : aucun article refusé sur un seul site, la fenêtre s'ouvre sans rien de prérempli", async () => {
    fauxServeur({
      sites: TROIS_SITES,
      apres: commande(),
      livraisons: [
        refusSurSites([
          [1, MAGASIN.id, RIZ, "4"],
          [2, DEPOT_SOG.id, RIZ, "2"],
        ]),
      ],
    });
    afficher("/commandes/42/livraison", CHEF);
    await screen.findByLabelText(
      `À livrer depuis Dépôt Sogoniko : ${RIZ.nom}, en ${RIZ.unite}`,
    );
    fireEvent.change(champ(THE), { target: { value: "" } });
    fireEvent.change(champ(RIZ, "Dépôt Sogoniko"), { target: { value: "2" } });
    await enregistrer();
    await screen.findByText("2 points à corriger avant d'enregistrer");
    const dialogue = await ouvrirAnnulation();
    for (const article of [RIZ, THE]) {
      const un = within(dialogue).getByLabelText(
        `À annuler : ${article.nom}, en ${article.unite}`,
      ) as HTMLInputElement;
      expect(un.value).toBe("");
    }
  });

  test("le refus se pose sous le site et l'article que nomme le serveur, même si le rang dit autre chose", async () => {
    fauxServeur({
      sites: TROIS_SITES,
      apres: commande(),
      livraisons: [
        json(422, {
          detail: "Stock insuffisant.",
          // Rang 1 est Riz@Médine dans l'envoi ; le serveur nomme Thé@Kalaban.
          lignes: [
            {
              rang: 1,
              site_id: DEPOT_KAL.id,
              article_id: THE.id,
              message: "Thé : manque 1.",
            },
          ],
        }),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByLabelText(
      `À livrer depuis Dépôt Kalaban : ${THE.nom}, en ${THE.unite}`,
    );
    await enregistrer();
    await screen.findByText("Thé : manque 1.");
    expect(champ(THE, "Dépôt Kalaban").getAttribute("aria-invalid")).toBe(
      "true",
    );
    expect(champ(RIZ).getAttribute("aria-invalid")).toBe("false");
  });

  test("sans site nommé, le refus se pose sous le champ du rang, dans l'ordre des envois", async () => {
    fauxServeur({
      sites: TROIS_SITES,
      apres: commande(),
      livraisons: [
        json(422, {
          detail: "Quantité invalide.",
          lignes: [
            { rang: 2, article_id: RIZ.id, message: "Quantité invalide." },
          ],
        }),
      ],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByLabelText(
      `À livrer depuis Dépôt Sogoniko : ${RIZ.nom}, en ${RIZ.unite}`,
    );
    // Envois : Médine (Riz, Thé), puis Sogoniko (Riz) : le rang 2 est Thé@Médine ;
    // vider Thé fait du rang 2 le Riz de Sogoniko.
    fireEvent.change(champ(THE), { target: { value: "" } });
    fireEvent.change(champ(RIZ, "Dépôt Sogoniko"), { target: { value: "1" } });
    await enregistrer();
    await screen.findAllByText("Quantité invalide.");
    expect(champ(RIZ, "Dépôt Sogoniko").getAttribute("aria-invalid")).toBe(
      "true",
    );
    expect(champ(RIZ).getAttribute("aria-invalid")).toBe("false");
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
    const liste = await screen.findByRole("list", {
      name: `Sites de ${RIZ.nom}`,
    });
    await waitFor(() =>
      expect(liste.textContent).toContain("10 sacs en stock"),
    );
    await enregistrer();
    await refusSousLaLigne(/disponible 8, manque 12/);
    await waitFor(() =>
      expect(
        screen.getByRole("list", { name: `Sites de ${RIZ.nom}` }).textContent,
      ).toContain("8 sacs en stock"),
    );
  });

  test("stock par site illisible : seul le magasin est proposé, et l'écran le dit", async () => {
    const serveur = fauxServeur({
      sites: () => json(503, { detail: "Indisponible." }),
      livraisons: ["ok"],
    });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByText(
      /Le stock par site ne se lit pas : seul le magasin est proposé\./,
    );
    expect(champsDeLaLigne(RIZ)).toEqual([champ(RIZ)]);
    await enregistrer();
    await screen.findByText("Livraison enregistrée : 2 articles livrés.");
    expect(serveur.livraisons()[0].corps).toMatchObject({
      envois: [{ site: MAGASIN.id }],
    });
  });
});
