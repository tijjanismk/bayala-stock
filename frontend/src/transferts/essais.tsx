import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";
import { routes } from "@/App";
import type { TransfertDetail, TransfertResume } from "@/transferts/donnees";

// Réseau simulé des tests des transferts (CONTEXT.md, Tests) : ce que le
// serveur rend vraiment (stock/api.py, config/erreurs.py), rien de plus.

export const MEDINE = {
  id: 1,
  code: "MED",
  nom: "Médine",
  nature: "magasin",
  archive: false,
  ecriture: true,
};
export const DEPOT = {
  id: 2,
  code: "MED-D1",
  nom: "Médine 1",
  nature: "depot",
  archive: false,
  ecriture: true,
};
export const SOGONIKO = {
  id: 3,
  code: "SOG",
  nom: "Sogoniko",
  nature: "magasin",
  archive: false,
  ecriture: false,
};

/** Site ouvert que l'utilisateur ne lit pas : une destination seulement (T73). */
export const BADALABOUGOU = {
  id: 4,
  code: "BAD",
  nom: "Badalabougou",
  nature: "magasin",
  archive: false,
  ecriture: false,
};

export const ARTICLES = Array.from({ length: 3 }, (_, rang) => ({
  id: 101 + rang,
  code: `ART-0${rang + 1}`,
  nom: `Article 0${rang + 1}`,
  unite: "sac",
  archive: false,
}));

export function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

export function resume(
  id: number,
  origine = DEPOT,
  destination = MEDINE,
): TransfertResume {
  return {
    id,
    numero: `ENV-${id}`,
    origine_id: origine.id,
    origine_code: origine.code,
    origine_nom: origine.nom,
    destination_id: destination.id,
    destination_code: destination.code,
    destination_nom: destination.nom,
    auteur: "ibrahim",
    date_reelle: "2026-11-27T08:15:00Z",
    date_saisie: "2026-11-27T08:15:00Z",
    etat: "en_cours",
    reception_id: null,
    reception_numero: null,
    retour_expediteur: null,
    articles: 2,
  };
}

/** Un envoi de `DEPOT` vers `MEDINE` : 60 de l'article 1, 1 284,5 du 2. */
export function detail(
  id = 90,
  origine = DEPOT,
  destination = MEDINE,
): TransfertDetail {
  return {
    ...resume(id, origine, destination),
    lignes: [
      { ...ligne(ARTICLES[0]), envoye: "60.000" },
      { ...ligne(ARTICLES[1]), envoye: "1284.500" },
    ],
    reception: null,
  };
}

function ligne(article: (typeof ARTICLES)[number]) {
  return {
    article_id: article.id,
    code: article.code,
    nom: article.nom,
    unite: article.unite,
    recu: null,
    ecart: null,
  };
}

/** Le même envoi, reçu : la réponse 201 de la réception. */
export function recu(envoi: TransfertDetail, site = envoi.destination_id) {
  return {
    ...envoi,
    etat: "recu" as const,
    reception_id: 7,
    retour_expediteur: site === envoi.origine_id,
    reception: {
      id: 300,
      site_id: site,
      site_code: "",
      site_nom: "",
      auteur: "awa",
      date_reelle: "2026-11-27T10:00:00Z",
      date_saisie: "2026-11-27T10:00:00Z",
      motif: "",
    },
  };
}

export type Requete = {
  methode: string;
  chemin: string;
  query: URLSearchParams;
  cle: string | null;
  corps: Record<string, unknown> | null;
};

type Repondre = (requete: Requete) => Response | Promise<Response>;

/**
 * Faux serveur : sites, destinations et recherche d'articles servis d'office ; le reste par
 * `routes`, clé « MÉTHODE /chemin ». Chaque requête est retenue.
 */
export function fauxServeur(
  routes: Record<string, Repondre | Repondre[]>,
  sites: unknown[] = [MEDINE, DEPOT, SOGONIKO],
  destinations: unknown[] = [MEDINE, DEPOT, SOGONIKO, BADALABOUGOU].map(
    ({ id, code, nom, nature }) => ({ id, code, nom, nature }),
  ),
) {
  const requetes: Requete[] = [];
  const faux = vi.fn(async (brute: Request) => {
    const url = new URL(brute.url);
    const texte = brute.method === "GET" ? "" : await brute.text();
    const requete: Requete = {
      methode: brute.method,
      chemin: url.pathname,
      query: url.searchParams,
      cle: brute.headers.get("Idempotency-Key"),
      corps: texte ? (JSON.parse(texte) as Record<string, unknown>) : null,
    };
    requetes.push(requete);
    if (url.pathname === "/api/sites") return json(200, sites);
    if (url.pathname === "/api/articles") {
      const cherche = (url.searchParams.get("recherche") ?? "").toLowerCase();
      const elements = ARTICLES.filter((article) =>
        `${article.code} ${article.nom}`.toLowerCase().includes(cherche),
      );
      return json(200, { elements, total: elements.length });
    }
    const route = routes[`${brute.method} ${url.pathname}`];
    if (!route && url.pathname === "/api/transferts/destinations") {
      // Tous les sites ouverts, lus ou non, l'origine comprise (ADR 0014).
      return json(200, destinations);
    }
    const repondre = Array.isArray(route) ? route.shift() : route;
    if (!repondre) {
      throw new Error(`Requête inattendue : ${brute.method} ${url.pathname}`);
    }
    return repondre(requete);
  });
  vi.stubGlobal("fetch", faux);
  return requetes;
}

export function afficher(chemin: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={routeur} />
    </QueryClientProvider>,
  );
  return routeur;
}

export const UUID =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
