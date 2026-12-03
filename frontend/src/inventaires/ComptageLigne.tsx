import { useEffect, useRef, useState, type FormEvent, type Ref } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { MessageRefus } from "@/components/formulaire/MessageEnvoi";
import { RechercheArticle } from "@/components/RechercheArticle";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  ETATS_DE_LIGNE,
  type InventaireDetail,
  type LigneInventaire,
} from "@/inventaires/donnees";
import { avecUnite, envoyerGeste, quantitePourEnvoi } from "@/pages/saisie";
import { quantiteLisible } from "@/stock/formats";

type CorpsComptage = components["schemas"]["Comptage"];

/** Ce que l'écran sait de l'article à compter : la recherche ou la ligne le donnent. */
export type ArticleACompter = {
  id: number;
  code: string;
  nom: string;
  unite: string;
};

/**
 * L'article choisi pour le comptage ; `jeton` change à chaque choix, pour que
 * le champ de la quantité reparte de zéro et reprenne le focus, même quand on
 * choisit deux fois le même article.
 */
export type ACompter = {
  article: ArticleACompter;
  quantite: string;
  jeton: number;
};

type Arret =
  | { genre: "quantite"; message: string }
  | { genre: "article"; message: string }
  | { genre: "refus"; detail: string }
  | { genre: "sans-reponse" };

const ID_QUANTITE = "quantite-comptee";
const ID_ARTICLE = "article-a-compter";

/**
 * « Compter un article » d'un inventaire ouvert (E-33, ADR 0025) : la recherche
 * choisit l'article, puis sa quantité comptée s'enregistre, une ligne à la
 * fois ; Entrée dans la quantité l'envoie. Compter un article déjà compté le
 * recompte. Aucune règle ici : le serveur lit le stock, juge la quantité
 * (vide, négative, trop de décimales), l'article et l'état de la ligne, et
 * son refus se dit sous le champ. Le comptage n'a pas de clé : recompter
 * remplace, le renvoyer est sans risque ; sans réponse, l'écran relit.
 */
export function ComptageLigne({
  inventaire,
  aCompter,
  recherche,
  onChoisir,
  onCompte,
  onSansSucces,
}: {
  inventaire: InventaireDetail;
  aCompter: ACompter | null;
  /** Le champ de recherche : il reprend le focus après un comptage. */
  recherche: Ref<HTMLInputElement>;
  onChoisir: (article: ArticleACompter, quantite?: string) => void;
  onCompte: (rendu: InventaireDetail, article: ArticleACompter) => void;
  /** Refus ou réponse non reçue : l'état a pu changer, l'écran le relit. */
  onSansSucces: () => void;
}) {
  return (
    <Card className="@container">
      <h2 className="text-lg font-bold">Compter un article</h2>
      <RechercheArticle
        champ={recherche}
        onChoisir={onChoisir}
        libelle="Article à compter"
        aide="Code ou nom, dès deux lettres. Entrée choisit, puis la quantité comptée."
      />
      {aCompter && (
        <SaisieDuComptage
          key={aCompter.jeton}
          inventaire={inventaire}
          article={aCompter.article}
          depart={aCompter.quantite}
          ligne={inventaire.lignes.find(
            (ligne) => ligne.article_id === aCompter.article.id,
          )}
          onCompte={onCompte}
          onSansSucces={onSansSucces}
        />
      )}
    </Card>
  );
}

