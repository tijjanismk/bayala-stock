import createClient from "openapi-fetch";
import type { paths } from "./schema";

/**
 * Client de l'API, typé par le schéma généré depuis Django (T11) : ne
 * jamais écrire ces types à la main, lancer « npm run api ».
 * Même origine que la page : Caddy en production, proxy de Vite en
 * développement (T12). `fetch` est relu à chaque appel pour que les tests
 * puissent le remplacer.
 */
export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  fetch: (requete) => globalThis.fetch(requete),
});
