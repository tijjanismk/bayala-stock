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
    client_id: 7,
    client_nom: "Boutique Sidibé",
    magasin_id: MAGASIN.id,
    magasin_code: MAGASIN.code,
    magasin_nom: MAGASIN.nom,
    date_reelle: "2026-11-27T10:00:00Z",
    date_saisie: "2026-11-27T10:00:00Z",
    figee_le: null,
    soldee_le: null,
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
}: {
  lue?: () => Commande | Response;
  apres?: Commande;
  livraisons?: Issue[];
  annulations?: Issue[];
  liste?: () => Response;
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
    if (requete.method === "GET") return json(404, { detail: "Introuvable." });
    const appel: Appel = {
      chemin,
      cle: requete.headers.get("Idempotency-Key"),
      corps: await requete.json(),
    };
    appels.push(appel);
    const deja = parCle.get(appel.cle ?? "");
    if (deja) return json(201, deja);
    const file = chemin.endsWith("/livraisons") ? livraisons : annulations;
    const issue = file.shift();
    if (!issue) throw new Error(`POST inattendu : ${chemin}`);
    if (issue instanceof Response) return issue;
    const corps = appel.corps as {
      lignes?: { article: number; quantite: string }[];
      cause?: string;
      motif?: string;
    };
    const rendu = {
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
    livraisons: () => appels.filter((a) => a.chemin.endsWith("/livraisons")),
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

function champ(article: typeof RIZ) {
  return screen.getByLabelText(
    `À livrer : ${article.nom}, en ${article.unite}`,
  );
}

async function enregistrer() {
  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Enregistrer la livraison" }),
    );
  });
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
      site: MAGASIN.id,
      date_reelle: null,
      lignes: [
        { article: RIZ.id, quantite: "20" },
        { article: THE.id, quantite: "6.5" },
      ],
    });
  });

  test("livraison partielle ligne par ligne : quantité changée, ligne vidée non envoyée", async () => {
    const serveur = fauxServeur({ livraisons: ["ok"], apres: commande() });
    afficher("/commandes/42/livraison", GESTIONNAIRE);
    await screen.findByDisplayValue("20");
    fireEvent.change(champ(RIZ), { target: { value: "" } });
    fireEvent.change(champ(THE), { target: { value: "2,5" } });
    expect(screen.getByText("1 article")).toBeTruthy();
    await enregistrer();
    await screen.findByText("Livraison enregistrée : 1 article livré.");
    expect(serveur.livraisons()[0].corps).toMatchObject({
      lignes: [{ article: THE.id, quantite: "2.5" }],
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
    await screen.findByText("5 sacs");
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
    expect(champ(RIZ).getAttribute("aria-describedby")).toBe(message.id);
    expect(champ(RIZ).getAttribute("aria-invalid")).toBe("true");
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
    const message = await screen.findByText(/Thé vert : Stock insuffisant/);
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
    await screen.findByText(/disponible 8, manque 12/);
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
    await screen.findByText(/disponible 8, manque 12/);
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
    await screen.findByText(/disponible 8, manque 12/);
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
    expect((champ(RIZ) as HTMLInputElement).disabled).toBe(true);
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
          { rang: 1, article_id: 5, message: "m", manque: "2.000" },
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
        posts += 1;
        const corps = (await requete.json()) as {
          lignes: { article: number; quantite: string }[];
        };
        return json(201, {
          id: 90 + posts,
          commande_id: 42,
          operation_id: 500,
          site_id: 1,
          date_reelle: "2026-11-28T10:00:00Z",
          lignes: corps.lignes.map((l) => ({
            article_id: l.article,
            quantite: l.quantite,
          })),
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
        { article: RIZ.id, quantite: "12" },
        { article: THE.id, quantite: "6.5" },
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
    await screen.findByText(/disponible 8, manque 12/);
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
