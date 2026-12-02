import { useEffect } from "react";
import type { Colonne } from "@/components/formulaire/TableLignes";
import { Button } from "@/components/ui/button";
import {
  nomDuSite,
  useEmplacements,
  type Emplacement,
} from "@/pages/commandes/commandes";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import { avecUnite } from "@/pages/saisie";
import type { LigneSaisie, useLignes } from "@/pages/useLignes";
import { quantiteLisible } from "@/stock/formats";

/**
 * Ce qu'une ligne de commande saisie porte de plus que l'article et la
 * quantité (E-17, ADR 0022) : sa clé à l'écran (T760) et son site, `null`
 * tant qu'il n'est pas proposé (stock pas encore lu, ou illisible).
 */
export type SiteDeLaLigne = {
  cle: number;
  site: number | null;
  /** Son nom, pour le bandeau des refus (T767). */
  nomDuSite: string | null;
};
export type SaisieParSite = ReturnType<typeof useLignes<SiteDeLaLigne>>;
export type LigneParSite = LigneSaisie<SiteDeLaLigne>;

const COLONNES: Colonne[] = [{ entete: "Site", className: "w-[40%]" }];

/** Un dépôt sans stock ne se propose pas ; le magasin, toujours (ADR 0022). */
const aDuStock = (site: Emplacement) => /[1-9]/.test(site.quantite);

/**
 * Les lignes de la commande à saisir (E-17) : la recherche au-dessus (T762),
 * puis N° | Article | Site | Quantité. Le site se choisit sur la ligne parmi
 * ceux qui ont l'article en stock, lu au serveur ; « Autre site » fait une
 * deuxième ligne du même article. L'écran ne juge rien : une quantité au-delà
 * du stock part telle quelle, la commande est la source.
 */
export function LignesParSite({
  saisie,
  magasin,
  nouvelleCle,
}: {
  saisie: SaisieParSite;
  /** Le magasin de la commande : lui et ses dépôts servent les lignes. */
  magasin: { id: number; nom: string };
  /** La clé d'une ligne ajoutée par « Autre site ». */
  nouvelleCle: () => number;
}) {
  return (
    <LignesDeSaisie
      saisie={saisie}
      titre="Articles commandés"
      colonnes={COLONNES}
      avantQuantite
      rechercheAuDessus
      cases={(ligne) => [
        <CaseSite
          key="site"
          ligne={ligne}
          saisie={saisie}
          magasin={magasin}
          nouvelleCle={nouvelleCle}
        />,
      ]}
    />
  );
}

function CaseSite({
  ligne,
  saisie,
  magasin,
  nouvelleCle,
}: {
  ligne: LigneParSite;
  saisie: SaisieParSite;
  magasin: { id: number; nom: string };
  nouvelleCle: () => number;
}) {
  const { article } = ligne;
  const lus = useEmplacements(magasin.id, [article.id]);
  const sites = (lus.data ?? []).filter(
    (site) =>
      site.article_id === article.id &&
      (site.site_id === magasin.id || aDuStock(site)),
  );
  // Les sites déjà pris par une autre ligne du même article (T764).
  const prises = new Set(
    saisie.lignes
      .filter(
        (autre) => autre.article.id === article.id && autre.cle !== ligne.cle,
      )
      .map((autre) => autre.site),
  );
  const choix = sites.filter((site) => !prises.has(site.site_id));
  const libres = choix.filter((site) => site.site_id !== ligne.site);
  const { changer } = saisie;
  const defaut = choix.find(aDuStock) ?? choix[0];
  const poser = (site: Emplacement, proposeParLEcran = false) =>
    changer(
      ligne.cle,
      { site: site.site_id, nomDuSite: nomDuSite(site) },
      proposeParLEcran,
    );

  // Le site proposé d'office, une seule fois (T761) ; remis à `null` par un
  // changement de magasin (T766), il est proposé de nouveau.
  const aProposer = ligne.site === null && defaut !== undefined;
  useEffect(() => {
    if (aProposer) poser(defaut, true);
    // `poser` change à chaque rendu ; seul compte le site encore à proposer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aProposer]);

  if (!lus.data) {
    return (
      <p className="text-sm text-muted-foreground">
        {lus.isError
          ? `Le stock par site ne se lit pas : la ligne part du magasin ${magasin.nom}.`
          : "Lecture du stock par site…"}
      </p>
    );
  }
  const enStock = (site: Emplacement) =>
    `${nomDuSite(site)}, ${avecUnite(quantiteLisible(site.quantite), article.unite)} en stock`;
  const id = `site-${ligne.cle}`;
  return (
    <div className="flex flex-col items-start gap-1">
      {choix.length > 1 ? (
        <>
          <label htmlFor={id} className="sr-only">
            Site de {article.nom}
          </label>
          <select
            id={id}
            value={ligne.site ?? ""}
            onChange={(evenement) => {
              const site = choix.find(
                (choisi) => choisi.site_id === Number(evenement.target.value),
              );
              if (site) poser(site);
            }}
            className="flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground"
          >
            {choix.map((site) => (
              <option key={site.site_id} value={site.site_id}>
                {enStock(site)}
              </option>
            ))}
          </select>
        </>
      ) : (
        <p className="py-2.5">{choix[0] ? enStock(choix[0]) : magasin.nom}</p>
      )}
      {libres.length > 0 && (
        <Button
          type="button"
          variant="link"
          className="min-h-11 px-0"
          onClick={() => {
            const site = libres.find(aDuStock) ?? libres[0];
            saisie.inserer(
              {
                article,
                quantite: "",
                cle: nouvelleCle(),
                site: site.site_id,
                nomDuSite: nomDuSite(site),
              },
              ligne.cle,
            );
          }}
        >
          Autre site <span className="sr-only">pour {article.nom}</span>
        </Button>
      )}
    </div>
  );
}
