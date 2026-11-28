import { cleanup, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { depot, json, monter, simuler } from "@/coque/essais";
import { sectionsPermises, type SectionRapports } from "./liste";

// Page « Rapports » sous la garde de session (E-9, relecture du 28, point 6) :
// les droits viennent de `/api/moi`, l'écran masque ce qui n'est pas permis.

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const SECTIONS: SectionRapports[] = [
  {
    titre: "Marchandise",
    rapports: [
      { titre: "Stock", detail: "", chemin: "/stock" },
      {
        titre: "Corrections",
        detail: "",
        chemin: "/rapports/corrections",
        droit: "stock.corriger_stock",
      },
    ],
  },
  {
    titre: "Contrôle",
    droit: "audit.lire_journal",
    rapports: [
      { titre: "Journal d'audit", detail: "", chemin: "/rapports/audit" },
    ],
  },
  {
    titre: "Réservé",
    rapports: [{ titre: "Seul", detail: "", chemin: "/seul", droit: "x.y" }],
  },
];

test("sans le droit, le rapport, la section et la section vidée disparaissent", () => {
  expect(sectionsPermises(SECTIONS, ["stock.saisir_entree"])).toEqual([
    {
      titre: "Marchandise",
      rapports: [{ titre: "Stock", detail: "", chemin: "/stock" }],
    },
  ]);
});

test("avec les droits, tout s'affiche ; hors de la garde de session aussi", () => {
  const tous = ["stock.corriger_stock", "audit.lire_journal", "x.y"];
  expect(sectionsPermises(SECTIONS, tous)).toEqual(SECTIONS);
  expect(sectionsPermises(SECTIONS, null)).toEqual(SECTIONS);
});

test("la page lit les droits de la session et garde les rapports sans droit", async () => {
  simuler({ "GET /api/moi": () => json(200, depot) });
  monter("/rapports");
  const section = (
    await screen.findByRole("heading", { name: "Commandes et clients" })
  ).closest("section")!;
  expect(
    within(section).getByRole("link", { name: /Rapport d'un client/ }),
  ).toBeDefined();
});
