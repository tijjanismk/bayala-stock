import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useEnvoi } from "@/pages/referentiels/envoi";
import { exiger } from "@/pages/referentiels/erreurs";
import { useSaisie } from "@/pages/referentiels/saisie";
import {
  BarreValidation,
  ChampTexte,
  MessageInchange,
  MessageRefus,
} from "@/pages/referentiels/Formulaire";

export type Client = components["schemas"]["ClientSortie"];

const CHAMPS = ["nom", "telephone", "quartier"];

/**
 * Saisie d'un client (E-2, `client.html`) : nom, téléphone, quartier. Vide
 * pour un nouveau client, rempli pour le modifier ; la modification n'envoie
 * que les champs changés (rien si rien n'a changé). `prefixe` distingue les id quand le formulaire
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
  const {
    saisie,
    changes: modifies,
    changer,
  } = useSaisie({
    nom: client?.nom ?? "",
    telephone: client?.telephone ?? "",
    quartier: client?.quartier ?? "",
  });
  const { nom, telephone, quartier } = saisie;
  const [inchange, setInchange] = useState(false);
  const requetes = useQueryClient();
  // Seuls les champs changés depuis le chargement partent (T294).
  const changes = client && modifies;

  const { refus, enCours, envoyer } = useEnvoi({
    cle: ["clients", prefixe],
    prefixe,
    champs: CHAMPS,
    envoyer: (): Promise<Client> =>
      client
        ? exiger(
            api.PATCH("/api/clients/{client_id}", {
              params: { path: { client_id: client.id } },
              body: changes ?? {},
            }),
          )
        : exiger(
            api.POST("/api/clients", { body: { nom, telephone, quartier } }),
          ),
    apres: async (enregistre: Client) => {
      await requetes.invalidateQueries({ queryKey: ["clients"] });
      onEnregistre(enregistre);
    },
  });

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault();
    // En fenêtre, l'envoi ne doit pas remonter au formulaire d'en dessous
    // (React fait traverser les portails aux évènements).
    evenement.stopPropagation();
    const rien = changes !== undefined && Object.keys(changes).length === 0;
    setInchange(rien);
    if (!rien) envoyer();
  }

  const champs = (
    <>
      <ChampTexte
        id={`${prefixe}-nom`}
        libelle="Nom"
        value={nom}
        onChange={(e) => changer("nom", e.target.value)}
        autoComplete="off"
        erreur={refus?.champs.nom}
      />
      <ChampTexte
        id={`${prefixe}-telephone`}
        libelle="Téléphone"
        value={telephone}
        onChange={(e) => changer("telephone", e.target.value)}
        inputMode="tel"
        autoComplete="off"
        erreur={refus?.champs.telephone}
      />
      <ChampTexte
        id={`${prefixe}-quartier`}
        libelle="Quartier"
        value={quartier}
        onChange={(e) => changer("quartier", e.target.value)}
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
      <MessageInchange visible={inchange} />
      {boutons ? (
        <>
          <div className="flex flex-col gap-4">{champs}</div>
          {boutons(enCours)}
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
            <Button type="submit" disabled={enCours}>
              Enregistrer le client
            </Button>
          </BarreValidation>
        </>
      )}
    </form>
  );
}
