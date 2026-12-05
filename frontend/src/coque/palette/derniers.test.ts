import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import {
  CLE_DERNIERS_OUVERTS,
  lireDerniersOuverts,
  oublierOuverte,
  retenirOuverte,
  viderDerniersOuverts,
} from "@/coque/palette/derniers";

// E-44 : ce que le poste garde des derniers ouverts : sorte et identifiant
// seuls (porteur, « identifiant seul »), cinq au plus, le plus récent d'abord.

beforeEach(() => window.localStorage.clear());
afterEach(() => vi.restoreAllMocks());

const garde = () =>
  JSON.parse(window.localStorage.getItem(CLE_DERNIERS_OUVERTS) ?? "null");

describe("retenir", () => {
  test("la plus récente d'abord ; déjà là, elle remonte sans doublon", () => {
    retenirOuverte("article", 3);
    retenirOuverte("client", 7);
    retenirOuverte("commande", 12);
    retenirOuverte("article", 3);
    expect(lireDerniersOuverts()).toEqual([
      { sorte: "article", id: 3 },
      { sorte: "commande", id: 12 },
      { sorte: "client", id: 7 },
    ]);
  });

  test("la même identité dans deux sortes fait deux fiches", () => {
    retenirOuverte("article", 7);
    retenirOuverte("client", 7);
    expect(lireDerniersOuverts()).toHaveLength(2);
  });

  test("cinq au plus : la plus ancienne part", () => {
    for (const id of [1, 2, 3, 4, 5, 6]) retenirOuverte("article", id);
    expect(lireDerniersOuverts().map((fiche) => fiche.id)).toEqual([
      6, 5, 4, 3, 2,
    ]);
    expect(garde()).toHaveLength(5);
  });

  test("le poste ne garde que la sorte et l'identifiant, aucun nom", () => {
    retenirOuverte("client", 7);
    retenirOuverte("article", 3);
    expect(garde()).toEqual([
      { sorte: "article", id: 3 },
      { sorte: "client", id: 7 },
    ]);
  });
});

describe("lire", () => {
  test("rien de gardé : liste vide", () => {
    expect(lireDerniersOuverts()).toEqual([]);
  });

  test("un texte mal formé ou qui n'est pas une liste : liste vide", () => {
    window.localStorage.setItem(CLE_DERNIERS_OUVERTS, "{pas du json");
    expect(lireDerniersOuverts()).toEqual([]);
    window.localStorage.setItem(CLE_DERNIERS_OUVERTS, '{"sorte":"article"}');
    expect(lireDerniersOuverts()).toEqual([]);
  });

  test("une fiche qui porte autre chose (un nom), une sorte inconnue ou un identifiant faux est écartée", () => {
    window.localStorage.setItem(
      CLE_DERNIERS_OUVERTS,
      JSON.stringify([
        { sorte: "client", id: 7, nom: "Awa Traoré" },
        { sorte: "fournisseur", id: 2 },
        { sorte: "article", id: "3" },
        { sorte: "article", id: -1 },
        { sorte: "article", id: 1.5 },
        null,
        { sorte: "commande", id: 12 },
      ]),
    );
    expect(lireDerniersOuverts()).toEqual([{ sorte: "commande", id: 12 }]);
    // Réécrite, la liste perd ce qui a été écarté.
    retenirOuverte("article", 3);
    expect(window.localStorage.getItem(CLE_DERNIERS_OUVERTS)).not.toContain(
      "Awa",
    );
  });

  test("sans stockage (navigation privée), rien ne lève", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("refusé");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("refusé");
    });
    expect(lireDerniersOuverts()).toEqual([]);
    expect(() => retenirOuverte("article", 3)).not.toThrow();
    expect(() => viderDerniersOuverts()).not.toThrow();
  });
});

describe("oublier et vider", () => {
  test("une fiche oubliée quitte la liste, les autres restent dans l'ordre", () => {
    retenirOuverte("article", 3);
    retenirOuverte("commande", 12);
    retenirOuverte("client", 7);
    oublierOuverte("commande", 12);
    expect(lireDerniersOuverts()).toEqual([
      { sorte: "client", id: 7 },
      { sorte: "article", id: 3 },
    ]);
  });

  test("vider efface la clé du poste", () => {
    retenirOuverte("article", 3);
    viderDerniersOuverts();
    expect(window.localStorage.getItem(CLE_DERNIERS_OUVERTS)).toBeNull();
  });
});
