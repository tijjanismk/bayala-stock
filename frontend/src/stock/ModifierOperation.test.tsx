import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, test, vi } from "vitest";
import type { components } from "@/api/schema";
import { routes } from "@/App";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";
import { attendreSousLeChamp } from "@/pages/referentiels/essais";

// E-19, « Modifier un document » (ADR 0020) : réseau simulé. Le bouton sur la
// fiche d'une opération, la saisie pré-remplie, l'envoi en un geste, les refus
// du serveur sous le champ et sous la ligne, « remplacé par » sur l'original.
// E-35 : le retour, l'annulation du non-livré, la livraison avec ses retours.

type Operation = components["schemas"]["OperationSortie"];
type Livraison = components["schemas"]["LivraisonDetail"];
type Retour = components["schemas"]["RetourSortie"];
type Annulation = components["schemas"]["AnnulationSortie"];
type Commande = components["schemas"]["CommandeDetail"];
type CorpsEntree = components["schemas"]["RemplacementEntreeSaisie"];
type CorpsCorrection = components["schemas"]["RemplacementCorrectionSaisie"];
type CorpsLivraison = components["schemas"]["RemplacementLivraisonSaisie"];
type CorpsRetour = components["schemas"]["RemplacementRetourSaisie"];
type CorpsAnnulation = components["schemas"]["RemplacementAnnulationSaisie"];

const SITES: SessionOuverte["moi"]["sites"] = [
  {
    id: 1,
    code: "MED",
    nom: "Médine",
    nature: "magasin",
    archive: false,
    ecriture: true,
  },
  {
    id: 2,
    code: "SOG",
    nom: "Entrepôt Sogoniko",
    nature: "depot",
    archive: false,
    ecriture: true,
  },
];

const ARTICLES = [1, 2, 3].map((rang) => ({
  id: 100 + rang,
  code: `ART-0${rang}`,
  nom: `Article 0${rang}`,
  unite: "sac",
  archive: false,
}));

function mouvement(article: number, quantite: string, site = 1) {
  const lu = ARTICLES.find((choix) => choix.id === article)!;
  return {
    article_id: lu.id,
    code: lu.code,
    nom: lu.nom,
    unite: lu.unite,
    site_id: site,
    quantite,
    en_transit: false,
  };
}

const ENTREE: Operation = {
  id: 42,
  numero: "ENT-42",
  nature: "entree",
  site_id: 1,
  site_code: "MED",
  site_nom: "Médine",
  auteur: "awa",
  date_reelle: "2026-11-27T09:50:00Z",
  date_saisie: "2026-11-27T09:52:00Z",
  motif: "",
  reference: "Conteneur MSKU 448",
  commande_id: null,
  commande_numero: null,
  client_id: null,
  client_nom: null,
  client_quartier: null,
  lignes: [mouvement(101, "12.000"), mouvement(102, "3.500")],
};
const MOTIF = "Quantité mal comptée à l'arrivée";
/** L'entrée corrigée, son original marqué et sa contre-passation, tels que le serveur les rend. */
const ENTREE_CORRIGEE: Operation = {
  ...ENTREE,
  id: 57,
  numero: "ENT-57",
  motif: MOTIF,
  remplace_id: 42,
  remplace_numero: "ENT-42",
  lignes: [mouvement(101, "10.000"), mouvement(102, "3.500")],
};
const ENTREE_REMPLACEE: Operation = {
  ...ENTREE,
  remplacee_par_id: 57,
  remplacee_par_numero: "ENT-57",
};
const CONTRE_PASSATION: Operation = {
  ...ENTREE,
  id: 56,
  numero: "CTR-56",
  nature: "contre_passation",
  motif: MOTIF,
  lignes: [mouvement(101, "-12.000"), mouvement(102, "-3.500")],
};

const CORRECTION: Operation = {
  ...ENTREE,
  id: 70,
  numero: "COR-70",
  nature: "correction",
  reference: "",
  motif: "Casse constatée au comptage",
  lignes: [mouvement(101, "-2.000"), mouvement(102, "1.000")],
};

const LIVRAISON: Operation = {
  ...ENTREE,
  id: 90,
  numero: "LIV-90",
  nature: "livraison",
  reference: "",
  commande_id: 18350,
  commande_numero: "CMD-18350",
  client_id: 8,
  client_nom: "Kiosque Coulibaly",
  client_quartier: "Hamdallaye",
  lignes: [mouvement(101, "-12.000"), mouvement(102, "-4.000")],
};
/** La livraison de LIV-90 parmi celles de sa commande : ses lignes et leurs sites. */
const LIVRAISONS: Livraison[] = [
  {
    id: 6,
    numero: "LIV-80",
    commande_id: 18350,
    commande_numero: "CMD-18350",
    operation_id: 80,
    site_id: 1,
    site_code: "MED",
    site_nom: "Médine",
    auteur: "awa",
    date_reelle: "2026-11-20T08:00:00Z",
    lignes: [],
  },
  {
    id: 7,
    numero: "LIV-90",
    commande_id: 18350,
    commande_numero: "CMD-18350",
    operation_id: 90,
    site_id: 1,
    site_code: "MED",
    site_nom: "Médine",
    auteur: "awa",
    date_reelle: "2026-11-27T09:50:00Z",
    lignes: [
      {
        site_id: 1,
        site_code: "MED",
        article_id: 101,
        article_code: "ART-01",
        article_nom: "Article 01",
        livre: "12.000",
        retourne: "0.000",
        retournable: "12.000",
      },
      {
        site_id: 2,
        site_code: "SOG",
        article_id: 102,
        article_code: "ART-02",
        article_nom: "Article 02",
        livre: "4.000",
        retourne: "0.000",
        retournable: "4.000",
      },
    ],
    retours: [],
  },
];

/** Deux retours vivants de LIV-90 (A-28), et leurs opérations. */
const RET_93: Retour = {
  id: 13,
  numero: "RET-93",
  livraison_id: 7,
  livraison_numero: "LIV-90",
  commande_id: 18350,
  commande_numero: "CMD-18350",
  operation_id: 93,
  site_id: 1,
  date_reelle: "2026-11-28T10:00:00Z",
  cause: "client",
  motif: "Sacs mouillés à l'ouverture",
  lignes: [
    { article_id: 101, site_id: 1, site_code: "MED", quantite: "2.000" },
  ],
};
const RET_94: Retour = {
  ...RET_93,
  id: 14,
  numero: "RET-94",
  operation_id: 94,
  date_reelle: "2026-11-29T15:30:00Z",
  cause: "erreur_saisie",
  motif: "Livraison saisie en trop",
  lignes: [
    { article_id: 102, site_id: 2, site_code: "SOG", quantite: "1.000" },
    { article_id: 101, site_id: 1, site_code: "MED", quantite: "1.500" },
  ],
};
const AVEC_RETOURS: Livraison[] = [
  LIVRAISONS[0],
  { ...LIVRAISONS[1], retours: [RET_93, RET_94] },
];
const RETOUR: Operation = {
  ...LIVRAISON,
  id: 93,
  numero: "RET-93",
  nature: "retour",
  date_reelle: RET_93.date_reelle,
  motif: RET_93.motif,
  document_id: 13,
  lignes: [mouvement(101, "2.000")],
};

