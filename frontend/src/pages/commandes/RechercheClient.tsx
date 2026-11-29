import {
  useEffect,
  useId,
  useState,
  type KeyboardEvent,
  type ReactNode,
  type Ref,
} from "react";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { useClientsTrouves, type Client } from "@/pages/commandes/commandes";

/**
 * Le client de la commande (E-3) : recherche par nom, téléphone ou quartier
 * dès deux caractères (règle 6), propositions au clavier comme pour les
 * articles (flèches, Entrée, Échap). Une fois choisi, le client s'affiche
 * avec « Changer ». `apres` reçoit le bouton de création rapide.
 */
export function RechercheClient({
  client,
  onChoisir,
  champ,
  erreur,
  apres,
  idChamp,
  erreurAnnoncee = true,
}: {
  client: Client | null;
  onChoisir: (client: Client | null) => void;
  champ?: Ref<HTMLInputElement>;
  erreur?: string;
  apres?: ReactNode;
  /** L'`id` du champ, pour qu'un lien du bandeau des refus y mène (E-21). */
  idChamp?: string;
  /**
   * L'erreur est une alerte, sauf sur un formulaire dont le bandeau des points
   * à corriger l'annonce déjà (la commande, E-21).
   */
  erreurAnnoncee?: boolean;
}) {
  const id = useId();
  const champId = idChamp ?? `${id}-champ`;
  const [texte, setTexte] = useState("");
  const [actif, setActif] = useState(0);
  const [ferme, setFerme] = useState(false);
  const [tropTot, setTropTot] = useState(false);
  const trouves = useClientsTrouves(texte);
  const cherche = texte.trim().length >= 2;
  const propositions = cherche ? (trouves.data ?? []) : [];
  const ouvert = !ferme && propositions.length > 0;
  const etat = !cherche
    ? null
    : trouves.isError
      ? "La recherche ne répond pas. Vérifiez la connexion, puis retapez."
      : trouves.isFetching && !propositions.length
        ? tropTot
          ? "Recherche en cours : attendez les propositions, puis Entrée."
          : "Recherche en cours…"
        : !ferme && trouves.isSuccess && !propositions.length
          ? `Aucun client ne correspond à « ${texte.trim()} ».`
          : null;

  useEffect(() => {
    if (!ouvert) return;
    document
      .getElementById(`${id}-${actif}`)
      ?.scrollIntoView?.({ block: "nearest" });
  }, [id, actif, ouvert]);

  const choisir = (trouve: Client) => {
    onChoisir(trouve);
    setTexte("");
    setActif(0);
    setTropTot(false);
  };

  const touche = (evenement: KeyboardEvent<HTMLInputElement>) => {
    if (evenement.key === "ArrowDown" && propositions.length) {
      evenement.preventDefault();
      setFerme(false);
      setActif((rang) => (rang + 1) % propositions.length);
    } else if (evenement.key === "ArrowUp" && propositions.length) {
      evenement.preventDefault();
      setFerme(false);
      setActif(
        (rang) => (rang - 1 + propositions.length) % propositions.length,
      );
    } else if (evenement.key === "Escape" && ouvert) {
      evenement.preventDefault();
      setFerme(true);
    } else if (evenement.key === "Enter") {
      evenement.preventDefault();
      const trouve = ouvert ? propositions[actif] : undefined;
      if (trouve) choisir(trouve);
      else if (cherche && trouves.isFetching) setTropTot(true);
    }
  };

  // Le client choisi : une pastille dans la même case, « Changer » à droite
  // (maquette d'E-21). Le nom du bouton contient le mot visible (2.5.3).
  if (client) {
    return (
      <div className="flex min-w-0 flex-col gap-1.5">
        <p className="font-semibold">Client</p>
        <div className="flex min-h-11 items-center justify-between gap-2 rounded-md border border-input bg-bleu-pale py-1 pr-1 pl-3">
          <div className="min-w-0">
            <p className="font-semibold break-words">{client.nom}</p>
            <p className="text-sm text-muted-foreground">
              {[client.quartier, client.telephone].filter(Boolean).join(", ")}
            </p>
          </div>
          <Button
            type="button"
            variant="link"
            aria-label="Changer de client"
            className="px-2"
            onClick={() => onChoisir(null)}
          >
            Changer
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="relative flex min-w-0 flex-col gap-1.5">
      <Label htmlFor={champId}>Client</Label>
      <div className="flex flex-wrap items-start gap-2">
        <Input
          ref={champ}
          id={champId}
          type="search"
          role="combobox"
          autoComplete="off"
          className="min-w-0 flex-1 basis-48"
          aria-autocomplete="list"
          aria-expanded={ouvert}
          aria-controls={`${id}-liste`}
          aria-activedescendant={ouvert ? `${id}-${actif}` : undefined}
          aria-describedby={`${id}-aide${erreur ? ` ${id}-erreur` : ""}`}
          aria-invalid={!!erreur}
          value={texte}
          onChange={(evenement) => {
            setTexte(evenement.target.value);
            setActif(0);
            setFerme(false);
            setTropTot(false);
          }}
          onKeyDown={touche}
        />
        {apres}
      </div>
      <p id={`${id}-aide`} className="text-sm text-muted-foreground">
        Nom, téléphone ou quartier, dès deux lettres.
      </p>
      {erreur && (
        <MessageDeChamp id={`${id}-erreur`} alerte={erreurAnnoncee}>
          {erreur}
        </MessageDeChamp>
      )}
      <ul
        id={`${id}-liste`}
        role="listbox"
        aria-label="Clients trouvés"
        hidden={!ouvert}
        className="absolute inset-x-0 top-[4.75rem] z-10 max-h-72 overflow-y-auto rounded-md border border-input bg-popover shadow-lg"
      >
        {ouvert &&
          propositions.map((trouve, rang) => (
            <li
              key={trouve.id}
              id={`${id}-${rang}`}
              role="option"
              aria-selected={rang === actif}
              className={cn(
                "flex min-h-11 cursor-pointer flex-wrap items-center gap-x-2 px-3 py-2",
                rang === actif && "bg-bleu-pale text-bleu-fonce",
              )}
              onMouseDown={(evenement) => evenement.preventDefault()}
              onClick={() => choisir(trouve)}
            >
              <span className="font-semibold">{trouve.nom}</span>
              <span className="text-sm">
                {[trouve.quartier, trouve.telephone].filter(Boolean).join(", ")}
              </span>
            </li>
          ))}
      </ul>
      <p role="status" className="text-sm empty:hidden">
        {etat}
      </p>
    </div>
  );
}
