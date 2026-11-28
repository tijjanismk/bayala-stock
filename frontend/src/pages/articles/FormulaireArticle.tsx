import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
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

const CHAMPS = ["code", "nom", "unite"];

/**
 * Saisie d'un article (E-2, `article-nouveau.html`) : vide pour un nouvel
 * article, rempli pour le modifier, le code alors en lecture seule. La
 * modification n'envoie que les champs que l'utilisateur a changés depuis
 * le chargement, jamais le code (T294) ; si rien n'a changé, rien n'est
 * envoyé et l'écran le dit.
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
  const requetes = useQueryClient();
  // Le code ne se modifie pas : seuls le nom et l'unité partent (T294).
  const changes = article && {
    ...(modifies.nom !== undefined && { nom: modifies.nom }),
    ...(modifies.unite !== undefined && { unite: modifies.unite }),
  };

  const { refus, enCours, envoyer } = useEnvoi({
    cle: ["articles", "envoi"],
    prefixe: "article",
    champs: CHAMPS,
    envoyer: (): Promise<Article> =>
      article
        ? exiger(
            api.PATCH("/api/articles/{article_id}", {
              params: { path: { article_id: article.id } },
              body: changes ?? {},
            }),
          )
        : exiger(api.POST("/api/articles", { body: { code, nom, unite } })),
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
        champsAffiches={CHAMPS}
      />
      <MessageInchange visible={inchange} />
      <Card className="max-w-xl">
        <ChampTexte
          id="article-code"
          libelle="Code"
          value={code}
          onChange={(e) => changer("code", e.target.value)}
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
          onChange={(e) => changer("nom", e.target.value)}
          autoComplete="off"
          erreur={refus?.champs.nom}
        />
        <ChampTexte
          id="article-unite"
          libelle="Unité"
          value={unite}
          onChange={(e) => changer("unite", e.target.value)}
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
        <Button type="submit" disabled={enCours}>
          Enregistrer l'article
        </Button>
      </BarreValidation>
    </form>
  );
}