/** Une annulation du non-livré : son opération n'a pas de mouvement ; elle se lit dans sa commande. */
const ANNULATION: Operation = {
  ...LIVRAISON,
  id: 60,
  numero: "ANN-60",
  nature: "annulation",
  motif: "Plus de stock avant la saison",
  document_id: 5,
  lignes: [],
};
const ANNULEE: Annulation = {
  id: 5,
  numero: "ANN-60",
  commande_id: 18350,
  commande_numero: "CMD-18350",
  operation_id: 60,
  date_reelle: "2026-11-27T09:50:00Z",
  cause: "rupture",
  motif: "Plus de stock avant la saison",
  lignes: [
    { article_id: 101, site_id: 1, site_code: "MED", quantite: "3.000" },
    { article_id: 102, site_id: 2, site_code: "SOG", quantite: "6.000" },
  ],
};
const COMMANDE: Commande = {
  id: 18350,
  numero: "CMD-18350",
  client_id: 8,
  client_nom: "Kiosque Coulibaly",
  magasin_id: 1,
  magasin_code: "MED",
  magasin_nom: "Médine",
  date_reelle: "2026-11-19T09:00:00Z",
  date_saisie: "2026-11-19T09:00:00Z",
  figee_le: "2026-11-20T08:00:00Z",
  soldee_le: null,
  reference: null,
  lignes: [
    [101, 1, "MED", "Médine"] as const,
    [102, 2, "SOG", "Entrepôt Sogoniko"] as const,
  ].map(([article, site, code, nom], rang) => ({
    id: rang + 1,
    site_id: site,
    site_code: code,
    site_nom: nom,
    article_id: article,
    article_code: `ART-0${rang + 1}`,
    article_nom: `Article 0${rang + 1}`,
    unite: "sac",
    quantite: "20.000",
    livre: "12.000",
    annule: "3.000",
    repris: "0.000",
    reste: "5.000",
  })),
};

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Envoi = {
  chemin: string;
  cle: string | null;
  corps: Record<string, unknown>;
};

const inattendues: string[] = [];

/**
 * Faux serveur : `operations` est ce que chaque fiche rend (un test le change
 * pour la suite d'un remplacement) ; `reponses` sert les POST, dans l'ordre ;
 * `commande` : ce que la commande CMD-18350 rend de ses livraisons et de ses
 * annulations.
 */
function fauxServeur(
  operations: Record<number, Operation>,
  reponses: (() => Response | Promise<Response>)[] = [],
  commande: { livraisons?: Livraison[]; annulations?: Annulation[] } = {},
) {
  const envois: Envoi[] = [];
  const page = (elements: unknown[]) =>
    json(200, { total: elements.length, elements });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (requete: Request) => {
      const url = new URL(requete.url);
      if (requete.method === "GET") {
        if (url.pathname === "/api/sites") return json(200, SITES);
        if (url.pathname === "/api/articles") {
          const texte = (url.searchParams.get("recherche") ?? "").toLowerCase();
          const elements = ARTICLES.filter((article) =>
            `${article.code} ${article.nom}`.toLowerCase().includes(texte),
          );
          return json(200, { elements, total: elements.length });
        }
        if (url.pathname === "/api/commandes/18350/livraisons") {
          return page(commande.livraisons ?? LIVRAISONS);
        }
        if (url.pathname === "/api/commandes/18350/annulations") {
          return page(commande.annulations ?? [ANNULEE]);
        }
        if (url.pathname === "/api/commandes/18350") {
          return json(200, COMMANDE);
        }
        const lue = /^\/api\/operations\/(\d+)$/.exec(url.pathname);
        if (lue) {
          const operation = operations[Number(lue[1])];
          return operation
            ? json(200, operation)
            : json(404, { detail: "Opération inconnue." });
        }
      }
      if (requete.method === "POST" && url.pathname.endsWith("/remplacement")) {
        envois.push({
          chemin: url.pathname,
          cle: requete.headers.get("Idempotency-Key"),
          corps: (await requete.json()) as Record<string, unknown>,
        });
        const reponse = reponses.shift();
        if (reponse) return reponse();
      }
      inattendues.push(`${requete.method} ${url.pathname}`);
      return json(500, { detail: "Requête inattendue." });
    }),
  );
  return envois;
}

/** `superutilisateur` nul : pas de session connue (tests des écrans, T265). */
function afficher(adresse: string, superutilisateur: boolean | null = true) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  const session: SessionOuverte | null =
    superutilisateur === null
      ? null
      : {
          moi: {
            identifiant: "admin",
            nom: "Administrateur",
            // Tous les droits ne font pas le superutilisateur : le serveur le dit (T561).
            droits: ["stock.saisir_entree", "stock.corriger_stock"],
            sites: SITES,
            superutilisateur,
            administration: false,
          },
          site: SITES[0],
          deconnecter: async () => null,
        };
  render(
    <QueryClientProvider client={client}>
      <ContexteSession.Provider value={session}>
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
    </QueryClientProvider>,
  );
  return routeur;
}

const champ = (libelle: string | RegExp) =>
  screen.getByLabelText(libelle) as HTMLInputElement;
const quantite = (nom: string, plus = "") =>
  champ(`Quantité de ${nom}, en sac${plus}`);
const actif = () => document.activeElement as HTMLElement;

async function ouvrirLeFormulaire(titre: string) {
  await screen.findByRole("heading", { level: 1, name: titre });
  return screen.findByRole("form", { name: titre });
}

function enregistrer() {
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer la modification" }),
  );
}

function ecrireLeMotif(texte = MOTIF) {
  fireEvent.change(champ("Motif de la modification"), {
    target: { value: texte },
  });
}

const fait = () =>
  json(201, {
    original: ENTREE_REMPLACEE,
    contre_passation: CONTRE_PASSATION,
    corrige: ENTREE_CORRIGEE,
  });

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  expect(inattendues.splice(0)).toEqual([]);
});

describe("la fiche d'un document validé", () => {
  test("« Modifier » n'est montré qu'au superutilisateur", async () => {
    fauxServeur({ 42: ENTREE });
    afficher("/operations/42", false);
    await screen.findByRole("heading", { level: 1, name: "Entrée ENT-42" });
    await screen.findByText("Conteneur MSKU 448");

    expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
    expect(
      screen.getByText(
        "Geste enregistré : il ne se modifie pas et ne s'efface pas.",
      ),
    ).toBeDefined();
  });

  test("sans session connue, pas de bouton non plus", async () => {
    fauxServeur({ 42: ENTREE });
    afficher("/operations/42", null);
    await screen.findByText("Conteneur MSKU 448");

    expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
  });

  test("le superutilisateur a « Modifier », qui mène à la saisie pré-remplie", async () => {
    fauxServeur({ 42: ENTREE });
    const routeur = afficher("/operations/42");

    const bouton = await screen.findByRole("link", { name: "Modifier" });
    expect(bouton.getAttribute("href")).toBe("/operations/42/modifier");
    expect(
      screen.getByText(/Le modifier écrit sa contre-passation/),
    ).toBeDefined();
    fireEvent.click(bouton);

    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");
    expect(routeur.state.location.pathname).toBe("/operations/42/modifier");
  });

  test.each([
    ["un document déjà remplacé", ENTREE_REMPLACEE],
    ["une contre-passation", CONTRE_PASSATION],
    [
      "un retour déjà remplacé",
      { ...RETOUR, remplacee_par_id: 97, remplacee_par_numero: "RET-97" },
    ],
    [
      "une annulation déjà remplacée",
      { ...ANNULATION, remplacee_par_id: 66, remplacee_par_numero: "ANN-66" },
    ],
    [
      "un stock initial",
      { ...ENTREE, numero: "INI-42", nature: "stock_initial" },
    ],
  ])("pas de bouton sur %s, même pour le superutilisateur", async (_, lue) => {
    fauxServeur({ [lue.id]: lue });
    afficher(`/operations/${lue.id}`);
    await screen.findByText("Qui, où, quand, pourquoi");

    expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
  });

  test.each([
    ["un retour vivant", RETOUR, "Retour RET-93"],
    ["une annulation vivante", ANNULATION, "Annulation du non-livré ANN-60"],
  ])(
    "« Modifier » est sur %s pour le superutilisateur, et pour lui seul (E-35)",
    async (_, lue, titre) => {
      fauxServeur({ [lue.id]: lue });
      afficher(`/operations/${lue.id}`);
      await screen.findByRole("heading", { level: 1, name: titre });
      expect(
        (await screen.findByRole("link", { name: "Modifier" })).getAttribute(
          "href",
        ),
      ).toBe(`/operations/${lue.id}/modifier`);

      cleanup();
      afficher(`/operations/${lue.id}`, false);
      await screen.findByText("Qui, où, quand, pourquoi");
      expect(screen.queryByRole("link", { name: "Modifier" })).toBeNull();
    },
  );

  test("l'original dit « remplacé par » avec le lien du corrigé", async () => {
    fauxServeur({ 42: ENTREE_REMPLACEE });
    afficher("/operations/42");

    const mention = await screen.findByText("Document remplacé");
    const phrase = mention.closest("p")!;
    expect(phrase.textContent).toBe("Document remplacé par ENT-57");
    expect(
      within(phrase).getByRole("link", { name: "ENT-57" }).getAttribute("href"),
    ).toBe("/operations/57");
    // Des mots, sans signe dessiné (ADR 0021).
    expect(phrase.querySelector("svg")).toBeNull();
  });

  test("le corrigé dit « remplace » avec le lien de l'original ; la contre-passation porte son nom", async () => {
    fauxServeur({ 57: ENTREE_CORRIGEE, 56: CONTRE_PASSATION });
    afficher("/operations/57");

    const lien = await screen.findByRole("link", { name: "ENT-42" });
    expect(lien.closest("p")!.textContent).toBe("Remplace ENT-42");
    expect(lien.getAttribute("href")).toBe("/operations/42");

    cleanup();
    afficher("/operations/56");
    await screen.findByRole("heading", {
      level: 1,
      name: "Contre-passation CTR-56",
    });
  });
});

