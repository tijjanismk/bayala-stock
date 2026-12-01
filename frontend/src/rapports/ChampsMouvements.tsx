import { useEffect, useRef } from "react";
import { RechercheArticle } from "@/components/RechercheArticle";
import { Button } from "@/components/ui/button";
import type { Site } from "@/stock/donnees";
import { useChoix } from "./commun";
import {
  focaliserAfficher,
  useArticleAttendu,
  type ArticleAttendu,
  type ArticleChoisi,
} from "./journal";
import {
  ChampGroupe,
  ChampJour,
  ChampMagasin,
  FormulaireRapport,
} from "./Filtres";

/**
 * Le filtre « Article » : la recherche par code ou par nom (celle des
 * saisies), ou l'article retenu et « Tous les articles » pour le retirer.
 */
export function ChampArticle({
  article,
  connu,
  attendu,
  onChoisir,
}: {
  article: ArticleChoisi | null;
  /** L'article de l'adresse tel que le serveur l'a lu, s'il est arrivé. */
  connu?: { id: number; nom: string; code: string };
  attendu: ArticleAttendu;
  onChoisir: (article: ArticleChoisi | null) => void;
}) {
  const cadre = useRef<HTMLDivElement>(null);
  const { erreur } = attendu;
  // Texte tapé sans choix au moment d'« Afficher » : le focus revient au champ.
  useEffect(() => {
    if (erreur) cadre.current?.querySelector("input")?.focus();
  }, [erreur]);
  if (!article)
    return (
      <div
        ref={cadre}
        className="space-y-1 sm:col-span-2"
        onInput={(e) => attendu.taper((e.target as HTMLInputElement).value)}
      >
        <RechercheArticle
          libelle="Article"
          aide="Code ou nom, dès deux lettres. Sans article choisi : tous les articles."
          onChoisir={(trouve) => {
            focaliserAfficher(cadre.current);
            attendu.taper("");
            onChoisir({ id: trouve.id, nom: trouve.nom, code: trouve.code });
          }}
        />
        {erreur && (
          <p role="alert" className="text-sm font-semibold text-refus">
            {erreur}
          </p>
        )}
      </div>
    );
  const mots = article.nom
    ? article
    : connu?.id === article.id
      ? connu
      : undefined;
  return (
    <div className="space-y-1 sm:col-span-2">
      <p className="text-sm font-medium">Article</p>
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-semibold">
          {mots?.nom ?? `Article n° ${article.id}`}
          {mots?.code && (
            <span className="ml-2 text-sm font-normal">{mots.code}</span>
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
  /** Le numéro seul : le nom lu tard ne doit pas effacer un retrait (`useChoix`). */
  article: ArticleChoisi | null;
  depuis: string;
  jusqua: string;
  groupe: string;
};

/** Les filtres des ruptures, du transit et des écarts : site, article, période. */
export function FiltresSiteArticle({
  prefixe,
  libelleSite,
  sites,
  valeurs,
  groupes,
  connu,
  onAfficher,
}: {
  prefixe: string;
  libelleSite: string;
  sites: Site[] | undefined;
  valeurs: ValeursSiteArticle;
  /** Les regroupements du rapport ; aucun pour les ruptures. */
  groupes: { valeur: string; libelle: string }[];
  connu?: { id: number; nom: string; code: string };
  onAfficher: (choix: Record<string, string | number | undefined>) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const attendu = useArticleAttendu();
  return (
    <FormulaireRapport
      onAfficher={() => {
        if (!attendu.verifier(choix.article)) return;
        onAfficher({
          site: choix.site,
          article: choix.article?.id,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
          groupe: choix.groupe,
        });
      }}
    >
      <ChampMagasin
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
        connu={connu}
        attendu={attendu}
        onChoisir={(article) => changer({ article })}
      />
      {groupes.length > 0 && (
        <ChampGroupe
          id={`${prefixe}-groupe`}
          options={groupes}
          valeur={choix.groupe}
          onChange={(groupe) => changer({ groupe })}
        />
      )}
    </FormulaireRapport>
  );
}
