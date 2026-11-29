// Aides communes des écrans d'import (I-1, I-3, E-22) : envoi du fichier,
// lecture d'un refus du serveur, pluriel, appels. Aucune règle : le serveur seul juge.
import { useRef, useState } from "react";
import type { components } from "@/api/schema";
import { MESSAGE_RESEAU } from "@/stock/donnees";

type ErreurImport = components["schemas"]["ErreurImport"];

export type Refus = { detail: string; lignes: ErreurImport[] };

export function pluriel(nombre: number, un: string, plusieurs: string) {
  return `${nombre} ${nombre > 1 ? plusieurs : un}`;
}

/** Le refus du serveur : son message, et ses lignes quand il en donne. */
export function lireRefus(corps: unknown, statut: number): Refus {
  const erreur = corps as { detail?: unknown; lignes?: unknown } | undefined;
  if (typeof erreur?.detail !== "string") {
    return {
      detail: `Le serveur a répondu par une erreur (${statut}). Recommencez ; si cela continue, prévenez l'administrateur.`,
      lignes: [],
    };
  }
  const lignes = Array.isArray(erreur.lignes)
    ? (erreur.lignes as ErreurImport[])
    : [];
  return { detail: erreur.detail, lignes };
}

export function envoiDu(fichier: File) {
  return {
    body: { fichier: "" },
    bodySerializer: () => {
      const donnees = new FormData();
      donnees.append("fichier", fichier);
      return donnees;
    },
  };
}

type Etape = "apercu" | "import";
type Reponse<T> = { data?: T; error?: unknown; response: Response };

/**
 * Les appels d'un écran d'import (E-22) : un seul en cours. La réponse d'un
 * aperçu dépassé par un autre (fichier choisi de nouveau, site changé) est
 * ignorée : l'aperçu affiché est toujours celui du dernier choix. Celle d'un
 * import ne l'est jamais (l'écran ne permet rien d'autre pendant l'import).
 * `alors` reçoit les données d'une réponse retenue qui réussit ;
 * `etapeRefusee` dit si le refus affiché vient de l'aperçu ou de l'import.
 */
export function useAppel() {
  const [enCours, setEnCours] = useState<Etape | null>(null);
  const [refus, setRefus] = useState<Refus | null>(null);
  const [etapeRefusee, setEtapeRefusee] = useState<Etape | null>(null);
  const dernierApercu = useRef(0);

  async function appeler<T>(
    etape: Etape,
    appel: () => Promise<Reponse<T>>,
    alors: (donnees: T) => void,
  ) {
    const numero =
      etape === "apercu" ? ++dernierApercu.current : dernierApercu.current;
    const retenu = () => etape === "import" || numero === dernierApercu.current;
    const refuser = (motif: Refus) => {
      setRefus(motif);
      setEtapeRefusee(etape);
    };
    setEnCours(etape);
    setRefus(null);
    try {
      const { data, error, response } = await appel();
      if (!retenu()) return;
      if (data !== undefined) alors(data);
      else refuser(lireRefus(error, response.status));
    } catch {
      if (retenu()) refuser({ detail: MESSAGE_RESEAU, lignes: [] });
    } finally {
      if (retenu()) setEnCours(null);
    }
  }

  return {
    enCours,
    refus,
    etapeRefusee,
    appeler,
    /** Un refus de l'écran lui-même (aucun site où importer). */
    refuser: (motif: Refus) => {
      setRefus(motif);
      setEtapeRefusee(null);
    },
  };
}

/** Les lignes d'un aperçu, dans l'ordre du fichier (colonne 0 : la ligne). */
export function parLigne(lignes: (string | number)[][]) {
  return [...lignes].sort((a, b) => Number(a[0]) - Number(b[0]));
}