describe("modifier une entrée", () => {
  test("la saisie est pré-remplie : date réelle, référence, lignes ; le motif est à écrire", async () => {
    fauxServeur({ 42: ENTREE });
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    expect(champ("Date de l'entrée").value).toBe("2026-11-27");
    expect(champ("Date de l'entrée").type).toBe("date");
    expect(screen.getByText("27 novembre 2026")).toBeDefined();
    expect(champ(/^Référence/).value).toBe("Conteneur MSKU 448");
    expect(quantite("Article 01").value).toBe("12");
    expect(quantite("Article 02").value).toBe("3,5");
    expect(screen.getByText("Médine (MED)")).toBeDefined();
    const motif = champ("Motif de la modification");
    expect(motif.value).toBe("");
    expect(motif.getAttribute("aria-required")).toBe("true");
    // Le fil ramène à la fiche du document.
    expect(
      within(screen.getByRole("navigation", { name: "Fil d'Ariane" }))
        .getByRole("link", { name: "Entrée ENT-42" })
        .getAttribute("href"),
    ).toBe("/operations/42");
  });

  test("un seul envoi, avec sa clé ; l'annonce dit les deux numéros sur la fiche du corrigé", async () => {
    const operations: Record<number, Operation> = { 42: ENTREE };
    const envois = fauxServeur(operations, [
      () => {
        operations[42] = ENTREE_REMPLACEE;
        operations[57] = ENTREE_CORRIGEE;
        return fait();
      },
    ]);
    const routeur = afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    fireEvent.change(quantite("Article 01"), { target: { value: "10" } });
    ecrireLeMotif();
    enregistrer();

    const annonce = await screen.findByText("Modification enregistrée");
    expect(annonce.closest('[role="status"]')!.textContent).toBe(
      "Modification enregistréeENT-42 remplacée par ENT-57.",
    );
    expect(routeur.state.location.pathname).toBe("/operations/57");
    await screen.findByRole("heading", { level: 1, name: "Entrée ENT-57" });
    expect(
      screen.getByRole("link", { name: "ENT-42" }).getAttribute("href"),
    ).toBe("/operations/42");

    expect(envois).toHaveLength(1);
    expect(envois[0].chemin).toBe("/api/stock/entrees/42/remplacement");
    expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
    // La date non touchée part telle que le serveur l'a rendue.
    expect(envois[0].corps).toEqual({
      motif: MOTIF,
      date_reelle: "2026-11-27T09:50:00Z",
      reference: "Conteneur MSKU 448",
      lignes: [
        { article: 101, quantite: "10" },
        { article: 102, quantite: "3.5" },
      ],
    } satisfies CorpsEntree);
  });

  test("la date changée, une ligne retirée, un article ajouté partent dans le même envoi", async () => {
    const envois = fauxServeur({ 42: ENTREE, 57: ENTREE_CORRIGEE }, [fait]);
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    fireEvent.change(champ("Date de l'entrée"), {
      target: { value: "2026-11-20" },
    });
    expect(screen.getByText("20 novembre 2026")).toBeDefined();
    fireEvent.click(screen.getByRole("button", { name: "Retirer Article 02" }));
    fireEvent.change(actif(), { target: { value: "ART-03" } });
    await screen.findByRole("option", { name: /Article 03/ });
    fireEvent.keyDown(actif(), { key: "Enter" });
    expect(actif()).toBe(quantite("Article 03"));
    fireEvent.change(actif(), { target: { value: "7" } });
    ecrireLeMotif();
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(envois).toHaveLength(1);
    expect(envois[0].corps).toEqual({
      motif: MOTIF,
      date_reelle: "2026-11-20T12:00:00+00:00",
      reference: "Conteneur MSKU 448",
      lignes: [
        { article: 101, quantite: "12" },
        { article: 103, quantite: "7" },
      ],
    } satisfies CorpsEntree);
  });

  test("refus 422 : le motif et la date refusés se disent sous leur champ", async () => {
    const envois = fauxServeur({ 42: ENTREE }, [
      () =>
        json(422, {
          detail: "« motif » : Ce champ ne peut pas être vide.",
          champs: {
            motif: "Ce champ ne peut pas être vide.",
            date_reelle: "Une date est un texte ISO 8601 avec son fuseau.",
          },
        }),
    ]);
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    // L'écran ne juge rien : le motif vide et la date vidée partent tels quels.
    fireEvent.change(champ("Date de l'entrée"), { target: { value: "" } });
    enregistrer();

    const sousLeMotif = await screen.findByText(
      "Ce champ ne peut pas être vide.",
    );
    attendreSousLeChamp(
      sousLeMotif,
      "motif-modification",
      "Motif de la modification",
    );
    attendreSousLeChamp(
      screen.getByText("Une date est un texte ISO 8601 avec son fuseau."),
      "date-reelle",
      "Date de l'entrée",
    );
    expect(
      screen.getByText("2 points à corriger avant d'enregistrer"),
    ).toBeDefined();
    // Le focus va au premier point, dans l'ordre de l'écran.
    expect(actif()).toBe(champ("Date de l'entrée"));
    expect(envois[0].corps).toMatchObject({ motif: "", date_reelle: "" });
    // Ni message général en double, ni signe dessiné (ADR 0021).
    expect(screen.queryByText("Rien n'est enregistré")).toBeNull();
    expect(screen.getByRole("alert").querySelector("svg")).toBeNull();

    // Un champ retouché perd son message ; l'autre le garde.
    ecrireLeMotif();
    expect(screen.queryByText("Ce champ ne peut pas être vide.")).toBeNull();
    expect(
      screen.getByText("1 point à corriger avant d'enregistrer"),
    ).toBeDefined();
  });

  test("refus 422 : la ligne refusée porte le message du serveur, sous elle", async () => {
    const message = "Article 02 : une quantité a deux décimales au plus.";
    fauxServeur({ 42: ENTREE }, [
      () =>
        json(422, {
          detail: message,
          lignes: [{ rang: 2, article: 102, site_id: 1, message }],
        }),
    ]);
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    fireEvent.change(quantite("Article 02"), { target: { value: "3,555" } });
    ecrireLeMotif();
    enregistrer();

    const sousLaLigne = await screen.findByText(message);
    const refusee = quantite("Article 02");
    expect(sousLaLigne.id).toBe(`${refusee.id}-erreur`);
    expect(sousLaLigne.closest('[role="alert"]')).toBeNull();
    expect(refusee.getAttribute("aria-invalid")).toBe("true");
    expect(refusee.getAttribute("aria-describedby")).toBe(sousLaLigne.id);
    expect(quantite("Article 01").getAttribute("aria-invalid")).toBe("false");
    expect(actif()).toBe(refusee);
    expect(
      within(screen.getByRole("alert")).getByRole("link", {
        name: `Ligne 2, Article 02 : ${message}`,
      }),
    ).toHaveProperty("hash", `#${refusee.id}`);
  });

  test("403 : le refus du serveur se dit en mots, pour qui ouvre l'adresse sans être superutilisateur", async () => {
    const envois = fauxServeur({ 42: ENTREE }, [
      () =>
        json(403, {
          detail: "Ce geste est réservé au superutilisateur.",
          droit: "superutilisateur",
        }),
    ]);
    // L'écran masque le bouton ; il ne protège pas l'adresse : le serveur juge.
    afficher("/operations/42/modifier", false);
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    ecrireLeMotif();
    enregistrer();

    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toBe(
      "Rien n'est enregistréCe geste est réservé au superutilisateur.",
    );
    expect(alerte.querySelector("svg")).toBeNull();
    expect(envois).toHaveLength(1);
    // La saisie reste : rien n'est perdu.
    expect(champ("Motif de la modification").value).toBe(MOTIF);
  });

  test("409 : la clé déjà prise se dit en mots, et le renvoi part sous une clé neuve", async () => {
    const envois = fauxServeur({ 42: ENTREE, 57: ENTREE_CORRIGEE }, [
      () =>
        json(409, {
          detail:
            "Cette clé d'idempotence a déjà servi à un autre utilisateur.",
        }),
      fait,
    ]);
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    ecrireLeMotif();
    enregistrer();

    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toBe(
      "Rien n'est enregistréCette clé d'idempotence a déjà servi à un autre utilisateur. Rien n'est enregistré à votre nom : vous pouvez renvoyer la saisie.",
    );
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(envois).toHaveLength(2);
    expect(envois[1].cle).not.toBe(envois[0].cle);
    expect(envois[1].corps).toEqual(envois[0].corps);
  });

  test("après un refus 422, le renvoi corrigé part sous une clé neuve (T763)", async () => {
    const envois = fauxServeur({ 42: ENTREE, 57: ENTREE_CORRIGEE }, [
      () =>
        json(422, {
          detail: "« motif » : Ce champ ne peut pas être vide.",
          champs: { motif: "Ce champ ne peut pas être vide." },
        }),
      fait,
    ]);
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    enregistrer();
    await screen.findByText("Ce champ ne peut pas être vide.");
    expect(actif()).toBe(champ("Motif de la modification"));
    ecrireLeMotif();
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(envois).toHaveLength(2);
    expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(envois[1].cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(envois[1].cle).not.toBe(envois[0].cle);
    expect(envois[1].corps).toMatchObject({ motif: MOTIF });
  });

  test("réponse non reçue : la saisie se fige, « Réessayer » renvoie le même corps sous la même clé", async () => {
    const envois = fauxServeur({ 42: ENTREE, 57: ENTREE_CORRIGEE }, [
      () => {
        throw new TypeError("Failed to fetch");
      },
      fait,
    ]);
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    ecrireLeMotif();
    enregistrer();

    await screen.findByText("Réponse non reçue");
    expect(
      screen.getByText(/La modification est peut-être déjà enregistrée/),
    ).toBeDefined();
    expect(champ("Motif de la modification").matches(":disabled")).toBe(true);
    expect(
      screen.queryByRole("button", { name: "Enregistrer la modification" }),
    ).toBeNull();
    fireEvent.click(
      screen.getByRole("button", { name: "Réessayer le même envoi" }),
    );

    await screen.findByText("Modification enregistrée");
    expect(envois).toHaveLength(2);
    expect(envois[1].cle).toBe(envois[0].cle);
    expect(envois[1].corps).toEqual(envois[0].corps);
  });

  test("un document déjà remplacé n'a pas de saisie : l'écran mène à son remplaçant", async () => {
    const envois = fauxServeur({ 42: ENTREE_REMPLACEE });
    afficher("/operations/42/modifier");

    await screen.findByText("Ce document est déjà remplacé");
    expect(
      screen.getByRole("link", { name: "ENT-57" }).getAttribute("href"),
    ).toBe("/operations/57");
    expect(screen.queryByRole("form")).toBeNull();
    expect(envois).toHaveLength(0);
  });

  test("une sorte que l'écran ne remplace pas n'a pas de saisie", async () => {
    fauxServeur({
      42: { ...ENTREE, numero: "INI-42", nature: "stock_initial" },
    });
    afficher("/operations/42/modifier");

    await screen.findByText("Ce document ne se modifie pas à l'écran");
    expect(screen.queryByRole("form")).toBeNull();
  });
});

describe("modifier une correction", () => {
  test("le sens et le motif de la correction sont pré-remplis ; le signe part avec le sens", async () => {
    const corrigee: Operation = {
      ...CORRECTION,
      id: 72,
      numero: "COR-72",
      remplace_id: 70,
      remplace_numero: "COR-70",
    };
    const envois = fauxServeur({ 70: CORRECTION, 72: corrigee }, [
      () =>
        json(201, {
          original: {
            ...CORRECTION,
            remplacee_par_id: 72,
            remplacee_par_numero: "COR-72",
          },
          contre_passation: { ...CONTRE_PASSATION, id: 71, numero: "CTR-71" },
          corrige: corrigee,
        }),
    ]);
    const routeur = afficher("/operations/70/modifier");
    await ouvrirLeFormulaire("Modifier la correction COR-70");

    expect(champ("Date de la correction").value).toBe("2026-11-27");
    expect(champ("Motif de la correction").value).toBe(
      "Casse constatée au comptage",
    );
    const sens = (nom: string) =>
      within(
        screen.getByRole("group", { name: `Sens de la correction de ${nom}` }),
      );
    expect(
      (
        sens("Article 01").getByLabelText(
          "Retirer du stock",
        ) as HTMLInputElement
      ).checked,
    ).toBe(true);
    expect(
      (
        sens("Article 02").getByLabelText(
          "Ajouter au stock",
        ) as HTMLInputElement
      ).checked,
    ).toBe(true);
    expect(quantite("Article 01").value).toBe("2");

    fireEvent.change(quantite("Article 01"), { target: { value: "3" } });
    fireEvent.click(sens("Article 02").getByLabelText("Retirer du stock"));
    ecrireLeMotif("Trois sacs cassés, pas deux");
    enregistrer();

    const annonce = await screen.findByText("Modification enregistrée");
    expect(annonce.closest('[role="status"]')!.textContent).toContain(
      "COR-70 remplacée par COR-72.",
    );
    expect(routeur.state.location.pathname).toBe("/operations/72");
    expect(envois).toHaveLength(1);
    expect(envois[0].chemin).toBe("/api/stock/corrections/70/remplacement");
    expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(envois[0].corps).toEqual({
      motif: "Trois sacs cassés, pas deux",
      motif_du_corrige: "Casse constatée au comptage",
      date_reelle: "2026-11-27T09:50:00Z",
      lignes: [
        { article: 101, quantite: "-3" },
        { article: 102, quantite: "-1" },
      ],
    } satisfies CorpsCorrection);
  });
});

describe("modifier une livraison", () => {
  const livree = (numero: string, id: number, operation: number) => ({
    id,
    numero,
    commande_id: 18350,
    commande_numero: "CMD-18350",
    operation_id: operation,
    site_id: 1,
    site_code: "MED",
    site_nom: "Médine",
    date_reelle: "2026-11-27T09:50:00Z",
    lignes: [],
  });

  test("ses lignes et leurs sites sont pré-remplis ; l'envoi désigne la livraison et chaque site", async () => {
    const corrigee: Operation = {
      ...LIVRAISON,
      id: 95,
      numero: "LIV-95",
      remplace_id: 90,
      remplace_numero: "LIV-90",
    };
    const envois = fauxServeur({ 90: LIVRAISON, 95: corrigee }, [
      () =>
        json(201, {
          original: {
            ...livree("LIV-90", 7, 90),
            remplacee_par_id: 95,
            remplacee_par_numero: "LIV-95",
          },
          contre_passation: { ...CONTRE_PASSATION, id: 94, numero: "CTR-94" },
          corrige: {
            ...livree("LIV-95", 9, 95),
            remplace_id: 90,
            remplace_numero: "LIV-90",
          },
          retours: [],
        }),
    ]);
    const routeur = afficher("/operations/90/modifier");
    const formulaire = await ouvrirLeFormulaire("Modifier la livraison LIV-90");

    // Le nom du site de chaque ligne vient de `/api/sites`.
    await screen.findByText("Entrepôt Sogoniko");
    expect(champ("Date de la livraison").value).toBe("2026-11-27");
    expect(screen.getByText("CMD-18350, Kiosque Coulibaly")).toBeDefined();
    expect(quantite("Article 01", ", Médine").value).toBe("12");
    expect(quantite("Article 02", ", Entrepôt Sogoniko").value).toBe("4");
    // Les lignes d'une livraison sont celles de l'original : pas de recherche d'article.
    expect(within(formulaire).queryByRole("combobox")).toBeNull();

    fireEvent.change(quantite("Article 01", ", Médine"), {
      target: { value: "10" },
    });
    ecrireLeMotif("Dix sacs remis, pas douze");
    enregistrer();

    const annonce = await screen.findByText("Modification enregistrée");
    expect(annonce.closest('[role="status"]')!.textContent).toContain(
      "LIV-90 remplacée par LIV-95.",
    );
    expect(routeur.state.location.pathname).toBe("/operations/95");
    expect(envois).toHaveLength(1);
    expect(envois[0].chemin).toBe("/api/livraisons/7/remplacement");
    expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(envois[0].corps).toEqual({
      motif: "Dix sacs remis, pas douze",
      date_reelle: "2026-11-27T09:50:00Z",
      lignes: [
        { article: 101, quantite: "10", site: 1 },
        { article: 102, quantite: "4", site: 2 },
      ],
      retours: [],
    } satisfies CorpsLivraison);
  });

  test("une ligne retirée ne part pas ; le focus passe à sa voisine", async () => {
    const envois = fauxServeur({ 90: LIVRAISON }, [
      () => json(422, { detail: "Refus d'essai." }),
    ]);
    afficher("/operations/90/modifier");
    await ouvrirLeFormulaire("Modifier la livraison LIV-90");

    fireEvent.click(
      await screen.findByRole("button", { name: "Retirer Article 01, Médine" }),
    );
    expect(actif()).toBe(quantite("Article 02", ", Entrepôt Sogoniko"));
    ecrireLeMotif();
    enregistrer();

    await screen.findByText("Refus d'essai.");
    expect(envois[0].corps.lignes).toEqual([
      { article: 102, quantite: "4", site: 2 },
    ]);
  });

  test("un refus général du serveur se dit en mots, et la saisie reste", async () => {
    const detail =
      "LIV-90 : le client « Kiosque Coulibaly » est archivé : ce remplacement rouvrirait sa commande ; désarchivez-le d'abord (H57).";
    fauxServeur({ 90: LIVRAISON }, [() => json(422, { detail })]);
    afficher("/operations/90/modifier");
    await ouvrirLeFormulaire("Modifier la livraison LIV-90");

    ecrireLeMotif();
    enregistrer();

    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toBe(`Rien n'est enregistré${detail}`);
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Enregistrer la modification" }),
      ).toHaveProperty("disabled", false),
    );
  });

  describe("avec ses retours (E-35)", () => {
    const ouvrir = async (
      reponses: (() => Response)[] = [],
      operations: Record<number, Operation> = { 90: LIVRAISON },
    ) => {
      const envois = fauxServeur(operations, reponses, {
        livraisons: AVEC_RETOURS,
      });
      const routeur = afficher("/operations/90/modifier");
      await ouvrirLeFormulaire("Modifier la livraison LIV-90");
      await screen.findByText("Entrepôt Sogoniko");
      return { envois, routeur };
    };
    const rendu = (nom: string, retour: string) =>
      quantite(nom, `, retour ${retour}`);

    test("chaque retour vivant est pré-rempli, avec sa date ; l'envoi en porte un corrigé par retour", async () => {
      const corrigee: Operation = {
        ...LIVRAISON,
        id: 95,
        numero: "LIV-95",
        remplace_id: 90,
        remplace_numero: "LIV-90",
      };
      const { envois, routeur } = await ouvrir(
        [
          () =>
            json(201, {
              original: {
                ...livree("LIV-90", 7, 90),
                remplacee_par_id: 95,
                remplacee_par_numero: "LIV-95",
              },
              contre_passation: {
                ...CONTRE_PASSATION,
                id: 94,
                numero: "CTR-94",
              },
              corrige: livree("LIV-95", 9, 95),
              retours: [],
            }),
        ],
        { 90: LIVRAISON, 95: corrigee },
      );

      expect(
        screen.getByText(/Cette livraison a 2 retours/).textContent,
      ).toContain("le serveur les remplace avec elle");
      const premier = screen.getByRole("region", { name: "Retour RET-93" });
      expect(premier.textContent).toContain(
        "Le client rend la marchandise. Motif : Sacs mouillés à l'ouverture.",
      );
      expect(champ("Date du retour RET-93").value).toBe("2026-11-28");
      expect(champ("Date du retour RET-94").value).toBe("2026-11-29");
      expect(rendu("Article 01", "RET-93").value).toBe("2");
      expect(rendu("Article 02", "RET-94").value).toBe("1");
      expect(rendu("Article 01", "RET-94").value).toBe("1,5");
      // La livraison garde ses propres lignes, avec leur site.
      expect(quantite("Article 01", ", Médine").value).toBe("12");

      fireEvent.change(rendu("Article 01", "RET-93"), {
        target: { value: "1" },
      });
      fireEvent.change(champ("Date du retour RET-94"), {
        target: { value: "2026-11-30" },
      });
      ecrireLeMotif("Un seul sac rendu");
      enregistrer();

      await screen.findByText("Modification enregistrée");
      expect(routeur.state.location.pathname).toBe("/operations/95");
      expect(envois).toHaveLength(1);
      expect(envois[0].chemin).toBe("/api/livraisons/7/remplacement");
      expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
      expect(envois[0].corps).toEqual({
        motif: "Un seul sac rendu",
        date_reelle: "2026-11-27T09:50:00Z",
        lignes: [
          { article: 101, quantite: "12", site: 1 },
          { article: 102, quantite: "4", site: 2 },
        ],
        retours: [
          {
            retour: 13,
            // La date non touchée d'un retour part telle que le serveur l'a rendue.
            date_reelle: "2026-11-28T10:00:00Z",
            lignes: [{ article: 101, quantite: "1" }],
          },
          {
            retour: 14,
            date_reelle: "2026-11-30T12:00:00+00:00",
            lignes: [
              { article: 102, quantite: "1" },
              { article: 101, quantite: "1.5" },
            ],
          },
        ],
      } satisfies CorpsLivraison);
    });

    test("la ligne refusée d'un retour corrigé se dit sous la ligne de ce retour (T925)", async () => {
      const message =
        "RET-94 corrigé : Article 02 : on ne rend pas plus que le livré.";
      await ouvrir([
        () =>
          json(422, {
            detail: message,
            // Rang 1 dans les lignes de RET-94, pas dans celles de la livraison.
            lignes: [
              { rang: 1, article: 102, site_id: 2, retour: 14, message },
            ],
          }),
      ]);

      ecrireLeMotif();
      enregistrer();

      const sousLaLigne = await screen.findByText(message);
      const refusee = rendu("Article 02", "RET-94");
      expect(sousLaLigne.id).toBe(`${refusee.id}-erreur`);
      expect(sousLaLigne.closest('[role="alert"]')).toBeNull();
      expect(refusee.getAttribute("aria-describedby")).toBe(sousLaLigne.id);
      expect(actif()).toBe(refusee);
      // Ni la ligne 1 de la livraison ni celle de l'autre retour ne sont en cause.
      for (const autre of [
        quantite("Article 01", ", Médine"),
        rendu("Article 01", "RET-93"),
        rendu("Article 01", "RET-94"),
      ]) {
        expect(autre.getAttribute("aria-invalid")).toBe("false");
      }
      const bandeau = screen.getByRole("alert");
      expect(
        within(bandeau).getByRole("link", {
          name: `Retour RET-94, ligne 1, Article 02 : ${message}`,
        }),
      ).toHaveProperty("hash", `#${refusee.id}`);
      expect(bandeau.textContent).toContain("1 point à corriger");
      expect(screen.queryByText("Rien n'est enregistré")).toBeNull();
    });

    test("une ligne de la livraison et une ligne de retour refusées ensemble : chacune sous la sienne", async () => {
      await ouvrir([
        () =>
          json(422, {
            detail: "2 lignes refusées.",
            lignes: [
              { rang: 1, article: 101, site_id: 1, message: "Refus du livré." },
              { rang: 1, article: 101, retour: 13, message: "Refus du rendu." },
            ],
          }),
      ]);

      ecrireLeMotif();
      enregistrer();

      const duLivre = await screen.findByText("Refus du livré.");
      expect(duLivre.id).toBe(
        `${quantite("Article 01", ", Médine").id}-erreur`,
      );
      expect(screen.getByText("Refus du rendu.").id).toBe(
        `${rendu("Article 01", "RET-93").id}-erreur`,
      );
      expect(actif()).toBe(quantite("Article 01", ", Médine"));
      expect(
        screen.getByText("2 points à corriger avant d'enregistrer"),
      ).toBeDefined();
    });

    test("la date vidée d'un retour : le refus du serveur, qui ne dit pas quel retour, va sous la date partie vide (T963)", async () => {
      const message = "Une date est un texte ISO 8601 avec son fuseau.";
      const { envois } = await ouvrir([
        () =>
          json(422, {
            detail: `« date_reelle » : ${message}`,
            champs: { date_reelle: message },
          }),
      ]);

      fireEvent.change(champ("Date du retour RET-94"), {
        target: { value: "" },
      });
      ecrireLeMotif();
      enregistrer();

      attendreSousLeChamp(
        await screen.findByText(message),
        "date-retour-14",
        "Date du retour RET-94",
      );
      expect(actif()).toBe(champ("Date du retour RET-94"));
      expect(champ("Date de la livraison").getAttribute("aria-invalid")).toBe(
        null,
      );
      expect(champ("Date du retour RET-93").getAttribute("aria-invalid")).toBe(
        null,
      );
      expect(
        (envois[0].corps as CorpsLivraison).retours.map(
          (retour) => retour.date_reelle,
        ),
      ).toEqual(["2026-11-28T10:00:00Z", ""]);
    });

    test("une date refusée sans qu'aucune soit partie vide : le bandeau dit que ce peut être celle d'un retour", async () => {
      const message = "Ce champ est obligatoire.";
      await ouvrir([
        () =>
          json(422, {
            detail: `« date_reelle » : ${message}`,
            champs: { date_reelle: message },
          }),
      ]);

      ecrireLeMotif();
      enregistrer();

      attendreSousLeChamp(
        await screen.findByText(message),
        "date-reelle",
        "Date de la livraison ou d'un de ses retours",
      );
      expect(actif()).toBe(champ("Date de la livraison"));
    });

    test("une ligne de retour retirée ne part pas ; le focus passe à sa voisine du même retour", async () => {
      const { envois } = await ouvrir([
        () => json(422, { detail: "Refus d'essai." }),
      ]);

      fireEvent.click(
        screen.getByRole("button", {
          name: "Retirer Article 02, retour RET-94",
        }),
      );
      expect(actif()).toBe(rendu("Article 01", "RET-94"));
      ecrireLeMotif();
      enregistrer();

      await screen.findByText("Refus d'essai.");
      expect((envois[0].corps as CorpsLivraison).retours[1].lignes).toEqual([
        { article: 101, quantite: "1.5" },
      ]);
    });
  });

  test("refus 422 d'une ligne : sous la ligne, avec son site dans le bandeau", async () => {
    const message = "Article 02 : il reste 3 à livrer sur cette ligne.";
    fauxServeur({ 90: LIVRAISON }, [
      () =>
        json(422, {
          detail: message,
          lignes: [{ rang: 2, article: 102, site_id: 2, message }],
        }),
    ]);
    afficher("/operations/90/modifier");
    await ouvrirLeFormulaire("Modifier la livraison LIV-90");

    ecrireLeMotif();
    enregistrer();

    const sousLaLigne = await screen.findByText(message);
    const refusee = quantite("Article 02", ", Entrepôt Sogoniko");
    expect(sousLaLigne.id).toBe(`${refusee.id}-erreur`);
    expect(refusee.getAttribute("aria-describedby")).toBe(sousLaLigne.id);
    expect(actif()).toBe(refusee);
    expect(
      within(screen.getByRole("alert")).getByRole("link", {
        name: `Ligne 2, Article 02, Entrepôt Sogoniko : ${message}`,
      }),
    ).toBeDefined();
  });
});

