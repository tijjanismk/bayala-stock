import { afterEach, beforeEach, expect, test } from "vitest";
import { api, lireJetonCsrf } from "@/api/client";
import { json, poserCookieCsrf, simuler } from "@/coque/essais";

// Le jeton CSRF du client d'API (E-1b, T269).

beforeEach(() => poserCookieCsrf(null));
afterEach(() => poserCookieCsrf(null));

test("une requête qui écrit porte le jeton du cookie, relu à chaque fois", async () => {
  const reseau = simuler({
    "POST /api/deconnexion": () => new Response(null, { status: 204 }),
  });

  poserCookieCsrf("avant");
  await api.POST("/api/deconnexion");
  // Django change le jeton à la connexion : le suivant part avec le nouveau.
  poserCookieCsrf("apres");
  await api.POST("/api/deconnexion");

  expect(
    reseau
      .pour("POST /api/deconnexion")
      .map((r) => r.headers.get("X-CSRFToken")),
  ).toEqual(["avant", "apres"]);
});

test("une lecture ne porte pas de jeton", async () => {
  const reseau = simuler({
    "GET /api/moi": () => json(401, { detail: "Non." }),
  });
  poserCookieCsrf("jeton");

  await api.GET("/api/moi");

  expect(reseau.pour("GET /api/moi")[0].headers.get("X-CSRFToken")).toBeNull();
});

test("sans cookie, aucun en-tête : le serveur refusera", async () => {
  const reseau = simuler({
    "POST /api/deconnexion": () => new Response(null, { status: 403 }),
  });

  await api.POST("/api/deconnexion");

  expect(
    reseau.pour("POST /api/deconnexion")[0].headers.has("X-CSRFToken"),
  ).toBe(false);
});

test("le jeton se lit parmi d'autres cookies", () => {
  document.cookie = "autre=1; path=/";
  poserCookieCsrf("abc");

  expect(lireJetonCsrf()).toBe("abc");
  document.cookie = "autre=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
});
