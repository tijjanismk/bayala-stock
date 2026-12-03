import { useRef, useState, type RefObject } from "react";
import { api } from "@/api/client";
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
import type { InventaireDetail } from "@/inventaires/donnees";
import { envoyerGeste } from "@/pages/saisie";

type Arret = { genre: "refus"; detail: string } | { genre: "sans-reponse" };

/**
 * Fenêtre « Clore l'inventaire » (E-33, ADR 0025), montrée à qui a le droit de
 * valider. Elle est la confirmation d'un geste définitif (règle 5) : rien ne
 * part avant « Confirmer la clôture ». La clôture n'a pas de clé : un
 * inventaire clos ne se clôt plus, le serveur refuse la seconde (T872) ; après
 * un refus ou une réponse non reçue, l'écran relit l'inventaire.
 */
export function ClotureInventaire({
  ouverte,
  onOuverte,
  inventaire,
  onClos,
  onSansSucces,
  retour,
}: {
  ouverte: boolean;
  onOuverte: (ouverte: boolean) => void;
  inventaire: InventaireDetail;
  onClos: (rendu: InventaireDetail) => void;
  /** Refus ou réponse non reçue : l'état a pu changer, l'écran le relit. */
  onSansSucces: () => void;
  /** Le bouton qui ouvre la fenêtre : il reprend le focus à la fermeture. */
  retour: RefObject<HTMLButtonElement | null>;
}) {
  const [envoi, setEnvoi] = useState(false);
  const [arret, setArret] = useState<Arret | null>(null);
  // Un double appui part avant que l'état « envoi » soit relu : on le retient ici.
  const enCours = useRef(false);

  const confirmer = async () => {
    if (enCours.current) return;
    enCours.current = true;
    setEnvoi(true);
    setArret(null);
    const resultat = await envoyerGeste(() =>
      api.POST("/api/inventaires/{inventaire_id}/cloture", {
        params: { path: { inventaire_id: inventaire.id } },
      }),
    );
    enCours.current = false;
    setEnvoi(false);
    if ("enregistre" in resultat) {
      onClos(resultat.enregistre);
      return;
    }
    const { refus, statut } = resultat;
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
          // Clos, le bouton a disparu : la fiche pose le focus sur son annonce,
          // et la fenêtre ne le reprend pas pour le rendre à la page.
          evenement.preventDefault();
          retour.current?.focus();
        }}
      >
        <DialogHeader>
          <DialogTitle>Clore l'inventaire {inventaire.numero}</DialogTitle>
          <DialogDescription>
            {inventaire.site_nom}. Un inventaire clos ne change plus : ni
            comptage, ni validation. Ses lignes non validées sont gardées telles
            quelles ; elles ne touchent pas au stock.
          </DialogDescription>
        </DialogHeader>
        {arret?.genre === "refus" && (
          <MessageRefus
            detail={arret.detail}
            titre="L'inventaire n'est pas clos"
          />
        )}
        {arret?.genre === "sans-reponse" && (
          <Alert variant="attention">
            <AlertTitle>Réponse non reçue</AlertTitle>
            <AlertDescription>
              La clôture est peut-être déjà enregistrée : l'écran relit
              l'inventaire. S'il est encore ouvert, confirmez de nouveau ; un
              inventaire ne se clôt qu'une fois.
            </AlertDescription>
          </Alert>
        )}
        <DialogFooter>
          <DialogClose asChild>
            <Button type="button" variant="outline">
              Ne pas clore
            </Button>
          </DialogClose>
          <Button
            type="button"
            disabled={envoi}
            onClick={() => void confirmer()}
          >
            {envoi ? "Clôture…" : "Confirmer la clôture"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
