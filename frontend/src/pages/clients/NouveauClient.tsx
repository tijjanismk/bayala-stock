import { useNavigate } from "react-router";
import { Page } from "@/coque/Page";
import { FormulaireClient } from "@/pages/clients/FormulaireClient";

/** Nouveau client (E-2) ; une fois enregistré, retour à la liste. */
export function NouveauClient() {
  const naviguer = useNavigate();
  return (
    <Page
      titre="Nouveau client"
      sousTitre="Il sera client de tous les magasins."
      fil={[
        { texte: "Accueil", chemin: "/" },
        { texte: "Clients", chemin: "/clients" },
      ]}
    >
      <FormulaireClient
        onEnregistre={(client) =>
          naviguer("/clients", {
            state: {
              succes: {
                titre: `Client ${client.nom} enregistré.`,
                detail: [client.quartier, client.telephone]
                  .filter(Boolean)
                  .join(", "),
              },
            },
          })
        }
      />
    </Page>
  );
}
