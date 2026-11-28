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

const SANS_JETON = new Set(["GET", "HEAD", "OPTIONS"]);

/** Jeton CSRF du cookie `csrftoken` posé par Django, ou null s'il manque. */
export function lireJetonCsrf(): string | null {
  for (const morceau of document.cookie.split(";")) {
    const [nom, ...valeur] = morceau.trim().split("=");
    if (nom === "csrftoken") return decodeURIComponent(valeur.join("="));
  }
  return null;
}

// Toute requête qui écrit porte le jeton CSRF (E-1b, T269). Il est relu à
// chaque fois : Django le change à la connexion (consigne E-1). Sans cookie,
// rien n'est envoyé et le serveur répond 403.
api.use({
  onRequest({ request }) {
    if (SANS_JETON.has(request.method)) return request;
    const jeton = lireJetonCsrf();
    if (jeton) request.headers.set("X-CSRFToken", jeton);
    return request;
  },
});
