import { useState } from "react";
import { Alert, AlertTitle } from "@/components/ui/alert";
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
import { useEnvoi } from "@/pages/referentiels/envoi";

/**
 * Interrupteur des gestes d'archivage à l'écran (E-37, porteur, 2026-12-04) :
 * à faux, les fiches d'article, de client et de site ne montrent plus leur
 * bouton « Archiver… ». Le serveur garde ses routes, les listes disent toujours
 * l'état « archivé ». Le remettre à vrai rétablit les trois boutons.
 */
export const ARCHIVAGE_A_L_ECRAN: boolean = false;

/**
 * Archivage confirmé avant d'être envoyé (E-2, `client.html`) : le premier
 * bouton n'ouvre que la fenêtre ; seul « Archiver… » de la fenêtre envoie.
 * Un refus du serveur (stock restant, commande non soldée) s'y affiche.
 */
export function DialogueArchivage({
  nom,
  ouvrir,
  explication,
  garder,
  confirmer,
  archiver,
  onArchive,
}: {
  nom: string;
  ouvrir: string;
  explication: string;
  garder: string;
  confirmer: string;
  archiver: () => Promise<unknown>;
  onArchive: () => void;
}) {
  const [ouverte, setOuverte] = useState(false);
  const { refus, enCours, envoyer, oublier } = useEnvoi({
    cle: ["archivage"],
    prefixe: "archivage",
    envoyer: archiver,
    apres: () => {
      setOuverte(false);
      onArchive();
    },
  });

  return (
    <Dialog
      open={ouverte}
      onOpenChange={(valeur) => {
        // Pendant l'envoi, la fenêtre reste ouverte : l'archivage partira
        // de toute façon, l'écran doit le dire.
        if (enCours) return;
        setOuverte(valeur);
        if (!valeur) oublier();
      }}
    >
      <DialogTrigger asChild>
        <Button type="button" variant="outline">
          {ouvrir}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Archiver {nom} ?</DialogTitle>
          <DialogDescription>{explication}</DialogDescription>
        </DialogHeader>
        {refus && (
          <Alert variant="refus" id="archivage-refus" tabIndex={-1}>
            <AlertTitle>L'archivage est refusé.</AlertTitle>
            <p>{refus.message}</p>
          </Alert>
        )}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <DialogClose asChild>
            <Button type="button" variant="outline" disabled={enCours}>
              {garder}
            </Button>
          </DialogClose>
          <Button
            type="button"
            variant="destructive"
            disabled={enCours}
            onClick={envoyer}
          >
            {confirmer}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
