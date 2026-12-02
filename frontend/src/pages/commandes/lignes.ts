import type { Point } from "@/components/formulaire/BandeauPoints";
import { articles, type Emplacement } from "@/pages/commandes/commandes";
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

/**
 * Ce qu'une ligne de commande saisie porte de plus que l'article et la
 * quantité (E-17, ADR 0022) : sa clé à l'écran (T760) et son site, `null`
 * tant qu'il n'est pas proposé (stock pas encore lu, illisible, ou aucun site
 * libre pour cette ligne).
 */
export type SiteDeLaLigne = {
  cle: number;
  site: number | null;
  /** Son nom, pour l'afficher même si le serveur ne le rend plus (T769). */
  nomDuSite: string | null;
};
export type SaisieParSite = ReturnType<typeof useLignes<SiteDeLaLigne>>;
export type LigneParSite = LigneSaisie<SiteDeLaLigne>;

/** Le stock présent est-il au-dessus de zéro : sert au site proposé (T761). */
export const aDuStock = (site: Emplacement) => /[1-9]/.test(site.quantite);

/** « 2 articles », ou « 1 article sur 2 lignes » (T773). */
export function compteDesLignes(lignes: LigneParSite[]): string {
  const distincts = new Set(lignes.map((ligne) => ligne.article.id)).size;
  return lignes.length > distincts
    ? `${articles(distincts)} sur ${lignes.length} lignes`
    : articles(distincts);
}

/**
 * Les sites à poser d'office (T761, T768) : une ligne après l'autre, dans
 * l'ordre de la table, chacune hors des sites déjà pris par une ligne du même
 * article ; le premier qui a du stock, sinon le premier rendu. Une ligne dont
 * le stock n'est pas lu, ou sans site libre, n'en reçoit pas.
 */
export function sitesAProposer(
  lignes: LigneParSite[],
  sitesDe: (article: number) => Emplacement[] | undefined,
): { cle: number; site: Emplacement }[] {
  const pris = new Map<number, Set<number>>();
  const prisDe = (article: number) => {
    if (!pris.has(article)) pris.set(article, new Set());
    return pris.get(article)!;
  };
  for (const ligne of lignes) {
    if (ligne.site !== null) prisDe(ligne.article.id).add(ligne.site);
  }
  const poses: { cle: number; site: Emplacement }[] = [];
  for (const ligne of lignes) {
    const sites = sitesDe(ligne.article.id);
    if (ligne.site !== null || !sites) continue;
    const libres = sites.filter(
      (site) => !prisDe(ligne.article.id).has(site.site_id),
    );
    const site = libres.find(aDuStock) ?? libres[0];
    if (!site) continue;
    prisDe(ligne.article.id).add(site.site_id);
    poses.push({ cle: ligne.cle, site });
  }
  return poses;
}
