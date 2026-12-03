import { useId, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Page } from "@/coque/Page";
import { cheminRetours } from "@/pages/commandes/retour";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Retours", chemin: "/retours" },
];

/**
 * « Enregistrer un retour » (E-5, T337 ; à `/retours/nouveau` depuis E-34,
 * `/retours` étant la liste des retours) : l'API ne liste pas les livraisons
 * toutes commandes confondues (maquette `retours.html`) ; on part du numéro
 * de la commande, puis de sa livraison.
 */
export function RetourParCommande() {
  const id = useId();
  const navigate = useNavigate();
  const [numero, setNumero] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);

  const ouvrir = (evenement: FormEvent) => {
    evenement.preventDefault();
    const texte = numero.replace(/\s/g, "").replace(/^n°/i, "");
    const commande = Number(texte);
    if (!/^\d+$/.test(texte) || commande <= 0) {
      setErreur("Tapez le numéro de la commande, en chiffres, par exemple 42.");
      return;
    }
    navigate(cheminRetours(commande));
  };

  return (
    <Page
      titre="Enregistrer un retour"
      fil={FIL}
      sousTitre="Un retour part de la livraison d'où vient la marchandise rendue : ouvrez d'abord sa commande."
    >
      <Card className="max-w-md">
        <form onSubmit={ouvrir} className="space-y-3" noValidate>
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-numero`}>Numéro de la commande</Label>
            <Input
              id={`${id}-numero`}
              inputMode="numeric"
              autoComplete="off"
              value={numero}
              aria-invalid={!!erreur}
              aria-describedby={erreur ? `${id}-erreur` : undefined}
              onChange={(evenement) => {
                setNumero(evenement.target.value);
                setErreur(null);
              }}
            />
            {erreur && (
              <p
                id={`${id}-erreur`}
                role="alert"
                className="text-sm font-semibold text-refus"
              >
                {erreur}
              </p>
            )}
          </div>
          <Button type="submit">Voir les livraisons</Button>
        </form>
      </Card>
    </Page>
  );
}
