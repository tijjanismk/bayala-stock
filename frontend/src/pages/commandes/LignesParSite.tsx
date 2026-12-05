import { useQueries, type UseQueryResult } from "@tanstack/react-query";
import { useEffect } from "react";
import { CHAMP_SERRE, type Colonne } from "@/components/formulaire/TableLignes";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  nomDuSite,
  requeteEmplacements,
  type Emplacement,
} from "@/pages/commandes/commandes";
import {
  aDuStock,
  compteDesLignes,
  sitesAProposer,
  type LigneParSite,
  type SaisieParSite,
} from "@/pages/commandes/lignes";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import { avecUnite } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";

const COLONNES: Colonne[] = [{ entete: "Site", className: "w-[40%]" }];

/**
 * Le magasin de la commande, tel que `/api/sites` le rend : `vend_son_stock`
 * à faux, il ne porte aucune ligne et n'est pas pris par défaut (ADR 0023).
 */
type MagasinDeLaCommande = {
  id: number;
  nom: string;
  vend_son_stock?: boolean | null;
};

/**
 * Les lignes de la commande à saisir (E-17) : la recherche au-dessus de la
 * table, dans la section (T762, T776), puis N° | Article | Site | Quantité.
 * Le site se choisit sur la ligne parmi ceux que le serveur rend pour
 * l'article (T643 : le magasin toujours, un dépôt s'il en a, T777) ; « Autre
 * site » fait une deuxième ligne du même article. L'écran ne juge rien : une
 * quantité au-delà du stock part telle quelle, la commande est la source.
 * Un magasin qui ne vend pas son propre stock (E-28, ADR 0023) n'est pas
 * rendu par le serveur : aucune ligne ne le propose ; une ligne sans site lu
 * part sans site, et le serveur lui donne son entrepôt ou le demande.
 */
