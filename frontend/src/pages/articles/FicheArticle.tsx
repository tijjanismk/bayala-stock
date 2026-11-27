import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Page } from "@/coque/Page";
import {
  FormulaireArticle,
  type Article,
} from "@/pages/articles/FormulaireArticle";
import { DialogueArchivage } from "@/pages/referentiels/DialogueArchivage";
import { exiger } from "@/pages/referentiels/erreurs";
import { MessageDeRetour } from "@/pages/referentiels/Formulaire";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Articles", chemin: "/articles" },
];

/**
 * Fiche d'un article déjà lu (E-2) : son identité, la modifier, l'archiver
 * après confirmation. Les mouvements et le stock sont à E-8, sous l'identité.
 */
export function FicheArticleContenu({ article }: { article: Article }) {
  const naviguer = useNavigate();
  const requetes = useQueryClient();

  return (
    <Page
      titre={article.nom}
      sousTitre={`${article.code}, unité : ${article.unite}`}
      fil={FIL}
    >
      <MessageDeRetour />
      {article.archive && (
        <Alert>
          <p>
            Cet article est archivé : il n'est plus proposé à la saisie. Ses
            mouvements et ses rapports restent.
          </p>
        </Alert>
      )}
      <FormulaireArticle
        key={article.id}
        article={article}
        onEnregistre={(enregistre) =>
          naviguer(".", {
            replace: true,
            state: {
              succes: { titre: `Article ${enregistre.code} enregistré.` },
            },
          })
        }
      />
      {!article.archive && (
        <DialogueArchivage
          nom={article.nom}
          ouvrir="Archiver l'article…"
          explication="L'article ne sera plus proposé à la saisie. Ses mouvements et ses rapports restent. Le serveur refuse tant qu'il en reste en stock ou en transit."
          garder="Garder l'article"
          confirmer="Archiver l'article"
          archiver={() =>
            exiger(
              api.PATCH("/api/articles/{article_id}", {
                params: { path: { article_id: article.id } },
                body: { archive: true },
              }),
            )
          }
          onArchive={async () => {
            await requetes.invalidateQueries({ queryKey: ["articles"] });
            naviguer("/articles", {
              state: {
                succes: {
                  titre: `Article ${article.code} archivé.`,
                  detail:
                    "Il n'est plus proposé à la saisie et reste dans les rapports.",
                },
              },
            });
          }}
        />
      )}
      {/* E-8 : mouvements et stock de l'article, sous son identité. */}
    </Page>
  );
}
