import { useEffect, useRef, useState } from "react";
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

type Format = "a4" | "a5";
type Apercu = { adresse: string; nom: string; format: Format };

export function ImprimerPdf({
  chemin,
  requete,
  colonnesMasquees,
}: {
  chemin: string;
  requete?: Parameters<typeof lienFichier>[1];
  colonnesMasquees?: readonly string[];
}) {
  const [ouvert, setOuvert] = useState(false);
  const [enCours, setEnCours] = useState(false);
  const [erreur, setErreur] = useState("");
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const envoi = useRef(false);

  useEffect(() => {
    if (apercu) return () => URL.revokeObjectURL(apercu.adresse);
  }, [apercu]);

  async function imprimer(format: Format) {
    if (envoi.current) return;
    setErreur("");
    envoi.current = true;
    setEnCours(true);
    try {
      const reponse = await fetch(
        lienFichier(
          chemin,
          {
            ...requete,
            format,
            colonnes_masquees: colonnesMasquees?.join(","),
          },
          "pdf",
        ),
        { credentials: "same-origin" },
      );
      if (!reponse.ok) {
        const corps: unknown = await reponse.json().catch(() => null);
        setErreur(
          corps
            ? messageErreur(corps)
            : `Le serveur a refusé l'impression (${reponse.status}).`,
        );
        return;
      }
      if (!reponse.headers.get("Content-Type")?.startsWith("application/pdf")) {
        setErreur("Le serveur n'a pas renvoyé de fichier PDF.");
        return;
      }
      const nom =
        reponse.headers
          .get("Content-Disposition")
          ?.match(/filename="([^"]+)"/i)?.[1] ?? `bayala-${format}.pdf`;
      const adresse = URL.createObjectURL(await reponse.blob());
      setApercu({ adresse, nom, format });
    } catch {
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
          if (!choix) setApercu(null);
        }}
      >
        <DialogTrigger asChild>
          <Button type="button" variant="outline">
            Imprimer
          </Button>
        </DialogTrigger>
        <DialogContent className={apercu ? "max-w-5xl" : undefined}>
          <DialogHeader>
            <DialogTitle>Imprimer</DialogTitle>
            <DialogDescription>
              {apercu
                ? "Utilisez le bouton d’impression de l’aperçu."
                : "Choisissez le format du PDF."}
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              disabled={enCours}
              aria-pressed={apercu?.format === "a4"}
              onClick={() => void imprimer("a4")}
            >
              A4
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={enCours}
              aria-pressed={apercu?.format === "a5"}
              onClick={() => void imprimer("a5")}
            >
              A5
            </Button>
            {apercu && (
              <Button asChild variant="outline">
                <a href={apercu.adresse} download={apercu.nom}>
                  Télécharger le PDF
                </a>
              </Button>
            )}
          </div>
          {enCours && <p role="status">Préparation du PDF…</p>}
          {erreur && (
            <p role="alert" className="text-sm font-semibold text-refus">
              {erreur}
            </p>
          )}
          {apercu && (
            <iframe
              src={apercu.adresse}
              title={`Aperçu PDF ${apercu.format.toUpperCase()}`}
              className="h-[65dvh] w-full rounded-md border"
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
