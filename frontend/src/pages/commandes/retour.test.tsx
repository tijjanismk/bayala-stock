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
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";
import type { Commande } from "@/pages/commandes/commandes";
import { dateDuRetour, type Livraison } from "@/pages/commandes/retour";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";

// Tests d'E-5 : retour sur une livraison, réseau simulé (CONTEXT.md, Tests).
// Le faux serveur garde les gestes par clé d'idempotence (ADR 0007) ; il ne
// calcule rien : chaque test lui dit quoi rendre.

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
const DATE_LIVRAISON = "2026-11-26T15:30:00.123456Z";

function ligneCommande(article: typeof RIZ, livre: string) {
  return {
    id: article.id + 1000,
    site_id: MAGASIN.id,
    site_code: MAGASIN.code,
    site_nom: MAGASIN.nom,
    article_id: article.id,
    article_code: article.code,
    article_nom: article.nom,
    unite: article.unite,
    quantite: "20.000",
    livre,
    annule: "0.000",
    repris: "0.000",
    reste: "0.000",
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
    date_reelle: "2026-11-25T10:00:00Z",
    date_saisie: "2026-11-25T10:00:00Z",
    figee_le: DATE_LIVRAISON,
    soldee_le: DATE_LIVRAISON,
    reference: null,
    lignes: [ligneCommande(RIZ, "20.000"), ligneCommande(THE, "20.000")],
    ...changes,
  };
}

function ligneLivree(article: typeof RIZ, livre: string, retourne = "0.000") {
  return {
    site_id: MAGASIN.id,
    site_code: MAGASIN.code,
    article_id: article.id,
    article_code: article.code,
    article_nom: article.nom,
    livre,
    retourne,
    retournable: (Number(livre) - Number(retourne)).toFixed(3),
  };
}

function livraison(changes: Partial<Livraison> = {}): Livraison {
  return {
    id: 90,
    numero: "LIV-90",
    commande_id: 42,
    commande_numero: "CMD-42",
    operation_id: 500,
    site_id: MAGASIN.id,
    site_code: MAGASIN.code,
    site_nom: MAGASIN.nom,
    auteur: "awa",
    date_reelle: DATE_LIVRAISON,
    lignes: [ligneLivree(RIZ, "12.000"), ligneLivree(THE, "8.000")],
    ...changes,
  };
}

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

/** Refus d'une quantité au-delà du livré, tel que l'écrit le serveur (M-9, T74). */
function refusAuDela(rang: number, article: typeof RIZ) {
  return json(422, {
    detail: "Retour refusé.",
    lignes: [
      {
        rang,
        article_id: article.id,
        message: `${article.nom} : on ne rend pas plus que le livré (8, déjà rendu 0).`,
      },
    ],
  });
}

type Appel = { chemin: string; cle: string | null; corps: unknown };
type Issue = "ok" | "perdue" | Response;

/**
 * Faux serveur. `retours` sert les POST dans l'ordre ; « ok » rend le retour ;
 * « perdue » l'enregistre puis coupe la connexion. Une clé déjà vue rend le
 * retour déjà enregistré.
 */
function fauxServeur({
  lue = () => commande(),
  livraisons = () => [livraison()],
  retours = [],
}: {
  lue?: () => Commande | Response;
  livraisons?: () => Livraison[] | Response;
  retours?: Issue[];
} = {}) {
  const appels: Appel[] = [];
  const parCle = new Map<string, unknown>();
  const lectures = { livraisons: 0 };
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    const chemin = url.pathname;
    if (requete.method === "GET" && chemin === "/api/commandes/42") {
      const rendu = lue();
      return rendu instanceof Response ? rendu : json(200, rendu);
    }
    if (requete.method === "GET" && chemin === "/api/commandes/42/livraisons") {
      lectures.livraisons += 1;
      expect(url.searchParams.get("par_page")).toBe("200");
      const rendu = livraisons();
      return rendu instanceof Response
        ? rendu
        : json(200, { elements: rendu, total: rendu.length });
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
    const issue = retours.shift();
    if (!issue) throw new Error(`POST inattendu : ${chemin}`);
    if (issue instanceof Response) return issue;
    const corps = appel.corps as {
      cause: string;
      motif: string;
      lignes: { article: number; quantite: string }[];
    };
    const rendu = {
      id: 300,
      livraison_id: 90,
      commande_id: 42,
      operation_id: 600,
      site_id: MAGASIN.id,
      date_reelle: "2026-11-28T10:00:00Z",
      cause: corps.cause,
      motif: corps.motif,
      lignes: corps.lignes.map((l) => ({
        article_id: l.article,
        quantite: l.quantite,
      })),
    };
    parCle.set(appel.cle ?? "", rendu);
    if (issue === "perdue") throw new TypeError("Failed to fetch");
    return json(201, rendu);
  });
  vi.stubGlobal("fetch", faux);
  return { appels, lectures };
}

