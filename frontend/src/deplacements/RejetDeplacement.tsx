import { useId, useRef, useState, type RefObject } from "react";
import { api } from "@/api/client";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { MessageRefus } from "@/components/formulaire/MessageEnvoi";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { DeplacementDetail } from "@/deplacements/donnees";
import { envoyerGeste } from "@/pages/saisie";

type Arret =
  | { genre: "motif"; message: string }
  | { genre: "refus"; detail: string }
  | { genre: "sans-reponse" };

/**
 * Fenêtre « Rejeter » d'un brouillon (E-29, ADR 0024), montrée à qui a le
 * droit de valider. Elle est la confirmation d'un geste définitif (règle 5) :
 * rien ne part avant « Confirmer le rejet ». Le motif est jugé par le serveur
 * (vide, trop long), dont le refus se dit sous le champ. Le rejet n'a pas de
 * clé : le renvoyer est sans risque, un déplacement rejeté ne se rejette plus
 * (T826) ; après une réponse non reçue, l'écran relit le déplacement.
 */
export function RejetDeplacement({
  ouverte,
  onOuverte,
  deplacement,
  onRejete,
  onSansSucces,
  retour,
}: {
  ouverte: boolean;
  onOuverte: (ouverte: boolean) => void;
  deplacement: DeplacementDetail;
  onRejete: (rendu: DeplacementDetail) => void;
  /** Refus ou réponse non reçue : l'état a pu changer, l'écran le relit. */
  onSansSucces: () => void;
  /** Le bouton qui ouvre la fenêtre : il reprend le focus à la fermeture. */
  retour: RefObject<HTMLButtonElement | null>;
}) {
  const id = useId();
  const [motif, setMotif] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const [arret, setArret] = useState<Arret | null>(null);
  // Un double appui part avant que l'état « envoi » soit relu : on le retient ici.
  const enCours = useRef(false);
  const champ = useRef<HTMLTextAreaElement>(null);
  const erreurMotif = arret?.genre === "motif" ? arret.message : undefined;

  const confirmer = async () => {
    if (enCours.current) return;
    enCours.current = true;
    setEnvoi(true);
    setArret(null);
    const resultat = await envoyerGeste(() =>
      api.POST("/api/deplacements/{deplacement_id}/rejet", {
        params: { path: { deplacement_id: deplacement.id } },
        body: { motif },
      }),
    );
    enCours.current = false;
    setEnvoi(false);
    if ("enregistre" in resultat) {
      onRejete(resultat.enregistre);
      return;
    }
    const { refus, statut } = resultat;
    const surLeMotif = refus.champs?.motif;
    if (surLeMotif) {
      setArret({ genre: "motif", message: surLeMotif });
      champ.current?.focus();
      return;
    }
    setArret(
      statut === 0 || statut >= 500
        ? { genre: "sans-reponse" }
        : { genre: "refus", detail: refus.detail },
    );
    onSansSucces();
  };

  return (
    <Dialog open={ouverte} onOpenChange={onOuverte}>
      <DialogContent
        onCloseAutoFocus={(evenement) => {
          if (!retour.current) return;
          evenement.preventDefault();
          retour.current.focus();
        }}
      >
        <DialogHeader>
          <DialogTitle>Rejeter le déplacement {deplacement.numero}</DialogTitle>
          <DialogDescription>
            De {deplacement.origine_nom} vers {deplacement.destination_nom}.
            Aucun stock ne bouge. Un déplacement rejeté ne se modifie plus et ne
            se valide plus ; il est gardé avec son motif.
          </DialogDescription>
        </DialogHeader>
        {arret?.genre === "refus" && <MessageRefus detail={arret.detail} />}
        {arret?.genre === "sans-reponse" && (
          <Alert variant="attention">
            <AlertTitle>Réponse non reçue</AlertTitle>
            <AlertDescription>
              Le rejet est peut-être déjà enregistré : l'écran relit le
              déplacement. S'il est encore en brouillon, confirmez de nouveau ;
              un déplacement ne se rejette qu'une fois.
            </AlertDescription>
          </Alert>
        )}
        <form
          className="space-y-1.5"
          onSubmit={(evenement) => evenement.preventDefault()}
        >
          <Label htmlFor={`${id}-motif`}>Motif</Label>
          <p id={`${id}-motif-aide`} className="text-sm text-muted-foreground">
            Obligatoire. Exemple : « Quantités à revoir avec l'entrepôt. »
          </p>
          <Textarea
            ref={champ}
            id={`${id}-motif`}
            value={motif}
            aria-invalid={erreurMotif ? true : undefined}
            aria-describedby={`${id}-motif-aide${erreurMotif ? ` ${id}-motif-erreur` : ""}`}
            onChange={(evenement) => {
              setMotif(evenement.target.value);
              if (erreurMotif) setArret(null);
            }}
          />
          {erreurMotif && (
            <MessageDeChamp id={`${id}-motif-erreur`} alerte>
              {erreurMotif}
            </MessageDeChamp>
          )}
        </form>
        <DialogFooter>
          <DialogClose asChild>
            <Button type="button" variant="outline">
              Ne pas rejeter
            </Button>
          </DialogClose>
          <Button
            type="button"
            disabled={envoi}
            onClick={() => void confirmer()}
          >
            {envoi ? "Rejet…" : "Confirmer le rejet"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
