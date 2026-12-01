import type { FormEvent, ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { CLASSES_CHOIX, type Site } from "@/stock/donnees";
import { OptionsSites } from "@/stock/OptionsSites";

/** Le formulaire des filtres d'un rapport, et son seul bouton principal. */
export function FormulaireRapport({
  onAfficher,
  children,
}: {
  onAfficher: () => void;
  children: ReactNode;
}) {
  function envoyer(evenement: FormEvent) {
    evenement.preventDefault();
    onAfficher();
  }
  return (
    <form
      onSubmit={envoyer}
      className="pas-a-l-impression grid grid-cols-1 items-start gap-3 sm:grid-cols-2 lg:grid-cols-4"
    >
      {children}
      <Button type="submit" className="sm:col-span-2 lg:col-span-1 lg:mt-7">
        Afficher
      </Button>
    </form>
  );
}

export function ChampMagasin({
  id,
  libelle = "Magasin",
  sites,
  valeur,
  onChange,
}: {
  id: string;
  libelle?: string;
  sites: Site[] | undefined;
  valeur: string;
  onChange: (valeur: string) => void;
}) {
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{libelle}</Label>
      <select
        id={id}
        className={CLASSES_CHOIX}
        value={valeur}
        onChange={(e) => onChange(e.target.value)}
      >
        <OptionsSites sites={sites} choisi={valeur} />
      </select>
    </div>
  );
}

export function ChampJour({
  id,
  libelle,
  valeur,
  onChange,
}: {
  id: string;
  libelle: string;
  valeur: string;
  onChange: (valeur: string) => void;
}) {
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{libelle}</Label>
      <Input
        id={id}
        type="date"
        value={valeur}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

/** « Regrouper par » : les regroupements que le rapport permet (E-26), ou aucun. */
export function ChampGroupe({
  id,
  options,
  valeur,
  onChange,
}: {
  id: string;
  options: { valeur: string; libelle: string }[];
  valeur: string;
  onChange: (valeur: string) => void;
}) {
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>Regrouper par</Label>
      <select
        id={id}
        className={CLASSES_CHOIX}
        value={valeur}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">Aucun regroupement</option>
        {options.map((option) => (
          <option key={option.valeur} value={option.valeur}>
            {option.libelle}
          </option>
        ))}
      </select>
    </div>
  );
}
