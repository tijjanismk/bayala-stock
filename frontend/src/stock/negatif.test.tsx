import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { estNegatif, stockLisible } from "./formats";
import {
  lieuDuSite,
  negatifsDesDocuments,
  negatifsRecus,
  phraseDuStockNegatif,
  quantiteNegative,
  sansDoublons,
  stocksNegatifs,
  type StockNegatif,
} from "./negatif";
import { AvertissementStockNegatif } from "./StockNegatif";

// Le stock négatif dit par le serveur après une écriture (E-36, ADR 0027) :
// l'écran le redit en mots, sans rien calculer.

afterEach(() => {
  cleanup();
  // jsdom n'a pas `scrollIntoView` : un test le pose, il ne reste pas.
  Reflect.deleteProperty(Element.prototype, "scrollIntoView");
});

const MEDINE = { id: 1, lieu: "au magasin Médine" };

function negatif(remplace: Partial<StockNegatif> = {}): StockNegatif {
  return {
    cle: "1:7",
    article: "Riz brisé 50 kg",
    unite: "sac",
    quantite: "-3.000",
    lieu: "au magasin Médine",
    ...remplace,
  };
}

test("stocksNegatifs : seules les lignes au stock dit négatif ; absent ou null, rien", () => {
  expect(
    stocksNegatifs(
      [
        { article_id: 7, nom: "Riz brisé 50 kg", unite: "sac" },
        { article_id: 8, nom: "Thé vert", unite: "kg", stock_negatif: null },
        {
          article_id: 9,
          nom: "Savon de ménage",
          unite: "carton",
          stock_negatif: "-2.500",
        },
      ],
      MEDINE,
    ),
  ).toEqual([
    {
      cle: "1:9",
      article: "Savon de ménage",
      unite: "carton",
      quantite: "-2.500",
      lieu: "au magasin Médine",
    },
  ]);
});

test("stocksNegatifs : une ligne sans nom le prend dans la commande ; un article que rien ne nomme ne montre pas sa clé", () => {
  const lus = stocksNegatifs(
    [
      { article_id: 7, stock_negatif: "-1.000" },
      { article_id: 99, stock_negatif: "-4.000" },
    ],
    MEDINE,
    new Map([[7, { nom: "Riz brisé 50 kg", unite: "sac" }]]),
  );
  expect(lus.map(phraseDuStockNegatif)).toEqual([
    "Riz brisé 50 kg : le stock écrit est de −1 sac au magasin Médine.",
    "Un article : le stock écrit est de −4 au magasin Médine.",
  ]);
});

test("quantiteNegative : le signe moins collé au nombre, l'unité au pluriel dès 2", () => {
  expect(quantiteNegative("-3.000", "sac")).toBe("−3 sacs");
  expect(quantiteNegative("-1.000", "sac")).toBe("−1 sac");
  expect(quantiteNegative("-1284.500", "kg")).toBe("−1 284,5 kg");
  // Jamais le trait d'union du clavier.
  expect(quantiteNegative("-3.000", "sac")).not.toContain("-");
});

test("stockLisible et estNegatif : zéro n'est pas négatif, même écrit « -0.000 »", () => {
  expect(stockLisible("-12.000")).toBe("−12");
  expect(stockLisible("240.000")).toBe("240");
  expect(stockLisible("-0.000")).toBe("0");
  expect(estNegatif("-12.000")).toBe(true);
  expect(estNegatif("-0.000")).toBe(false);
  expect(estNegatif("0.500")).toBe(false);
});

test("lieuDuSite : la nature connue se dit, sinon « sur le site »", () => {
  expect(lieuDuSite("Médine", "magasin")).toBe("au magasin Médine");
  expect(lieuDuSite("Sogoniko", "depot")).toBe("à l'entrepôt Sogoniko");
  expect(lieuDuSite("Entrepôt Sogoniko", "depot")).toBe(
    "à l'Entrepôt Sogoniko",
  );
  expect(lieuDuSite("Kalaban")).toBe("sur le site Kalaban");
});

test("sansDoublons : un site et un article ne se disent qu'une fois, le dernier constat reste", () => {
  expect(
    sansDoublons([
      negatif({ quantite: "-2.000" }),
      negatif({ cle: "2:7", lieu: "à l'entrepôt Sogoniko" }),
      negatif({ quantite: "-5.000" }),
    ]).map((lu) => [lu.cle, lu.quantite]),
  ).toEqual([
    ["1:7", "-5.000"],
    ["2:7", "-3.000"],
  ]);
});

