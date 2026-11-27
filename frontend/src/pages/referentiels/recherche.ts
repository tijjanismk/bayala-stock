import { useSearchParams } from "react-router";

/** La recherche part dès deux caractères (règle 6 de l'interface, E-2). */
export const MINIMUM_RECHERCHE = 2;

/** Lignes demandées par liste ; au-delà, on affine la recherche (T236). */
export const PAR_PAGE = 50;

/**
 * Le terme cherché, gardé dans l'adresse (`?recherche=`) pour qu'un retour
 * depuis la fiche retrouve la liste ; `envoye` est vide sous deux caractères.
 */
export function useRecherche() {
  const [parametres, changerParametres] = useSearchParams();
  const terme = parametres.get("recherche") ?? "";
  const nettoye = terme.trim();
  return {
    terme,
    envoye: nettoye.length >= MINIMUM_RECHERCHE ? nettoye : "",
    changer: (valeur: string) =>
      changerParametres(valeur ? { recherche: valeur } : {}, {
        replace: true,
      }),
  };
}

/** « 1 article », « 2 articles », « 1 930 clients ». */
export function compter(nombre: number, singulier: string, pluriel: string) {
  return `${nombre.toLocaleString("fr-FR")} ${nombre > 1 ? pluriel : singulier}`;
}
