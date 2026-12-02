// Aides des rapports des mouvements, des transferts et de l'audit (E-10).
// Aucune règle : le serveur filtre, trie, compte et choisit la période par
// défaut ; l'écran lit l'adresse, envoie les filtres et écrit en français.

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { api } from "@/api/client";
import type { operations } from "@/api/schema";
import { appelerApi, entierPositif, MESSAGE_RESEAU } from "@/stock/donnees";
import { jourDeLAdresse, magasinDeLAdresse } from "./commun";

/** Le droit qui ouvre le journal d'audit (`audit.voir_journal_audit`, A-7). */
export const DROIT_AUDIT = "audit.voir_journal_audit";

type Nature = NonNullable<
  NonNullable<operations["rapport_mouvements"]["parameters"]["query"]>["nature"]
>;

/** Les gestes que le journal sait filtrer (la liste du schéma de l'API). */
export const NATURES = [
  "entree",
  "livraison",
  "retour",
  "envoi",
  "reception",
  "correction",
  "stock_initial",
  "inventaire", // écarts d'un inventaire validé (ADR 0025)
] as const satisfies readonly Nature[];

export function natureDeLAdresse(texte: string | null): Nature | undefined {
  return NATURES.find((nature) => nature === texte);
}

/**
 * Les tables du journal d'audit et leur nom en français, recopiés de
 * `backend/rapports/audit.py` (`TABLES`) pour la liste du filtre (T325) :
 * l'API ne donne que les codes. Les lignes, elles, portent le nom du serveur.
 */
export const TABLES_AUDIT = {
  referentiels_site: "Sites",
  referentiels_article: "Articles",
  referentiels_client: "Clients",
  referentiels_unite: "Unités",
  comptes_utilisateur: "Comptes",
  comptes_utilisateur_groups: "Groupes d'un compte",
  comptes_utilisateur_user_permissions: "Droits d'un compte",
  auth_group: "Groupes",
  auth_group_permissions: "Droits d'un groupe",
  auth_permission: "Droits",
  comptes_siteautorise: "Sites autorisés",
  commandes_commande: "Commandes",
  commandes_lignecommande: "Lignes de commande",
  stock_deplacement: "Déplacements",
  stock_lignedeplacement: "Lignes de déplacement",
  stock_inventaire: "Inventaires",
  stock_ligneinventaire: "Lignes d'inventaire",
} as const satisfies Record<
  NonNullable<
    NonNullable<operations["rapport_audit"]["parameters"]["query"]>["table"]
  >,
  string
>;

export type TableAudit = keyof typeof TABLES_AUDIT;

export function tableDeLAdresse(texte: string | null): TableAudit | undefined {
  return texte && Object.hasOwn(TABLES_AUDIT, texte)
    ? (texte as TableAudit)
    : undefined;
}

/** Les filtres communs lus dans l'adresse : site, article, période, auteur. */
export function useFiltresDeLAdresse() {
  const [parametres, setParametres] = useSearchParams();
  return {
    parametres,
    setParametres,
    site: magasinDeLAdresse(parametres.get("site")),
    articleId: entierPositif(parametres.get("article")),
    auteurId: entierPositif(parametres.get("auteur")),
    depuis: jourDeLAdresse(parametres.get("depuis")),
    jusqua: jourDeLAdresse(parametres.get("jusqua")),
  };
}

/** L'article choisi dans l'adresse, lu par son identifiant (code, nom). */
export function useArticle(id: number | null) {
  return useQuery({
    queryKey: ["articles", id],
    queryFn: () =>
      appelerApi(() =>
        api.GET("/api/articles/{article_id}", {
          params: { path: { article_id: id ?? 0 } },
        }),
      ),
    enabled: id !== null,
    retry: (essais: number, erreur: Error) =>
      erreur.message === MESSAGE_RESEAU && essais < 1,
  });
}

/**
 * Le champ qui a le focus va disparaître (article choisi ou filtre retiré) :
 * le focus passe à « Afficher », le geste suivant, au lieu de tomber sur la page.
 */
export function focaliserAfficher(element: Element | null) {
  element
    ?.closest("form")
    ?.querySelector<HTMLButtonElement>('button[type="submit"]')
    ?.focus();
}

/** L'article retenu par un filtre : son identifiant, et ses mots s'ils sont lus. */
export type ArticleChoisi = { id: number; nom?: string; code?: string };

export const MESSAGE_ARTICLE_NON_CHOISI =
  "Choisissez un article dans la liste, ou videz le champ.";

/**
 * Le texte tapé dans « Article » sans choix dans la liste : « Afficher » le
 * refuse (sinon le rapport partirait sur tous les articles sans le dire).
 */
export function useArticleAttendu() {
  const [texte, setTexte] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  return {
    erreur,
    taper: (valeur: string) => {
      setTexte(valeur);
      setErreur(null);
    },
    verifier: (article: ArticleChoisi | null) => {
      const bloque = !article && texte.trim() !== "";
      setErreur(bloque ? MESSAGE_ARTICLE_NON_CHOISI : null);
      return !bloque;
    },
  };
}

export type ArticleAttendu = ReturnType<typeof useArticleAttendu>;
