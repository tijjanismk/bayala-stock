import { useIsMutating } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  FormulaireClient,
  type Client,
} from "@/pages/clients/FormulaireClient";

/**
 * Création rapide d'un client, en fenêtre, sans quitter l'écran d'en dessous
 * (E-2, pour la saisie de commande d'E-3 ; T240). Le client enregistré est
 * rendu à l'appelant par `onCree`, puis la fenêtre se ferme et le focus
 * revient au bouton qui l'a ouverte.
 */
export function NouveauClientRapide({
  onCree,
  texteBouton = "Nouveau client",
}: {
  onCree: (client: Client) => void;
  texteBouton?: string;
}) {
  const [ouverte, setOuverte] = useState(false);
  // Pendant l'envoi, la fenêtre reste ouverte : le client sera créé de toute
  // façon, et rendu par `onCree`.
  const enCours =
    useIsMutating({ mutationKey: ["clients", "client-rapide"] }) > 0;
  return (
    <Dialog
      open={ouverte}
      onOpenChange={(valeur) => {
        if (!enCours) setOuverte(valeur);
      }}
    >
      <DialogTrigger asChild>
        <Button type="button" variant="outline">
          {texteBouton}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Nouveau client</DialogTitle>
          <DialogDescription>
            Il sera client de tous les magasins.
          </DialogDescription>
        </DialogHeader>
        <FormulaireClient
          prefixe="client-rapide"
          onEnregistre={(client) => {
            setOuverte(false);
            onCree(client);
          }}
          boutons={(envoiEnCours) => (
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <DialogClose asChild>
                <Button type="button" variant="outline" disabled={envoiEnCours}>
                  Annuler
                </Button>
              </DialogClose>
              <Button type="submit" disabled={envoiEnCours}>
                {envoiEnCours ? "Enregistrement…" : "Enregistrer le client"}
              </Button>
            </div>
          )}
        />
      </DialogContent>
    </Dialog>
  );
}
