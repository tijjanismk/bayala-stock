/**
 * Lecture des refus du serveur pour les écrans des articles et des clients
 * (E-2). Le serveur seul juge la saisie : l'écran ne fait que montrer son
 * refus, sous le champ visé quand il en nomme un (`champs`), sinon en tête
 * du formulaire. Corps attendu : `Erreur` de `config/erreurs.py` (T177) ; un
 * corps hors de ce format (500 en HTML, proxy) donne un message général.
 */

export class Refus extends Error {
  readonly champs: Record<string, string>;
  readonly statut: number | null;

  constructor(
    detail: string,
    champs: Record<string, string> = {},
    statut: number | null = null,
  ) {
    super(detail);
    this.name = "Refus";
    this.champs = champs;
    this.statut = statut;
  }
}

const SANS_SESSION =
  "Vous n'êtes pas connecté, ou votre session a pris fin. Reconnectez-vous, puis recommencez.";
const SANS_REPONSE =
  "Le serveur ne répond pas. Vérifiez la connexion, puis recommencez.";

function messageInattendu(statut: number) {
  return `Le serveur a répondu par une erreur (${statut}). Recommencez ; si cela continue, prévenez l'administrateur.`;
}

function estErreurDuServeur(
  corps: unknown,
): corps is { detail: string; champs?: Record<string, string> | null } {
  return (
    typeof corps === "object" &&
    corps !== null &&
    typeof (corps as { detail?: unknown }).detail === "string"
  );
}

/** Le refus que montre l'écran, à partir de la réponse du serveur. */
export function lireRefus(corps: unknown, statut: number): Refus {
  if (statut === 401) return new Refus(SANS_SESSION, {}, statut);
  if (!estErreurDuServeur(corps)) {
    return new Refus(messageInattendu(statut), {}, statut);
  }
  return new Refus(corps.detail, corps.champs ?? {}, statut);
}

type Reponse<T> = { data?: T; error?: unknown; response: Response };

/**
 * Attend un appel du client `api` et rend ses données, ou lève un `Refus`
 * (réponse d'erreur ou serveur injoignable).
 */
export async function exiger<T>(appel: Promise<Reponse<T>>): Promise<T> {
  let reponse: Reponse<T>;
  try {
    reponse = await appel;
  } catch {
    throw new Refus(SANS_REPONSE);
  }
  if (!reponse.response.ok || reponse.data === undefined) {
    throw lireRefus(reponse.error, reponse.response.status);
  }
  return reponse.data;
}

/** Tout refus attrapé devient un `Refus` affichable. */
export function enRefus(erreur: unknown): Refus {
  return erreur instanceof Refus ? erreur : new Refus(SANS_REPONSE);
}

/**
 * Après un refus, le focus va au premier champ visé, sinon au message. Les
 * champs ont pour id `<prefixe>-<nom>`, le message `<prefixe>-refus`.
 */
export function focaliserLeRefus(
  refus: Refus,
  champs: string[],
  prefixe: string,
) {
  const premier = champs.find((nom) => nom in refus.champs) ?? "refus";
  queueMicrotask(() => {
    document.getElementById(`${prefixe}-${premier}`)?.focus();
  });
}
