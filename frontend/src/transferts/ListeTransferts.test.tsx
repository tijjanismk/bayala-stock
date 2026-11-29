import { cleanup, fireEvent, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import {
  afficher,
  DEPOT,
  fauxServeur,
  json,
  MEDINE,
  resume,
  SOGONIKO,
} from "@/transferts/essais";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("un site voit ses arrivées attendues, demandées au serveur pour lui", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": ({ query }) =>
      json(200, {
        elements: query.get("site") === "1" ? [resume(90)] : [],
        total: query.get("site") === "1" ? 1 : 0,
      }),
  });
  afficher("/transferts/arrivees");

  const liste = await screen.findByRole("list", {
    name: "Recevoir un transfert",
  });
  const lien = within(liste).getByRole("link", { name: /Depuis Médine 1/ });
  expect(lien.getAttribute("href")).toBe("/transferts/90/reception");
  expect(lien.textContent).toContain("Envoi ENV-90");
  expect(lien.textContent).toContain("par ibrahim, 2 articles");
  expect(lien.textContent).toContain("En transit");
  expect(
    screen.getByText(
      "Arrivées attendues au magasin Médine et pas encore reçus : 1",
    ),
  ).toBeTruthy();

  const lecture = requetes.find((r) => r.chemin === "/api/transferts")!;
  expect(lecture.query.get("sens")).toBe("arrivees");
  expect(lecture.query.get("etat")).toBe("en_cours");
  expect(lecture.query.get("site")).toBe("1");
});

test("un site voit ses envois en transit, chacun mène au retour à l'expéditeur", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": () =>
      json(200, { elements: [resume(91, MEDINE, SOGONIKO)], total: 1 }),
  });
  afficher("/transferts/envois");

  const lien = await screen.findByRole("link", { name: /Vers Sogoniko/ });
  expect(lien.getAttribute("href")).toBe("/transferts/91/retour");
  const lecture = requetes.find((r) => r.chemin === "/api/transferts")!;
  expect(lecture.query.get("sens")).toBe("envois");
  expect(lecture.query.get("site")).toBe("1");
});

test("changer de site redemande la liste pour ce site ; les sites sans écriture ne s'offrent pas", async () => {
  const requetes = fauxServeur({
    "GET /api/transferts": () => json(200, { elements: [], total: 0 }),
  });
  afficher("/transferts/arrivees");

  await screen.findByText("Aucun envoi n'est en route vers ce site.");
  const choix = screen.getByLabelText("Site") as HTMLSelectElement;
  expect([...choix.options].map((option) => option.value)).toEqual(["1", "2"]);
  fireEvent.change(choix, { target: { value: String(DEPOT.id) } });

  await screen.findByText(/Arrivées attendues au dépôt Médine 1/);
  const sites = requetes
    .filter((r) => r.chemin === "/api/transferts")
    .map((r) => r.query.get("site"));
  expect(sites).toEqual(["1", "2"]);
});

test("un refus du serveur s'affiche en clair", async () => {
  fauxServeur({
    "GET /api/transferts": () =>
      json(403, { detail: "Ce site ne vous est pas autorisé." }),
  });
  afficher("/transferts/arrivees");

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Ce site ne vous est pas autorisé.",
  );
});

test("une panne en lecture de la liste se dit en clair", async () => {
  fauxServeur({
    "GET /api/transferts": () => Promise.reject(new TypeError("coupure")),
  });
  afficher("/transferts/envois");

  expect((await screen.findByRole("alert")).textContent).toContain(
    "Le serveur n'a pas répondu",
  );
});
