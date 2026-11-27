import { useId, type ReactNode, type Ref } from "react";
import { Icone } from "@/components/Icone";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { jourEnMots, type Article, type Site } from "@/pages/saisie";

/**
 * Morceaux communs aux écrans de saisie d'une opération (E-6) : choix du
 * site, date repliée, barre de validation. Sans règle métier.
 */

/**
 * Le site du geste : affiché s'il est seul, choisi dans une liste sinon.
 * La liste ne montre que les sites où l'utilisateur peut écrire.
 */
export function ChoixSite({
  sites,
  site,
  onChange,
}: {
  sites: Site[];
  site: Site | undefined;
  onChange: (id: number) => void;
}) {
  const id = useId();
  if (sites.length < 2) return null;
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>Site</Label>
      <select
        id={id}
        value={site?.id ?? ""}
        onChange={(evenement) => onChange(Number(evenement.target.value))}
        className="flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground"
      >
        {sites.map((choix) => (
          <option key={choix.id} value={choix.id}>
            {choix.nom} ({choix.code})
          </option>
        ))}
      </select>
    </div>
  );
}

/**
 * Date du geste, repliée sur aujourd'hui (règle 4 de docs/interface.md) ; un
 * clic l'ouvre pour antidater. Le serveur dit jusqu'où on peut remonter.
 */
export function DateDuGeste({
  libelle,
  jour,
  aujourdhui,
  erreur,
  onChange,
}: {
  libelle: string;
  jour: string;
  aujourdhui: string;
  erreur?: string;
  onChange: (jour: string) => void;
}) {
  const id = useId();
  return (
    <details className="rounded-md border border-input" open={!!erreur}>
      <summary className="flex min-h-11 cursor-pointer flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2">
        <span>
          {libelle} :{" "}
          <strong>
            {jour === aujourdhui ? "aujourd'hui, " : ""}
            {jourEnMots(jour)}
          </strong>
        </span>
        <span className="text-bleu underline underline-offset-4">
          Changer la date
        </span>
      </summary>
      <div className="space-y-1.5 border-t border-input px-3 py-3">
        <Label htmlFor={id}>{libelle}</Label>
        <Input
          id={id}
          type="date"
          value={jour}
          max={aujourdhui}
          aria-invalid={!!erreur}
          aria-describedby={erreur ? `${id}-erreur` : undefined}
          onChange={(evenement) =>
            onChange(evenement.target.value || aujourdhui)
          }
        />
        {erreur && (
          <p id={`${id}-erreur`} className="text-sm font-semibold text-refus">
            {erreur}
          </p>
        )}
      </div>
    </details>
  );
}

/** Barre de validation en bas de l'écran (règle 3) : résumé et bouton. */
export function BarreValidation({
  resume,
  children,
}: {
  resume: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="pas-a-l-impression sticky bottom-0 -mx-4 flex flex-wrap items-center justify-between gap-3 border-t border-input bg-card px-4 py-3 lg:-mx-6 lg:px-6">
      <p>{resume}</p>
      {children}
    </div>
  );
}

/** Message du refus général, en tête de l'écran ou près du bouton. */
export function MessageRefus({
  detail,
  titre = "Rien n'est enregistré",
}: {
  detail: string;
  titre?: string;
}) {
  return (
    <Alert variant="refus">
      <AlertTitle>{titre}</AlertTitle>
      <AlertDescription>{detail}</AlertDescription>
    </Alert>
  );
}

/**
 * Une ligne saisie : l'article, sa quantité, de quoi la retirer et, sous elle,
 * le refus du serveur (règle 7). Entrée dans la quantité ramène à la
 * recherche ; elle ne valide jamais le formulaire.
 */
export function LigneArticle({
  article,
  quantite,
  erreur,
  champ,
  onQuantite,
  onSuivante,
  onRetirer,
  children,
}: {
  article: Article;
  quantite: string;
  erreur?: string;
  champ: Ref<HTMLInputElement>;
  onQuantite: (quantite: string) => void;
  onSuivante: () => void;
  onRetirer: () => void;
  children?: ReactNode;
}) {
  const id = useId();
  return (
    <li className="space-y-2 border-b border-input py-3 last:border-b-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1 basis-40">
          <p className="font-semibold">{article.nom}</p>
          <p className="text-sm text-muted-foreground">{article.code}</p>
        </div>
        {children}
        <div className="flex items-center gap-2">
          <Label htmlFor={id} className="sr-only">
            Quantité de {article.nom}, en {article.unite}
          </Label>
          <Input
            ref={champ}
            id={id}
            inputMode="decimal"
            autoComplete="off"
            className="w-28 text-right"
            value={quantite}
            aria-invalid={!!erreur}
            aria-describedby={erreur ? `${id}-erreur` : undefined}
            onChange={(evenement) => onQuantite(evenement.target.value)}
            onKeyDown={(evenement) => {
              if (evenement.key !== "Enter") return;
              evenement.preventDefault();
              onSuivante();
            }}
          />
          <span className="text-sm">{article.unite}</span>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label={`Retirer ${article.nom}`}
            onClick={onRetirer}
          >
            <Icone nom="fermer" />
          </Button>
        </div>
      </div>
      {erreur && (
        <p id={`${id}-erreur`} className="text-sm font-semibold text-refus">
          {erreur}
        </p>
      )}
    </li>
  );
}