describe("modifier un retour (E-35)", () => {
  const rendu = (numero: string, id: number, operation: number): Retour => ({
    ...RET_93,
    id,
    numero,
    operation_id: operation,
  });
  const ouvrir = async (
    reponses: (() => Response)[] = [],
    superutilisateur = true,
  ) => {
    const corrige: Operation = {
      ...RETOUR,
      id: 97,
      numero: "RET-97",
      document_id: 17,
      remplace_id: 93,
      remplace_numero: "RET-93",
    };
    const envois = fauxServeur({ 93: RETOUR, 97: corrige }, reponses, {
      livraisons: AVEC_RETOURS,
    });
    const routeur = afficher("/operations/93/modifier", superutilisateur);
    await ouvrirLeFormulaire("Modifier le retour RET-93");
    return { envois, routeur };
  };
  const remplace = () =>
    json(201, {
      original: {
        ...rendu("RET-93", 13, 93),
        remplacee_par_id: 97,
        remplacee_par_numero: "RET-97",
      },
      contre_passation: { ...CONTRE_PASSATION, id: 96, numero: "CTR-96" },
      corrige: {
        ...rendu("RET-97", 17, 97),
        remplace_id: 93,
        remplace_numero: "RET-93",
      },
    });

  test("il est pré-rempli depuis les retours de sa livraison ; un seul envoi, annoncé avec les deux numéros", async () => {
    const { envois, routeur } = await ouvrir([remplace]);

    expect(champ("Date du retour").value).toBe("2026-11-28");
    expect(champ("Le client rend la marchandise").checked).toBe(true);
    expect(champ("Motif du retour").value).toBe("Sacs mouillés à l'ouverture");
    expect(quantite("Article 01").value).toBe("2");
    expect(
      screen.getByText("CMD-18350, Kiosque Coulibaly, livraison LIV-90"),
    ).toBeDefined();
    // Les lignes d'un retour sont celles de l'original : pas de recherche d'article.
    expect(screen.queryByRole("combobox")).toBeNull();

    fireEvent.change(quantite("Article 01"), { target: { value: "1" } });
    fireEvent.click(champ("Erreur de saisie de la livraison"));
    ecrireLeMotif("Un seul sac rendu, par erreur de saisie");
    enregistrer();

    const annonce = await screen.findByText("Modification enregistrée");
    // « Retour » est masculin : l'annonce s'accorde.
    expect(annonce.closest('[role="status"]')!.textContent).toBe(
      "Modification enregistréeRET-93 remplacé par RET-97.",
    );
    expect(routeur.state.location.pathname).toBe("/operations/97");
    expect(envois).toHaveLength(1);
    // La route prend l'id du retour (`document_id`), pas celui de l'opération.
    expect(envois[0].chemin).toBe("/api/retours/13/remplacement");
    expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(envois[0].corps).toEqual({
      motif: "Un seul sac rendu, par erreur de saisie",
      motif_du_corrige: "Sacs mouillés à l'ouverture",
      date_reelle: "2026-11-28T10:00:00Z",
      cause: "erreur_saisie",
      lignes: [{ article: 101, quantite: "1" }],
    } satisfies CorpsRetour);
  });

  test("refus 422 : la cause et le motif refusés se disent sous leur champ ; le renvoi part sous une clé neuve", async () => {
    const { envois } = await ouvrir([
      () =>
        json(422, {
          detail: "« motif » : Ce champ ne peut pas être vide.",
          champs: {
            motif: "Ce champ ne peut pas être vide.",
            cause: "Valeurs permises : 'client' ou 'erreur_saisie'.",
          },
        }),
      remplace,
    ]);

    enregistrer();

    attendreSousLeChamp(
      await screen.findByText("Ce champ ne peut pas être vide."),
      "motif-modification",
      "Motif de la modification",
    );
    const sousLaCause = screen.getByText(
      "Valeurs permises : 'client' ou 'erreur_saisie'.",
    );
    expect(sousLaCause.id).toBe("cause-erreur");
    expect(sousLaCause.closest('[role="alert"]')).toBeNull();
    expect(
      screen
        .getByRole("group", { name: "Cause" })
        .getAttribute("aria-describedby"),
    ).toBe("cause-erreur");
    // Le premier point, dans l'ordre de l'écran : la cause.
    expect(actif()).toBe(champ("Le client rend la marchandise"));
    ecrireLeMotif();
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(envois).toHaveLength(2);
    expect(envois[1].cle).not.toBe(envois[0].cle);
  });

  test("refus 422 d'une ligne : sous la ligne du retour", async () => {
    const message = "Article 01 : on ne rend pas plus que le livré.";
    await ouvrir([
      () =>
        json(422, {
          detail: message,
          lignes: [{ rang: 1, article: 101, site_id: 1, message }],
        }),
    ]);

    ecrireLeMotif();
    enregistrer();

    const sousLaLigne = await screen.findByText(message);
    expect(sousLaLigne.id).toBe(`${quantite("Article 01").id}-erreur`);
    expect(actif()).toBe(quantite("Article 01"));
    expect(
      within(screen.getByRole("alert")).getByRole("link", {
        name: `Ligne 1, Article 01 : ${message}`,
      }),
    ).toBeDefined();
  });

  test("403 : le refus du serveur se dit en mots", async () => {
    const { envois } = await ouvrir(
      [
        () =>
          json(403, {
            detail: "Ce geste est réservé au superutilisateur.",
            droit: "superutilisateur",
          }),
      ],
      false,
    );

    ecrireLeMotif();
    enregistrer();

    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toBe(
      "Rien n'est enregistréCe geste est réservé au superutilisateur.",
    );
    expect(envois).toHaveLength(1);
  });

  test("un retour que sa commande ne rend pas n'a pas de saisie : l'écran le dit", async () => {
    fauxServeur({ 93: RETOUR }, [], { livraisons: LIVRAISONS });
    afficher("/operations/93/modifier");

    await screen.findByText("Le retour n'a pas pu être lu.");
    expect(screen.queryByRole("form")).toBeNull();
  });
});

