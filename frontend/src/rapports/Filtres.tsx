import type { FormEvent, ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { CLASSES_CHOIX, nomDuSite, type Site } from "@/stock/donnees";
import { OptionsSites } from "@/stock/OptionsSites";
import { magasins } from "./commun";

/**
 * Le formulaire des filtres d'un rapport, et son seul bouton principal.
 * `apres` vient après « Afficher » : « Effacer les filtres » (E-34).
 */
export function FormulaireRapport({
  onAfficher,
  apres,
  children,
}: {
  onAfficher: () => void;
  apres?: ReactNode;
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
      {apres}
    </form>
  );
}

/**
 * Le refus du serveur qui nomme ce champ (422, `champs`), sous lui (E-34).
 * L'alerte du rapport l'annonce déjà : ici, le message est relié au champ.
 */
function refusDuChamp(id: string, erreur: string | undefined) {
  return {
    attributs: erreur
      ? { "aria-invalid": true as const, "aria-describedby": `${id}-erreur` }
      : {},
    message: erreur && (
      <MessageDeChamp id={`${id}-erreur`}>{erreur}</MessageDeChamp>
    ),
  };
}

export function ChampMagasin({
  id,
  libelle = "Magasin",
  sites,
  valeur,
  erreur,
  onChange,
}: {
  id: string;
  libelle?: string;
  sites: Site[] | undefined;
  valeur: string;
  erreur?: string;
  onChange: (valeur: string) => void;
}) {
  const refus = refusDuChamp(id, erreur);
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{libelle}</Label>
      <select
        id={id}
        className={CLASSES_CHOIX}
        value={valeur}
        {...refus.attributs}
        onChange={(e) => onChange(e.target.value)}
      >
        <OptionsSites sites={sites} choisi={valeur} />
      </select>
      {refus.message}
    </div>
  );
}

/**
 * « Magasin et ses entrepôts » (A-27 ; journal d'E-32, liste des retours
 * d'E-34) : l'identifiant du magasin, ou vide pour tous. Un choix de l'adresse
 * absent de la liste lue garde son option : la liste dit ce que l'écran
 * demande, le serveur juge (comme `OptionsSites`).
 */
export function ChampMagasinEtEntrepots({
  id,
  sites,
  valeur,
  erreur,
  onChange,
}: {
  id: string;
  sites: Site[] | undefined;
  valeur: string;
  erreur?: string;
  onChange: (valeur: string) => void;
}) {
  const lesMagasins = magasins(sites);
  const absent =
    valeur !== "" && !lesMagasins?.some((site) => String(site.id) === valeur);
  const refus = refusDuChamp(id, erreur);
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>Magasin et ses entrepôts</Label>
      <select
        id={id}
        className={CLASSES_CHOIX}
        value={valeur}
        {...refus.attributs}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">Tous les magasins</option>
        {lesMagasins?.map((site) => (
          <option key={site.id} value={site.id}>
            {site.nom}
            {site.archive ? " (archivé)" : ""}
          </option>
        ))}
        {absent && (
          <option value={valeur}>{nomDuSite(sites, Number(valeur))}</option>
        )}
      </select>
      {refus.message}
    </div>
  );
}

export type Auteur = { id: number; identifiant: string };

/**
 * « Auteur » (A-27 ; journal d'E-32, liste des retours d'E-34) : l'identifiant
 * de l'auteur, ou vide pour tout le monde. Un choix de l'adresse absent de la
 * liste lue garde son option : la liste dit ce que l'écran demande, le serveur
 * juge. `erreurDeLecture` : la liste n'a pas pu être lue ; `erreur` : le refus
 * du serveur qui nomme ce filtre.
 */
export function ChampAuteur({
  id,
  auteurs,
  valeur,
  erreurDeLecture,
  erreur,
  onChange,
}: {
  id: string;
  auteurs: Auteur[] | undefined;
  valeur: string;
  erreurDeLecture: string | null;
  erreur?: string;
  onChange: (valeur: string) => void;
}) {
  const absent =
    valeur !== "" && !auteurs?.some((auteur) => String(auteur.id) === valeur);
  const decrit = [
    erreur ? `${id}-refus` : null,
    erreurDeLecture ? `${id}-erreur` : null,
  ].filter(Boolean);
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>Auteur</Label>
      <select
        id={id}
        className={CLASSES_CHOIX}
        value={valeur}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={decrit.length > 0 ? decrit.join(" ") : undefined}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">Tout le monde</option>
        {auteurs?.map((auteur) => (
          <option key={auteur.id} value={auteur.id}>
            {auteur.identifiant}
          </option>
        ))}
        {absent && <option value={valeur}>Auteur n° {valeur}</option>}
      </select>
      {erreur && <MessageDeChamp id={`${id}-refus`}>{erreur}</MessageDeChamp>}
      {erreurDeLecture && (
        <p
          id={`${id}-erreur`}
          role="alert"
          className="text-sm font-semibold text-refus"
        >
          La liste des auteurs n'a pas pu être lue. {erreurDeLecture}
        </p>
      )}
    </div>
  );
}

export function ChampJour({
  id,
  libelle,
  valeur,
  erreur,
  onChange,
}: {
  id: string;
  libelle: string;
  valeur: string;
  erreur?: string;
  onChange: (valeur: string) => void;
}) {
  const refus = refusDuChamp(id, erreur);
  return (
    <div className="space-y-1">
      <Label htmlFor={id}>{libelle}</Label>
      <Input
        id={id}
        type="date"
        value={valeur}
        {...refus.attributs}
        onChange={(e) => onChange(e.target.value)}
      />
      {refus.message}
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
