import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Page } from "@/coque/Page";
import {
  FormulaireClient,
  type Client,
} from "@/pages/clients/FormulaireClient";
import { DialogueArchivage } from "@/pages/referentiels/DialogueArchivage";
import { exiger } from "@/pages/referentiels/erreurs";
import { MessageDeRetour } from "@/pages/referentiels/Formulaire";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Clients", chemin: "/clients" },
];

/**
 * Fiche d'un client déjà lu (E-2, `client.html`) : le modifier, l'archiver
 * après confirmation.
 */
export function FicheClientContenu({ client }: { client: Client }) {
  const naviguer = useNavigate();
  const requetes = useQueryClient();

  return (
    <Page titre={client.nom} sousTitre="Client de tous les magasins" fil={FIL}>
      <MessageDeRetour />
      {client.archive && (
        <Alert>
          <p>
            Ce client est archivé : il n'est plus proposé à la saisie d'une
            commande. Ses commandes et ses rapports restent.
          </p>
        </Alert>
      )}
      <FormulaireClient
        key={client.id}
        client={client}
        onEnregistre={(enregistre) =>
          naviguer(".", {
            replace: true,
            state: {
              succes: { titre: `Client ${enregistre.nom} enregistré.` },
            },
          })
        }
      />
      {!client.archive && (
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
