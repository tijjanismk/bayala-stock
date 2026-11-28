import type { ReactNode } from "react";
import { RechercheArticle } from "@/components/RechercheArticle";
import { LigneArticle } from "@/components/Saisie";
import { Card } from "@/components/ui/card";
import { avecUnite } from "@/pages/saisie";
import type { useLignes } from "@/pages/useLignes";

type Saisie = ReturnType<typeof useLignes<object>>;

/**
 * Les lignes d'une commande au clavier (E-3), avec les aides d'E-6 : la
 * recherche, Entrée choisit, la quantité, Entrée revient à la recherche. Un
 * article déjà dans la liste ramène à sa ligne (T248, porteur : « Ramener à
 * la ligne »).
 */
export function LignesCommande({ saisie }: { saisie: Saisie }) {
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
          />
        ))}
      </ol>
      <RechercheArticle champ={saisie.recherche} onChoisir={saisie.ajouter} />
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
