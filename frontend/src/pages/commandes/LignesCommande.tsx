import { RechercheArticle } from "@/components/RechercheArticle";
import {
  CaseQuantite,
  LigneTable,
  TableLignes,
  type Colonne,
} from "@/components/formulaire/TableLignes";
import {
  articles,
  nomDuSite,
  useEmplacements,
} from "@/pages/commandes/commandes";
import { avecUnite, type Article } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";
import { idQuantite, type Saisie } from "@/pages/commandes/lignes";

const COLONNES: Colonne[] = [
  { entete: "Quantité", className: "w-48" },
  { entete: "Site", className: "w-[34%]" },
];

/**
 * Les lignes d'une commande (E-21, maquette `commande.html`) : une table
 * N° | Article | Quantité | Site, « Ajouter un article » en dernière ligne.
 * Au clavier, comme avant (E-3, E-6) : la recherche, Entrée choisit, la
 * quantité, Entrée revient à la recherche ; un article déjà dans la liste
 * ramène à sa ligne (T248).
 */
export function LignesCommande({
  saisie,
  magasin,
}: {
  saisie: Saisie;
  /** Le magasin de la commande : son stock et celui de ses dépôts (E-12). */
  magasin: number;
}) {
  const nombre = saisie.lignes.length;
  return (
    <TableLignes
      titre="Articles commandés"
      idTitre="titre-lignes"
      colonnes={COLONNES}
      prochain={nombre + 1}
      pied={<strong>{articles(nombre)}</strong>}
      ajout={
        <RechercheArticle
          champ={saisie.recherche}
          onChoisir={saisie.ajouter}
          enLigne
        />
      }
    >
      {saisie.lignes.map((ligne, rang) => {
        const id = idQuantite(ligne.article.id);
        const erreur = saisie.erreurs.get(ligne.article.id);
        return (
          <LigneTable
            key={ligne.article.id}
            numero={rang + 1}
            article={ligne.article}
            colonnes={COLONNES}
            erreur={erreur}
            idErreur={`${id}-erreur`}
            onRetirer={() => saisie.retirer(ligne.article.id)}
            cases={[
              <CaseQuantite
                key="quantite"
                id={id}
                article={ligne.article}
                valeur={ligne.quantite}
                erreur={erreur}
                idErreur={`${id}-erreur`}
                champ={saisie.champQuantite(ligne.article.id)}
                onChange={(quantite) =>
                  saisie.changer(ligne.article.id, { quantite })
                }
                onSuivante={() => saisie.recherche.current?.focus()}
              />,
              <StockParSite
                key="site"
                magasin={magasin}
                article={ligne.article}
              />,
            ]}
          />
        );
      })}
    </TableLignes>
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
