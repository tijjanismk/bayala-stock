import {
  cleanup,
  fireEvent,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { routes } from "@/App";
import { FicheClientContenu } from "@/pages/clients/FicheClient";
import { ListeClients } from "@/pages/clients/ListeClients";
import { NouveauClientRapide } from "@/pages/clients/NouveauClientRapide";
import {
  afficher,
  attendreSousLeChamp,
  reponseJson,
  simulerReseau,
} from "@/pages/referentiels/essais";

// Critères d'E-2 pour les clients, et la création rapide que la saisie de
// commande (E-3) reprendra.

// E-37 : les gestes d'archivage sont cachés à l'écran ; ce fichier garde leurs
// tests, l'interrupteur forcé à vrai. Le cas caché : `archivage-cache.test.tsx`.
vi.mock("@/pages/referentiels/DialogueArchivage", async (original) => ({
  ...(await original<
    typeof import("@/pages/referentiels/DialogueArchivage")
  >()),
  ARCHIVAGE_A_L_ECRAN: true,
}));

const SIDIBE = {
  id: 12,
  code: "CLI-00012",
  nom: "Boutique Sidibé",
  telephone: "76 12 34 56",
  quartier: "Niaréla",
  archive: false,
};
const MAIGA = {
  id: 13,
  nom: "Boutique Maïga",
  telephone: "",
  quartier: "Badalabougou",
  archive: false,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("la recherche des clients part dès deux caractères", async () => {
  const reseau = simulerReseau({
    "GET /api/clients": () =>
      reponseJson(200, { total: 2, elements: [MAIGA, SIDIBE] }),
  });
  afficher(routes, "/clients");
  expect(
    await screen.findByRole("link", { name: "Boutique Sidibé" }),
  ).toHaveProperty("pathname", "/clients/12");

  const champ = screen.getByLabelText("Chercher un client");
  fireEvent.change(champ, { target: { value: "b" } });
  fireEvent.change(champ, { target: { value: "bou" } });

  expect(
    await screen.findByText("2 clients trouvés pour « bou »", {
      selector: "caption",
    }),
  ).toBeDefined();
  const recherches = reseau
    .pour("GET /api/clients")
    .map((r) => new URL(r.url).searchParams.get("recherche"));
  expect(recherches).toEqual([null, "bou"]);
});

test("un nouveau client s'enregistre ; le refus du serveur va sous son champ", async () => {
  let essai = 0;
  const reseau = simulerReseau({
    "POST /api/clients": () =>
      ++essai === 1
        ? reponseJson(422, {
            detail: "« telephone » : Ce champ a 30 caractères au plus.",
            champs: { telephone: "Ce champ a 30 caractères au plus." },
          })
        : reponseJson(201, SIDIBE),
    "GET /api/clients": () => reponseJson(200, { total: 0, elements: [] }),
  });
  const routeur = afficher(routes, "/clients/nouveau");

  fireEvent.change(screen.getByLabelText("Nom"), {
    target: { value: "Boutique Sidibé" },
  });
  fireEvent.change(screen.getByLabelText("Téléphone (facultatif)"), {
    target: { value: "7".repeat(31) },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer le client" }),
  );

  const message = await screen.findByText("Ce champ a 30 caractères au plus.");
  attendreSousLeChamp(message, "client-telephone", "Téléphone");

  fireEvent.change(screen.getByLabelText("Téléphone (facultatif)"), {
    target: { value: "76 12 34 56" },
  });
  fireEvent.change(screen.getByLabelText("Quartier (facultatif)"), {
    target: { value: "Niaréla" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer le client" }),
  );

  expect(
    await screen.findByText("Client Boutique Sidibé enregistré."),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/clients");
  const envois = reseau.pour("POST /api/clients");
  expect(await envois[1].json()).toEqual({
    nom: "Boutique Sidibé",
    telephone: "76 12 34 56",
    quartier: "Niaréla",
  });
});

function afficherFiche() {
  return afficher(
    [
      {
        path: "/clients/:id",
        element: <FicheClientContenu client={SIDIBE} />,
      },
      { path: "/clients", element: <ListeClients /> },
    ],
    "/clients/12",
  );
}

test("l'archivage d'un client se confirme avant d'être envoyé", async () => {
  const reseau = simulerReseau({
    "PATCH /api/clients/12": () =>
      reponseJson(200, { ...SIDIBE, archive: true }),
    "GET /api/clients": () => reponseJson(200, { total: 0, elements: [] }),
  });
  const routeur = afficherFiche();

  fireEvent.click(screen.getByRole("button", { name: "Archiver ce client…" }));
  const fenetre = await screen.findByRole("dialog", {
    name: "Archiver Boutique Sidibé ?",
  });
  expect(reseau.recues).toHaveLength(0);

  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Garder le client" }),
  );
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(reseau.recues).toHaveLength(0);

  fireEvent.click(screen.getByRole("button", { name: "Archiver ce client…" }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Archiver le client",
    }),
  );

  expect(
    await screen.findByText("Client Boutique Sidibé archivé."),
  ).toBeDefined();
  expect(routeur.state.location.pathname).toBe("/clients");
  const [envoi] = reseau.pour("PATCH /api/clients/12");
  expect(await envoi.json()).toEqual({ archive: true });
});

test("la modification d'un client n'envoie que ce qui change", async () => {
  const reseau = simulerReseau({
    "PATCH /api/clients/12": () =>
      reponseJson(200, { ...SIDIBE, quartier: "Hippodrome" }),
  });
  afficherFiche();

  fireEvent.change(screen.getByLabelText("Quartier (facultatif)"), {
    target: { value: "Hippodrome" },
  });
  fireEvent.click(
    screen.getByRole("button", { name: "Enregistrer le client" }),
  );

  expect(
    await screen.findByText("Client Boutique Sidibé enregistré."),
  ).toBeDefined();
  const [envoi] = reseau.pour("PATCH /api/clients/12");
  expect(await envoi.json()).toEqual({ quartier: "Hippodrome" });
});

test("la création rapide rend le client à l'écran d'en dessous sans le soumettre", async () => {
  simulerReseau({
    "POST /api/clients": () => reponseJson(201, MAIGA),
  });
  const onCree = vi.fn();
  const soumissionDessous = vi.fn((e: React.FormEvent) => e.preventDefault());
  afficher(
    [
      {
        path: "/",
        element: (
          <form onSubmit={soumissionDessous}>
            <NouveauClientRapide onCree={onCree} />
          </form>
        ),
      },
    ],
    "/",
  );

  const bouton = screen.getByRole("button", { name: "Nouveau client" });
  fireEvent.click(bouton);
  const fenetre = await screen.findByRole("dialog", { name: "Nouveau client" });
  fireEvent.change(within(fenetre).getByLabelText("Nom"), {
    target: { value: "Boutique Maïga" },
  });
  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Enregistrer le client" }),
  );

  await waitFor(() => expect(onCree).toHaveBeenCalledWith(MAIGA));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(soumissionDessous).not.toHaveBeenCalled();
  await waitFor(() => expect(document.activeElement).toBe(bouton));
});

// Relecture d'E-2 (parent, 2026-11-27).

function afficherRapide(onCree: (client: unknown) => void) {
  afficher(
    [{ path: "/", element: <NouveauClientRapide onCree={onCree} /> }],
    "/",
  );
  fireEvent.click(screen.getByRole("button", { name: "Nouveau client" }));
  return screen.findByRole("dialog", { name: "Nouveau client" });
}

test("un refus dans la création rapide reste dans la fenêtre, sous son champ", async () => {
  simulerReseau({
    "POST /api/clients": () =>
      reponseJson(422, {
        detail: "« nom » : Ce champ ne peut pas être vide.",
        champs: { nom: "Ce champ ne peut pas être vide." },
      }),
  });
  const onCree = vi.fn();
  const fenetre = await afficherRapide(onCree);

  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Enregistrer le client" }),
  );

  const message = await within(fenetre).findByText(
    "Ce champ ne peut pas être vide.",
  );
  attendreSousLeChamp(message, "client-rapide-nom", "Nom");
  await waitFor(() =>
    expect(document.activeElement).toBe(within(fenetre).getByLabelText("Nom")),
  );
  expect(screen.getByRole("dialog")).toBeDefined();
  expect(onCree).not.toHaveBeenCalled();
});

test("pendant l'envoi de la création rapide, « Annuler » est inactif", async () => {
  let repondre: (reponse: Response) => void = () => {};
  simulerReseau({
    "POST /api/clients": () =>
      new Promise<Response>((resoudre) => {
        repondre = resoudre;
      }),
  });
  const onCree = vi.fn();
  const fenetre = await afficherRapide(onCree);
  fireEvent.change(within(fenetre).getByLabelText("Nom"), {
    target: { value: "Boutique Maïga" },
  });

  fireEvent.click(
    within(fenetre).getByRole("button", { name: "Enregistrer le client" }),
  );

  const annuler = within(fenetre).getByRole("button", { name: "Annuler" });
  await waitFor(() => expect(annuler).toHaveProperty("disabled", true));
  fireEvent.keyDown(fenetre, { key: "Escape" });
  expect(screen.getByRole("dialog")).toBeDefined();

  repondre(reponseJson(201, MAIGA));
  await waitFor(() => expect(onCree).toHaveBeenCalledWith(MAIGA));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});
