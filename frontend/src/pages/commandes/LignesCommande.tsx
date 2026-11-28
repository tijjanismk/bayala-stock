import type { ReactNode } from "react";
import { RechercheArticle } from "@/components/RechercheArticle";
import { LigneArticle } from "@/components/Saisie";
import { Card } from "@/components/ui/card";
import { nomDuSite, useEmplacements } from "@/pages/commandes/commandes";
import { avecUnite, type Article } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";
import type { useLignes } from "@/pages/useLignes";

type Saisie = ReturnType<typeof useLignes<object>>;

/**
 * Les lignes d'une commande au clavier (E-3), avec les aides d'E-6 : la
 * recherche, Entrée choisit, la quantité, Entrée revient à la recherche. Un
 * article déjà dans la liste ramène à sa ligne (T248, porteur : « Ramener à
 * la ligne »).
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
    // Marge de défilement : le champ qui prend le focus ne se pose jamais
    // sous la barre de validation, haute de deux lignes à 320 px (T279).
    <div className="[&_input]:scroll-mt-4 [&_input]:scroll-mb-40">
      <h3 id="titre-lignes" className="font-bold">
        Articles commandés
      </h3>
      <ol aria-labelledby="titre-lignes">
        {saisie.lignes.map((ligne) => (
          <LigneArticle
            key={ligne.article.id}
            article={ligne.article}
            quantite={ligne.quantite}
            erreur={saisie.erreurs.get(ligne.article.id)}
            champ={saisie.champQuantite(ligne.article.id)}
            onQuantite={(quantite) =>
              saisie.changer(ligne.article.id, { quantite })
            }
            onSuivante={() => saisie.recherche.current?.focus()}
            onRetirer={() => saisie.retirer(ligne.article.id)}
          >
            <StockParSite magasin={magasin} article={ligne.article} />
          </LigneArticle>
        ))}
      </ol>
      <RechercheArticle champ={saisie.recherche} onChoisir={saisie.ajouter} />
    </div>
  );
}

/**
 * Sous l'article choisi, où il se trouve : le magasin puis ses dépôts, avec le
 * stock présent lu du serveur (E-12, ADR 0015). Lecture seule : la commande ne
 * porte pas de site, le site se choisit à la livraison ; rien n'est réservé.
 */
function StockParSite({
  magasin,
  article,
}: {
  magasin: number;
  article: Article;
}) {
  const lus = useEmplacements(magasin, [article.id]);
  const sites = lus.data?.filter((site) => site.article_id === article.id);
  return (
    <div className="order-last basis-full text-sm">
      {sites ? (
        <dl
          aria-label={`Stock de ${article.nom} par site`}
          className="flex flex-wrap gap-x-4 gap-y-1"
        >
          {sites.map((site) => (
            <div key={site.site_id} className="flex gap-1">
              <dt className="text-muted-foreground">{nomDuSite(site)} :</dt>
              <dd className="tabular-nums">
                {avecUnite(quantiteLisible(site.quantite), article.unite)}
              </dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="text-muted-foreground">
          {lus.isError
            ? "Le stock par site ne se lit pas ; la commande s'enregistre quand même."
            : "Lecture du stock par site…"}
        </p>
      )}
    </div>
  );
}

/** Le récapitulatif (règle 2) : à droite sur portable, dessous sur téléphone. */
export function Recapitulatif({
  saisie,
  entete,
}: {
  saisie: Saisie;
  entete: { terme: string; valeur: ReactNode }[];
}) {
  return (
    <Card aria-labelledby="titre-recap" className="lg:sticky lg:top-4">
      <h2 id="titre-recap" className="text-lg font-bold">
        Récapitulatif
      </h2>
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
        {entete.map(({ terme, valeur }) => (
          <div key={terme} className="contents">
            <dt className="text-muted-foreground">{terme}</dt>
            <dd className="break-words">{valeur}</dd>
          </div>
        ))}
      </dl>
      <ol className="space-y-1">
        {saisie.lignes.map((ligne) => (
          <li key={ligne.article.id} className="flex justify-between gap-3">
            <span className="min-w-0 break-words">{ligne.article.nom}</span>
            <span className="shrink-0 tabular-nums">
              {avecUnite(ligne.quantite, ligne.article.unite)}
            </span>
          </li>
        ))}
      </ol>
      <p className="text-sm text-muted-foreground">
        La commande se modifie tant que rien n'est livré.
      </p>
    </Card>
  );
}