const MAGASINIER = ["commandes.livrer", "commandes.recevoir_retour"];
const SANS_RETOUR = ["commandes.livrer"];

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
          administration: false,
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

const FORMULAIRE = "/commandes/42/livraisons/90/retour";

function champ(article: typeof RIZ) {
  return screen.getByLabelText(`Rendu : ${article.nom}, en ${article.unite}`);
}

async function ouvrirFormulaire() {
  await screen.findByRole("heading", { name: "Articles rendus" });
}

async function enregistrer() {
  await act(async () => {
    fireEvent.click(
      screen.getByRole("button", { name: "Enregistrer le retour" }),
    );
  });
}

beforeEach(() => {
  // Seule l'horloge est simulée : « aujourd'hui » vaut le 28 novembre 2026.
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-11-28T10:00:00Z"));
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("partir d'une livraison", () => {
  test("depuis la fiche : « Enregistrer un retour », puis la livraison choisie", async () => {
    fauxServeur({
      livraisons: () => [
        livraison(),
        livraison({
          id: 91,
          numero: "LIV-91",
          date_reelle: "2026-11-27T09:00:00Z",
          lignes: [ligneLivree(RIZ, "8.000", "8.000")],
        }),
      ],
    });
    const routeur = afficher("/commandes/42", MAGASINIER);
    fireEvent.click(
      await screen.findByRole("link", { name: "Enregistrer un retour" }),
    );
    expect(
      await screen.findByRole("link", {
        name: "Retour sur la livraison LIV-90",
      }),
    ).toBeTruthy();
    // La livraison 91 est toute rendue : aucun lien, l'état en mots.
    expect(
      screen.queryByRole("link", { name: "Retour sur la livraison LIV-91" }),
    ).toBeNull();
    expect(screen.getByText("Tout est déjà rendu.")).toBeTruthy();
    fireEvent.click(
      screen.getByRole("link", { name: "Retour sur la livraison LIV-90" }),
    );
    await ouvrirFormulaire();
    expect(routeur.state.location.pathname).toBe(FORMULAIRE);
  });

  test("une seule livraison : le retour s'ouvre tout de suite", async () => {
    fauxServeur();
    const routeur = afficher("/commandes/42/retours", MAGASINIER);
    await ouvrirFormulaire();
    expect(routeur.state.location.pathname).toBe(FORMULAIRE);
  });

  test("le fil d'Ariane de la saisie ramène à la liste des retours (E-34)", async () => {
    fauxServeur();
    afficher("/commandes/42/retours", MAGASINIER);
    await ouvrirFormulaire();
    expect(
      within(screen.getByRole("navigation", { name: "Fil d'Ariane" }))
        .getByRole("link", { name: "Retours" })
        .getAttribute("href"),
    ).toBe("/retours");
  });

  test("le bouton de la fiche suit le droit et le livré lu du serveur", async () => {
    fauxServeur();
    afficher("/commandes/42", SANS_RETOUR);
    await screen.findByText("Terminée");
    expect(
      screen.queryByRole("link", { name: "Enregistrer un retour" }),
    ).toBeNull();
    cleanup();
    fauxServeur({
      lue: () =>
        commande({
          figee_le: null,
          soldee_le: null,
          lignes: [ligneCommande(RIZ, "0.000")],
        }),
    });
    afficher("/commandes/42", MAGASINIER);
    await screen.findByText("Rien n'est encore livré");
    expect(
      screen.queryByRole("link", { name: "Enregistrer un retour" }),
    ).toBeNull();
  });

  test("« Enregistrer un retour » (/retours/nouveau, E-34) : le numéro de la commande mène à ses livraisons", async () => {
    fauxServeur();
    const routeur = afficher("/retours/nouveau", MAGASINIER);
    const numero = await screen.findByLabelText("Numéro de la commande");
    fireEvent.change(numero, { target: { value: "quarante" } });
    fireEvent.click(
      screen.getByRole("button", { name: "Voir les livraisons" }),
    );
    expect(screen.getByRole("alert").textContent).toContain("en chiffres");
    fireEvent.change(numero, { target: { value: " 42 " } });
    fireEvent.click(
      screen.getByRole("button", { name: "Voir les livraisons" }),
    );
    await ouvrirFormulaire();
    expect(routeur.state.location.pathname).toBe(FORMULAIRE);
  });
});

describe("enregistrer un retour", () => {
  test("retour partiel du client : la ligne vide ne part pas, l'annonce compte ce que rend la route", async () => {
    const serveur = fauxServeur({ retours: ["ok"] });
    const routeur = afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    // Rien n'est proposé d'avance (maquette retour.html).
    expect((champ(RIZ) as HTMLInputElement).value).toBe("");
    fireEvent.change(champ(RIZ), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Deux sacs humides" },
    });
    expect(
      within(screen.getByRole("table")).getByText("1 article"),
    ).toBeTruthy();
    await enregistrer();
    await screen.findByText("Retour enregistré : 1 article rendu.");
    expect(routeur.state.location.pathname).toBe("/commandes/42");
    const [appel] = serveur.appels;
    expect(appel.chemin).toBe("/api/livraisons/90/retours");
    expect(appel.cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(appel.corps).toEqual({
      site: MAGASIN.id,
      cause: "client",
      motif: "Deux sacs humides",
      date_reelle: null,
      lignes: [{ article: RIZ.id, quantite: "2" }],
    });
  });

  test("le site envoyé est celui de la livraison, pas une valeur de l'écran", async () => {
    const serveur = fauxServeur({
      livraisons: () => [livraison({ site_id: 5 })],
      retours: ["ok"],
    });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(THE), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Carton abîmé" },
    });
    await enregistrer();
    await screen.findByText("Retour enregistré : 1 article rendu.");
    expect(serveur.appels[0].corps).toMatchObject({ site: 5 });
  });

  test("E-12 : le retour d'une livraison faite depuis un dépôt propose ce dépôt et l'envoie (ADR 0015, 0016)", async () => {
    const serveur = fauxServeur({
      livraisons: () => [
        livraison({ site_id: 8, site_code: "KAL", site_nom: "Kalaban" }),
      ],
      retours: ["ok"],
    });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    // Le site d'origine est dit avant la saisie, et dans l'en-tête (E-23).
    screen.getByText("la marchandise rentre dans le stock d'Entrepôt Kalaban");
    fireEvent.change(champ(RIZ), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Deux sacs humides" },
    });
    await enregistrer();
    await screen.findByText("Retour enregistré : 1 article rendu.");
    expect(serveur.appels[0].chemin).toBe("/api/livraisons/90/retours");
    expect(serveur.appels[0].corps).toMatchObject({ site: 8 });
  });

  test("E-12 : la liste des livraisons dit le site d'où chacune est partie", async () => {
    fauxServeur({
      livraisons: () => [
        livraison(),
        livraison({
          id: 91,
          numero: "LIV-91",
          site_id: 8,
          site_code: "KAL",
          site_nom: "Kalaban",
        }),
      ],
    });
    afficher("/commandes/42/retours", MAGASINIER);
    const liste = await screen.findByRole("list", {
      name: "Livraisons de la commande",
    });
    expect(liste.textContent).toContain("Livrée depuis : Magasin Médine");
    expect(liste.textContent).toContain("Livrée depuis : Entrepôt Kalaban");
  });

  test("quantité au-delà du livré : le refus du serveur s'affiche sous sa ligne, la première étant vide", async () => {
    const serveur = fauxServeur({ retours: [refusAuDela(1, THE)] });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(THE), { target: { value: "9" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Rendu" },
    });
    const avant = serveur.lectures.livraisons;
    await enregistrer();
    // Rang 1 des lignes envoyées = le thé, deuxième ligne affichée.
    const message = (
      await screen.findAllByText(/on ne rend pas plus que le livré/)
    ).find((element) => element.tagName === "P")!;
    attendreSousLeChamp(message, champ(THE).id, `Ligne 2, ${THE.nom}`);
    expect(champ(RIZ).getAttribute("aria-invalid")).toBe("false");
    // Le détail général ne se répète pas : le bandeau compte le point (E-23).
    expect(screen.queryByText("Retour refusé.")).toBeNull();
    // La saisie reste ; le déjà rendu se relit (un autre poste a pu rendre).
    expect((champ(THE) as HTMLInputElement).value).toBe("9");
    await waitFor(() =>
      expect(serveur.lectures.livraisons).toBeGreaterThan(avant),
    );
  });

  test("motif manquant : le serveur le signale sous le motif (champs)", async () => {
    const serveur = fauxServeur({
      retours: [
        json(422, {
          detail: "« motif » : Ce champ ne peut pas être vide.",
          champs: { motif: "Ce champ ne peut pas être vide." },
        }),
      ],
    });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    await enregistrer();
    const motif = screen.getByLabelText("Motif");
    const message = await screen.findByText("Ce champ ne peut pas être vide.");
    expect(motif.getAttribute("aria-describedby")).toContain(message.id);
    expect(motif.getAttribute("aria-invalid")).toBe("true");
    // Le bandeau compte le point, y mène, et le focus y va (E-23).
    attendreSousLeChamp(message, motif.id, "Motif");
    expect(document.activeElement).toBe(motif);
    // Le motif part tel quel : l'écran ne juge pas, le serveur refuse.
    expect(serveur.appels[0].corps).toMatchObject({ motif: "" });
    expect((champ(RIZ) as HTMLInputElement).value).toBe("1");
  });

  test("motif refusé par le service, sans champ : son message s'affiche", async () => {
    fauxServeur({
      retours: [json(422, { detail: "Un retour porte un motif (H13)." })],
    });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    await enregistrer();
    expect(
      await screen.findByText("Un retour porte un motif (H13)."),
    ).toBeTruthy();
  });

  test.each([
    {
      superutilisateur: true,
      dateAffichee: "2026-11-26",
      dateEnvoyee: DATE_LIVRAISON,
    },
    { superutilisateur: false, dateAffichee: "2026-11-28", dateEnvoyee: null },
  ])(
    "reprise pour erreur, avec superutilisateur à $superutilisateur",
    async ({ superutilisateur, dateAffichee, dateEnvoyee }) => {
      const serveur = fauxServeur({ retours: ["ok"] });
      afficher(FORMULAIRE, MAGASINIER, superutilisateur);
      await ouvrirFormulaire();
      fireEvent.click(
        screen.getByLabelText("Erreur de saisie de la livraison"),
      );
      const date = screen.getByLabelText("Date du retour") as HTMLInputElement;
      expect(date.value).toBe(dateAffichee);
      expect(date.readOnly).toBe(!superutilisateur);
      fireEvent.change(champ(RIZ), { target: { value: "2" } });
      fireEvent.change(screen.getByLabelText("Motif"), {
        target: { value: "Deux sacs saisis en trop" },
      });
      await enregistrer();
      await screen.findByText("Retour enregistré : 1 article rendu.");
      expect(serveur.appels[0].corps).toMatchObject({
        cause: "erreur_saisie",
        date_reelle: dateEnvoyee,
      });
    },
  );

  test("les colonnes N°, Article, Livré, Déjà rendu, Rendu ; le récapitulatif est retiré (E-23)", async () => {
    fauxServeur();
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    const tete = within(screen.getByRole("table")).getAllByRole("columnheader");
    expect(tete.map((colonne) => colonne.textContent)).toEqual([
      "N°",
      "Article",
      "Livré",
      "Déjà rendu",
      "Rendu",
    ]);
    expect(screen.queryByText("Récapitulatif")).toBeNull();
  });

  test("ligne toute rendue : aucun champ, l'état en mots", async () => {
    fauxServeur({
      livraisons: () => [
        livraison({
          lignes: [
            ligneLivree(RIZ, "12.000", "12.000"),
            ligneLivree(THE, "8.000"),
          ],
        }),
      ],
    });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    expect(screen.getByText("Tout est déjà rendu.")).toBeTruthy();
    expect(
      screen.queryByLabelText(`Rendu : ${RIZ.nom}, en ${RIZ.unite}`),
    ).toBeNull();
    expect(champ(THE)).toBeTruthy();
  });
});

