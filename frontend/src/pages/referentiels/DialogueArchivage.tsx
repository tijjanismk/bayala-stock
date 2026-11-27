import { useMutation } from "@tanstack/react-query";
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
import { enRefus } from "@/pages/referentiels/erreurs";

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
  const envoi = useMutation({
    mutationFn: archiver,
    onSuccess: () => {
      setOuverte(false);
      onArchive();
    },
  });
  const refus = envoi.error ? enRefus(envoi.error) : null;

  return (
    <Dialog
      open={ouverte}
      onOpenChange={(valeur) => {
        setOuverte(valeur);
        if (!valeur) envoi.reset();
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
          <Alert variant="refus">
            <AlertTitle>L'archivage est refusé.</AlertTitle>
            <p>{refus.message}</p>
          </Alert>
        )}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <DialogClose asChild>
            <Button type="button" variant="outline">
              {garder}
            </Button>
          </DialogClose>
          <Button
            type="button"
            variant="destructive"
            disabled={envoi.isPending}
            onClick={() => envoi.mutate()}
          >
            {confirmer}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
