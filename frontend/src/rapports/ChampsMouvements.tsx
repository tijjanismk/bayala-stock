import { useRef } from "react";
import { RechercheArticle } from "@/components/RechercheArticle";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { CLASSES_CHOIX, type Site } from "@/stock/donnees";
import { OptionsSites } from "@/stock/OptionsSites";
import { useChoix } from "./commun";
import { focaliserAfficher } from "./journal";
import { ChampJour, FormulaireRapport } from "./Filtres";

/** L'article retenu par un filtre : son identifiant, et ses mots s'ils sont lus. */
export type ArticleChoisi = { id: number; nom?: string; code?: string };

/** Le filtre « Site » des rapports d'E-10 : tous les sites lus, magasins et dépôts. */
export function ChampSite({
  id,
  libelle = "Site",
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

/**
 * Le filtre « Article » : la recherche par code ou par nom (celle des
 * saisies), ou l'article retenu et « Tous les articles » pour le retirer.
 */
export function ChampArticle({
  article,
  onChoisir,
}: {
  article: ArticleChoisi | null;
  onChoisir: (article: ArticleChoisi | null) => void;
}) {
  const cadre = useRef<HTMLDivElement>(null);
  if (!article)
    return (
      <div ref={cadre} className="sm:col-span-2">
        <RechercheArticle
          libelle="Article"
          aide="Code ou nom, dès deux lettres. Sans article choisi : tous les articles."
          onChoisir={(trouve) => {
            focaliserAfficher(cadre.current);
            onChoisir({ id: trouve.id, nom: trouve.nom, code: trouve.code });
          }}
        />
      </div>
    );
  return (
    <div className="space-y-1 sm:col-span-2">
      <p className="text-sm font-medium">Article</p>
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-semibold">
          {article.nom ?? `Article n° ${article.id}`}
          {article.code && (
            <span className="ml-2 text-sm font-normal">{article.code}</span>
          )}
        </p>
        <Button
          type="button"
          variant="outline"
          onClick={(e) => {
            focaliserAfficher(e.currentTarget);
            onChoisir(null);
          }}
        >
          Tous les articles
        </Button>
      </div>
    </div>
  );
}

export type ValeursSiteArticle = {
  site: string;
  article: ArticleChoisi | null;
  depuis: string;
  jusqua: string;
};

/** Les filtres des ruptures, du transit et des écarts : site, article, période. */
export function FiltresSiteArticle({
  prefixe,
  libelleSite,
  sites,
  valeurs,
  onAfficher,
}: {
  prefixe: string;
  libelleSite?: string;
  sites: Site[] | undefined;
  valeurs: ValeursSiteArticle;
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  return (
    <FormulaireRapport
      onAfficher={() =>
        onAfficher({
          site: choix.site,
          article: choix.article?.id,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
        })
      }
    >
      <ChampSite
        id={`${prefixe}-site`}
        libelle={libelleSite}
        sites={sites}
        valeur={choix.site}
        onChange={(site) => changer({ site })}
      />
      <ChampJour
        id={`${prefixe}-depuis`}
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id={`${prefixe}-jusqua`}
        libelle="Au"
        valeur={choix.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
      <ChampArticle
        article={choix.article}
        onChoisir={(article) => changer({ article })}
      />
    </FormulaireRapport>
  );
}
