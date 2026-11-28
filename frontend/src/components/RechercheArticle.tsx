import {
  useEffect,
  useId,
  useState,
  type KeyboardEvent,
  type Ref,
} from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { useArticlesTrouves, type Article } from "@/pages/saisie";

/**
 * Champ « Ajouter un article » des écrans de saisie (E-6, T243) : recherche
 * par code ou par nom dès deux caractères (règle 6 de docs/interface.md),
 * propositions en liste (motif « combobox » de l'ARIA), au clavier : flèches
 * pour parcourir, Entrée pour choisir, Échap pour fermer.
 */
export function RechercheArticle({
  onChoisir,
  champ,
  libelle = "Ajouter un article",
  aide = "Code ou nom, dès deux lettres. Entrée choisit, puis la quantité.",
}: {
  onChoisir: (article: Article) => void;
  champ?: Ref<HTMLInputElement>;
  /** Textes du champ ; les rapports (E-10) s'en servent comme filtre. */
  libelle?: string;
  aide?: string;
}) {
  const id = useId();
  const [texte, setTexte] = useState("");
  const [actif, setActif] = useState(0);
  const [ferme, setFerme] = useState(false);
  const [tropTot, setTropTot] = useState(false);
  const trouves = useArticlesTrouves(texte);
  const propositions = texte.trim().length >= 2 ? (trouves.data ?? []) : [];
  const ouvert = !ferme && propositions.length > 0;
  const cherche = texte.trim().length >= 2;
  const rien = !ferme && cherche && trouves.isSuccess && !propositions.length;
  const etat = !cherche
    ? null
    : trouves.isError
      ? "La recherche ne répond pas. Vérifiez la connexion, puis retapez."
      : trouves.isFetching && !propositions.length
        ? tropTot
          ? "Recherche en cours : attendez les propositions, puis Entrée."
          : "Recherche en cours…"
        : rien
          ? `Aucun article ne correspond à « ${texte.trim()} ».`
          : null;

  // L'option active reste visible quand on la déplace aux flèches.
  useEffect(() => {
    if (!ouvert) return;
    document
      .getElementById(`${id}-${actif}`)
      ?.scrollIntoView?.({ block: "nearest" });
  }, [id, actif, ouvert]);

  const choisir = (article: Article) => {
    onChoisir(article);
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
      // Entrée ne valide jamais le formulaire depuis ce champ.
      evenement.preventDefault();
      const article = ouvert ? propositions[actif] : undefined;
      if (article) choisir(article);
      else if (cherche && trouves.isFetching) setTropTot(true);
    }
  };

  return (
    <div className="relative space-y-1.5">
      <Label htmlFor={`${id}-champ`}>{libelle}</Label>
      <Input
        ref={champ}
        id={`${id}-champ`}
        type="search"
        role="combobox"
        autoComplete="off"
        aria-autocomplete="list"
        aria-expanded={ouvert}
        aria-controls={`${id}-liste`}
        aria-activedescendant={ouvert ? `${id}-${actif}` : undefined}
        aria-describedby={`${id}-aide`}
        value={texte}
        onChange={(evenement) => {
          setTexte(evenement.target.value);
          setActif(0);
          setFerme(false);
          setTropTot(false);
        }}
        onKeyDown={touche}
      />
      <p id={`${id}-aide`} className="text-sm text-muted-foreground">
        {aide}
      </p>
      <ul
        id={`${id}-liste`}
        role="listbox"
        aria-label="Articles trouvés"
        hidden={!ouvert}
        className="absolute inset-x-0 z-10 mt-1 max-h-72 overflow-y-auto rounded-md border border-input bg-popover shadow-lg"
      >
        {ouvert &&
          propositions.map((article, rang) => (
            <li
              key={article.id}
              id={`${id}-${rang}`}
              role="option"
              aria-selected={rang === actif}
              className={cn(
                "flex min-h-11 cursor-pointer flex-wrap items-center gap-x-2 px-3 py-2",
                rang === actif && "bg-bleu-pale text-bleu-fonce",
              )}
              // Le focus reste dans le champ : on choisit au relâcher.
              onMouseDown={(evenement) => evenement.preventDefault()}
              onClick={() => choisir(article)}
            >
              <span className="font-semibold">{article.nom}</span>
              <span className="text-sm">{article.code}</span>
            </li>
          ))}
      </ul>
      <p role="status" className="text-sm empty:hidden">
        {etat}
      </p>
    </div>
  );
}
