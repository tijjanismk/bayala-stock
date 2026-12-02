import type { Colonne } from "@/components/formulaire/TableLignes";
import { nomDuSite, useEmplacements } from "@/pages/commandes/commandes";
import {
  compteDesLignes,
  type LigneParSite,
  type SaisieParSite,
} from "@/pages/commandes/lignes";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import { avecUnite, type Article } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";

const COLONNES: Colonne[] = [{ entete: "Site", className: "w-[34%]" }];
const SANS_SITE = "Entrepôt donné par le serveur à l'enregistrement";

/**
 * Les lignes d'une commande rouverte (E-21, E-27) : la table des lignes d'un
 * geste (`LignesDeSaisie`), N° | Article | Site | Quantité. La colonne Site
 * dit le site de la ligne, en lecture seule (porteur, 2026-12-02 : « Site en
 * lecture seule »), puis le stock de l'article par site (E-12). Une ligne
 * ajoutée sans site (magasin qui ne vend pas son propre stock, E-28) le dit :
 * le serveur lui donne son entrepôt à l'enregistrement, ou le demande.
 */
export function LignesCommande({
  saisie,
  magasin,
}: {
  saisie: SaisieParSite;
  /** Le magasin de la commande : son stock et celui de ses dépôts (E-12). */
  magasin: number;
}) {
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
      precision={precision}
      pied={<strong>{compteDesLignes(saisie.lignes)}</strong>}
      cases={(ligne) => [
        <div key="site" className="flex flex-col gap-1">
          {ligne.nomDuSite ? (
            <p>{ligne.nomDuSite}</p>
          ) : (
            <p className="text-muted-foreground">{SANS_SITE}</p>
          )}
          <StockParSite
            magasin={magasin}
            article={ligne.article}
            precision={precision(ligne, saisie.lignes.indexOf(ligne))}
          />
        </div>,
      ]}
    />
  );
}

/**
 * Où se trouve l'article : le magasin puis ses dépôts, avec le stock présent
 * lu du serveur (E-12, ADR 0015). Lecture seule : rien n'est réservé. Un site
 * sans stock ne s'affiche pas (porteur, 2026-11-29).
 */
function StockParSite({
  magasin,
  article,
  precision,
}: {
  magasin: number;
  article: Article;
  /** « ligne 2 » : distingue les deux listes d'un article sur deux lignes. */
  precision?: string;
}) {
  const lus = useEmplacements(magasin, [article.id]);
  if (!lus.data) {
    return (
      <p className="text-sm text-muted-foreground">
        {lus.isError
          ? "Le stock par site ne se lit pas ; la commande s'enregistre quand même."
          : "Lecture du stock par site…"}
      </p>
    );
  }
  const sites = lus.data.filter(
    (site) => site.article_id === article.id && /[1-9]/.test(site.quantite),
  );
  if (!sites.length) {
    return (
      <p className="text-sm text-muted-foreground">
        Aucun site n'en a en stock.
      </p>
    );
  }
  return (
    <dl
      aria-label={`Stock de ${article.nom} par site${precision ? `, ${precision}` : ""}`}
      className="flex flex-col gap-0.5 text-sm"
    >
      {sites.map((site) => (
        <div key={site.site_id} className="flex flex-wrap gap-x-1.5">
          <dt>{nomDuSite(site)},</dt>
          <dd className="text-muted-foreground tabular-nums">
            {avecUnite(quantiteLisible(site.quantite), article.unite)} en stock
          </dd>
        </div>
      ))}
    </dl>
  );
}
