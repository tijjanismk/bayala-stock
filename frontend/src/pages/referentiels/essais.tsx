import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import {
  createMemoryRouter,
  RouterProvider,
  type RouteObject,
} from "react-router";
import { vi } from "vitest";

// Aides des tests d'E-2 : réseau simulé (T236 et suivants) et rendu d'un
// écran dans un routeur en mémoire.

export function reponseJson(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

type Repondeur = (requete: Request) => Response | Promise<Response>;

/**
 * Remplace `fetch` : chaque requête va au premier répondeur dont la clé
 * « MÉTHODE /chemin » correspond ; les requêtes reçues sont gardées.
 */
export function simulerReseau(repondeurs: Record<string, Repondeur>) {
  const recues: Request[] = [];
  const faux = vi.fn(async (requete: Request) => {
    recues.push(requete.clone());
    const cle = `${requete.method} ${new URL(requete.url).pathname}`;
    const repondeur = repondeurs[cle];
    if (!repondeur) throw new Error(`Requête non prévue : ${cle}`);
    return repondeur(requete);
  });
  vi.stubGlobal("fetch", faux);
  return {
    recues,
    /** Requêtes reçues pour « MÉTHODE /chemin ». */
    pour: (cle: string) =>
      recues.filter((r) => `${r.method} ${new URL(r.url).pathname}` === cle),
  };
}

export function afficher(routes: RouteObject[], adresse: string) {
  const requetes = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const routeur = createMemoryRouter(routes, { initialEntries: [adresse] });
  render(
    <QueryClientProvider client={requetes}>
      <RouterProvider router={routeur} />
    </QueryClientProvider>,
  );
  return routeur;
}
