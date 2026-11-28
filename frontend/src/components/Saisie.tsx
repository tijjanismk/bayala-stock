import { useId, type ReactNode, type Ref } from "react";
import { Icone } from "@/components/Icone";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  COUPURE,
  jourEnMots,
  type Article,
  type Refus,
  type Site,
} from "@/pages/saisie";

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
  libelle = "Site",
}: {
  sites: Site[];
  site: Site | undefined;
  onChange: (id: number) => void;
  /** « Magasin » pour une commande (E-3). */
  libelle?: string;
}) {
  const id = useId();
  if (sites.length < 2) return null;
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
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
  onChange,
}: {
  libelle: string;
  /** `null` : aujourd'hui, la date du serveur au moment de l'envoi. */
  jour: string | null;
  aujourdhui: string;
  onChange: (jour: string | null) => void;
}) {
  const id = useId();
  const affiche = jour ?? aujourdhui;
  return (
    <details className="rounded-md border border-input">
      <summary className="flex min-h-11 cursor-pointer flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2">
        <span>
          {libelle} :{" "}
          <strong>
            {affiche === aujourdhui ? "aujourd'hui, " : ""}
            {jourEnMots(affiche)}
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
          value={affiche}
          max={aujourdhui}
          onChange={(evenement) => {
            const choisi = evenement.target.value;
            onChange(!choisi || choisi === aujourdhui ? null : choisi);
          }}
        />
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
        <p
          id={`${id}-erreur`}
          role="alert"
          className="text-sm font-semibold text-refus"
        >
          {erreur}
        </p>
      )}
    </li>
  );
}

/**
 * Message après un envoi qui n'a pas abouti (T249) : saisie figée tant que le
 * serveur n'a pas répondu, refus sinon ; saisie abandonnée.
 */
export function MessageEnvoi({
  refus,
  figee,
  abandonnee,
  geste,
  masculin = false,
  verifier = `Vérifiez au stock avant de ${masculin ? "le" : "la"} refaire.`,
}: {
  refus: Refus | null;
  figee: boolean;
  abandonnee: boolean;
  /** « L'entrée », « La correction », « L'envoi ». */
  geste: string;
  /** Le geste est un nom masculin (« L'envoi », « Le retour », E-7) : les accords suivent. */
  masculin?: boolean;
  /** Où vérifier après un abandon (E-3 : la liste des commandes du client). */
  verifier?: string;
}) {
  const enregistre = masculin ? "enregistré" : "enregistrée";
  if (abandonnee) {
    return (
      <Alert>
        <AlertTitle>Saisie abandonnée</AlertTitle>
        <AlertDescription>
          {geste} est peut-être {enregistre}. {verifier}
        </AlertDescription>
      </Alert>
    );
  }
  if (!refus) return null;
  if (!figee) return <MessageRefus detail={refus.detail} />;
  return (
    <Alert variant="attention">
      <AlertTitle>
        {refus === COUPURE ? "Réponse non reçue" : "Envoi en suspens"}
      </AlertTitle>
      <AlertDescription>
        {refus === COUPURE ? "" : `${refus.detail} `}
        {geste} est peut-être déjà {enregistre}. La saisie est figée : réessayez
        le même envoi, il ne s'enregistrera qu'une fois.
      </AlertDescription>
    </Alert>
  );
}

/** Les deux seuls gestes d'une saisie figée (T249). */
export function BoutonsFiges({
  envoi,
  onReessayer,
  onAbandonner,
}: {
  envoi: boolean;
  onReessayer: () => void;
  onAbandonner: () => void;
}) {
  return (
    <div className="flex flex-wrap gap-2">
      <Button type="button" variant="outline" onClick={onAbandonner}>
        Abandonner cette saisie
      </Button>
      <Button type="button" disabled={envoi} onClick={onReessayer}>
        {envoi ? "Nouvel essai…" : "Réessayer le même envoi"}
      </Button>
    </div>
  );
}
