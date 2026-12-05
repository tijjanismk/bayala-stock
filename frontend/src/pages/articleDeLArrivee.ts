import { useEffect, useRef } from "react";
import { useLocation, useSearchParams } from "react-router";
import { useArticle } from "@/rapports/journal";
import type { Article } from "@/pages/saisie";
import { entierPositif } from "@/stock/donnees";

/**
 * E-44 : `?article=<id>` (venu de la palette) ajoute cet article aux lignes
 * de l'Entrée ou de la Correction à l'arrivée, rien d'autre ; le focus va à
 * sa quantité. Une fois par arrivée : un autre article choisi alors que
 * l'écran est déjà ouvert s'ajoute aux lignes déjà là ; le même article
 * choisi de nouveau (après un enregistrement) revient en ligne. Un identifiant
 * illisible ou inconnu n'ajoute rien, sans message : le serveur juge à
 * l'envoi, archivé compris (porteur, 2026-12-05).
 */
export function useArticleDeLArrivee(ajouter: (article: Article) => void) {
  const [parametres] = useSearchParams();
  // Chaque navigation a sa clé, même vers la même adresse (la palette).
  const { key: arrivee } = useLocation();
  const id = entierPositif(parametres.get("article"));
  const lu = useArticle(id);
  const article = id !== null && lu.data?.id === id ? lu.data : null;
  // L'arrivée déjà servie ; le mode strict de React lance deux fois l'effet
  // au montage, la ligne ne s'ajoute qu'une fois.
  const servie = useRef<string | null>(null);
  useEffect(() => {
    if (!article) return;
    const cle = `${arrivee}:${article.id}`;
    if (servie.current === cle) return;
    servie.current = cle;
    ajouter(article);
  }, [arrivee, article, ajouter]);
}
