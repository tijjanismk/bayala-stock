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

type Operation = components["schemas"]["OperationSortie"];
type Livraison = components["schemas"]["LivraisonDetail"];
type CorpsEntree = components["schemas"]["RemplacementEntreeSaisie"];
type CorpsCorrection = components["schemas"]["RemplacementCorrectionSaisie"];
type CorpsLivraison = components["schemas"]["RemplacementLivraisonSaisie"];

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
  },
];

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
 * pour la suite d'un remplacement) ; `reponses` sert les POST, dans l'ordre.
 */
function fauxServeur(
  operations: Record<number, Operation>,
  reponses: (() => Response | Promise<Response>)[] = [],
) {
  const envois: Envoi[] = [];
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
          return json(200, {
            total: LIVRAISONS.length,
            elements: LIVRAISONS,
          });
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
      "un retour, que l'écran ne sait pas remplacer",
      {
        ...LIVRAISON,
        numero: "RET-90",
        nature: "retour",
      },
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

  test("une livraison qui a des retours : le refus du serveur se dit en mots", async () => {
    const detail =
      "LIV-90 a déjà des retours (RET-93) : une livraison ne se remplace pas sans ses retours ; remplacez-les ensemble, avec les quantités rendues (ADR 0020).";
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