describe("modifier une annulation du non-livré (E-35)", () => {
  const annulee = (numero: string, id: number, operation: number) => ({
    ...ANNULEE,
    id,
    numero,
    operation_id: operation,
  });
  const ouvrir = async (reponses: (() => Response)[] = []) => {
    const corrige: Operation = {
      ...ANNULATION,
      id: 66,
      numero: "ANN-66",
      document_id: 6,
      remplace_id: 60,
      remplace_numero: "ANN-60",
    };
    const envois = fauxServeur({ 60: ANNULATION, 66: corrige }, reponses);
    const routeur = afficher("/operations/60/modifier");
    await ouvrirLeFormulaire("Modifier l'annulation ANN-60");
    await screen.findByText("Entrepôt Sogoniko");
    return { envois, routeur };
  };
  const remplacee = () =>
    json(201, {
      original: {
        ...annulee("ANN-60", 5, 60),
        remplacee_par_id: 66,
        remplacee_par_numero: "ANN-66",
      },
      contre_passation: {
        ...CONTRE_PASSATION,
        id: 65,
        numero: "CTR-65",
        lignes: [],
      },
      corrige: {
        ...annulee("ANN-66", 6, 66),
        remplace_id: 60,
        remplace_numero: "ANN-60",
      },
    });

  test("elle est pré-remplie depuis les annulations de sa commande ; un seul envoi, annoncé avec les deux numéros", async () => {
    const { envois, routeur } = await ouvrir([remplacee]);

    expect(champ("Date de l'annulation").value).toBe("2026-11-27");
    expect(champ("Rupture de stock").checked).toBe(true);
    expect(champ("Motif de l'annulation").value).toBe(
      "Plus de stock avant la saison",
    );
    // Le nom et l'unité viennent de la commande : l'opération n'a pas de mouvement.
    expect(quantite("Article 01", ", Médine").value).toBe("3");
    expect(quantite("Article 02", ", Entrepôt Sogoniko").value).toBe("6");

    fireEvent.change(quantite("Article 02", ", Entrepôt Sogoniko"), {
      target: { value: "4,5" },
    });
    fireEvent.click(champ("Demande du client"));
    ecrireLeMotif("Le client n'en voulait plus que quatre et demi");
    enregistrer();

    const annonce = await screen.findByText("Modification enregistrée");
    expect(annonce.closest('[role="status"]')!.textContent).toBe(
      "Modification enregistréeANN-60 remplacée par ANN-66.",
    );
    expect(routeur.state.location.pathname).toBe("/operations/66");
    expect(envois).toHaveLength(1);
    expect(envois[0].chemin).toBe("/api/annulations/5/remplacement");
    expect(envois[0].cle).toMatch(/^[0-9a-f-]{36}$/);
    expect(envois[0].corps).toEqual({
      motif: "Le client n'en voulait plus que quatre et demi",
      motif_du_corrige: "Plus de stock avant la saison",
      date_reelle: "2026-11-27T09:50:00Z",
      cause: "client",
      lignes: [
        { article: 101, quantite: "3", site: 1 },
        { article: 102, quantite: "4.5", site: 2 },
      ],
    } satisfies CorpsAnnulation);
  });

  test("refus 422 d'une ligne : sous la ligne et son site", async () => {
    const message = "Article 02 : il ne reste que 5 à livrer sur cette ligne.";
    await ouvrir([
      () =>
        json(422, {
          detail: message,
          lignes: [{ rang: 2, article: 102, site_id: 2, message }],
        }),
    ]);

    ecrireLeMotif();
    enregistrer();

    const sousLaLigne = await screen.findByText(message);
    const refusee = quantite("Article 02", ", Entrepôt Sogoniko");
    expect(sousLaLigne.id).toBe(`${refusee.id}-erreur`);
    expect(actif()).toBe(refusee);
    expect(
      within(screen.getByRole("alert")).getByRole("link", {
        name: `Ligne 2, Article 02, Entrepôt Sogoniko : ${message}`,
      }),
    ).toBeDefined();
  });

  test("409 : la clé déjà prise se dit en mots, et le renvoi part sous une clé neuve", async () => {
    const { envois } = await ouvrir([
      () =>
        json(409, {
          detail:
            "Cette clé d'idempotence a déjà servi à un autre utilisateur.",
        }),
      remplacee,
    ]);

    ecrireLeMotif();
    enregistrer();

    const alerte = await screen.findByRole("alert");
    expect(alerte.textContent).toBe(
      "Rien n'est enregistréCette clé d'idempotence a déjà servi à un autre utilisateur. Rien n'est enregistré à votre nom : vous pouvez renvoyer la saisie.",
    );
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(envois).toHaveLength(2);
    expect(envois[1].cle).not.toBe(envois[0].cle);
  });
});

