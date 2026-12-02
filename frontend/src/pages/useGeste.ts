import { useRef, useState } from "react";
import { envoyerGeste, nouvelleCle, type Refus } from "@/pages/saisie";

type Reponse<Rendu> = { data?: Rendu; error?: unknown; response: Response };

/**
 * Ce que l'écran fait de la réponse : vider la saisie, ou montrer les refus.
 * `Rendu` est ce que la route rend au succès : une opération, un transfert,
 * une commande.
 */
export type Issue<Rendu> =
  { enregistre: Rendu } | { refus: Refus; envoyes: number[] } | null;

/**
 * Envoi d'un geste avec sa clé d'idempotence (ADR 0007) et la règle du
 * porteur après une réponse non reçue : « Figer la saisie » (T249).
 *
 * - La clé naît à l'ouverture et change après un succès, un 409, un abandon,
 *   ou quand l'écran envoie un autre geste (`autreCle` : la commande renvoyée
 *   après un refus, T763).
 * - Pas de réponse (coupure) ou une erreur 5xx : la saisie se fige ; seul
 *   « Réessayer le même envoi » renvoie le même corps sous la même clé. Le
 *   serveur rend le geste déjà enregistré, ou l'enregistre une fois. Un 5xx
 *   ne prouve rien : 502, 503 et 504 viennent de Caddy pendant que Django a
 *   pu écrire, et un 500 de Django peut suivre l'écriture (réponse construite
 *   après le service). Un 4xx d'un premier envoi ne fige pas : 401 et 403
 *   tombent à la porte, avant la vue, ou dans le service avant toute écriture
 *   (droit, site) ; 400, 404, 409 et 422 n'écrivent rien.
 * - On sort de l'état figé par un succès ; par un 422 (le serveur a jugé le
 *   corps sans rien trouver sous cette clé : rien n'est enregistré, la saisie
 *   se corrige) ; par un 409 (clé déjà prise par un autre utilisateur : rien
 *   à notre nom, nouvelle clé) ; ou par « Abandonner cette saisie ». Une fois
 *   figée, tout autre statut (401, 403, 5xx, nouvelle coupure) ne dit rien
 *   du premier envoi : la saisie reste figée.
 */
export function useGeste<Corps, Rendu>(
  poster: (corps: Corps, cle: string) => Promise<Reponse<Rendu>>,
) {
  const [cle, setCle] = useState(nouvelleCle);
  const [envoi, setEnvoi] = useState(false);
  const [refus, setRefus] = useState<Refus | null>(null);
  const [figee, setFigee] = useState<{
    corps: Corps;
    envoyes: number[];
  } | null>(null);
  const [enregistree, setEnregistree] = useState<Rendu | null>(null);
  const [abandonnee, setAbandonnee] = useState(false);
  // Un double appui part avant que l'état « envoi » soit relu : on le retient ici.
  const enCours = useRef(false);

  const envoyer = async (
    corps: Corps,
    envoyes: number[],
    /**
     * Un autre geste que celui refusé : dans la commande, tout renvoi après
     * un refus part sous une clé neuve (T662, T763), gardée ensuite pour
     * « Réessayer le même envoi » après une coupure.
     */
    autreCle = false,
  ): Promise<Issue<Rendu>> => {
    if (enCours.current) return null;
    const utilisee = autreCle ? nouvelleCle() : cle;
    if (autreCle) setCle(utilisee);
    enCours.current = true;
    setEnvoi(true);
    setRefus(null);
    setEnregistree(null);
    setAbandonnee(false);
    const resultat = await envoyerGeste(() => poster(corps, utilisee));
    enCours.current = false;
    setEnvoi(false);

    if ("enregistre" in resultat) {
      setFigee(null);
      setCle(nouvelleCle());
      setEnregistree(resultat.enregistre);
      return resultat;
    }
    const { refus: lu, statut } = resultat;
    if (statut === 422) {
      setFigee(null);
    } else if (statut === 409) {
      setFigee(null);
      setCle(nouvelleCle());
    } else if (statut === 0 || statut >= 500 || figee) {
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