describe("envoi incertain et refus", () => {
  test("double appui sur « Enregistrer le retour » : un seul envoi", async () => {
    const serveur = fauxServeur({ retours: ["ok"] });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Rendu" },
    });
    const bouton = screen.getByRole("button", {
      name: "Enregistrer le retour",
    });
    await act(async () => {
      fireEvent.click(bouton);
      fireEvent.click(bouton);
    });
    await screen.findByText("Retour enregistré : 1 article rendu.");
    expect(serveur.appels).toHaveLength(1);
  });

  test("coupure : la saisie se fige, « Réessayer » renvoie la même clé, un seul retour", async () => {
    const serveur = fauxServeur({ retours: ["perdue"] });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Rendu" },
    });
    await enregistrer();
    await screen.findByText("Réponse non reçue");
    expect(
      screen.getByText(/Le retour est peut-être déjà enregistré/),
    ).toBeTruthy();
    expect(champ(RIZ).matches(":disabled")).toBe(true);
    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: "Réessayer le même envoi" }),
      );
    });
    await screen.findByText("Retour enregistré : 1 article rendu.");
    expect(serveur.appels).toHaveLength(2);
    expect(serveur.appels[1].cle).toBe(serveur.appels[0].cle);
    expect(serveur.appels[1].corps).toEqual(serveur.appels[0].corps);
  });

  test("coupure puis abandon : la saisie repart vide, avec son avertissement", async () => {
    fauxServeur({ retours: ["perdue"] });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    await enregistrer();
    await screen.findByText("Réponse non reçue");
    fireEvent.click(
      screen.getByRole("button", { name: "Abandonner cette saisie" }),
    );
    expect(await screen.findByText("Saisie abandonnée")).toBeTruthy();
    expect(screen.getByText(/Le retour est peut-être enregistré/)).toBeTruthy();
    expect((champ(RIZ) as HTMLInputElement).value).toBe("");
    expect((champ(RIZ) as HTMLInputElement).disabled).toBe(false);
  });

  test("409 : clé prise par un autre, nouvelle clé au prochain envoi", async () => {
    const serveur = fauxServeur({
      retours: [
        json(409, { detail: "Cette clé d'idempotence est déjà utilisée." }),
        "ok",
      ],
    });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Rendu" },
    });
    await enregistrer();
    await screen.findByText(/Rien n'est enregistré à votre nom/);
    await enregistrer();
    await screen.findByText("Retour enregistré : 1 article rendu.");
    expect(serveur.appels[1].cle).not.toBe(serveur.appels[0].cle);
  });

  test("403 à l'envoi : le message du serveur, la saisie n'est pas figée", async () => {
    fauxServeur({
      retours: [
        json(403, {
          detail: "Vous n'avez pas le droit « Recevoir un retour ».",
          droit: "commandes.recevoir_retour",
        }),
      ],
    });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    await enregistrer();
    expect(
      await screen.findByText(
        "Vous n'avez pas le droit « Recevoir un retour ».",
      ),
    ).toBeTruthy();
    expect((champ(RIZ) as HTMLInputElement).disabled).toBe(false);
    expect(
      screen.getByRole("button", { name: "Enregistrer le retour" }),
    ).toBeTruthy();
  });

  test("404 à l'envoi (livraison d'un autre site) : le message, saisie non figée", async () => {
    fauxServeur({ retours: [json(404, { detail: "Livraison inconnue." })] });
    afficher(FORMULAIRE, MAGASINIER);
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "1" } });
    await enregistrer();
    expect(await screen.findByText("Livraison inconnue.")).toBeTruthy();
    expect((champ(RIZ) as HTMLInputElement).disabled).toBe(false);
  });
});

