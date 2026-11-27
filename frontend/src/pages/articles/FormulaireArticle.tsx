import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  enRefus,
  exiger,
  focaliserLeRefus,
} from "@/pages/referentiels/erreurs";
import {
  BarreValidation,
  ChampTexte,
  MessageRefus,
} from "@/pages/referentiels/Formulaire";

export type Article = components["schemas"]["ArticleSortie"];

const CHAMPS = ["code", "nom", "unite"];

/**
 * Saisie d'un article (E-2, `article-nouveau.html`) : vide pour un nouvel
 * article, rempli pour le modifier, le code alors en lecture seule. La
 * modification n'envoie que les champs changés, jamais le code.
 */
export function FormulaireArticle({
  article,
  onEnregistre,
}: {
  article?: Article;
  onEnregistre: (article: Article) => void;
}) {
  const [code, setCode] = useState(article?.code ?? "");
  const [nom, setNom] = useState(article?.nom ?? "");
  const [unite, setUnite] = useState(article?.unite ?? "pièce");
  const requetes = useQueryClient();

  const envoi = useMutation({
    mutationFn: async (): Promise<Article> => {
      if (!article) {
        return exiger(
          api.POST("/api/articles", { body: { code, nom, unite } }),
        );
      }
      const changes = {
        ...(nom !== article.nom && { nom }),
        ...(unite !== article.unite && { unite }),
      };
      if (Object.keys(changes).length === 0) return article;
      return exiger(
        api.PATCH("/api/articles/{article_id}", {
          params: { path: { article_id: article.id } },
          body: changes,
        }),
      );
    },
    onSuccess: async (enregistre) => {
      await requetes.invalidateQueries({ queryKey: ["articles"] });
      onEnregistre(enregistre);
    },
    onError: (erreur) => focaliserLeRefus(enRefus(erreur), CHAMPS, "article"),
  });
  const refus = envoi.error ? enRefus(envoi.error) : null;

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault();
    if (!envoi.isPending) envoi.mutate();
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
        champsAffiches={CHAMPS}
      />
      <Card className="max-w-xl">
        <ChampTexte
          id="article-code"
          libelle="Code"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          readOnly={Boolean(article)}
          autoCapitalize="characters"
          autoComplete="off"
          aide={
            article
              ? "Le code ne se modifie pas."
              : "Court, unique. Il ne se modifie plus après l'enregistrement."
          }
          erreur={refus?.champs.code}
        />
        <ChampTexte
          id="article-nom"
          libelle="Nom"
          value={nom}
          onChange={(e) => setNom(e.target.value)}
          autoComplete="off"
          erreur={refus?.champs.nom}
        />
        <ChampTexte
          id="article-unite"
          libelle="Unité"
          value={unite}
          onChange={(e) => setUnite(e.target.value)}
          autoComplete="off"
          aide="Une seule unité par article. Elle se fige au premier mouvement."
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
        <Button type="submit" disabled={envoi.isPending}>
          Enregistrer l'article
        </Button>
      </BarreValidation>
    </form>
  );
}
