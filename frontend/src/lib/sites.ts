/** Sans accent ni majuscule, pour comparer deux mots. */
function simplifie(texte: string): string {
  return texte.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("fr");
}

/**
 * Le mot affiché de chaque nature (ADR 0023, D2 : `depot` se lit
 * « entrepôt »), puis les mots qui, en tête d'un nom, disent déjà cette
 * nature : « dépôt » y reste, pour les sites nommés avant le changement de mot.
 */
const MOTS: Record<string, { affiche: string; deja: string[] }> = {
  depot: { affiche: "entrepôt", deja: ["entrepot", "depot"] },
  magasin: { affiche: "magasin", deja: ["magasin"] },
};

/**
 * Le nom d'un site précédé de sa nature (« Entrepôt Kalaban », « magasin
 * Médine »), sauf si son premier mot la dit déjà, sans égard à la casse ni
 * aux accents : « Entrepôt Sogoniko » reste tel quel, jamais « Entrepôt
 * Entrepôt Sogoniko » ; « Dépôt volume 1-1 », nommé ainsi par l'utilisateur,
 * garde son nom (E-21, E-30, T920). La nature vient du serveur ; l'écran ne
 * fait que l'écrire.
 */
export function nomAvecNature(
  nom: string,
  nature: string,
  majuscule = true,
): string {
  const { affiche, deja } = MOTS[nature] ?? MOTS.magasin;
  const debut = simplifie(nom);
  if (deja.some((mot) => debut === mot || debut.startsWith(`${mot} `))) {
    return nom;
  }
  const ecrit = majuscule
    ? `${affiche[0].toUpperCase()}${affiche.slice(1)}`
    : affiche;
  return `${ecrit} ${nom}`;
}

/** Le nom écrit commence par une voyelle : l'article s'élide devant lui. */
function elide(ecrit: string): boolean {
  return /^[aeiouy]/.test(simplifie(ecrit));
}

/**
 * « au magasin Médine », « à l'entrepôt Sogoniko », « au Dépôt BAC1 » : un
 * nom de site déjà écrit (`nomAvecNature`), après « à » dans une phrase.
 */
export function auSite(ecrit: string): string {
  return elide(ecrit) ? `à l'${ecrit}` : `au ${ecrit}`;
}

/**
 * « de Magasin Médine », « d'Entrepôt Kalaban » : un nom de site déjà écrit,
 * après « de » dans une phrase.
 */
export function deSite(ecrit: string): string {
  return elide(ecrit) ? `d'${ecrit}` : `de ${ecrit}`;
}
