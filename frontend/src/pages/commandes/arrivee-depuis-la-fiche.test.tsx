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
import { routes } from "@/App";
import { ContexteSession, type SessionOuverte } from "@/coque/moi";
import type { Commande } from "@/pages/commandes/commandes";

// E-42 : les paramètres d'arrivée des écrans qu'ouvre la fiche d'un client.
// `?client=<id>` choisit le client d'une nouvelle commande ; `?annuler=oui`
// ouvre la fenêtre d'annulation du non-livré, pour qui en a le droit.

const MAGASIN = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin" as const,
  archive: false,
  ecriture: true,
};
const CLIENT = {
  id: 7,
  code: "CLI-00007",
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: false,
};
const COMMANDE: Commande = {
  id: 42,
  numero: "CMD-42",
  client_id: CLIENT.id,
  client_nom: CLIENT.nom,
  magasin_id: MAGASIN.id,
  magasin_code: MAGASIN.code,
  magasin_nom: MAGASIN.nom,
  date_reelle: "2026-11-27T10:00:00Z",
  date_saisie: "2026-11-27T10:00:00Z",
  figee_le: null,
  soldee_le: null,
  reference: null,
  lignes: [
    {
      id: 1101,
      site_id: MAGASIN.id,
      site_code: MAGASIN.code,
      site_nom: MAGASIN.nom,
      article_id: 101,
      article_code: "RIZ-050",
      article_nom: "Riz brisé 50 kg",
      unite: "sac",
      quantite: "20.000",
      livre: "0.000",
      annule: "0.000",
      repris: "0.000",
      reste: "20.000",
    },
  ],
};

const GESTIONNAIRE = ["commandes.livrer", "commandes.saisir_commande"];
const CHEF = [...GESTIONNAIRE, "commandes.annuler_non_livre"];

function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

/** Faux serveur en lecture seule : un envoi est compté, puis refusé. */
function fauxServeur() {
  const lus: string[] = [];
  const envois: string[] = [];
  const faux = vi.fn(async (requete: Request) => {
    const url = new URL(requete.url);
    const chemin = url.pathname;
    if (requete.method !== "GET") {
      envois.push(`${requete.method} ${chemin}`);
      throw new Error(`Envoi inattendu : ${chemin}`);
    }
    lus.push(chemin);
    if (chemin === "/api/sites") return json(200, [MAGASIN]);
    if (chemin === `/api/clients/${CLIENT.id}`) return json(200, CLIENT);
    if (chemin === "/api/commandes/42") return json(200, COMMANDE);
    if (chemin === "/api/magasins/1/emplacements") return json(200, []);
    return json(404, { detail: "Introuvable." });
  });
  vi.stubGlobal("fetch", faux);
  return { lus, envois };
}

/** Affiche l'adresse ; `droits` absent : pas de session (tests des écrans, T265). */
function afficher(adresse: string, droits?: string[]) {
  const requetes = new QueryClient({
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
          administration: false,
        },
        site: MAGASIN,
        deconnecter: async () => null,
      }
    : null;
  render(
    <QueryClientProvider client={requetes}>
      <ContexteSession.Provider value={session}>
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
    </QueryClientProvider>,
  );
  return routeur;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Nouvelle commande, ?client=", () => {
  test("arrive avec le client de l'adresse choisi, le focus sur l'article", async () => {
    const serveur = fauxServeur();
    afficher(`/commandes/nouvelle?client=${CLIENT.id}`, GESTIONNAIRE);

    const changer = await screen.findByRole("button", {
      name: "Changer de client",
    });
    const pastille = changer.parentElement!;
    expect(within(pastille).getByText(CLIENT.nom)).toBeDefined();
    expect(serveur.lus).toContain(`/api/clients/${CLIENT.id}`);
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole("combobox", { name: "Ajouter un article" }),
      ),
    );
  });

  test("un client illisible laisse le champ vide, sans rien envoyer", async () => {
    const serveur = fauxServeur();
    afficher("/commandes/nouvelle?client=99", GESTIONNAIRE);

    await waitFor(() => expect(serveur.lus).toContain("/api/clients/99"));
    await screen.findByRole("combobox", { name: "Ajouter un article" });
    expect(
      screen.queryByRole("button", { name: "Changer de client" }),
    ).toBeNull();
  });

  test("sans le paramètre, aucun client n'est lu ni choisi", async () => {
    const serveur = fauxServeur();
    afficher("/commandes/nouvelle", GESTIONNAIRE);

    await screen.findByRole("combobox", { name: "Ajouter un article" });
    expect(serveur.lus.some((lu) => lu.startsWith("/api/clients/"))).toBe(
      false,
    );
    expect(
      screen.queryByRole("button", { name: "Changer de client" }),
    ).toBeNull();
  });
});

describe("Livrer une commande, ?annuler=oui", () => {
  test("ouvre la fenêtre d'annulation pour le chef, sans rien envoyer", async () => {
    const serveur = fauxServeur();
    afficher("/commandes/42/livraison?annuler=oui", CHEF);

    const fenetre = await screen.findByRole("dialog", {
      name: "Annuler le non-livré",
    });
    expect(serveur.envois).toEqual([]);

    // Fermée par Échap, elle rend le focus au bouton qui l'ouvre.
    fireEvent.keyDown(fenetre, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() =>
      expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Annuler le non-livré…" }),
      ),
    );
    expect(serveur.envois).toEqual([]);
  });

  test("sans le droit d'annuler, la fenêtre ne s'ouvre pas", async () => {
    fauxServeur();
    afficher("/commandes/42/livraison?annuler=oui", GESTIONNAIRE);

    await screen.findByRole("button", { name: "Enregistrer la livraison" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("sans le paramètre, le chef arrive sans fenêtre ouverte", async () => {
    fauxServeur();
    afficher("/commandes/42/livraison", CHEF);

    await screen.findByRole("button", { name: "Annuler le non-livré…" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
