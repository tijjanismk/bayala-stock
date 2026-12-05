// Les gestes de la fiche d'un client (E-42) : où chacun mène, et qui le voit.
// Aucune règle : chaque geste ouvre l'écran qui existe déjà, client ou
// commande déjà choisis ; l'écran masque ce que le droit ne permet pas, le
// serveur seul juge.

import { estPermise } from "@/coque/menu";
import {
  cheminLivraison,
  peutAnnuler,
  peutLivrer,
} from "@/pages/commandes/livraison";
import { peutRetourner } from "@/pages/commandes/retour";

export { cheminLivraison };
export { cheminRetours } from "@/pages/commandes/retour";

/** Modifier un client (`PATCH /api/clients/{id}`). */
export const DROIT_CLIENTS = "referentiels.gerer_clients";

export type GestesPermis = {
  nouvelleCommande: boolean;
  livrer: boolean;
  annuler: boolean;
  retour: boolean;
  modifier: boolean;
};

/**
 * Ce que la fiche montre selon les droits de `/api/moi`. `null` (hors de la
 * garde de session, tests des écrans) : comme le menu et la fiche d'une
 * commande, tout sauf l'annulation (T315).
 */
export function gestesPermis(droits: readonly string[] | null): GestesPermis {
  const permis = (id: string) => droits === null || estPermise(id, droits);
  return {
    nouvelleCommande: permis("commande-nouvelle"),
    livrer: peutLivrer(droits),
    annuler: peutAnnuler(droits),
    retour: peutRetourner(droits),
    modifier: droits === null || droits.includes(DROIT_CLIENTS),
  };
}

/** La saisie d'une commande, ce client déjà choisi. */
export function cheminNouvelleCommande(client: number): string {
  return `/commandes/nouvelle?client=${client}`;
}

/** La livraison d'une commande, la fenêtre d'annulation du non-livré ouverte. */
export function cheminAnnulation(commande: number): string {
  return `${cheminLivraison(commande)}?annuler=oui`;
}

/** Le rapport de ce client (E-9), qui lit son client dans l'adresse. */
export function cheminRapport(client: number): string {
  return `/rapports/client?client=${client}`;
}