describe("lecture", () => {
  test("404 en lecture : le message du serveur", async () => {
    fauxServeur({
      livraisons: () => json(404, { detail: "Commande inconnue." }),
    });
    afficher(FORMULAIRE, MAGASINIER);
    expect(await screen.findByText("Commande inconnue.")).toBeTruthy();
  });

  test("403 en lecture : le message du serveur", async () => {
    fauxServeur({
      lue: () => json(403, { detail: "Ce site ne vous est pas ouvert." }),
    });
    afficher(FORMULAIRE, MAGASINIER);
    expect(
      await screen.findByText("Ce site ne vous est pas ouvert."),
    ).toBeTruthy();
  });

  test("panne de réseau en lecture : la connexion, jamais « inconnue »", async () => {
    fauxServeur();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    );
    afficher("/commandes/42/retours", MAGASINIER);
    expect(await screen.findByText(/La connexion a coupé/)).toBeTruthy();
    expect(screen.queryByText(/inconnue/)).toBeNull();
  });

  test("livraison absente de la commande : « Livraison inconnue », lien vers ses livraisons", async () => {
    fauxServeur();
    afficher("/commandes/42/livraisons/77/retour", MAGASINIER);
    expect(
      await screen.findByText(/Livraison inconnue sur cette commande/),
    ).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Voir les livraisons de la commande" }),
    ).toBeTruthy();
  });
});

