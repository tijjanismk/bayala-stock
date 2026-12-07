import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { chef, json, magasin, monter, simuler } from "@/coque/essais";

const CHEMIN = "/parametres/colonnes";

afterEach(() => {
  cleanup();
  window.localStorage.clear();
  vi.unstubAllGlobals();
});

async function choix(titre: string) {
  return within(await screen.findByRole("group", { name: titre }));
}

test("les choix survivent à une nouvelle session et restent distincts par compte et par liste", async () => {
  let profil = magasin;
  simuler({ "GET /api/moi": () => json(200, profil) });
  monter(CHEMIN);

  fireEvent.click(
    (await choix("À livrer")).getByRole("checkbox", { name: "Date" }),
  );
  const retours = await choix("Retours");
  expect(screen.queryByRole("group", { name: "Journal d'audit" })).toBeNull();
  expect(
    retours.getByRole("checkbox", { name: "Date", checked: true }),
  ).toBeTruthy();
  fireEvent.click(retours.getByRole("checkbox", { name: "Motif" }));

  // L'application recrée son routeur et son cache, comme au rechargement.
  cleanup();
  monter(CHEMIN);
  expect(
    (await choix("À livrer")).getByRole("checkbox", {
      name: "Date",
      checked: false,
    }),
  ).toBeTruthy();
  expect(
    (await choix("Retours")).getByRole("checkbox", {
      name: "Motif",
      checked: false,
    }),
  ).toBeTruthy();

  cleanup();
  profil = chef;
  monter(CHEMIN);
  expect(
    (await choix("À livrer")).getByRole("checkbox", {
      name: "Date",
      checked: true,
    }),
  ).toBeTruthy();
  expect(
    (await choix("Retours")).getByRole("checkbox", {
      name: "Motif",
      checked: true,
    }),
  ).toBeTruthy();

  cleanup();
  profil = magasin;
  monter(CHEMIN);
  const livraisons = await choix("À livrer");
  expect(
    livraisons.getByRole("checkbox", { name: "Date", checked: false }),
  ).toBeTruthy();
  fireEvent.click(
    livraisons.getByRole("button", { name: "Réafficher toutes les colonnes" }),
  );
  expect(
    livraisons.getByRole("checkbox", { name: "Date", checked: true }),
  ).toBeTruthy();
  expect(
    (await choix("Retours")).getByRole("checkbox", {
      name: "Motif",
      checked: false,
    }),
  ).toBeTruthy();
});
