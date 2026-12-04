// Aides de la liste des retours (E-34, A-29). Aucune règle : le serveur
// filtre, trie, compte et choisit la période par défaut ; l'écran lit
// l'adresse, envoie les filtres et montre ce que la réponse dit.

import { api } from "@/api/client";
import type { components, operations } from "@/api/schema";
import { lireRefus, RefusLu } from "@/pages/saisie";
import { MESSAGE_RESEAU } from "@/stock/donnees";

export type LigneRetour = components["schemas"]["LigneRetourRapport"];
export type CauseRetour = LigneRetour["cause"];

type RequeteRetours = NonNullable<
  operations["rapport_retours"]["parameters"]["query"]
>;

/** Où l'on enregistre un retour : la saisie d'E-5, déplacée par E-34. */
export const CHEMIN_NOUVEAU_RETOUR = "/retours/nouveau";

/**
 * Les causes du filtre, dans les mots du serveur, recopiés de
 * `backend/commandes/models.py` (`Retour.Cause`) : l'API ne donne que les
 * codes pour le filtre. Les lignes, elles, portent le libellé du serveur.
 */
export const CAUSES = {
  client: "Rendu par le client",
  erreur_saisie: "Reprise pour erreur de saisie",
} as const satisfies Record<CauseRetour, string>;

/** La cause de l'adresse ; une valeur que le filtre ne connaît pas est ignorée. */
export function causeDeLAdresse(texte: string | null): CauseRetour | undefined {
  return texte !== null && Object.hasOwn(CAUSES, texte)
    ? (texte as CauseRetour)
    : undefined;
}

/**
 * Une page des retours. Un refus du serveur garde ses champs (`RefusLu`) :
 * l'écran écrit le message sous le filtre que le serveur nomme (422) ; une
 * panne du réseau se dit comme ailleurs.
 */
export async function lireRetours(requete: RequeteRetours) {
  let reponse: Awaited<ReturnType<typeof appeler>>;
  try {
    reponse = await appeler(requete);
  } catch {
    throw new Error(MESSAGE_RESEAU);
  }
  if (reponse.data === undefined)
    throw new RefusLu(lireRefus(reponse.response.status, reponse.error));
  return reponse.data;
}

function appeler(requete: RequeteRetours) {
  return api.GET("/api/rapports/retours", { params: { query: requete } });
}
