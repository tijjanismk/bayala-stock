import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, test } from "vitest";
import { BandeauPoints } from "@/components/formulaire/BandeauPoints";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Champ } from "@/components/formulaire/Champ";
import { LigneTable, TableLignes } from "@/components/formulaire/TableLignes";
import { LienDeLigne } from "@/components/LienDeLigne";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";

// Pièces communes des formulaires (E-21, maquette `docs/maquettes/formulaires/`).

afterEach(cleanup);

const ARTICLE = {
  id: 7,
  code: "ART-00009",
  nom: "Tôle ondulée 0,30 mm",
  unite: "pièce",
  archive: false,
} as const;

describe("Champ", () => {
  test("« (facultatif) » n'apparaît que sur un champ qu'on peut laisser vide", () => {
    render(
      <>
        <Champ id="nom" libelle="Nom">
          {(attributs) => <input {...attributs} />}
        </Champ>
        <Champ id="tel" libelle="Téléphone" facultatif>
          {(attributs) => <input {...attributs} />}
        </Champ>
      </>,
    );
    expect(screen.getByLabelText("Nom")).toBeDefined();
    expect(screen.getByLabelText("Téléphone (facultatif)")).toBeDefined();
  });

  test("le refus est dit en mots sous le champ, relié à lui, sans signe ni alerte", () => {
    render(
      <Champ
        id="nom"
        libelle="Nom"
        aide="Tel qu'il s'écrit."
        erreur="Ce champ ne peut pas être vide."
      >
        {(attributs) => <input {...attributs} />}
      </Champ>,
    );
    const champ = screen.getByLabelText("Nom");
    expect(champ.getAttribute("aria-invalid")).toBe("true");
    expect(champ.getAttribute("aria-describedby")).toBe("nom-erreur nom-aide");
    const message = document.getElementById("nom-erreur")!;
    expect(message.textContent).toBe("Ce champ ne peut pas être vide.");
    expect(message.querySelector("svg")).toBeNull();
    // Le gras est le repère qui n'est pas la couleur (1.4.1) ; l'aide voisine est maigre.
    expect(message.className).toContain("font-semibold");
    expect(
      document.getElementById("nom-aide")!.className.includes("font-semibold"),
    ).toBe(false);
    // Le bandeau en tête est la seule alerte de l'écran.
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("BandeauPoints", () => {
  test("rien à corriger : pas de bandeau", () => {
    const { container } = render(<BandeauPoints points={[]} />);
    expect(container.textContent).toBe("");
  });

  test("compte les points, mène à chacun, sans signe", () => {
    render(
      <>
        <BandeauPoints
          points={[
            {
              cible: "q-1",
              texte: "Ligne 1, Fer à béton 8 mm : stock insuffisant",
            },
            { cible: "q-2", texte: "Ligne 2, Tôle : deux décimales au plus" },
          ]}
        />
        <input id="q-1" aria-label="q1" />
        <input id="q-2" aria-label="q2" />
      </>,
    );
    const bandeau = screen.getByRole("alert");
    expect(bandeau.textContent).toContain(
      "2 points à corriger avant d'enregistrer",
    );
    expect(bandeau.querySelector("svg")).toBeNull();
    fireEvent.click(
      within(bandeau).getByRole("link", { name: /^Ligne 2, Tôle/ }),
    );
    expect(document.activeElement).toBe(screen.getByLabelText("q2"));
  });
});

describe("BarreValidation", () => {
  test("collée au bas de la fenêtre, avec son résumé et le bouton", () => {
    render(
      <BarreValidation resume="3 articles">
        <button type="submit">Enregistrer la commande</button>
      </BarreValidation>,
    );
    const barre = document.querySelector("[data-barre-validation]")!;
    expect(barre.className).toContain("fixed");
    expect(barre.className).toContain("bottom-0");
    expect(within(barre as HTMLElement).getByText("3 articles")).toBeDefined();
    expect(
      within(barre as HTMLElement).getByRole("button", {
        name: "Enregistrer la commande",
      }),
    ).toBeDefined();
  });

  test("dans le flux sur une fiche : ni collée, ni cale", () => {
    const { container } = render(
      <BarreValidation fixe={false}>
        <button type="submit">Enregistrer l'article</button>
      </BarreValidation>,
    );
    const barre = document.querySelector("[data-barre-validation]")!;
    expect(barre.className).not.toContain("fixed");
    expect(container.querySelectorAll("[aria-hidden]")).toHaveLength(0);
    expect(
      document.documentElement.style.getPropertyValue("--hauteur-barre"),
    ).toBe("");
  });
});

describe("TableLignes", () => {
  const colonnes = [{ entete: "Quantité" }, { entete: "Site" }];

  test("des colonnes N° | Article | Quantité | Site | Retirer, l'ajout en dernière ligne", () => {
    render(
      <TableLignes
        titre="Articles commandés"
        idTitre="t"
        colonnes={colonnes}
        prochain={2}
        ajout={<input aria-label="Ajouter un article" />}
        pied="1 article"
      >
        <LigneTable
          numero={1}
          article={ARTICLE}
          colonnes={colonnes}
          cases={[<span key="q">25</span>, <span key="s">Dépôt BAC1</span>]}
          idErreur="e-1"
          onRetirer={() => {}}
        />
      </TableLignes>,
    );
    const table = screen.getByRole("table", { name: "Articles commandés" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((entete) => entete.textContent),
    ).toEqual(["N°", "Article", "Quantité", "Site", "Retirer"]);
    const lignes = within(table).getAllByRole("row");
    expect(within(lignes[1]).getByText(ARTICLE.nom)).toBeDefined();
    expect(
      within(lignes[1]).getByRole("button", { name: `Retirer ${ARTICLE.nom}` }),
    ).toBeDefined();
    expect(within(lignes[2]).getByText("2")).toBeDefined();
    expect(
      within(lignes[2]).getByLabelText("Ajouter un article"),
    ).toBeDefined();
    expect(within(table).getByText("1 article")).toBeDefined();
  });

  test("un refus s'affiche sur un rang à lui, sous sa ligne", () => {
    render(
      <TableLignes
        titre="Articles"
        idTitre="t"
        colonnes={colonnes}
        prochain={2}
        ajout={null}
      >
        <LigneTable
          numero={1}
          article={ARTICLE}
          colonnes={colonnes}
          cases={[<span key="q">3,555</span>, <span key="s">BAC1</span>]}
          erreur="Une quantité a deux décimales au plus."
          idErreur="e-1"
          onRetirer={() => {}}
        />
      </TableLignes>,
    );
    const message = document.getElementById("e-1")!;
    expect(message.textContent).toBe("Une quantité a deux décimales au plus.");
    expect(message.closest("tr")).not.toBe(
      screen.getByText(ARTICLE.nom).closest("tr"),
    );
  });
});

describe("Tables et liens de ligne", () => {
  test("toutes les tables ont un filet de 1 px entre deux cases voisines", () => {
    render(
      <Table>
        <TableBody>
          <TableRow>
            <TableCell>a</TableCell>
            <TableCell>b</TableCell>
          </TableRow>
        </TableBody>
      </Table>,
    );
    expect(screen.getByRole("table").className).toContain(
      "[&_:is(th,td)+:is(th,td)]:border-l",
    );
  });

  test("le nom d'une ligne est en gras, souligné seulement au survol et au focus", () => {
    const routeur = createMemoryRouter([
      { path: "/", element: <LienDeLigne to="/articles/7">Tôle</LienDeLigne> },
    ]);
    render(<RouterProvider router={routeur} />);
    const lien = screen.getByRole("link", { name: "Tôle" });
    expect(lien.className).toContain("font-semibold");
    expect(lien.className).toContain("no-underline");
    expect(lien.className).toContain("hover:underline");
    expect(lien.className).toContain("focus-visible:underline");
  });
});
