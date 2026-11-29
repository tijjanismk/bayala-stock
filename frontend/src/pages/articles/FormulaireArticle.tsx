import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Champ } from "@/components/formulaire/Champ";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useEnvoi } from "@/pages/referentiels/envoi";
import { exiger } from "@/pages/referentiels/erreurs";
import { useSaisie } from "@/pages/referentiels/saisie";
import {
  MessageInchange,
  RefusDuFormulaire,
} from "@/pages/referentiels/Formulaire";

export type Article = components["schemas"]["ArticleSortie"];

// Le code n'est affiché qu'à la modification : à la création, le serveur le
// donne (ADR 0017) et un refus qui le viserait va en tête du formulaire.
const LIBELLES_CREATION = { nom: "Nom", unite: "Unité" };
const LIBELLES_MODIFICATION = { code: "Code", ...LIBELLES_CREATION };
// Constantes : `useEnvoi` reprend le focus quand elles changent.
const CHAMPS_CREATION = Object.keys(LIBELLES_CREATION);
const CHAMPS_MODIFICATION = Object.keys(LIBELLES_MODIFICATION);

/** Les unités actives, par nom (`GET /api/unites`, M-16). */
function useUnites() {
  return useQuery({
    queryKey: ["unites"],
    queryFn: () => exiger(api.GET("/api/unites")),
  });
}

/**
 * Saisie d'un article (E-2, refaite en E-22 : `formulaires/article.html`) : vide pour un nouvel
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
      <RefusDuFormulaire
        prefixe="article"
        titre={
          article
            ? "L'article n'est pas modifié."
            : "L'article n'est pas enregistré."
        }
        refus={refus}
        libelles={article ? LIBELLES_MODIFICATION : LIBELLES_CREATION}
      />
      <MessageInchange visible={inchange} />
      <Card className="max-w-3xl">
        <div className="grid gap-4 md:grid-cols-2 md:items-start">
          {article && (
            <Champ
              id="article-code"
              libelle="Code"
              aide="Donné par le serveur, il ne se modifie pas."
              erreur={refus?.champs.code}
              className="md:col-span-2"
            >
              {(attributs) => <Input {...attributs} value={code} readOnly />}
            </Champ>
          )}
          <Champ id="article-nom" libelle="Nom" erreur={refus?.champs.nom}>
            {(attributs) => (
              <Input
                {...attributs}
                value={nom}
                onChange={(e) => changer("nom", e.target.value)}
                autoComplete="off"
              />
            )}
          </Champ>
          {/* L'unité n'est pas `required` dans le schéma (« pièce » par
              défaut), mais la liste est toujours remplie : pas de
              « (facultatif) » (E-22). */}
          <Champ
            id="article-unite"
            libelle="Unité"
            erreur={refus?.champs.unite}
            aide={
              unites.isError
                ? "La liste des unités n'a pas pu être lue : rechargez la page."
                : "Une seule unité par article. Elle se fige au premier mouvement."
            }
          >
            {(attributs) => (
              <select
                {...attributs}
                value={unite}
                onChange={(e) => changer("unite", e.target.value)}
                className="flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground"
              >
                {unite === "" && <option value="">Choisir une unité</option>}
                {choix.map((nomUnite) => (
                  <option key={nomUnite} value={nomUnite}>
                    {nomUnite}
                  </option>
                ))}
              </select>
            )}
          </Champ>
        </div>
      </Card>
      <BarreValidation
        fixe={!article}
        resume={
          <>
            <strong className="text-foreground">
              {nom.trim() || "Nom à saisir"}
            </strong>
            , unité : {unite.trim() || "aucune"}
          </>
        }
      >
        <Button type="submit" disabled={enCours}>
          {enCours ? "Enregistrement…" : "Enregistrer l'article"}
        </Button>
      </BarreValidation>
    </form>
  );
}
