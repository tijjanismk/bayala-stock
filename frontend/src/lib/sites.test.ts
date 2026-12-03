import { describe, expect, test } from "vitest";
import { auSite, deSite, nomAvecNature } from "@/lib/sites";

// E-21, relevé des formulaires : « Magasin Magasin Médine » venait de la nature
// ajoutée devant un nom qui la porte déjà. E-30 (ADR 0023, D2) : `depot` se lit
// « entrepôt » ; vu au vrai serveur, « Dépôt Entrepôt Magasin Essai ».
describe("nomAvecNature", () => {
  test("ajoute la nature devant un nom qui ne la dit pas, avec le mot affiché", () => {
    expect(nomAvecNature("Kalaban", "depot")).toBe("Entrepôt Kalaban");
    expect(nomAvecNature("Médine", "magasin")).toBe("Magasin Médine");
    expect(nomAvecNature("Sogoniko", "depot", false)).toBe("entrepôt Sogoniko");
  });

  test("« Entrepôt Sogoniko », jamais « Entrepôt Entrepôt Sogoniko »", () => {
    expect(nomAvecNature("Entrepôt Sogoniko", "depot")).toBe(
      "Entrepôt Sogoniko",
    );
    expect(nomAvecNature("Entrepôt Magasin Essai", "depot")).toBe(
      "Entrepôt Magasin Essai",
    );
    expect(nomAvecNature("entrepot sogoniko", "depot", false)).toBe(
      "entrepot sogoniko",
    );
    expect(nomAvecNature("ENTREPÔT", "depot")).toBe("ENTREPÔT");
  });

  test("un site nommé « Dépôt … » par l'utilisateur garde son nom tel quel", () => {
    expect(nomAvecNature("Dépôt volume 1-1", "depot")).toBe("Dépôt volume 1-1");
    expect(nomAvecNature("Dépôt BAC1", "depot")).toBe("Dépôt BAC1");
    expect(nomAvecNature("depot BAC1", "depot", false)).toBe("depot BAC1");
  });

  test("ne double jamais « magasin », avec ou sans majuscule", () => {
    expect(nomAvecNature("Magasin Médine", "magasin", false)).toBe(
      "Magasin Médine",
    );
    expect(nomAvecNature("MAGASIN", "magasin")).toBe("MAGASIN");
  });

  test("un mot qui commence pareil n'est pas la nature", () => {
    expect(nomAvecNature("Magasinier", "magasin")).toBe("Magasin Magasinier");
    expect(nomAvecNature("Dépôtoir", "depot")).toBe("Entrepôt Dépôtoir");
    expect(nomAvecNature("Entrepôts réunis", "depot")).toBe(
      "Entrepôt Entrepôts réunis",
    );
  });

  test("le mot de l'autre nature en tête du nom ne dispense pas de la sienne", () => {
    expect(nomAvecNature("Magasin annexe", "depot")).toBe(
      "Entrepôt Magasin annexe",
    );
    expect(nomAvecNature("Entrepôt central", "magasin")).toBe(
      "Magasin Entrepôt central",
    );
  });

  test("aucun nom écrit par la fonction ne dit « dépôt » de lui-même", () => {
    for (const majuscule of [true, false]) {
      expect(nomAvecNature("Kalaban", "depot", majuscule)).not.toMatch(
        /dépôt/i,
      );
    }
  });
});

// E-30 : « au dépôt Sogoniko » devenait « au entrepôt Sogoniko » ; la phrase
// s'accorde avec le nom écrit.
describe("le nom d'un site dans une phrase", () => {
  test("« à » : « à l'entrepôt », « au magasin », « au Dépôt » saisi tel quel", () => {
    expect(auSite(nomAvecNature("Sogoniko", "depot", false))).toBe(
      "à l'entrepôt Sogoniko",
    );
    expect(auSite(nomAvecNature("Entrepôt Sogoniko", "depot", false))).toBe(
      "à l'Entrepôt Sogoniko",
    );
    expect(auSite(nomAvecNature("Médine", "magasin", false))).toBe(
      "au magasin Médine",
    );
    expect(auSite(nomAvecNature("Dépôt BAC1", "depot", false))).toBe(
      "au Dépôt BAC1",
    );
  });

  test("« de » : « d'Entrepôt Kalaban », « de Magasin Médine »", () => {
    expect(deSite(nomAvecNature("Kalaban", "depot"))).toBe(
      "d'Entrepôt Kalaban",
    );
    expect(deSite(nomAvecNature("Médine", "magasin"))).toBe(
      "de Magasin Médine",
    );
    expect(deSite(nomAvecNature("Dépôt volume 1-1", "depot"))).toBe(
      "de Dépôt volume 1-1",
    );
  });
});
