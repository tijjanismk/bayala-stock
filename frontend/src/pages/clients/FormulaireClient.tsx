import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Champ } from "@/components/formulaire/Champ";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useEnvoi } from "@/pages/referentiels/envoi";
import { exiger } from "@/pages/referentiels/erreurs";
import { useSaisie } from "@/pages/referentiels/saisie";
import {
  MessageInchange,
  RefusDuFormulaire,
} from "@/pages/referentiels/Formulaire";

export type Client = components["schemas"]["ClientSortie"];

const LIBELLES = { nom: "Nom", telephone: "Téléphone", quartier: "Quartier" };
const CHAMPS = Object.keys(LIBELLES);

/**
 * Saisie d'un client (E-2, refaite en E-22 : `formulaires/client.html`) : nom, téléphone, quartier. Vide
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

  // Nom sur toute la largeur, puis téléphone et quartier côte à côte dès
  // 768 px (`formulaires/client.html`) ; en fenêtre, une seule colonne.
  const champs = (
    <div
      className={
        boutons ? "grid gap-4" : "grid gap-4 md:grid-cols-2 md:items-start"
      }
    >
      <Champ
        id={`${prefixe}-nom`}
        libelle="Nom"
        erreur={refus?.champs.nom}
        className={boutons ? undefined : "md:col-span-2"}
      >
        {(attributs) => (
          <Input
            {...attributs}
            value={nom}
            onChange={(e) => changer("nom", e.target.value)}
            autoComplete="off"
          />
        )}
      </Champ>
      <Champ
        id={`${prefixe}-telephone`}
        libelle="Téléphone"
        facultatif
        erreur={refus?.champs.telephone}
      >
        {(attributs) => (
          <Input
            {...attributs}
            value={telephone}
            onChange={(e) => changer("telephone", e.target.value)}
            inputMode="tel"
            autoComplete="off"
          />
        )}
      </Champ>
      <Champ
        id={`${prefixe}-quartier`}
        libelle="Quartier"
        facultatif
        erreur={refus?.champs.quartier}
      >
        {(attributs) => (
          <Input
            {...attributs}
            value={quartier}
            onChange={(e) => changer("quartier", e.target.value)}
            autoComplete="off"
          />
        )}
      </Champ>
    </div>
  );

  return (
    <form noValidate onSubmit={soumettre} className="space-y-5">
      <RefusDuFormulaire
        prefixe={prefixe}
        titre={
          client
            ? "Le client n'est pas modifié."
            : "Le client n'est pas enregistré."
        }
        refus={refus}
        libelles={LIBELLES}
      />
      <MessageInchange visible={inchange} />
      {boutons ? (
        <>
          {champs}
          {boutons(enCours)}
        </>
      ) : (
        <>
          <Card className="max-w-3xl">{champs}</Card>
          <BarreValidation
            fixe={!client}
            resume={
              <>
                <strong className="text-foreground">
                  {nom.trim() || "Nom à saisir"}
                </strong>
                {quartier.trim() && `, ${quartier.trim()}`}
              </>
            }
          >
            <Button type="submit" disabled={enCours}>
              {enCours ? "Enregistrement…" : "Enregistrer le client"}
            </Button>
          </BarreValidation>
        </>
      )}
    </form>
  );
}
