import { cleanup, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import {
  afficher,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";

// E-37 : les gestes d'archivage sont cachés à l'écran, pour le moment. Les
// fiches d'un article, d'un client et d'un site non archivés, ouvertes par
// leur adresse, n'ont aucun bouton « Archiver ». Les tests du geste lui-même
// restent dans `articles`, `clients`, `sites` et `fiches`, interrupteur forcé.

const SUCRE = {
  id: 7,
  code: "SUC-050",
  nom: "Sucre en poudre 50 kg",
  unite: "sac",
  archive: false,
};
const SIDIBE = {
  id: 12,
  code: "CLI-00012",
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: false,
};
const MEDINE = {
  id: 1,
  code: "MAG-MED",
  nom: "Magasin Médine",
  nature: "magasin",
  magasin: null,
  archive: false,
  ecriture: true,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** Aucun bouton dont le nom parle d'archiver, quel que soit son libellé. */
function attendreAucunBoutonArchiver() {
  expect(screen.queryByRole("button", { name: /archiver/i })).toBeNull();
  expect(screen.queryByRole("dialog")).toBeNull();
}

test("la fiche d'un article non archivé n'a aucun bouton « Archiver »", async () => {
  simulerReseau({
    "GET /api/unites": () =>
      reponseJson(200, [{ id: 3, nom: "sac", archive: false }]),
    "GET /api/articles/7": () => reponseJson(200, SUCRE),
    "GET /api/stock/articles/7": () =>
      reponseJson(200, {
        total: 0,
        article_id: 7,
        code: "SUC-050",
        nom: "Sucre en poudre 50 kg",
        site_id: null,
        depuis: "2026-08-27",
        jusqua: null,
        elements: [],
      }),
    "GET /api/sites": () => reponseJson(200, []),
  });
  afficher(routes, "/articles/7");

  // La fiche est là, avec son formulaire et ses mouvements : on ne juge pas
  // l'écran d'attente.
  await screen.findByRole("heading", { level: 1, name: SUCRE.nom });
  await screen.findByRole("button", { name: "Enregistrer l'article" });
  await screen.findByRole("heading", {
    level: 2,
    name: "Mouvements et stock après",
  });
  attendreAucunBoutonArchiver();
});

test("la fiche d'un client non archivé n'a aucun bouton « Archiver »", async () => {
  simulerReseau({
    "GET /api/clients/12": () => reponseJson(200, SIDIBE),
  });
  afficher(routes, "/clients/12");

  await screen.findByRole("heading", { level: 1, name: SIDIBE.nom });
  await screen.findByRole("button", { name: "Enregistrer le client" });
  attendreAucunBoutonArchiver();
});

test("la fiche d'un site non archivé n'a aucun bouton « Archiver »", async () => {
  simulerReseau({
    "GET /api/sites": () => reponseJson(200, [MEDINE]),
  });
  afficher(routes, "/sites/1");

  await screen.findByRole("heading", { level: 1, name: MEDINE.nom });
  await screen.findByRole("button", { name: "Enregistrer le site" });
  attendreAucunBoutonArchiver();
});
