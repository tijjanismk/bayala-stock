import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { lienFichier, MESSAGE_RESEAU, messageErreur } from "@/stock/donnees";

export function ImprimerPdf({
  chemin,
  requete,
}: {
  chemin: string;
  requete?: Parameters<typeof lienFichier>[1];
}) {
  const [ouvert, setOuvert] = useState(false);
  const [enCours, setEnCours] = useState(false);
  const [erreur, setErreur] = useState("");
  const envoi = useRef(false);

  async function imprimer(format: "a4" | "a5") {
    if (envoi.current) return;
    setErreur("");
    // L'ouverture doit rester dans le clic, avant la réponse du serveur.
    const onglet = window.open("about:blank", "_blank");
    if (!onglet) {
      setErreur(
        "Le navigateur a bloqué l'onglet. Autorisez son ouverture pour imprimer.",
      );
      return;
    }
    onglet.opener = null;
    envoi.current = true;
    setEnCours(true);
    try {
      const reponse = await fetch(
        lienFichier(chemin, { ...requete, format }, "pdf"),
        { credentials: "same-origin" },
      );
      if (!reponse.ok) {
        const corps: unknown = await reponse.json().catch(() => null);
        setErreur(
          corps
            ? messageErreur(corps)
            : `Le serveur a refusé l'impression (${reponse.status}).`,
        );
        onglet.close();
        return;
      }
      if (!reponse.headers.get("Content-Type")?.startsWith("application/pdf")) {
        setErreur("Le serveur n'a pas renvoyé de fichier PDF.");
        onglet.close();
        return;
      }
      if (!onglet.closed) {
        const adresse = URL.createObjectURL(await reponse.blob());
        onglet.location.href = adresse;
        window.setTimeout(() => URL.revokeObjectURL(adresse), 60_000);
      }
      setOuvert(false);
    } catch {
      onglet.close();
      setErreur(MESSAGE_RESEAU);
    } finally {
      envoi.current = false;
      setEnCours(false);
    }
  }

  return (
    <div className="pas-a-l-impression">
      <Dialog
        open={ouvert}
        onOpenChange={(choix) => {
          if (envoi.current) return;
          setErreur("");
          setOuvert(choix);
        }}
      >
        <DialogTrigger asChild>
          <Button type="button" variant="outline">
            Imprimer
          </Button>
        </DialogTrigger>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Imprimer</DialogTitle>
            <DialogDescription>Choisissez le format du PDF.</DialogDescription>
          </DialogHeader>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              disabled={enCours}
              onClick={() => void imprimer("a4")}
            >
              A4
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={enCours}
              onClick={() => void imprimer("a5")}
            >
              A5
            </Button>
          </div>
          {enCours && <p role="status">Préparation du PDF…</p>}
          {erreur && (
            <p role="alert" className="text-sm font-semibold text-refus">
              {erreur}
            </p>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
