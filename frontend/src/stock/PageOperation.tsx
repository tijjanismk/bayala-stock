import { useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "react-router";
import { api } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Card } from "@/components/ui/card";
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
import { BoutonImprimer } from "./BoutonImprimer";
import { messageErreur, nomDuSite, useSites } from "./donnees";
import { dateHeureLongue, mouvementLisible, natureLisible } from "./formats";

/**
 * Détail d'une opération (E-8) : qui, où, quand (date du geste et date de la
 * saisie), pourquoi, et ses lignes. Une opération validée ne se modifie pas.
 */
export function PageOperation() {
  const { operationId = "" } = useParams();
  const [parametres] = useSearchParams();
  const articleId = parametres.get("article");
  const id = Number(operationId);
  const sites = useSites();

  const operation = useQuery({
    queryKey: ["operation", id],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/operations/{operation_id}", {
        params: { path: { operation_id: id } },
      });
      if (!data) throw new Error(messageErreur(error));
      return data;
    },
    enabled: Number.isInteger(id) && id > 0,
  });

  const op = operation.data;
  const titre = op
    ? `${natureLisible(op.nature)} n° ${op.id}`
    : `Opération n° ${operationId}`;
  const article = op?.lignes.find((l) => String(l.article_id) === articleId);
  const fil = [
    { texte: "Accueil", chemin: "/" },
    { texte: "Stock", chemin: "/stock" },
    ...(articleId
      ? [
          {
            texte: article?.nom ?? "Fiche de l'article",
            chemin: `/articles/${articleId}`,
          },
        ]
      : []),
  ];

  return (
    <Page titre={titre} fil={fil}>
      <div className="impression-stock space-y-4">
        {!(Number.isInteger(id) && id > 0) && (
          <Alert variant="refus">
            <p>Cette adresse ne désigne aucune opération.</p>
          </Alert>
        )}
        {operation.isError && (
          <Alert variant="refus">
            <p>{operation.error.message}</p>
          </Alert>
        )}
        {operation.isPending && id > 0 && (
          <p role="status">Chargement de l'opération…</p>
        )}

        {op && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p>Geste enregistré : il ne se modifie pas et ne s'efface pas.</p>
              <BoutonImprimer />
            </div>
            <Card>
              <h2 className="text-lg font-bold">Qui, où, quand, pourquoi</h2>
              <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-[auto_1fr]">
                <dt className="font-semibold">Qui</dt>
                <dd>{op.auteur}</dd>
                <dt className="font-semibold">Où</dt>
                <dd>
                  {op.site_nom} ({op.site_code})
                </dd>
                <dt className="font-semibold">Quand, date du geste</dt>
                <dd>{dateHeureLongue(op.date_reelle)}</dd>
                <dt className="font-semibold">Quand, date de la saisie</dt>
                <dd>{dateHeureLongue(op.date_saisie)}</dd>
                <dt className="font-semibold">Motif</dt>
                <dd>{op.motif || "Aucun"}</dd>
                <dt className="font-semibold">Référence</dt>
                <dd>{op.reference || "Aucune"}</dd>
              </dl>
            </Card>
            <Table aria-labelledby="legende-operation">
              <TableCaption id="legende-operation">
                Articles de {titre.charAt(0).toLowerCase() + titre.slice(1)}
              </TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead>Article</TableHead>
                  <TableHead>Code</TableHead>
                  <TableHead>Site</TableHead>
                  <TableHead className="text-right">Quantité</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {op.lignes.map((ligne) => (
                  <TableRow
                    key={`${ligne.article_id}-${ligne.site_id}-${ligne.en_transit}`}
                  >
                    <TableCell>{ligne.nom}</TableCell>
                    <TableCell>{ligne.code}</TableCell>
                    <TableCell>
                      {ligne.site_id === op.site_id
                        ? op.site_nom
                        : nomDuSite(sites.data, ligne.site_id)}
                      {ligne.en_transit && (
                        <span className="block text-sm">en transit</span>
                      )}
                    </TableCell>
                    <TableCell className="text-right whitespace-nowrap">
                      {mouvementLisible(ligne.quantite)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </>
        )}
      </div>
    </Page>
  );
}
