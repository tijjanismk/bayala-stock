import { useRef, useState } from "react";
import {
  envoyerGeste,
  nouvelleCle,
  type Operation,
  type Refus,
} from "@/pages/saisie";

type Reponse = { data?: Operation; error?: unknown; response: Response };

/** Ce que l'écran fait de la réponse : vider la saisie, ou montrer les refus. */
export type Issue =
  { operation: Operation } | { refus: Refus; envoyes: number[] } | null;

/**
 * Envoi d'un geste avec sa clé d'idempotence (ADR 0007) et la règle du
 * porteur après une réponse non reçue : « Figer la saisie » (T249).
 *
 * - La clé naît à l'ouverture et ne change qu'après un succès.
 * - Pas de réponse (coupure) : la saisie se fige ; seul « Réessayer le même
 *   envoi » renvoie le même corps sous la même clé. Le serveur rend le geste
 *   déjà enregistré, ou l'enregistre une fois.
 * - On sort de l'état figé par un succès ; par un 422 (le serveur a jugé le
 *   corps sans rien trouver sous cette clé : rien n'est enregistré, la saisie
 *   se corrige) ; par un 409 (clé déjà prise par un autre utilisateur : rien
 *   à notre nom, nouvelle clé) ; ou par « Abandonner cette saisie ». Tout
 *   autre statut (401, 403, 5xx, nouvelle coupure) ne prouve rien : la saisie
 *   reste figée.
 */
export function useGeste<Corps>(
  poster: (corps: Corps, cle: string) => Promise<Reponse>,
) {
  const [cle, setCle] = useState(nouvelleCle);
  const [envoi, setEnvoi] = useState(false);
  const [refus, setRefus] = useState<Refus | null>(null);
  const [figee, setFigee] = useState<{
    corps: Corps;
    envoyes: number[];
  } | null>(null);
  const [enregistree, setEnregistree] = useState<Operation | null>(null);
  const [abandonnee, setAbandonnee] = useState(false);
  // Un double appui part avant que l'état « envoi » soit relu : on le retient ici.
  const enCours = useRef(false);

  const envoyer = async (corps: Corps, envoyes: number[]): Promise<Issue> => {
    if (enCours.current) return null;
    enCours.current = true;
    setEnvoi(true);
    setRefus(null);
    setEnregistree(null);
    setAbandonnee(false);
    const resultat = await envoyerGeste(() => poster(corps, cle));
    enCours.current = false;
    setEnvoi(false);

    if ("operation" in resultat) {
      setFigee(null);
      setCle(nouvelleCle());
      setEnregistree(resultat.operation);
      return resultat;
    }
    const { refus: lu, statut } = resultat;
    if (statut === 422) {
      setFigee(null);
    } else if (statut === 409) {
      setFigee(null);
      setCle(nouvelleCle());
    } else if (statut === 0 || figee) {
      setFigee({ corps, envoyes });
    }
    setRefus(
      statut === 409
        ? {
            ...lu,
            detail: `${lu.detail} Rien n'est enregistré à votre nom : vous pouvez renvoyer la saisie.`,
          }
        : lu,
    );
    return { refus: lu, envoyes };
  };

  const reessayer = () =>
    figee ? envoyer(figee.corps, figee.envoyes) : Promise.resolve(null);

  /** Sortie de l'état figé sans réponse du serveur : nouvelle clé, saisie à vider. */
  const abandonner = () => {
    setFigee(null);
    setRefus(null);
    setCle(nouvelleCle());
    setAbandonnee(true);
  };

  return {
    envoi,
    refus,
    figee: figee !== null,
    enregistree,
    abandonnee,
    envoyer,
    reessayer,
    abandonner,
  };
}
