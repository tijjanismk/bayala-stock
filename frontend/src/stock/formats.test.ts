import { describe, expect, test } from "vitest";
import {
  dateHeureCourte,
  dateHeureLongue,
  jourLisible,
  mouvementLisible,
  natureLisible,
  quantiteLisible,
} from "./formats";

describe("quantités, sans flottant", () => {
  test.each([
    ["0.000", "0"],
    ["-0.000", "0"],
    ["18.500", "18,5"],
    ["240.000", "240"],
    ["1284.000", "1 284"],
    ["1234567.125", "1 234 567,125"],
    ["-12.000", "-12"],
    ["0.001", "0,001"],
    // au-delà de la précision d'un flottant : la chaîne passe telle quelle
    ["9007199254740993.001", "9 007 199 254 740 993,001"],
  ])("%s → %s", (valeur, attendu) => {
    expect(quantiteLisible(valeur)).toBe(attendu);
  });

  test("une valeur inattendue s'affiche telle quelle", () => {
    expect(quantiteLisible("abc")).toBe("abc");
  });

  test.each([
    ["-12.000", "sort 12"],
    ["2.000", "entre 2"],
    ["0.000", "0"],
    ["-0.500", "sort 0,5"],
  ])("mouvement %s → %s", (valeur, attendu) => {
    expect(mouvementLisible(valeur)).toBe(attendu);
  });
});

describe("dates à l'heure de Bamako", () => {
  test("instant UTC affiché à Bamako (UTC+0, sans heure d'été)", () => {
    expect(dateHeureCourte("2026-11-26T09:50:00Z")).toBe("26/11/2026 09 h 50");
    expect(dateHeureCourte("2026-11-26T10:50:00+01:00")).toBe(
      "26/11/2026 09 h 50",
    );
  });

  test("dates de l'API à la microseconde (T204) lues sans perte d'affichage", () => {
    expect(dateHeureCourte("2026-11-26T09:50:59.123456+00:00")).toBe(
      "26/11/2026 09 h 50",
    );
    expect(dateHeureLongue("2026-11-26T09:52:00.000001Z")).toBe(
      "jeudi 26 novembre 2026 à 09 h 52",
    );
  });

  test("date longue du détail d'une opération", () => {
    expect(dateHeureLongue("2026-11-26T09:50:00Z")).toBe(
      "jeudi 26 novembre 2026 à 09 h 50",
    );
  });

  test("jour ISO sans fuseau", () => {
    expect(jourLisible("2026-08-27")).toBe("27/08/2026");
  });
});

test("natures avec les mots du vocabulaire", () => {
  expect(natureLisible("livraison")).toBe("Livraison");
  expect(natureLisible("reception")).toBe("Réception");
  expect(natureLisible("inventaire")).toBe("Inventaire");
  expect(natureLisible("inconnue")).toBe("inconnue");
});
