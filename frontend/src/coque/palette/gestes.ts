import type { components } from "@/api/schema";
import { estPermise } from "@/coque/menu";
import { cheminLivraison, peutLivrer } from "@/pages/commandes/livraison";
import { cheminRetours, peutRetourner } from "@/pages/commandes/retour";

// Les gestes que la palette propose sur un résultat (E-43) : un libellé et un
// chemin, chacun selon son droit. L'écran masque ce qui n'est pas permis ; il
// ne protège rien, le serveur juge à l'arrivée. Sans session connue (droits
// null, tests des écrans), tout s'affiche, comme le menu et la fiche.

export type ArticleTrouve = components["schemas"]["ArticleSortie"];
export type ClientTrouve = components["schemas"]["ClientSortie"];
export type CommandeTrouvee = components["schemas"]["CommandeResume"];
/** Une commande relue par son identifiant (derniers ouverts, E-44). */
export type CommandeLue = components["schemas"]["CommandeDetail"];

export type Geste = {
  /** Libellé affiché sur le bouton du geste. */
  texte: string;
  /** Nom complet pour le lecteur d'écran (« Mouvements de SUC-001 Sucre »). */
  nom: string;
  chemin: string;
};

type Droits = readonly string[] | null;

/** Vrai si l'entrée `id` du menu est permise, ou sans session connue. */
function permis(id: string, droits: Droits): boolean {
  return droits === null || estPermise(id, droits);
}

/** Article : sa fiche et le journal de ses mouvements, sans droit (menu). */
export function gestesArticle(article: ArticleTrouve): Geste[] {
  const qui = `${article.code} ${article.nom}`;
  return [
    {
      texte: "Fiche",
      nom: `Fiche de ${qui}`,
      chemin: `/articles/${article.id}`,
    },
    {
      texte: "Mouvements",
      nom: `Mouvements de ${qui}`,
      chemin: `/rapports/mouvements?article=${article.id}`,
    },
  ];
}

/**
 * E-44 : une entrée ou une correction de cet article, chacune avec le droit
 * de son entrée du menu ; l'écran arrive avec l'article déjà en ligne
 * (paramètre `article`).
 */
export function gestesDeStock(
  article: ArticleTrouve,
  droits: Droits,
  superutilisateur = false,
): Geste[] {
  const qui = `${article.code} ${article.nom}`;
  const gestes: Geste[] = [];
  if (permis("entree", droits)) {
    gestes.push({
      texte: "Entrée",
      nom: `Entrée de ${qui}`,
      chemin: `/entree?article=${article.id}`,
    });
  }
  if (droits === null || estPermise("correction", droits, superutilisateur)) {
    gestes.push({
      texte: "Correction",
      nom: `Correction de ${qui}`,
      chemin: `/correction?article=${article.id}`,
    });
  }
  return gestes;
}

/**
 * Client : sa fiche avec le droit de l'entrée « Clients » du menu, son
 * rapport (sans droit, comme la page « Rapports »), et une commande pour lui
 * avec le droit de « Nouvelle commande » (paramètre `client` d'E-42).
 */
export function gestesClient(client: ClientTrouve, droits: Droits): Geste[] {
  const gestes: Geste[] = [];
  if (permis("clients", droits)) {
    gestes.push({
      texte: "Fiche",
      nom: `Fiche de ${client.nom}`,
      chemin: `/clients/${client.id}`,
    });
  }
  gestes.push({
    texte: "Rapport",
    nom: `Rapport du client ${client.nom}`,
    chemin: `/rapports/client?client=${client.id}`,
  });
  if (permis("commande-nouvelle", droits)) {
    gestes.push({
      texte: `Nouvelle commande pour ${client.nom}`,
      nom: `Nouvelle commande pour ${client.nom}`,
      chemin: `/commandes/nouvelle?client=${client.id}`,
    });
  }
  return gestes;
}

/**
 * Commande : l'ouvrir ; la livrer si elle n'est pas soldée, et un retour si
 * du livré existe, chacun avec son droit, comme les boutons de sa fiche.
 */
export function gestesCommande(
  commande: CommandeTrouvee,
  droits: Droits,
): Geste[] {
  const gestes: Geste[] = [
    {
      texte: "Ouvrir",
      nom: `Ouvrir la commande ${commande.numero}`,
      chemin: `/commandes/${commande.id}`,
    },
  ];
  if (!commande.soldee_le && peutLivrer(droits)) {
    gestes.push({
      texte: "Livrer",
      nom: `Livrer la commande ${commande.numero}`,
      chemin: cheminLivraison(commande.id),
    });
  }
  if (commande.livraison_commencee && peutRetourner(droits)) {
    gestes.push({
      texte: "Retour",
      nom: `Retour sur la commande ${commande.numero}`,
      chemin: cheminRetours(commande.id),
    });
  }
  return gestes;
}

/** Une fiche des derniers ouverts, relue au serveur (E-44). */
export type FicheLue =
  | { sorte: "article"; article: ArticleTrouve }
  | { sorte: "client"; client: ClientTrouve }
  | { sorte: "commande"; commande: CommandeLue };

/**
 * Le geste d'une fiche des derniers ouverts : le premier que la recherche
 * offrirait, avec les mêmes droits. Article : sa fiche ; client : sa fiche,
 * ou son rapport sans le droit des clients ; commande : l'ouvrir.
 */
export function gesteDeLaFiche(fiche: FicheLue, droits: Droits): Geste {
  if (fiche.sorte === "article") return gestesArticle(fiche.article)[0];
  if (fiche.sorte === "client") return gestesClient(fiche.client, droits)[0];
  return {
    texte: "Ouvrir",
    nom: `Ouvrir la commande ${fiche.commande.numero}`,
    chemin: `/commandes/${fiche.commande.id}`,
  };
}
