// Mise en forme des quantités et des dates pour l'écran (E-8). Aucune règle :
// le serveur calcule, l'écran écrit en français. Les quantités restent des
// chaînes décimales (H15) : jamais de Number(), jamais de flottant.

const DECIMALE = /^(-)?(\d+)(?:\.(\d+))?$/;
const ESPACE_FINE = "\u202f"; // espace fine insécable, séparateur des milliers

/** « 1284.500 » → « 1 284,5 » ; « -12.000 » → « -12 ». */
export function quantiteLisible(valeur: string): string {
  const morceaux = DECIMALE.exec(valeur);
  if (!morceaux) return valeur;
  const [, moins = "", entier, decimales = ""] = morceaux;
  const groupe = entier
    .replace(/^0+(?=\d)/, "")
    .replace(/\B(?=(\d{3})+(?!\d))/g, ESPACE_FINE);
  const reste = decimales.replace(/0+$/, "");
  const signe = moins && /[1-9]/.test(entier + decimales) ? "-" : "";
  return `${signe}${groupe}${reste ? `,${reste}` : ""}`;
}

/** Un stock sous zéro, tel que le serveur l'écrit (« -12.000 ») ; zéro ne l'est pas. */
export function estNegatif(valeur: string): boolean {
  return quantiteLisible(valeur).startsWith("-");
}

/**
 * Un stock, qui peut être négatif (ADR 0027) : « -12.000 » → « −12 », avec le
 * signe moins, plus lisible que le trait d'union du clavier (T1081). Les
 * champs de saisie gardent `quantiteLisible`.
 */
export function stockLisible(valeur: string): string {
  return quantiteLisible(valeur).replace(/^-/, "−");
}

/** Un nombre de lignes, groupé comme les quantités : « 1 284 ». */
export function nombreLisible(nombre: number): string {
  return quantiteLisible(String(nombre));
}

/** Une quantité signée dite en mots (règle 7) : « sort 12 », « entre 2 ». */
export function mouvementLisible(valeur: string): string {
  const texte = quantiteLisible(valeur);
  if (texte.startsWith("-")) return `sort ${texte.slice(1)}`;
  if (texte === "0" || !DECIMALE.test(valeur)) return texte;
  return `entre ${texte}`;
}

const NATURES: Record<string, string> = {
  stock_initial: "Stock initial",
  entree: "Entrée",
  correction: "Correction",
  livraison: "Livraison",
  annulation: "Annulation du non-livré",
  retour: "Retour",
  envoi: "Envoi",
  reception: "Réception",
  contre_passation: "Contre-passation", // défait un document remplacé (ADR 0020)
  inventaire: "Inventaire", // écarts d'un inventaire validé (ADR 0025)
};

/** Le nom d'une nature d'opération, avec les mots de CONTEXT.md. */
export function natureLisible(nature: string): string {
  return NATURES[nature] ?? nature;
}

const BAMAKO = "Africa/Bamako";

const COURTE = new Intl.DateTimeFormat("fr-FR", {
  timeZone: BAMAKO,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const LONGUE = new Intl.DateTimeFormat("fr-FR", {
  timeZone: BAMAKO,
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function parties(format: Intl.DateTimeFormat, iso: string) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  const valeurs: Partial<Record<Intl.DateTimeFormatPartTypes, string>> = {};
  for (const partie of format.formatToParts(date)) {
    valeurs[partie.type] = partie.value;
  }
  return valeurs;
}

/** Instant ISO 8601 → « 26/11/2026 09 h 50 », à l'heure de Bamako. */
export function dateHeureCourte(iso: string): string {
  const p = parties(COURTE, iso);
  if (!p) return iso;
  return `${p.day}/${p.month}/${p.year} ${p.hour} h ${p.minute}`;
}

/** Instant ISO 8601 → « jeudi 26 novembre 2026 à 09 h 50 », à Bamako. */
export function dateHeureLongue(iso: string): string {
  const p = parties(LONGUE, iso);
  if (!p) return iso;
  return `${p.weekday} ${p.day} ${p.month} ${p.year} à ${p.hour} h ${p.minute}`;
}

/** Jour ISO « 2026-11-26 » → « 26/11/2026 », sans passer par un fuseau. */
export function jourLisible(jour: string): string {
  const morceaux = /^(\d{4})-(\d{2})-(\d{2})$/.exec(jour);
  return morceaux ? `${morceaux[3]}/${morceaux[2]}/${morceaux[1]}` : jour;
}
