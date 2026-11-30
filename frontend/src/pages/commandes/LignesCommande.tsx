import type { Colonne } from "@/components/formulaire/TableLignes";
import { nomDuSite, useEmplacements } from "@/pages/commandes/commandes";
import type { Saisie } from "@/pages/commandes/lignes";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import { avecUnite, type Article } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";

const COLONNES: Colonne[] = [{ entete: "Site", className: "w-[34%]" }];

/**
 * Les lignes d'une commande (E-21, maquette `commande.html`) : la table des
 * lignes d'un geste (`LignesDeSaisie`) et, dans la colonne Site, le stock de
 * l'article par site, en lecture seule.
 */
export function LignesCommande({
  saisie,
  magasin,
}: {
  saisie: Saisie;
  /** Le magasin de la commande : son stock et celui de ses dépôts (E-12). */
  magasin: number;
}) {
  return (
    <LignesDeSaisie
      saisie={saisie}
      titre="Articles commandés"
      colonnes={COLONNES}
      cases={(ligne) => [
        <StockParSite key="site" magasin={magasin} article={ligne.article} />,
      ]}
    />
  );
}

/**
 * Où se trouve l'article : le magasin puis ses dépôts, avec le stock présent
 * lu du serveur (E-12, ADR 0015). Lecture seule : rien n'est réservé, le site
 * se choisit à la livraison tant que le nouvel ADR du dépôt n'est pas écrit.
 * Un site sans stock ne s'affiche pas (porteur, 2026-11-29).
 */
function StockParSite({
  magasin,
  article,
}: {
  magasin: number;
  article: Article;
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
    return <p className="text-muted-foreground">Aucun site n'en a en stock.</p>;
  }
  return (
    <dl
      aria-label={`Stock de ${article.nom} par site`}
      className="flex flex-col gap-0.5"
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