describe("la fiche d'une commande mène à ses annulations (E-35)", () => {
  test("le superutilisateur y trouve chaque annulation, avec le lien de sa fiche", async () => {
    fauxServeur({}, [], {
      annulations: [
        { ...ANNULEE, remplacee_par_id: 66, remplacee_par_numero: "ANN-66" },
        {
          ...ANNULEE,
          id: 6,
          numero: "ANN-66",
          operation_id: 66,
          cause: "client",
          remplace_id: 60,
          remplace_numero: "ANN-60",
        },
      ],
    });
    afficher("/commandes/18350");

    const carte = await screen.findByRole("region", {
      name: "Annulations du non-livré",
    });
    const liens = within(carte).getAllByRole("link");
    expect(liens.map((lien) => lien.getAttribute("href"))).toEqual([
      "/operations/60",
      "/operations/66",
    ]);
    const [remplacee, vivante] = within(carte).getAllByRole("listitem");
    expect(remplacee.textContent).toBe(
      "ANN-6027/11/2026 09 h 50, Rupture de stockremplacée par ANN-66",
    );
    expect(vivante.textContent).toBe(
      "ANN-6627/11/2026 09 h 50, Demande du client",
    );
    expect(carte.querySelector("svg")).toBeNull();
  });

  test("sans superutilisateur, la liste n'est ni lue ni montrée", async () => {
    const demandees: string[] = [];
    fauxServeur({});
    const faux = globalThis.fetch;
    vi.stubGlobal("fetch", (requete: Request) => {
      demandees.push(new URL(requete.url).pathname);
      return faux(requete);
    });
    afficher("/commandes/18350", false);

    await screen.findByRole("heading", {
      level: 1,
      name: "Commande CMD-18350",
    });
    await screen.findByText("Articles commandés");
    expect(screen.queryByText("Annulations du non-livré")).toBeNull();
    expect(demandees).toContain("/api/commandes/18350");
    expect(demandees).not.toContain("/api/commandes/18350/annulations");
  });

  test("une commande sans annulation n'a pas la carte", async () => {
    const demandees: string[] = [];
    fauxServeur({}, [], { annulations: [] });
    const faux = globalThis.fetch;
    vi.stubGlobal("fetch", (requete: Request) => {
      demandees.push(new URL(requete.url).pathname);
      return faux(requete);
    });
    afficher("/commandes/18350");

    await screen.findByText("Articles commandés");
    await waitFor(() =>
      expect(demandees).toContain("/api/commandes/18350/annulations"),
    );
    expect(screen.queryByText("Annulations du non-livré")).toBeNull();
  });
});

