import { describe, expect, test } from "vitest";
import { nomAvecNature } from "@/lib/sites";

// E-21, relevé des formulaires : « Dépôt Dépôt BAC1 », « Magasin Magasin
// Médine » venaient de la nature ajoutée devant un nom qui la porte déjà.
describe("nomAvecNature", () => {
  test("ajoute la nature devant un nom qui ne la dit pas", () => {
    expect(nomAvecNature("Kalaban", "depot")).toBe("Dépôt Kalaban");
    expect(nomAvecNature("Médine", "magasin")).toBe("Magasin Médine");
    expect(nomAvecNature("Sogoniko", "depot", false)).toBe("dépôt Sogoniko");
  });

  test("ne double jamais la nature, avec ou sans accent ni majuscule", () => {
    expect(nomAvecNature("Dépôt BAC1", "depot")).toBe("Dépôt BAC1");
    expect(nomAvecNature("depot BAC1", "depot")).toBe("depot BAC1");
    expect(nomAvecNature("Magasin Médine", "magasin", false)).toBe(
      "Magasin Médine",
    );
    expect(nomAvecNature("MAGASIN", "magasin")).toBe("MAGASIN");
  });

  test("un mot qui commence pareil n'est pas la nature", () => {
    expect(nomAvecNature("Magasinier", "magasin")).toBe("Magasin Magasinier");
    expect(nomAvecNature("Dépôtoir", "depot")).toBe("Dépôt Dépôtoir");
  });
});
