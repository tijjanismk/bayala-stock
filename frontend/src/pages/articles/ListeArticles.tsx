import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { exiger } from "@/pages/referentiels/erreurs";
import { Etat, MessageDeRetour } from "@/pages/referentiels/Formulaire";
import {
  compter,
  PAR_PAGE,
  useRecherche,
} from "@/pages/referentiels/recherche";

/**
 * Liste des articles (E-2, `articles.html`) : recherche dans le code ou le
 * nom dès deux caractères ; archivés compris, avec leur état (T237).
 */
export function ListeArticles() {
  const { terme, envoye, changer } = useRecherche();
  const { data, error, isPlaceholderData } = useQuery({
    queryKey: ["articles", "liste", envoye],
    queryFn: () =>
      exiger(
        api.GET("/api/articles", {
          params: {
            query: {
              recherche: envoye || undefined,
              archives: "inclus",
              par_page: PAR_PAGE,
            },
          },
        }),
      ),
    placeholderData: keepPreviousData,
  });

  // Pendant qu'une nouvelle recherche charge, les anciennes lignes restent
  // affichées, mais la légende ne donne pas leur nombre pour le nouveau terme.
  let legende = envoye
    ? `Recherche de « ${envoye} »…`
    : "Recherche des articles…";
  if (data && !isPlaceholderData) {
    const trouves = compter(data.total, "article trouvé", "articles trouvés");
    if (envoye) legende = `${trouves} pour « ${envoye} »`;
    else if (data.total > data.elements.length)
      legende = `Les ${data.elements.length} premiers articles par code, sur ${data.total.toLocaleString("fr-FR")}`;
    else legende = `${compter(data.total, "article", "articles")}, par code`;
  }

  return (
    <Page
      titre="Articles"
      sousTitre="Les mêmes pour tous les sites"
      fil={[{ texte: "Accueil", chemin: "/" }]}
    >
      <MessageDeRetour />
      <div>
        <Button asChild>
          <Link to="/articles/nouveau" className="no-underline">
            Nouvel article
          </Link>
        </Button>
      </div>
      <div className="flex max-w-xl flex-col gap-1.5">
        <Label htmlFor="recherche">Chercher un article</Label>
        <Input
          type="search"
          id="recherche"
          value={terme}
          onChange={(evenement) => changer(evenement.target.value)}
          aria-describedby="aide-recherche"
          autoComplete="off"
        />
        <span id="aide-recherche" className="text-sm text-muted-foreground">
          Code ou nom, dès deux lettres.
        </span>
      </div>
      <p role="status" className="sr-only">
        {data && !isPlaceholderData ? legende : ""}
      </p>
      {error ? (
        <Alert variant="refus">
          <AlertTitle>La liste des articles n'a pas pu être lue.</AlertTitle>
          <p>{error.message}</p>
        </Alert>
      ) : (
        <Table
          aria-busy={isPlaceholderData || undefined}
          aria-labelledby="titre-articles"
        >
          <TableCaption id="titre-articles">{legende}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>Article</TableHead>
              <TableHead>Code</TableHead>
              <TableHead>Unité</TableHead>
              <TableHead>État</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.elements.map((article) => (
              <TableRow key={article.id}>
                <th scope="row" className="px-3 py-0 text-left font-normal">
                  <Link
                    to={`/articles/${article.id}`}
                    className="inline-block min-h-11 py-2.5 text-bleu underline underline-offset-4"
                  >
                    {article.nom}
                  </Link>
                </th>
                <TableCell className="whitespace-nowrap">
                  {article.code}
                </TableCell>
                <TableCell>{article.unite}</TableCell>
                <TableCell>
                  <Etat archive={article.archive} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {data && !isPlaceholderData && data.total > data.elements.length && (
        <p className="text-muted-foreground">
          Seuls les {data.elements.length} premiers s'affichent : précisez la
          recherche par le code ou le nom.
        </p>
      )}
    </Page>
  );
}