function SaisieDuComptage({
  inventaire,
  article,
  depart,
  ligne,
  onCompte,
  onSansSucces,
}: {
  inventaire: InventaireDetail;
  article: ArticleACompter;
  depart: string;
  /** La ligne déjà comptée de cet article, s'il y en a une. */
  ligne: LigneInventaire | undefined;
  onCompte: (rendu: InventaireDetail, article: ArticleACompter) => void;
  onSansSucces: () => void;
}) {
  const [quantite, setQuantite] = useState(depart);
  const [envoi, setEnvoi] = useState(false);
  const [arret, setArret] = useState<Arret | null>(null);
  // Un double appui part avant que l'état « envoi » soit relu : on le retient ici.
  const enCours = useRef(false);
  const champ = useRef<HTMLInputElement>(null);
  const erreurQuantite =
    arret?.genre === "quantite" ? arret.message : undefined;
  const erreurArticle = arret?.genre === "article" ? arret.message : undefined;

  // L'article vient d'être choisi : la suite se tape dans la quantité.
  useEffect(() => {
    champ.current?.focus();
  }, []);

  const compter = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (enCours.current) return;
    enCours.current = true;
    setEnvoi(true);
    setArret(null);
    const corps: CorpsComptage = {
      article: article.id,
      quantite: quantitePourEnvoi(quantite),
    };
    const resultat = await envoyerGeste(() =>
      api.POST("/api/inventaires/{inventaire_id}/lignes", {
        params: { path: { inventaire_id: inventaire.id } },
        body: corps,
      }),
    );
    enCours.current = false;
    setEnvoi(false);
    if ("enregistre" in resultat) {
      onCompte(resultat.enregistre, article);
      return;
    }
    const { refus, statut } = resultat;
    if (refus.champs?.quantite) {
      setArret({ genre: "quantite", message: refus.champs.quantite });
      champ.current?.focus();
      return;
    }
    if (refus.champs?.article) {
      setArret({ genre: "article", message: refus.champs.article });
      return;
    }
    setArret(
      statut === 0 || statut >= 500
        ? { genre: "sans-reponse" }
        : { genre: "refus", detail: refus.detail },
    );
    onSansSucces();
  };

  return (
    <form
      onSubmit={compter}
      noValidate
      aria-label={`Comptage de ${article.nom}`}
      className="space-y-3 border-t border-input pt-3"
    >
      {arret?.genre === "refus" && <MessageRefus detail={arret.detail} />}
      {arret?.genre === "sans-reponse" && (
        <Alert variant="attention">
          <AlertTitle>Réponse non reçue</AlertTitle>
          <AlertDescription>
            Le comptage est peut-être déjà enregistré : l'écran relit
            l'inventaire. Si la ligne n'y est pas, renvoyez-le ; recompter
            remplace le comptage précédent, rien ne se compte deux fois.
          </AlertDescription>
        </Alert>
      )}
      <div>
        <p
          id={ID_ARTICLE}
          tabIndex={-1}
          aria-describedby={erreurArticle ? `${ID_ARTICLE}-erreur` : undefined}
          className="font-semibold break-words"
        >
          {article.nom}
        </p>
        <p className="text-sm text-muted-foreground">{article.code}</p>
        {erreurArticle && (
          <MessageDeChamp id={`${ID_ARTICLE}-erreur`} alerte>
            {erreurArticle}
          </MessageDeChamp>
        )}
      </div>
      <div className="flex min-w-0 flex-col gap-1.5">
        <Label htmlFor={ID_QUANTITE}>
          Quantité comptée
          <span className="sr-only">
            {" "}
            de {article.nom}, en {article.unite}
          </span>
        </Label>
        <div className="flex items-center gap-2">
          <Input
            ref={champ}
            id={ID_QUANTITE}
            inputMode="decimal"
            autoComplete="off"
            className="w-36 text-right tabular-nums"
            value={quantite}
            aria-invalid={erreurQuantite ? true : undefined}
            aria-describedby={`${ID_QUANTITE}-aide${erreurQuantite ? ` ${ID_QUANTITE}-erreur` : ""}`}
            onChange={(evenement) => {
              setQuantite(evenement.target.value);
              if (erreurQuantite) setArret(null);
            }}
          />
          <span className="text-muted-foreground">{article.unite}</span>
        </div>
        {erreurQuantite && (
          <MessageDeChamp id={`${ID_QUANTITE}-erreur`} alerte>
            {erreurQuantite}
          </MessageDeChamp>
        )}
        <p id={`${ID_QUANTITE}-aide`} className="text-sm text-muted-foreground">
          {ligne
            ? `Déjà compté : ${avecUnite(quantiteLisible(ligne.quantite_comptee), ligne.unite)}, état « ${ETATS_DE_LIGNE[ligne.etat].mot} ». Un nouveau comptage remplace le précédent tant que la ligne n'est pas validée.`
            : "Ce qui est sur le site, zéro compris. Le serveur lit le stock et calcule l'écart."}
        </p>
      </div>
      <div className="flex max-sm:[&_button]:w-full">
        <Button type="submit" variant="outline" disabled={envoi}>
          {envoi ? "Enregistrement…" : "Enregistrer le comptage"}
        </Button>
      </div>
    </form>
  );
}
