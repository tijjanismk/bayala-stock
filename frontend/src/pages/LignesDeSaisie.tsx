import type { ReactNode } from "react";
import {
  CaseQuantite,
  LigneTable,
  TableLignes,
  type Colonne,
} from "@/components/formulaire/TableLignes";
import { RechercheArticle } from "@/components/RechercheArticle";
import { articles } from "@/pages/commandes/commandes";
import { idQuantite } from "@/pages/commandes/lignes";
import type { LigneSaisie, useLignes } from "@/pages/useLignes";

const QUANTITE: Colonne = { entete: "Quantité", className: "w-48" };

/**
 * Les lignes d'un geste où l'on ajoute des articles (E-21 pour la commande,
 * E-23 pour l'entrée, la correction et l'envoi) : la table N° | Article |
 * Quantité | colonnes du geste, « Ajouter un article » en dernière ligne.
 * Au clavier (E-3, E-6) : la recherche, Entrée choisit, la quantité, Entrée
 * revient à la recherche ; un article déjà dans la liste ramène à sa ligne
 * (T248). Le refus du serveur se dit sous sa ligne ; rien n'est jugé ici.
 */
export function LignesDeSaisie<Extra extends object>({
  saisie,
  titre,
  colonnes = [],
  cases,
  avantQuantite = false,
  nettoyer = (texte) => texte,
  rechercheAuDessus = false,
}: {
  saisie: ReturnType<typeof useLignes<Extra>>;
  titre: string;
  /** Les colonnes du geste après la quantité. */
  colonnes?: Colonne[];
  /** Leurs cases, dans le même ordre. */
  cases?: (ligne: LigneSaisie<Extra>) => ReactNode[];
  /** Les colonnes du geste précèdent la quantité (le sens d'une correction). */
  avantQuantite?: boolean;
  /** Ce qu'on retire de la quantité tapée (le signe d'une correction, T248). */
  nettoyer?: (texte: string) => string;
  /**
   * La recherche au-dessus de la table, pas en dernière ligne (la commande,
   * E-17, T762).
   */
  rechercheAuDessus?: boolean;
}) {
  const nombre = saisie.lignes.length;
  const toutes = avantQuantite
    ? [...colonnes, QUANTITE]
    : [QUANTITE, ...colonnes];
  const recherche = (
    <RechercheArticle
      champ={saisie.recherche}
      onChoisir={saisie.ajouter}
      enLigne={!rechercheAuDessus}
    />
  );
  const table = (
    <TableLignes
      titre={titre}
      idTitre="titre-lignes"
      colonnes={toutes}
      prochain={nombre + 1}
      pied={<strong>{articles(nombre)}</strong>}
      ajout={rechercheAuDessus ? undefined : recherche}
      retirable
    >
      {saisie.lignes.map((ligne, rang) => {
        const cle = saisie.cle(ligne);
        const id = idQuantite(cle);
        const erreur = saisie.erreurs.get(cle);
        return (
          <LigneTable
            key={cle}
            numero={rang + 1}
            article={ligne.article}
            colonnes={toutes}
            erreur={erreur}
            idErreur={`${id}-erreur`}
            onRetirer={() => saisie.retirer(cle)}
            cases={(() => {
              const quantite = (
                <CaseQuantite
                  key="quantite"
                  id={id}
                  article={ligne.article}
                  valeur={ligne.quantite}
                  erreur={erreur}
                  idErreur={`${id}-erreur`}
                  champ={saisie.champQuantite(cle)}
                  onChange={(quantite) =>
                    saisie.changer(cle, {
                      quantite: nettoyer(quantite),
                    } as Partial<LigneSaisie<Extra>>)
                  }
                  onSuivante={() => saisie.recherche.current?.focus()}
                />
              );
              const autres = cases?.(ligne) ?? [];
              return avantQuantite
                ? [...autres, quantite]
                : [quantite, ...autres];
            })()}
          />
        );
      })}
    </TableLignes>
  );
  return rechercheAuDessus ? (
    <div className="space-y-4">
      {recherche}
      {table}
    </div>
  ) : (
    table
  );
}