export function LignesParSite({
  saisie,
  magasin,
  nouvelleCle,
}: {
  saisie: SaisieParSite;
  /** Le magasin de la commande : lui et ses dépôts servent les lignes. */
  magasin: MagasinDeLaCommande;
  /** La clé d'une ligne ajoutée par « Autre site ». */
  nouvelleCle: () => number;
}) {
  const ids = [...new Set(saisie.lignes.map((ligne) => ligne.article.id))];
  const lectures = useQueries({
    queries: ids.map((id) => requeteEmplacements(magasin.id, [id])),
  });
  const lectureDe = (article: number) => lectures[ids.indexOf(article)];
  const sitesDe = (article: number) =>
    lectureDe(article)?.data?.filter((site) => site.article_id === article);

  // Un seul endroit pose les sites d'office, pour que deux lignes du même
  // article n'aient jamais le même (B1 de la relecture du 2026-12-02).
  const poses = sitesAProposer(saisie.lignes, sitesDe);
  const signature = poses
    .map((pose) => `${pose.cle}:${pose.site.site_id}`)
    .join(",");
  const { changer } = saisie;
  useEffect(() => {
    for (const pose of poses) {
      changer(
        pose.cle,
        { site: pose.site.site_id, nomDuSite: nomDuSite(pose.site) },
        true,
      );
    }
    // `poses` se recalcule à chaque rendu ; sa signature dit s'il a changé.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  // Deux lignes d'un même article : « ligne 2 » distingue leurs noms (T774).
  const precision = (ligne: LigneParSite, rang: number) =>
    saisie.lignes.filter((autre) => autre.article.id === ligne.article.id)
      .length > 1
      ? `ligne ${rang + 1}`
      : undefined;

  return (
    <LignesDeSaisie
      saisie={saisie}
      titre="Articles commandés"
      colonnes={COLONNES}
      avantQuantite
      rechercheAuDessus
      serree
      precision={precision}
      pied={<strong>{compteDesLignes(saisie.lignes)}</strong>}
      cases={(ligne) => [
        <CaseSite
          key="site"
          ligne={ligne}
          saisie={saisie}
          magasin={magasin}
          lecture={lectureDe(ligne.article.id)}
          sites={sitesDe(ligne.article.id) ?? []}
          precision={precision(ligne, saisie.lignes.indexOf(ligne))}
          nouvelleCle={nouvelleCle}
        />,
      ]}
    />
  );
}

/**
 * Le site d'une ligne : n'affiche que `ligne.site` (T769). La liste propose
 * aussi les sites que les autres lignes du même article n'ont pas pris.
 */
function CaseSite({
  ligne,
  saisie,
  magasin,
  lecture,
  sites,
  precision,
  nouvelleCle,
}: {
  ligne: LigneParSite;
  saisie: SaisieParSite;
  magasin: MagasinDeLaCommande;
  lecture: UseQueryResult<Emplacement[]> | undefined;
  sites: Emplacement[];
  precision?: string;
  nouvelleCle: () => number;
}) {
  const { article } = ligne;
  const plus = precision ? `, ${precision}` : "";
  const sansStockPropre = magasin.vend_son_stock === false;
  if (!lecture?.data) {
    return (
      <p className="text-sm text-muted-foreground">
        {!lecture?.isError
          ? "Lecture du stock par site…"
          : sansStockPropre
            ? "Le stock par site ne se lit pas : la ligne part sans site, le serveur lui donne son entrepôt ou le demande."
            : `Le stock par site ne se lit pas : la ligne part du magasin ${magasin.nom}.`}
      </p>
    );
  }
  const memeArticle = saisie.lignes.filter(
    (autre) => autre.article.id === article.id,
  );
  const prisAilleurs = new Set(
    memeArticle
      .filter((autre) => autre.cle !== ligne.cle)
      .map((autre) => autre.site),
  );
  const prisPartout = new Set(memeArticle.map((autre) => autre.site));
  // Seule ligne de son article, dans un magasin qui ne vend pas son stock.
  const sansAutreLigne = sansStockPropre && memeArticle.length === 1;
  const libres = sites.filter((site) => !prisPartout.has(site.site_id));
  const quantite = (site: Emplacement) =>
    avecUnite(quantiteLisible(site.quantite), article.unite);
  // Le site de la ligne d'abord tel que lu ; s'il n'est plus rendu, son nom.
  const options: { id: number; texte: string; site?: Emplacement }[] = [
    ...sites
      .filter((site) => !prisAilleurs.has(site.site_id))
      .map((site) => ({
        id: site.site_id,
        texte: `${nomDuSite(site)} : ${quantite(site)}`,
        site,
      })),
  ];
  if (ligne.site !== null && !options.some((o) => o.id === ligne.site)) {
    options.unshift({
      id: ligne.site,
      texte: `${ligne.nomDuSite ?? "Site"} : plus en stock`,
    });
  }
  const id = `site-${ligne.cle}`;
  const courante = options.find((option) => option.id === ligne.site);
  return (
    // Le site et « Autre site » côte à côte : la ligne reste basse (E-38).
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {ligne.site === null && !options.length && sansAutreLigne ? (
        // Aucun site rendu pour l'article d'un magasin qui ne vend pas son
        // stock : la ligne part sans site, le serveur juge (ADR 0023, T807).
        <p className="py-2.5 text-muted-foreground pointer-fine:py-1.5">
          Aucun entrepôt de ce magasin n'a cet article en stock.
        </p>
      ) : ligne.site === null ? (
        // Un site libre est posé juste après ce rendu (T768) ; sinon, le dire.
        <p
          className={cn(
            "py-2.5 pointer-fine:py-1.5",
            !options.length && "text-refus",
          )}
        >
          {options.length
            ? "Choix du site…"
            : "Aucun autre site n'a cet article : retirez cette ligne."}
        </p>
      ) : options.length > 1 ? (
        <>
          <label htmlFor={id} className="sr-only">
            {`Site de ${article.nom}, stock présent${plus}`}
          </label>
          <select
            id={id}
            value={ligne.site}
            onChange={(evenement) => {
              const choisie = options.find(
                (option) => option.id === Number(evenement.target.value),
              );
              if (choisie?.site) {
                saisie.changer(ligne.cle, {
                  site: choisie.site.site_id,
                  nomDuSite: nomDuSite(choisie.site),
                });
              }
            }}
            className={cn(
              "flex min-h-11 min-w-40 flex-1 rounded-md border border-input bg-card px-3 py-2 text-base text-foreground",
              CHAMP_SERRE,
            )}
          >
            {options.map((option) => (
              <option key={option.id} value={option.id}>
                {option.texte}
              </option>
            ))}
          </select>
        </>
      ) : (
        <p className="py-2.5 pointer-fine:py-1.5">{courante?.texte}</p>
      )}
      {libres.length > 0 && (
        <Button
          type="button"
          variant="link"
          className="min-h-11 px-0 pointer-fine:min-h-9"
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
          Autre site{" "}
          <span className="sr-only">{`pour ${article.nom}${plus}`}</span>
        </Button>
      )}
    </div>
  );
}
