import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Icone } from "@/components/Icone";
import { useEnvoi } from "@/pages/referentiels/envoi";
import { exiger } from "@/pages/referentiels/erreurs";
import { useSaisie } from "@/pages/referentiels/saisie";
import {
  BarreValidation,
  ChampTexte,
  MessageInchange,
  MessageRefus,
} from "@/pages/referentiels/Formulaire";

export type Article = components["schemas"]["ArticleSortie"];

// Le code n'est affiché qu'à la modification : à la création, le serveur le
// donne (ADR 0017) et un refus qui le viserait va en tête du formulaire.
const CHAMPS_CREATION = ["nom", "unite"];
const CHAMPS_MODIFICATION = ["code", "nom", "unite"];

/** Les unités actives, par nom (`GET /api/unites`, M-16). */
function useUnites() {
  return useQuery({
    queryKey: ["unites"],
    queryFn: () => exiger(api.GET("/api/unites")),
  });
}

/**
 * Saisie d'un article (E-2, `article-nouveau.html`) : vide pour un nouvel
 * article, sans code (E-15 : le serveur le donne et l'écran l'affiche après
 * l'enregistrement) ; rempli pour le modifier, le code alors en lecture
 * seule. L'unité se choisit dans la liste du serveur, jamais en saisie
 * libre ; l'unité actuelle reste proposée même archivée. La modification
 * n'envoie que les champs que l'utilisateur a changés depuis le chargement,
 * jamais le code (T294) ; si rien n'a changé, rien n'est envoyé et l'écran
 * le dit.
 */
export function FormulaireArticle({
  article,
  onEnregistre,
}: {
  article?: Article;
  onEnregistre: (article: Article) => void;
}) {
  const {
    saisie,
    changes: modifies,
    changer,
  } = useSaisie({
    code: article?.code ?? "",
    nom: article?.nom ?? "",
    unite: article?.unite ?? "pièce",
  });
  const { code, nom, unite } = saisie;
  const [inchange, setInchange] = useState(false);
  const unites = useUnites();
  const noms = (unites.data ?? []).map((u) => u.nom);
  const choix = unite && !noms.includes(unite) ? [unite, ...noms] : noms;
  const champs = article ? CHAMPS_MODIFICATION : CHAMPS_CREATION;
  const requetes = useQueryClient();
  // Le code ne se modifie pas : seuls le nom et l'unité partent (T294).
  const changes = article && {
    ...(modifies.nom !== undefined && { nom: modifies.nom }),
    ...(modifies.unite !== undefined && { unite: modifies.unite }),
  };

  const { refus, enCours, envoyer } = useEnvoi({
    cle: ["articles", "envoi"],
    prefixe: "article",
    champs,
    envoyer: (): Promise<Article> =>
      article
        ? exiger(
            api.PATCH("/api/articles/{article_id}", {
              params: { path: { article_id: article.id } },
              body: changes ?? {},
            }),
          )
        : exiger(api.POST("/api/articles", { body: { nom, unite } })),
    apres: async (enregistre: Article) => {
      await requetes.invalidateQueries({ queryKey: ["articles"] });
      onEnregistre(enregistre);
    },
  });

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault();
    const rien = changes !== undefined && Object.keys(changes).length === 0;
    setInchange(rien);
    if (!rien) envoyer();
  }

  return (
    <form noValidate onSubmit={soumettre} className="space-y-5">
      <MessageRefus
        prefixe="article"
        titre={
          article
            ? "L'article n'est pas modifié."
            : "L'article n'est pas enregistré."
        }
        refus={refus}
        champsAffiches={champs}
      />
      <MessageInchange visible={inchange} />
      <Card className="max-w-xl">
        {article && (
          <ChampTexte
            id="article-code"
            libelle="Code"
            value={code}
            readOnly
            aide="Donné par le serveur, il ne se modifie pas."
            erreur={refus?.champs.code}
          />
        )}
        <ChampTexte
          id="article-nom"
          libelle="Nom"
          value={nom}
          onChange={(e) => changer("nom", e.target.value)}
          autoComplete="off"
          erreur={refus?.champs.nom}
        />
        <ChampUnite
          valeur={unite}
          choix={choix}
          enErreur={unites.isError}
          onChange={(valeur) => changer("unite", valeur)}
          erreur={refus?.champs.unite}
        />
      </Card>
      <BarreValidation
        resume={
          <>
            <strong className="text-foreground">
              {nom.trim() || "Article sans nom"}
            </strong>
            , unité : {unite.trim() || "aucune"}
          </>
        }
      >
        <Button type="submit" disabled={enCours}>
          Enregistrer l'article
        </Button>
      </BarreValidation>
    </form>
  );
}

/** L'unité, choisie dans la liste du serveur ; son refus dessous, en alerte. */
function ChampUnite({
  valeur,
  choix,
  enErreur,
  onChange,
  erreur,
}: {
  valeur: string;
  choix: string[];
  enErreur: boolean;
  onChange: (valeur: string) => void;
  erreur?: string;
}) {
  const decrit = [erreur && "erreur-article-unite", "aide-article-unite"]
    .filter(Boolean)
    .join(" ");
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor="article-unite">Unité</Label>
      <select
        id="article-unite"
        value={valeur}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={decrit}
        className="flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground"
      >
        {valeur === "" && <option value="">Choisir une unité</option>}
        {choix.map((nom) => (
          <option key={nom} value={nom}>
            {nom}
          </option>
        ))}
      </select>
      {erreur && (
        <span
          id="erreur-article-unite"
          role="alert"
          className="flex items-start gap-1.5 font-semibold text-refus"
        >
          <Icone nom="alerte" className="size-5" />
          {erreur}
        </span>
      )}
      <span id="aide-article-unite" className="text-sm text-muted-foreground">
        {enErreur
          ? "La liste des unités n'a pas pu être lue : rechargez la page."
          : "Une seule unité par article. Elle se fige au premier mouvement."}
      </span>
    </div>
  );
}
