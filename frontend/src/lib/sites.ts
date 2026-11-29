/** Sans accent ni majuscule, pour comparer deux mots. */
function simplifie(texte: string): string {
  return texte.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("fr");
}

/**
 * Le nom d'un site précédé de sa nature (« Dépôt Kalaban », « magasin
 * Médine »), sauf si le nom la dit déjà : « Dépôt BAC1 » reste tel quel,
 * jamais « Dépôt Dépôt BAC1 » (E-21, relevé des formulaires). La nature vient
 * du serveur ; l'écran ne fait que l'écrire.
 */
export function nomAvecNature(
  nom: string,
  nature: string,
  majuscule = true,
): string {
  const mot = nature === "depot" ? "dépôt" : "magasin";
  const debut = simplifie(nom);
  if (debut === simplifie(mot) || debut.startsWith(`${simplifie(mot)} `)) {
    return nom;
  }
  const ecrit = majuscule ? `${mot[0].toUpperCase()}${mot.slice(1)}` : mot;
  return `${ecrit} ${nom}`;
}
