import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  enRefus,
  exiger,
  focaliserLeRefus,
} from "@/pages/referentiels/erreurs";
import {
  BarreValidation,
  ChampTexte,
  MessageRefus,
} from "@/pages/referentiels/Formulaire";

export type Client = components["schemas"]["ClientSortie"];

const CHAMPS = ["nom", "telephone", "quartier"];

/**
 * Saisie d'un client (E-2, `client.html`) : nom, téléphone, quartier. Vide
 * pour un nouveau client, rempli pour le modifier ; la modification n'envoie
 * que les champs changés. `prefixe` distingue les id quand le formulaire
 * s'ouvre en fenêtre au-dessus d'un autre (création rapide, T240) ; `boutons`
 * remplace alors la barre de validation de la page.
 */
export function FormulaireClient({
  client,
  onEnregistre,
  prefixe = "client",
  boutons,
}: {
  client?: Client;
  onEnregistre: (client: Client) => void;
  prefixe?: string;
  boutons?: (envoiEnCours: boolean) => ReactNode;
}) {
  const [nom, setNom] = useState(client?.nom ?? "");
  const [telephone, setTelephone] = useState(client?.telephone ?? "");
  const [quartier, setQuartier] = useState(client?.quartier ?? "");
  const requetes = useQueryClient();

  const envoi = useMutation({
    mutationFn: async (): Promise<Client> => {
      if (!client) {
        return exiger(
          api.POST("/api/clients", { body: { nom, telephone, quartier } }),
        );
      }
      const changes = {
        ...(nom !== client.nom && { nom }),
        ...(telephone !== client.telephone && { telephone }),
        ...(quartier !== client.quartier && { quartier }),
      };
      if (Object.keys(changes).length === 0) return client;
      return exiger(
        api.PATCH("/api/clients/{client_id}", {
          params: { path: { client_id: client.id } },
          body: changes,
        }),
      );
    },
    onSuccess: async (enregistre) => {
      await requetes.invalidateQueries({ queryKey: ["clients"] });
      onEnregistre(enregistre);
    },
    onError: (erreur) => focaliserLeRefus(enRefus(erreur), CHAMPS, prefixe),
  });
  const refus = envoi.error ? enRefus(envoi.error) : null;

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault();
    // En fenêtre, l'envoi ne doit pas remonter au formulaire d'en dessous
    // (React fait traverser les portails aux évènements).
    evenement.stopPropagation();
    if (!envoi.isPending) envoi.mutate();
  }

  const champs = (
    <>
      <ChampTexte
        id={`${prefixe}-nom`}
        libelle="Nom"
        value={nom}
        onChange={(e) => setNom(e.target.value)}
        autoComplete="off"
        erreur={refus?.champs.nom}
      />
      <ChampTexte
        id={`${prefixe}-telephone`}
        libelle="Téléphone"
        value={telephone}
        onChange={(e) => setTelephone(e.target.value)}
        inputMode="tel"
        autoComplete="off"
        erreur={refus?.champs.telephone}
      />
      <ChampTexte
        id={`${prefixe}-quartier`}
        libelle="Quartier"
        value={quartier}
        onChange={(e) => setQuartier(e.target.value)}
        autoComplete="off"
        erreur={refus?.champs.quartier}
      />
    </>
  );

  return (
    <form noValidate onSubmit={soumettre} className="space-y-5">
      <MessageRefus
        prefixe={prefixe}
        titre={
          client
            ? "Le client n'est pas modifié."
            : "Le client n'est pas enregistré."
        }
        refus={refus}
        champsAffiches={CHAMPS}
      />
      {boutons ? (
        <>
          <div className="flex flex-col gap-4">{champs}</div>
          {boutons(envoi.isPending)}
        </>
      ) : (
        <>
          <Card className="max-w-xl">{champs}</Card>
          <BarreValidation
            resume={
              <>
                <strong className="text-foreground">
                  {nom.trim() || "Client sans nom"}
                </strong>
                {quartier.trim() && `, ${quartier.trim()}`}
              </>
            }
          >
            <Button type="submit" disabled={envoi.isPending}>
              Enregistrer le client
            </Button>
          </BarreValidation>
        </>
      )}
    </form>
  );
}
