import { useNavigate } from "react-router";
import { Page } from "@/coque/Page";
import { FormulaireArticle } from "@/pages/articles/FormulaireArticle";

/** Nouvel article (E-2) ; une fois enregistré, retour à la liste. */
export function NouvelArticle() {
  const naviguer = useNavigate();
  return (
    <Page
      titre="Nouvel article"
      sousTitre="Il sera proposé dans tous les sites."
      fil={[
        { texte: "Accueil", chemin: "/" },
        { texte: "Articles", chemin: "/articles" },
      ]}
    >
      <FormulaireArticle
        onEnregistre={(article) =>
          naviguer("/articles", {
            state: {
              succes: {
                titre: `Article ${article.code} enregistré.`,
                detail: `${article.nom}, unité : ${article.unite}.`,
              },
            },
          })
        }
      />
    </Page>
  );
}
