import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";
import { routes } from "@/App";
import { ContexteSession, type Moi } from "@/coque/moi";
import type { DeplacementDetail } from "@/deplacements/donnees";

// Réseau simulé des tests des déplacements (CONTEXT.md, Tests) : ce que le
// serveur rend vraiment (stock/api_deplacements.py, config/erreurs.py).

export const MEDINE = {
  id: 1,
  code: "MAG-001",
  nom: "Médine",
  nature: "magasin",
  archive: false,
  ecriture: true,
};
export const ENTREPOT = {
  id: 2,
  code: "DEP-001",
  nom: "Médine 1",
  nature: "depot",
  archive: false,
  ecriture: true,
};
export const SOGONIKO = {
  id: 3,
  code: "MAG-002",
  nom: "Sogoniko",
  nature: "magasin",
  archive: false,
  ecriture: false,
};
/** Site ouvert que l'utilisateur ne lit pas : une destination seulement (ADR 0014). */
export const BADALABOUGOU = {
  id: 4,
  code: "MAG-003",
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

export const DROIT_PREPARER = "stock.envoyer_transfert";
export const DROIT_VALIDER = "stock.valider_deplacement";

export function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Lieu = { id: number; code: string; nom: string };

/** Un brouillon de `ENTREPOT` vers `MEDINE` : 60 de l'article 1, 1 284,5 du 2. */
export function brouillon(
  id = 7,
  origine: Lieu = ENTREPOT,
  destination: Lieu = MEDINE,
): DeplacementDetail {
  return {
    id,
    numero: `DPL-${id}`,
    etat: "brouillon",
    origine_id: origine.id,
    origine_code: origine.code,
    origine_nom: origine.nom,
    destination_id: destination.id,
    destination_code: destination.code,
    destination_nom: destination.nom,
    auteur: "ibrahim",
    validateur: null,
    motif_rejet: "",
    cree_le: "2026-12-02T08:15:00Z",
    modifie_le: "2026-12-02T08:15:00Z",
    decide_le: null,
    date_reelle: null,
    envoi_id: null,
    envoi_numero: null,
    reception_id: null,
    reception_numero: null,
    articles: 2,
    lignes: [
      {
        article_id: 101,
        code: "ART-01",
        nom: "Article 01",
        unite: "sac",
        quantite: "60.000",
      },
      {
        article_id: 102,
        code: "ART-02",
        nom: "Article 02",
        unite: "sac",
        quantite: "1284.500",
      },
    ],
  };
}

/** Le même, validé : la réponse 201 de la validation. */
export function valide(deplacement = brouillon()): DeplacementDetail {
  return {
    ...deplacement,
    etat: "valide",
    validateur: "moussa",
    decide_le: "2026-12-02T10:00:00Z",
    date_reelle: "2026-12-02T10:00:00Z",
    envoi_id: 88,
    envoi_numero: "ENV-88",
    reception_id: 89,
    reception_numero: "REC-89",
  };
}

/** Le même, rejeté : la réponse 200 du rejet. */
export function rejete(
  motif: string,
  deplacement = brouillon(),
): DeplacementDetail {
  return {
    ...deplacement,
    etat: "rejete",
    validateur: "moussa",
    decide_le: "2026-12-02T10:00:00Z",
    motif_rejet: motif,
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
 * Faux serveur : sites, destinations et recherche d'articles servis d'office ;
 * le reste par `routes`, clé « MÉTHODE /chemin » (une liste sert ses réponses
 * dans l'ordre). Chaque requête est retenue.
 */
export function fauxServeur(
  routes: Record<string, Repondre | Repondre[]>,
  sites: unknown[] = [MEDINE, ENTREPOT, SOGONIKO],
  destinations: unknown[] = [MEDINE, ENTREPOT, SOGONIKO, BADALABOUGOU].map(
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
    const route = routes[`${brute.method} ${url.pathname}`];
    if (!route) {
      if (url.pathname === "/api/sites") return json(200, sites);
      if (url.pathname === "/api/transferts/destinations") {
        return json(200, destinations);
      }
      if (url.pathname === "/api/articles") {
        const cherche = (url.searchParams.get("recherche") ?? "").toLowerCase();
        const elements = ARTICLES.filter((article) =>
          `${article.code} ${article.nom}`.toLowerCase().includes(cherche),
        );
        return json(200, { elements, total: elements.length });
      }
      if (url.pathname === "/api/sante") return json(200, { etat: "ok" });
    }
    const repondre = Array.isArray(route)
      ? route.length > 1
        ? route.shift()
        : route[0]
      : route;
    if (!repondre) {
      throw new Error(`Requête inattendue : ${brute.method} ${url.pathname}`);
    }
    return repondre(requete);
  });
  vi.stubGlobal("fetch", faux);
  return {
    requetes,
    /** Les requêtes reçues pour « MÉTHODE /chemin ». */
    pour: (cle: string) =>
      requetes.filter((r) => `${r.methode} ${r.chemin}` === cle),
  };
}

/** Une session ouverte avec ces droits : ce que la garde lit de `/api/moi`. */
export function moiAvec(...droits: string[]): Moi {
  return {
    identifiant: "moussa",
    nom: "Moussa Keïta",
    droits: [...droits].sort(),
    sites: [MEDINE, ENTREPOT, SOGONIKO] as Moi["sites"],
    superutilisateur: false,
    administration: false,
  };
}

/** L'écran à cette adresse, dans la coque, avec la session de `moi`. */
export function afficher(
  chemin: string,
  moi: Moi = moiAvec(DROIT_PREPARER, DROIT_VALIDER),
) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] });
  render(
    <QueryClientProvider client={client}>
      <ContexteSession.Provider
        value={{
          moi,
          site: moi.sites[0] ?? null,
          deconnecter: async () => null,
        }}
      >
        <RouterProvider router={routeur} />
      </ContexteSession.Provider>
    </QueryClientProvider>,
  );
  return routeur;
}

export const UUID =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
