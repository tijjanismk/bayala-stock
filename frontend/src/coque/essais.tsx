import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";
import { application } from "@/App";
import type { Moi } from "@/coque/moi";

// Aides des tests d'E-1b : réseau simulé et application montée avec sa garde
// de session (T265).

export function json(statut: number, corps: unknown) {
  return new Response(JSON.stringify(corps), {
    status: statut,
    headers: { "Content-Type": "application/json" },
  });
}

export const nonConnecte = () =>
  json(401, { detail: "Vous n'êtes pas connecté." });

type Repondeur = (requete: Request) => Response | Promise<Response>;

/**
 * Remplace `fetch` : « MÉTHODE /chemin » → répondeur ; la sonde répond
 * « ok » ; toute autre requête reçoit un 404 au format de l'API.
 */
export function simuler(repondeurs: Record<string, Repondeur>) {
  const recues: Request[] = [];
  const faux = vi.fn(async (requete: Request) => {
    recues.push(requete.clone());
    const url = new URL(requete.url);
    const cle = `${requete.method} ${url.pathname}`;
    if (repondeurs[cle]) return repondeurs[cle](requete);
    if (cle === "GET /api/sante") return json(200, { etat: "ok" });
    return json(404, { detail: "Introuvable." });
  });
  vi.stubGlobal("fetch", faux);
  return {
    recues,
    pour: (cle: string) =>
      recues.filter((r) => `${r.method} ${new URL(r.url).pathname}` === cle),
  };
}

export function monter(adresse = "/") {
  const requetes = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const routeur = createMemoryRouter(application, {
    initialEntries: [adresse],
  });
  render(
    <QueryClientProvider client={requetes}>
      <RouterProvider router={routeur} />
    </QueryClientProvider>,
  );
  return { routeur, requetes };
}

export function poserCookieCsrf(jeton: string | null) {
  document.cookie =
    jeton === null
      ? "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/"
      : `csrftoken=${jeton}; path=/`;
}

const SITES: Moi["sites"] = [
  {
    id: 3,
    code: "DEP-MED1",
    nom: "Dépôt Médine 1",
    nature: "depot",
    archive: false,
    ecriture: false,
  },
  {
    id: 1,
    code: "MAG-MED",
    nom: "Magasin Médine",
    nature: "magasin",
    archive: false,
    ecriture: true,
  },
];

// Droits des trois groupes d'`initialiser_groupes` (docs/schema-donnees.md).
export const magasin: Moi = {
  identifiant: "awa.diarra",
  nom: "Awa Diarra",
  droits: [
    "commandes.livrer",
    "commandes.recevoir_retour",
    "commandes.saisir_commande",
    "referentiels.gerer_clients",
    "stock.antidater",
    "stock.envoyer_transfert",
    "stock.recevoir_transfert",
    "stock.saisir_entree",
  ],
  sites: SITES,
  superutilisateur: false,
  administration: false,
};

export const depot: Moi = {
  identifiant: "ibrahim.coulibaly",
  nom: "Ibrahim Coulibaly",
  droits: [
    "stock.antidater",
    "stock.envoyer_transfert",
    "stock.recevoir_transfert",
    "stock.saisir_entree",
  ],
  sites: [{ ...SITES[0], ecriture: true }],
  superutilisateur: false,
  administration: false,
};

export const chef: Moi = {
  identifiant: "moussa.keita",
  nom: "Moussa Keïta",
  droits: [...magasin.droits, "stock.corriger_stock"].sort(),
  sites: SITES.map((site) => ({ ...site, ecriture: true })),
  superutilisateur: false,
  administration: false,
};