test("negatifsDesDocuments : une livraison remplacée avec ses retours ne dit qu'une fois le même stock (T1062, T1083)", () => {
  // La contre-passation nomme le site et les articles ; la livraison et le
  // retour corrigés ne les nomment pas, et répètent le même constat.
  const lus = negatifsDesDocuments(
    [
      {
        site_id: 4,
        site_nom: "Sogoniko",
        lignes: [
          { article_id: 7, nom: "Riz brisé 50 kg", unite: "sac" },
          {
            article_id: 9,
            nom: "Savon de ménage",
            unite: "carton",
            stock_negatif: "-1.000",
          },
        ],
      },
      { site_id: 4, lignes: [{ article_id: 7, stock_negatif: "-2.000" }] },
      { site_id: 4, lignes: [{ article_id: 7, stock_negatif: "-2.000" }] },
    ],
    new Map([[4, "depot"]]),
  );
  expect(lus.map(phraseDuStockNegatif)).toEqual([
    "Savon de ménage : le stock écrit est de −1 carton à l'entrepôt Sogoniko.",
    "Riz brisé 50 kg : le stock écrit est de −2 sacs à l'entrepôt Sogoniko.",
  ]);
});

test("negatifsDesDocuments : sans nature ni nom lus, le site se dit quand même", () => {
  expect(
    negatifsDesDocuments([
      {
        site_id: 6,
        lignes: [
          { article_id: 7, nom: "Riz", unite: "sac", stock_negatif: "-2" },
        ],
      },
    ]).map(phraseDuStockNegatif),
  ).toEqual([
    "Riz : le stock écrit est de −2 sacs sur le site de l'opération.",
  ]);
});

test("negatifsRecus : ce que la navigation porte est vérifié avant d'être lu", () => {
  expect(negatifsRecus(null)).toEqual([]);
  expect(negatifsRecus({ message: "Livraison enregistrée." })).toEqual([]);
  expect(negatifsRecus({ negatifs: "oui" })).toEqual([]);
  expect(
    negatifsRecus({ negatifs: [negatif(), { cle: "1:8" }, null, "texte"] }),
  ).toEqual([negatif()]);
});

test("l'avertissement : rien à dire, rien d'affiché", () => {
  const { container } = render(<AvertissementStockNegatif negatifs={[]} />);
  expect(container.textContent).toBe("");
  expect(screen.queryByRole("alert")).toBeNull();
});

test("l'avertissement dit l'état en mots, sans signe dessiné (ADR 0021), et que c'est enregistré", () => {
  render(<AvertissementStockNegatif negatifs={[negatif()]} />);
  const alerte = screen.getByRole("alert");
  expect(alerte.textContent).toBe(
    "Stock négatif" +
      "Riz brisé 50 kg : le stock écrit est de −3 sacs au magasin Médine." +
      "C'est enregistré. Si la marchandise est là, son entrée reste à saisir ; sinon, vérifiez l'article et le site.",
  );
  expect(alerte.querySelector("svg")).toBeNull();
});

test("l'avertissement : plusieurs stocks négatifs, une ligne de liste chacun", () => {
  render(
    <AvertissementStockNegatif
      negatifs={[
        negatif(),
        negatif({
          cle: "2:9",
          article: "Savon de ménage",
          unite: "carton",
          quantite: "-1.000",
          lieu: "à l'entrepôt Sogoniko",
        }),
      ]}
    />,
  );
  expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
    "Riz brisé 50 kg : le stock écrit est de −3 sacs au magasin Médine.",
    "Savon de ménage : le stock écrit est de −1 carton à l'entrepôt Sogoniko.",
  ]);
});

test("une réponse incomplète ne casse rien : sans lignes, rien à dire ; sans nom de site, le site se dit quand même (T1085)", () => {
  expect(stocksNegatifs(undefined, MEDINE)).toEqual([]);
  expect(negatifsDesDocuments([{ site_id: 4 }])).toEqual([]);
  expect(lieuDuSite(undefined, "magasin")).toBe("sur le site de l'opération");
});

test("l'avertissement se met à l'écran quand il paraît, et de nouveau à chaque constat ; rien à dire, aucun défilement (T1087)", () => {
  const defiler = vi.fn();
  Element.prototype.scrollIntoView = defiler;
  const { rerender } = render(<AvertissementStockNegatif negatifs={[]} />);
  expect(defiler).not.toHaveBeenCalled();

  rerender(<AvertissementStockNegatif negatifs={[negatif()]} />);
  expect(defiler).toHaveBeenCalledTimes(1);
  // Au plus près : un message déjà visible ne fait rien bouger.
  expect(defiler).toHaveBeenCalledWith({ block: "nearest" });
  expect(defiler.mock.contexts[0]).toBe(screen.getByRole("alert"));

  // Le même constat redessiné ne redéfile pas ; un autre, si.
  rerender(<AvertissementStockNegatif negatifs={[negatif()]} />);
  expect(defiler).toHaveBeenCalledTimes(1);
  rerender(
    <AvertissementStockNegatif negatifs={[negatif({ quantite: "-8.000" })]} />,
  );
  expect(defiler).toHaveBeenCalledTimes(2);
  // Le focus ne bouge pas : la saisie reprend où le geste l'a laissée.
  expect(document.activeElement).toBe(document.body);
});
