import type { Point } from "@/components/formulaire/BandeauPoints";
import type { useLignes } from "@/pages/useLignes";

/** Les lignes saisies d'une commande (E-3), telles que `useLignes` les tient. */
export type Saisie = ReturnType<typeof useLignes<object>>;

/** L'`id` du champ de quantité d'une ligne, cible du bandeau des refus (E-21). */
export const idQuantite = (article: number) => `quantite-${article}`;

/**
 * Les points du bandeau pour les lignes refusées par le serveur : « Ligne 2,
 * Tôle ondulée 0,30 mm : une quantité a deux décimales au plus. »
 */
export function pointsDesLignes(saisie: Saisie): Point[] {
  return saisie.lignes.flatMap((ligne, rang) => {
    const erreur = saisie.erreurs.get(ligne.article.id);
    return erreur
      ? [
          {
            cible: idQuantite(ligne.article.id),
            texte: `Ligne ${rang + 1}, ${ligne.article.nom} : ${erreur}`,
          },
        ]
      : [];
  });
}
