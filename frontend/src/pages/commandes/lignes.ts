import type { Point } from "@/components/formulaire/BandeauPoints";
import type { LigneSaisie, useLignes } from "@/pages/useLignes";

/** Les lignes saisies d'une commande (E-3), telles que `useLignes` les tient. */
export type Saisie = ReturnType<typeof useLignes<object>>;

/**
 * L'`id` du champ de quantité d'une ligne, cible du bandeau des refus (E-21) ;
 * `cle` : ce qui désigne la ligne, son article ou sa clé (T760).
 */
export const idQuantite = (cle: number) => `quantite-${cle}`;

/**
 * Les points du bandeau pour les lignes refusées par le serveur : « Ligne 2,
 * Tôle ondulée 0,30 mm : une quantité a deux décimales au plus. » ; `precision`
 * ajoute ce qui distingue la ligne, son site (E-17, T767).
 */
export function pointsDesLignes<Extra extends object>(
  saisie: ReturnType<typeof useLignes<Extra>>,
  precision?: (ligne: LigneSaisie<Extra>) => string | null,
): Point[] {
  return saisie.lignes.flatMap((ligne, rang) => {
    const cle = saisie.cle(ligne);
    const erreur = saisie.erreurs.get(cle);
    const plus = precision?.(ligne);
    return erreur
      ? [
          {
            cible: idQuantite(cle),
            texte: `Ligne ${rang + 1}, ${ligne.article.nom}${plus ? `, ${plus}` : ""} : ${erreur}`,
          },
        ]
      : [];
  });
}
