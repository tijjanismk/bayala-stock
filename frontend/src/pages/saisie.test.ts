import { expect, test } from "vitest";
import {
  avecUnite,
  dateReelle,
  lireRefus,
  quantitePourEnvoi,
  sansSigne,
} from "@/pages/saisie";

test("une date jamais changée part vide ; une date choisie, à midi à Bamako", () => {
  // Vide : le serveur prend son heure, même si l'écran a passé minuit (T248).
  expect(dateReelle(null)).toBeNull();
  expect(dateReelle("2026-11-25")).toBe("2026-11-25T12:00:00+00:00");
});

test("la quantité part sans espaces, la virgule devient un point", () => {
  expect(quantitePourEnvoi(" 1 250,5 ")).toBe("1250.5");
  expect(quantitePourEnvoi("")).toBe("");
});

test("une quantité de correction ne porte jamais de signe", () => {
  expect(sansSigne("-3")).toBe("3");
  expect(sansSigne("+3")).toBe("3");
  expect(sansSigne("−3")).toBe("3");
  expect(sansSigne("12,5")).toBe("12,5");
});

test("l'unité prend un s à partir de 2, sauf abréviation ou unité composée", () => {
  expect(avecUnite("1", "sac")).toBe("1 sac");
  expect(avecUnite("1,5", "sac")).toBe("1,5 sac");
  expect(avecUnite("150", "sac")).toBe("150 sacs");
  expect(avecUnite("2", "pièce")).toBe("2 pièces");
  expect(avecUnite("3", "kg")).toBe("3 kg");
  expect(avecUnite("4", "carton de 48")).toBe("4 carton de 48");
  expect(avecUnite("5", "colis")).toBe("5 colis");
  expect(avecUnite("", "sac")).toBe("? sac");
});

test("un refus hors du format Erreur se lit quand même", () => {
  expect(lireRefus(500, "<html>Erreur</html>").detail).toBe(
    "Le serveur a répondu par une erreur (500). Réessayez ; si elle revient, prévenez le chef.",
  );
  expect(lireRefus(401, null).detail).toBe(
    "Vous n'êtes pas connecté. Connectez-vous, puis réessayez.",
  );
});

test("seules les lignes refusées bien formées sont gardées", () => {
  const refus = lireRefus(422, {
    detail: "3 lignes refusées.",
    lignes: [
      { rang: 1, message: "Riz : stock insuffisant." },
      { rang: "2", message: "rang en texte" },
      null,
      { rang: 3 },
    ],
  });
  expect(refus.detail).toBe("3 lignes refusées.");
  expect([...refus.lignes]).toEqual([[1, "Riz : stock insuffisant."]]);
  expect(
    lireRefus(422, { detail: "x", lignes: "pas une liste" }).lignes.size,
  ).toBe(0);
});

test("les lignes refusées d'un retour corrigé sont rangées par retour, hors des lignes du document (T925)", () => {
  const refus = lireRefus(422, {
    detail: "2 lignes refusées.",
    lignes: [
      { rang: 1, message: "Ligne de la livraison." },
      { rang: 1, retour: 14, message: "Ligne 1 du retour 14." },
      { rang: 2, retour: 14, message: "Ligne 2 du retour 14." },
    ],
  });
  expect([...refus.lignes]).toEqual([[1, "Ligne de la livraison."]]);
  expect([...refus.retours!.get(14)!]).toEqual([
    [1, "Ligne 1 du retour 14."],
    [2, "Ligne 2 du retour 14."],
  ]);
  expect(lireRefus(422, { detail: "x" }).retours!.size).toBe(0);
});