describe("E-36 : stock négatif après un remplacement (ADR 0027, T1062)", () => {
  test("le corrigé d'une entrée laisse un stock négatif : la fiche du corrigé le dit sous l'annonce", async () => {
    const operations: Record<number, Operation> = { 42: ENTREE };
    const envois = fauxServeur(operations, [
      () => {
        operations[57] = ENTREE_CORRIGEE;
        return json(201, {
          original: ENTREE_REMPLACEE,
          contre_passation: CONTRE_PASSATION,
          corrige: {
            ...ENTREE_CORRIGEE,
            lignes: [
              { ...mouvement(101, "10.000"), stock_negatif: "-2.000" },
              mouvement(102, "3.500"),
            ],
          },
        });
      },
    ]);
    const routeur = afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");

    fireEvent.change(quantite("Article 01"), { target: { value: "10" } });
    ecrireLeMotif();
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(routeur.state.location.pathname).toBe("/operations/57");
    expect(envois).toHaveLength(1);
    const alerte = screen.getByRole("alert");
    expect(alerte.textContent).toBe(
      "Stock négatif" +
        "Article 01 : le stock écrit est de −2 sacs au magasin Médine." +
        "C'est enregistré. Si la marchandise est là, son entrée reste à saisir ; sinon, vérifiez l'article et le site.",
    );
    expect(alerte.querySelector("svg")).toBeNull();
  });

  test("une livraison remplacée avec un retour : le même stock, dit sur les deux corrigés, ne se lit qu'une fois", async () => {
    const corrigee: Operation = {
      ...LIVRAISON,
      id: 95,
      numero: "LIV-95",
      remplace_id: 90,
      remplace_numero: "LIV-90",
    };
    const livree = (numero: string, id: number, operation: number) => ({
      id,
      numero,
      commande_id: 18350,
      commande_numero: "CMD-18350",
      operation_id: operation,
      site_id: 1,
      site_code: "MED",
      site_nom: "Médine",
      date_reelle: "2026-11-27T09:50:00Z",
      lignes: [],
    });
    // Ni la livraison ni le retour corrigés ne nomment l'article : la
    // contre-passation le nomme.
    const constat = {
      article_id: 101,
      site_id: 1,
      site_code: "MED",
      stock_negatif: "-5.000",
    };
    fauxServeur(
      { 90: LIVRAISON, 95: corrigee },
      [
        () =>
          json(201, {
            original: livree("LIV-90", 7, 90),
            contre_passation: {
              ...CONTRE_PASSATION,
              id: 94,
              numero: "CTR-94",
              lignes: [mouvement(101, "12.000"), mouvement(102, "4.000")],
            },
            corrige: {
              ...livree("LIV-95", 9, 95),
              lignes: [{ ...constat, quantite: "30.000" }],
            },
            retours: [
              {
                original: RET_93,
                contre_passation: {
                  ...CONTRE_PASSATION,
                  id: 96,
                  numero: "CTR-96",
                  lignes: [mouvement(101, "-2.000")],
                },
                corrige: {
                  ...RET_93,
                  id: 15,
                  numero: "RET-97",
                  operation_id: 97,
                  lignes: [{ ...constat, quantite: "2.000" }],
                },
              },
            ],
          }),
      ],
      { livraisons: [LIVRAISONS[0], { ...LIVRAISONS[1], retours: [RET_93] }] },
    );
    const routeur = afficher("/operations/90/modifier");
    await ouvrirLeFormulaire("Modifier la livraison LIV-90");
    await screen.findByText("Entrepôt Sogoniko");

    fireEvent.change(quantite("Article 01", ", Médine"), {
      target: { value: "30" },
    });
    ecrireLeMotif("Trente sacs remis, pas douze");
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(routeur.state.location.pathname).toBe("/operations/95");
    const alerte = screen.getByRole("alert");
    expect(within(alerte).queryAllByRole("listitem")).toHaveLength(0);
    expect(alerte.textContent).toContain(
      "Article 01 : le stock écrit est de −5 sacs au magasin Médine.",
    );
  });

  test("sans stock négatif dans la réponse, la fiche du corrigé n'avertit pas", async () => {
    const operations: Record<number, Operation> = { 42: ENTREE };
    fauxServeur(operations, [
      () => {
        operations[57] = ENTREE_CORRIGEE;
        return fait();
      },
    ]);
    afficher("/operations/42/modifier");
    await ouvrirLeFormulaire("Modifier l'entrée ENT-42");
    ecrireLeMotif();
    enregistrer();

    await screen.findByText("Modification enregistrée");
    expect(screen.queryByText("Stock négatif")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
