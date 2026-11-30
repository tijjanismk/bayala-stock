import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { BandeauPoints } from "@/components/formulaire/BandeauPoints";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  changerLaReference,
  type Commande,
  useSuperutilisateur,
} from "@/pages/commandes/commandes";
import { ChampReference, ID_REFERENCE } from "@/pages/commandes/ChampReference";

/**
 * La référence sur la fiche (E-18, ADR 0019). Elle se lit toujours ; avant le
 * figeage elle se change par « Modifier la commande », avec le reste. Sur une
 * commande figée, « Changer la référence » n'est montré qu'au superutilisateur
 * (T561) ; le serveur juge, et son refus se dit sous le champ.
 */
export function ReferenceDeLaCommande({ commande }: { commande: Commande }) {
  const requetes = useQueryClient();
  const superutilisateur = useSuperutilisateur();
  const [ouverte, setOuverte] = useState(false);
  const [texte, setTexte] = useState("");
  const [refus, setRefus] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);
  const [change, setChange] = useState(false);
  const enCours = useRef(false);

  const ouvrir = () => {
    setTexte(commande.reference ?? "");
    setRefus(null);
    setChange(false);
    setOuverte(true);
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (enCours.current) return;
    enCours.current = true;
    setEnvoi(true);
    setRefus(null);
    const issue = await changerLaReference(commande.id, texte);
    enCours.current = false;
    setEnvoi(false);
    if ("enregistre" in issue) {
      requetes.setQueryData(["commandes", commande.id], issue.enregistre);
      void requetes.invalidateQueries({ queryKey: ["commandes", "ouvertes"] });
      setOuverte(false);
      setChange(true);
      return;
    }
    setRefus(issue.refus.detail);
    document.getElementById(ID_REFERENCE)?.focus();
  };

  return (
    <Card aria-labelledby="titre-reference">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h2 id="titre-reference" className="font-semibold">
            Référence
          </h2>
          <p className="break-words">
            {commande.reference ?? (
              <span className="text-muted-foreground">Aucune</span>
            )}
          </p>
        </div>
        {commande.figee_le && superutilisateur && !ouverte && (
          <Button type="button" variant="outline" onClick={ouvrir}>
            Changer la référence
          </Button>
        )}
      </div>
      {change && <p role="status">Référence changée.</p>}
      {ouverte && (
        <form
          onSubmit={enregistrer}
          noValidate
          aria-label="Changer la référence"
          className="space-y-3"
        >
          {refus && (
            <BandeauPoints
              points={[{ cible: ID_REFERENCE, texte: `Référence : ${refus}` }]}
            />
          )}
          <ChampReference
            valeur={texte}
            onChange={setTexte}
            erreur={refus ?? undefined}
            className="max-w-sm"
          />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={envoi}>
              {envoi ? "Enregistrement…" : "Enregistrer la référence"}
            </Button>
            <Button
              type="button"
              variant="outline"
              disabled={envoi}
              onClick={() => setOuverte(false)}
            >
              Annuler
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}
