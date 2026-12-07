import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useLocation, useNavigate, useParams } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import {
  CommandesALivrer,
  CommandesSoldees,
} from "@/pages/clients/CommandesDuClient";
import { gestesPermis } from "@/pages/clients/gestes-du-client";
import { InformationsDuClient } from "@/pages/clients/InformationsDuClient";
import {
  FormulaireClient,
  type Client,
} from "@/pages/clients/FormulaireClient";
import {
  ARCHIVAGE_A_L_ECRAN,
  DialogueArchivage,
} from "@/pages/referentiels/DialogueArchivage";
import { enRefus, exiger } from "@/pages/referentiels/erreurs";
import { MessageDeRetour } from "@/pages/referentiels/Formulaire";
import { entierPositif } from "@/stock/donnees";
import { useRetenirOuverte } from "@/coque/palette/derniers";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Clients", chemin: "/clients" },
];

/**
 * Fiche d'un client déjà lu (E-2, `client.html`) : le modifier, l'archiver
 * après confirmation (geste caché tant qu'`ARCHIVAGE_A_L_ECRAN` est à faux,
 * E-37). `suite` (E-42) : ce que la route montre avant le formulaire ; sans
 * le droit de modifier (`modifiable` à faux), ni formulaire ni archivage.
 */
export function FicheClientContenu({
  client,
  suite,
  modifiable = true,
}: {
  client: Client;
  suite?: ReactNode;
  modifiable?: boolean;
}) {
  const naviguer = useNavigate();
  const ici = useLocation();
  const requetes = useQueryClient();

  return (
    <Page titre={client.nom} fil={FIL}>
      <MessageDeRetour />
      {client.archive && (
        <Alert>
          <p>Ce client est archivé.</p>
        </Alert>
      )}
      {suite}
      {suite && modifiable && (
        <h2 className="text-lg font-bold">Modifier la fiche</h2>
      )}
      {modifiable && (
        <FormulaireClient
          key={client.id}
          client={client}
          onEnregistre={(enregistre) =>
            // Garde les filtres de l'adresse (`?site=…&depuis=…`).
            naviguer(ici, {
              replace: true,
              state: {
                succes: { titre: `Client ${enregistre.nom} enregistré.` },
              },
            })
          }
        />
      )}
      {modifiable && ARCHIVAGE_A_L_ECRAN && !client.archive && (
        <DialogueArchivage
          nom={client.nom}
          ouvrir="Archiver ce client…"
          explication="Le client ne sera plus proposé à la saisie d'une commande. Ses commandes et ses rapports restent."
          garder="Garder le client"
          confirmer="Archiver le client"
          archiver={() =>
            exiger(
              api.PATCH("/api/clients/{client_id}", {
                params: { path: { client_id: client.id } },
                body: { archive: true },
              }),
            )
          }
          onArchive={async () => {
            await requetes.invalidateQueries({ queryKey: ["clients"] });
            naviguer("/clients", {
              state: {
                succes: {
                  titre: `Client ${client.nom} archivé.`,
                  detail:
                    "Il n'est plus proposé à la saisie et reste dans les rapports.",
                },
              },
            });
          }}
        />
      )}
    </Page>
  );
}

/**
 * Route `/clients/:id` (E-2) : lit le client par `GET /api/clients/{id}`, archivé
 * compris, puis affiche sa fiche. La requête est sous `["clients", …]` : un
 * enregistrement ou un archivage la rafraîchit. E-42 : avant le formulaire,
 * ses informations, ses commandes à livrer et terminées, et ses gestes, chacun
 * selon son droit.
 */
export function FicheClient() {
  const id = entierPositif(useParams().id);
  const gestes = gestesPermis(useSession()?.moi.droits ?? null);
  const lecture = useQuery({
    queryKey: ["clients", "fiche", id],
    queryFn: () =>
      exiger(
        api.GET("/api/clients/{client_id}", {
          params: { path: { client_id: id ?? 0 } },
        }),
      ),
    enabled: id !== null,
    // Le serveur a répondu (404, 403…) : relire ne changerait rien.
    retry: (essais, erreur) => enRefus(erreur).statut === null && essais < 3,
  });

  useRetenirOuverte("client", lecture.data?.id); // E-44

  if (lecture.data) {
    const client = lecture.data;
    return (
      <FicheClientContenu
        client={client}
        modifiable={gestes.modifier}
        suite={
          <>
            <InformationsDuClient client={client} gestes={gestes} />
            <CommandesALivrer client={client.id} gestes={gestes} />
            <CommandesSoldees client={client.id} gestes={gestes} />
          </>
        }
      />
    );
  }
  const introuvable =
    id === null || (lecture.error && enRefus(lecture.error).statut === 404);
  return (
    <Page titre={introuvable ? "Client inconnu" : "Fiche"} fil={FIL}>
      {introuvable ? (
        <Alert variant="attention">
          <AlertTitle>Client inconnu.</AlertTitle>
          <p>
            Cette adresse ne mène à aucune fiche. Cherchez-la dans la liste.
          </p>
        </Alert>
      ) : lecture.error ? (
        <Alert variant="refus">
          <AlertTitle>La fiche n'a pas pu être lue.</AlertTitle>
          <p>{lecture.error.message}</p>
        </Alert>
      ) : (
        <p role="status">Lecture de la fiche…</p>
      )}
    </Page>
  );
}