describe("dateDuRetour", () => {
  const AUJOURDHUI = "2026-11-28";
  const LIVREE = { date_reelle: DATE_LIVRAISON };

  test("retour du client, jour non touché : aujourd'hui, l'heure du serveur", () => {
    expect(
      dateDuRetour({
        cause: "client",
        jourChoisi: undefined,
        aujourdhui: AUJOURDHUI,
        livraison: LIVREE,
      }),
    ).toEqual({ jour: AUJOURDHUI, envoyee: null });
  });

  test("reprise, jour non touché : le jour de la livraison, sa date exacte", () => {
    expect(
      dateDuRetour({
        cause: "erreur_saisie",
        jourChoisi: undefined,
        aujourdhui: AUJOURDHUI,
        livraison: LIVREE,
      }),
    ).toEqual({ jour: "2026-11-26", envoyee: DATE_LIVRAISON });
  });

  test("reprise, aujourd'hui choisi : l'heure du serveur", () => {
    expect(
      dateDuRetour({
        cause: "erreur_saisie",
        jourChoisi: null,
        aujourdhui: AUJOURDHUI,
        livraison: LIVREE,
      }),
    ).toEqual({ jour: AUJOURDHUI, envoyee: null });
  });

  test("un autre jour : midi à Bamako ; le jour de la livraison : sa date exacte", () => {
    expect(
      dateDuRetour({
        cause: "client",
        jourChoisi: "2026-11-27",
        aujourdhui: AUJOURDHUI,
        livraison: LIVREE,
      }).envoyee,
    ).toBe("2026-11-27T12:00:00+00:00");
    expect(
      dateDuRetour({
        cause: "client",
        jourChoisi: "2026-11-26",
        aujourdhui: AUJOURDHUI,
        livraison: LIVREE,
      }).envoyee,
    ).toBe(DATE_LIVRAISON);
  });

  test("reprise d'une livraison d'aujourd'hui : sa date exacte, pas l'heure du serveur", () => {
    expect(
      dateDuRetour({
        cause: "erreur_saisie",
        jourChoisi: undefined,
        aujourdhui: "2026-11-26",
        livraison: LIVREE,
      }),
    ).toEqual({ jour: "2026-11-26", envoyee: DATE_LIVRAISON });
  });
});

