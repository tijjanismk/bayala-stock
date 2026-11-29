import { useQueryClient } from "@tanstack/react-query";
import {
  useEffect,
  useEffectEvent,
  useId,
  useState,
  type KeyboardEvent,
  type Ref,
} from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import {
  rechercheArticles,
  useArticlesTrouves,
  type Article,
} from "@/pages/saisie";

/**
 * Champ « Ajouter un article » des écrans de saisie (E-6, T243) : recherche
 * par code ou par nom dès deux caractères (règle 6 de docs/interface.md),
 * propositions en liste (motif « combobox » de l'ARIA), au clavier : flèches
 * pour parcourir, Entrée pour choisir, Échap pour fermer. Une Entrée tapée
 * avant l'arrivée des propositions choisit le premier article proposé dès
 * qu'il arrive (E-21, porteur : « Oui, dans E-21 ») : la personne qui saisit
 * vite ne tape plus sa quantité dans la recherche.
 */
export function RechercheArticle({
  onChoisir,
  champ,
  libelle = "Ajouter un article",
  aide = "Code ou nom, dès deux lettres. Entrée choisit, puis la quantité.",
  enLigne = false,
}: {
  /**
   * L'article choisi ; `quantite`, ce que la personne a tapé dans la recherche
   * après une Entrée trop tôt, quand ce n'est que des chiffres (E-21).
   */
  onChoisir: (article: Article, quantite?: string) => void;
  champ?: Ref<HTMLInputElement>;
  /** Textes du champ ; les rapports (E-10) s'en servent comme filtre. */
  libelle?: string;
  aide?: string;
  /**
   * Propositions dans le flux, sous le champ, au lieu d'une liste flottante :
   * dans une table (E-21), une liste flottante serait coupée par le cadre.
   */
  enLigne?: boolean;
}) {
  const id = useId();
  const requetes = useQueryClient();
  const [texte, setTexte] = useState("");
  const [actif, setActif] = useState(0);
  const [ferme, setFerme] = useState(false);
  // Le texte d'une Entrée tapée avant les propositions : son premier article
  // sera choisi dès que la réponse arrive.
  const [enAttente, setEnAttente] = useState<string | null>(null);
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
        ? enAttente
          ? "Recherche en cours : le premier article proposé sera choisi."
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

  const choisir = (article: Article, quantite?: string) => {
    onChoisir(article, quantite);
    setTexte("");
    setActif(0);
    setEnAttente(null);
  };

  // La réponse attendue par une Entrée trop tôt : la même requête que le
  // champ, sans la redemander (TanStack la partage). Les chiffres tapés dans
  // la recherche après l'Entrée deviennent la quantité, au lieu d'être perdus.
  const choisirLePremier = useEffectEvent(
    (articles: Article[], attendu: string) => {
      setEnAttente(null);
      if (!articles[0]) return;
      const suite = texte.trim().startsWith(attendu)
        ? texte.trim().slice(attendu.length).trim()
        : "";
      choisir(articles[0], /^[\d.,]+$/.test(suite) ? suite : undefined);
    },
  );
  useEffect(() => {
    if (!enAttente) return;
    let attendue = true;
    requetes
      .fetchQuery(rechercheArticles(enAttente))
      .then((articles) => attendue && choisirLePremier(articles, enAttente))
      .catch(() => attendue && setEnAttente(null));
    return () => {
      attendue = false;
    };
  }, [enAttente, requetes]);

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
      // Une seconde Entrée pendant l'attente ne remplace pas la première.
      else if (cherche && trouves.isFetching && !enAttente) {
        setEnAttente(texte.trim());
      }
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
        className={cn(
          "mt-1 max-h-72 overflow-y-auto rounded-md border border-input bg-popover",
          !enLigne && "absolute inset-x-0 z-10 shadow-lg",
        )}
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
              <span className="font-semibold">
                <Surligne texte={article.nom} cherche={texte} />
              </span>
              <span className="text-sm">
                <Surligne texte={article.code} cherche={texte} />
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

/**
 * Le texte d'une proposition, avec la partie tapée surlignée (maquette d'E-21) :
 * fond bleu ciel, couleur du texte ; sans la casse, comme la recherche.
 */
function Surligne({ texte, cherche }: { texte: string; cherche: string }) {
  const motif = cherche.trim().toLocaleLowerCase("fr");
  const debut = motif ? texte.toLocaleLowerCase("fr").indexOf(motif) : -1;
  if (debut < 0) return texte;
  const fin = debut + motif.length;
  return (
    <>
      {texte.slice(0, debut)}
      <mark className="rounded-sm bg-bleu-ciel text-foreground">
        {texte.slice(debut, fin)}
      </mark>
      {texte.slice(fin)}
    </>
  );
}
