import { describe, expect, test } from "vitest";
import {
  gestesArticle,
  gestesClient,
  gestesCommande,
  type ClientTrouve,
  type CommandeTrouvee,
} from "@/coque/palette/gestes";

// Les gestes de la palette (E-43) : chacun mène au bon chemin, et un geste
// sans le droit n'est pas proposé. L'écran masque ; le serveur juge.

const CLIENT: ClientTrouve = {
  id: 7,
  code: "CLI-007",
  nom: "Awa Traoré",
  telephone: "70 00 00 07",
  quartier: "Médine",
  archive: false,
};

function commande(champs: Partial<CommandeTrouvee> = {}): CommandeTrouvee {
  return {
    id: 12,
    numero: "CMD-12",
    client_id: 7,
    client_nom: "Awa Traoré",
    magasin_id: 1,
    magasin_code: "MAG-001",
    magasin_nom: "Magasin Médine",
    date_reelle: "2026-12-05T09:00:00Z",
    date_saisie: "2026-12-05T09:00:00Z",
    figee_le: null,
    soldee_le: null,
    reference: null,
    client_quartier: "Médine",
    nombre_lignes: 2,
    lignes_a_livrer: 2,
    livraison_commencee: true,
    ...champs,
  };
}

const chemins = (gestes: { texte: string; chemin: string }[]) =>
  gestes.map((geste) => [geste.texte, geste.chemin]);

test("article : la fiche et le journal de ses mouvements", () => {
  const gestes = gestesArticle({
    id: 3,
    code: "SUC-001",
    nom: "Sucre 50 kg",
    unite: "sac",
    archive: false,
  });
  expect(chemins(gestes)).toEqual([
    ["Fiche", "/articles/3"],
    ["Mouvements", "/rapports/mouvements?article=3"],
  ]);
  expect(gestes[1].nom).toBe("Mouvements de SUC-001 Sucre 50 kg");
});

describe("client", () => {
  test("avec les droits : fiche, rapport, nouvelle commande pour lui", () => {
    expect(
      chemins(
        gestesClient(CLIENT, [
          "referentiels.gerer_clients",
          "commandes.saisir_commande",
        ]),
      ),
    ).toEqual([
      ["Fiche", "/clients/7"],
      ["Rapport", "/rapports/client?client=7"],
      ["Nouvelle commande pour Awa Traoré", "/commandes/nouvelle?client=7"],
    ]);
  });

  test("sans droit : le rapport seul", () => {
    expect(chemins(gestesClient(CLIENT, []))).toEqual([
      ["Rapport", "/rapports/client?client=7"],
    ]);
  });

  test("sans session connue : tout, comme le menu", () => {
    expect(gestesClient(CLIENT, null)).toHaveLength(3);
  });
});

describe("commande", () => {
  const TOUS = ["commandes.livrer", "commandes.recevoir_retour"];

  test("ouverte, du livré, avec les droits : ouvrir, livrer, retour", () => {
    expect(chemins(gestesCommande(commande(), TOUS))).toEqual([
      ["Ouvrir", "/commandes/12"],
      ["Livrer", "/commandes/12/livraison"],
      ["Retour", "/commandes/12/retours"],
    ]);
  });

  test("sans droit : ouvrir seul", () => {
    expect(chemins(gestesCommande(commande(), []))).toEqual([
      ["Ouvrir", "/commandes/12"],
    ]);
  });

  test("soldée : plus de « Livrer », comme sur sa fiche", () => {
    const textes = gestesCommande(
      commande({ soldee_le: "2026-12-05T10:00:00Z" }),
      TOUS,
    ).map((geste) => geste.texte);
    expect(textes).toEqual(["Ouvrir", "Retour"]);
  });

  test("rien de livré : pas de « Retour »", () => {
    const textes = gestesCommande(
      commande({ livraison_commencee: false }),
      TOUS,
    ).map((geste) => geste.texte);
    expect(textes).toEqual(["Ouvrir", "Livrer"]);
  });
});
