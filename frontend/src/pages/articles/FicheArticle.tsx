import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate, useParams } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { Page } from "@/coque/Page";
import {
  FormulaireArticle,
  type Article,
} from "@/pages/articles/FormulaireArticle";
import {
  ARCHIVAGE_A_L_ECRAN,
  DialogueArchivage,
} from "@/pages/referentiels/DialogueArchivage";
import { enRefus, exiger } from "@/pages/referentiels/erreurs";
import { MessageDeRetour } from "@/pages/referentiels/Formulaire";
import { entierPositif } from "@/stock/donnees";
import { MouvementsArticle } from "@/stock/MouvementsArticle";
import { useRetenirOuverte } from "@/coque/palette/derniers";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Articles", chemin: "/articles" },
];

/**
 * Fiche d'un article déjà lu (E-2) : son identité, la modifier, l'archiver
 * après confirmation (geste caché tant qu'`ARCHIVAGE_A_L_ECRAN` est à faux,
 * E-37) ; dessous, ses mouvements et son stock (E-8).
 */
export function FicheArticleContenu({ article }: { article: Article }) {
  const naviguer = useNavigate();
  const ici = useLocation();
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
          <p>Cet article est archivé.</p>
        </Alert>
      )}
      <FormulaireArticle
        key={article.id}
        article={article}
        onEnregistre={(enregistre) => {
          // La légende des mouvements (E-8, clé `["fiche", id]`) reprend le
          // nom : elle se relit aussi.
          void requetes.invalidateQueries({
            queryKey: ["fiche", enregistre.id],
          });
          // Garde les filtres de l'adresse (`?site=…&depuis=…`).
          naviguer(ici, {
            replace: true,
            state: {
              succes: { titre: `Article ${enregistre.code} enregistré.` },
            },
          });
        }}
      />
      {ARCHIVAGE_A_L_ECRAN && !article.archive && (
        <DialogueArchivage
          nom={article.nom}
          ouvrir="Archiver l'article…"
          explication="L'article ne sera plus proposé à la saisie. Ses mouvements et ses rapports restent."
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
      <MouvementsArticle articleId={article.id} />
    </Page>
  );
}

/**
 * Route `/articles/:id` (E-2) : lit l'article par `GET /api/articles/{id}`, archivé
 * compris, puis affiche sa fiche. La requête est sous `["articles", …]` : un
 * enregistrement ou un archivage la rafraîchit.
 */
export function FicheArticle() {
  const id = entierPositif(useParams().id);
  const lecture = useQuery({
    queryKey: ["articles", "fiche", id],
    queryFn: () =>
      exiger(
        api.GET("/api/articles/{article_id}", {
          params: { path: { article_id: id ?? 0 } },
        }),
      ),
    enabled: id !== null,
    // Le serveur a répondu (404, 403…) : relire ne changerait rien.
    retry: (essais, erreur) => enRefus(erreur).statut === null && essais < 3,
  });

  useRetenirOuverte("article", lecture.data?.id); // E-44

  if (lecture.data) return <FicheArticleContenu article={lecture.data} />;
  const introuvable =
    id === null || (lecture.error && enRefus(lecture.error).statut === 404);
  return (
    <Page titre={introuvable ? "Article inconnu" : "Fiche"} fil={FIL}>
      {introuvable ? (
        <Alert variant="attention">
          <AlertTitle>Article inconnu.</AlertTitle>
          <p>
            Cette adresse ne mène à aucune fiche. Cherchez-la dans la liste.
          </p>
        </Alert>
      ) : lecture.error ? (
        <Alert variant="refus">
          <AlertTitle>La fiche n'a pas pu être lue.</AlertTitle>
          <p>{lecture.error.message}</p>
        </Alert>
      ) : (
        <p role="status">Lecture de la fiche…</p>
      )}
    </Page>
  );
}
