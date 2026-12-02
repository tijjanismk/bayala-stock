import { useRef, useState } from "react";
import type { Article, Refus } from "@/pages/saisie";

/** Une ligne saisie : l'article, la quantité telle qu'écrite, et le reste. */
export type LigneSaisie<Extra> = {
  article: Article;
  quantite: string;
} & Extra;

/**
 * Lignes d'un écran de saisie (E-6) : ajout depuis la recherche avec le focus
 * sur la quantité, retrait, et les refus du serveur rattachés à leur ligne.
 * Le serveur donne le rang de la ligne envoyée (à partir de 1) : on le relie
 * à l'article de la liste envoyée, pas à la ligne affichée.
 */
export function useLignes<Extra extends object>(
  nouvelle: () => Extra,
  /** Lignes de départ : celles d'une commande rouverte pour la modifier (E-3). */
  depart: LigneSaisie<Extra>[] = [],
  /**
   * Ce qui désigne une ligne : son article par défaut ; une clé à elle quand
   * le même article peut faire deux lignes (la commande, E-17, T760).
   */
  cle: (ligne: LigneSaisie<Extra>) => number = (ligne) => ligne.article.id,
) {
  const [lignes, setLignes] = useState<LigneSaisie<Extra>[]>(depart);
  const [erreurs, setErreurs] = useState<Map<number, string>>(new Map());
  const champs = useRef(new Map<number, HTMLInputElement>());
  const aFocaliser = useRef<number | null>(null);
  const recherche = useRef<HTMLInputElement>(null);

  /**
   * Ajoute l'article et met le focus sur sa quantité ; s'il est déjà là, y va.
   * `quantite` : déjà tapée dans la recherche après une Entrée trop tôt (E-21).
   */
  const ajouter = (article: Article, quantite = "") => {
    const deja = lignes.find((ligne) => ligne.article.id === article.id);
    if (deja) {
      champs.current.get(cle(deja))?.focus();
      return;
    }
    const ligne = { article, quantite, ...nouvelle() } as LigneSaisie<Extra>;
    aFocaliser.current = cle(ligne);
    setLignes((avant) => [...avant, ligne]);
  };

  /**
   * Ajoute une ligne telle quelle, même si son article est déjà là (un autre
   * site, E-17), juste après la ligne `apres` ; focus sur sa quantité.
   */
  const inserer = (ligne: LigneSaisie<Extra>, apres?: number) => {
    aFocaliser.current = cle(ligne);
    setLignes((avant) => {
      const rang = avant.findIndex((choix) => cle(choix) === apres);
      return rang < 0
        ? [...avant, ligne]
        : [...avant.slice(0, rang + 1), ligne, ...avant.slice(rang + 1)];
    });
  };

  /** Le refus d'une ligne s'efface dès qu'on la change ou qu'on la retire. */
  const oublierRefus = (id: number) =>
    setErreurs((avant) => {
      if (!avant.has(id)) return avant;
      const apres = new Map(avant);
      apres.delete(id);
      return apres;
    });

  const changer = (
    id: number,
    valeurs: Partial<LigneSaisie<Extra>>,
    /** Un complément posé par l'écran (le site proposé, E-17), pas une correction. */
    garderRefus = false,
  ) => {
    setLignes((avant) =>
      avant.map((ligne) =>
        cle(ligne) === id ? { ...ligne, ...valeurs } : ligne,
      ),
    );
    if (!garderRefus) oublierRefus(id);
  };

  const retirer = (id: number) => {
    setLignes((avant) => avant.filter((ligne) => cle(ligne) !== id));
    oublierRefus(id);
    recherche.current?.focus();
  };

  /** Le champ de quantité d'une ligne (par sa clé) ; prend le focus quand la ligne arrive. */
  const champQuantite = (id: number) => (champ: HTMLInputElement | null) => {
    if (!champ) {
      champs.current.delete(id);
      return;
    }
    champs.current.set(id, champ);
    if (aFocaliser.current === id) {
      aFocaliser.current = null;
      champ.focus();
    }
  };

  /**
   * Rattache les refus du serveur aux lignes envoyées (leurs clés, dans
   * l'ordre d'envoi) ; focus sur la première.
   */
  const montrerRefus = (refus: Refus | null, envoyes: number[]) => {
    const parArticle = new Map<number, string>();
    refus?.lignes.forEach((message, rang) => {
      const id = envoyes[rang - 1];
      if (id !== undefined) parArticle.set(id, message);
    });
    setErreurs(parArticle);
    const premiere = envoyes.find((id) => parArticle.has(id));
    if (premiere !== undefined) champs.current.get(premiere)?.focus();
  };

  const vider = () => {
    setLignes([]);
    setErreurs(new Map());
  };

  return {
    lignes,
    erreurs,
    recherche,
    ajouter,
    inserer,
    cle,
    changer,
    retirer,
    champQuantite,
    montrerRefus,
    vider,
  };
}