describe("E-36 : stock négatif après un retour (ADR 0027, B2)", () => {
  /** Le retour tel que la route le rend, avec ce que le serveur dit du stock. */
  function retourRendu(site: number, negatif?: string) {
    return json(201, {
      id: 300,
      numero: "RET-300",
      livraison_id: 90,
      livraison_numero: "LIV-90",
      commande_id: 42,
      commande_numero: "CMD-42",
      operation_id: 600,
      site_id: site,
      date_reelle: "2026-11-28T10:00:00Z",
      cause: "client",
      motif: "Deux sacs humides",
      lignes: [
        {
          article_id: RIZ.id,
          site_id: site,
          site_code: "KAL",
          quantite: "2.000",
          ...(negatif === undefined ? {} : { stock_negatif: negatif }),
        },
      ],
    });
  }

  async function rendreDeuxSacs() {
    await ouvrirFormulaire();
    fireEvent.change(champ(RIZ), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Motif"), {
      target: { value: "Deux sacs humides" },
    });
    await enregistrer();
    await screen.findByText("Retour enregistré : 1 article rendu.");
  }

  test("le stock reste négatif après le retour : enregistré, la fiche le dit, au site de la livraison", async () => {
    const serveur = fauxServeur({
      livraisons: () => [
        livraison({ site_id: 8, site_code: "KAL", site_nom: "Kalaban" }),
      ],
      retours: [retourRendu(8, "-4.000")],
    });
    const routeur = afficher(FORMULAIRE, MAGASINIER);
    await rendreDeuxSacs();

    expect(routeur.state.location.pathname).toBe("/commandes/42");
    expect(serveur.appels).toHaveLength(1);
    const alerte = screen.getByRole("alert");
    expect(alerte.textContent).toContain("Stock négatif");
    expect(alerte.textContent).toContain(
      "Riz brisé 50 kg : le stock écrit est de −4 sacs à l'entrepôt Kalaban.",
    );
    expect(alerte.querySelector("svg")).toBeNull();
  });

  test("sans stock négatif dans la réponse, la fiche n'avertit pas", async () => {
    fauxServeur({ retours: [retourRendu(MAGASIN.id)] });
    afficher(FORMULAIRE, MAGASINIER);
    await rendreDeuxSacs();

    expect(screen.queryByText("Stock négatif")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
