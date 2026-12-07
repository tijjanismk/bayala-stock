import {
  Link,
  useLocation,
  useNavigationType,
  useParams,
  useSearchParams,
} from "react-router";
import type { components } from "@/api/schema";
import { NotificationSucces } from "@/components/Notifications";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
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
import { useSuperutilisateur } from "@/pages/commandes/commandes";
import { ImprimerPdf } from "@/components/ImprimerPdf";
import { entierPositif, nomDuSite, useOperation, useSites } from "./donnees";
import { dateHeureLongue, mouvementLisible, natureLisible } from "./formats";
import { negatifsRecus } from "./negatif";
import { cheminDeLaFiche, cheminModifier, seModifie } from "./remplacement";
import { AvertissementStockNegatif } from "./StockNegatif";

type Operation = components["schemas"]["OperationSortie"];

/** La commande et le client d'une livraison, d'une annulation ou d'un retour. */
function pourquoi(op: Operation): string {
  const client = op.client_nom
    ? `${op.client_nom}${op.client_quartier ? `, ${op.client_quartier}` : ""}`
    : "";
  if (op.commande_numero)
    return `Commande ${op.commande_numero}${client ? ` de ${client}` : ""}`;
  return client || "Aucune commande";
}

/** Le chemin de la fiche d'où l'on vient, filtres compris, s'il est sûr. */
function retourVersLaFiche(etat: unknown, articleId: number): string {
  const fiche = `/articles/${articleId}`;
  if (etat && typeof etat === "object" && "retour" in etat) {
    const retour = etat.retour;
    if (
      typeof retour === "string" &&
      (retour === fiche || retour.startsWith(`${fiche}?`))
    )
      return retour;
  }
  return fiche;
}

/** L'annonce d'un remplacement qu'on vient d'enregistrer (E-19), si l'on en vient. */
function annonceRecue(etat: unknown): string | null {
  if (etat && typeof etat === "object" && "annonce" in etat) {
    return typeof etat.annonce === "string" ? etat.annonce : null;
  }
  return null;
}

// Une mention d'état : des mots, que le cadre coloré et le gras redoublent,
// sans signe dessiné (ADR 0021), comme au journal des mouvements.
const MENTION =
  "rounded-full border border-attention bg-attention-fond px-2 py-0.5 font-semibold text-attention";
const LIEN =
  "inline-flex min-h-11 items-center font-semibold text-bleu underline underline-offset-4";

/**
 * Détail d'une opération (E-8) : qui, où, quand (date du geste et date de la
 * saisie), pourquoi, et ses lignes. Une opération validée ne se modifie pas ;
 * le superutilisateur seul l'annule et la remplace (ADR 0020, E-19) : le
 * bouton « Modifier » ne se montre qu'à lui, sur un document vivant, et le
 * serveur juge. L'original dit « remplacé par », le corrigé « remplace », avec
 * le lien de l'autre document.
 */
export function PageOperation() {
  const { operationId } = useParams();
  const [parametres] = useSearchParams();
  const { state, key } = useLocation();
  const navigation = useNavigationType();
  const id = entierPositif(operationId);
  const articleId = entierPositif(parametres.get("article"));
  const sites = useSites();
  const superutilisateur = useSuperutilisateur();
  const operation = useOperation(id);
  const annonce = annonceRecue(state);

  const op = operation.data;
  const modifiable = !!op && superutilisateur && seModifie(op);
  const titre = op
    ? `${natureLisible(op.nature)} ${op.numero}`
    : id !== null
      ? "Opération"
      : "Opération introuvable";
  const article = op?.lignes.find((l) => l.article_id === articleId);
  const fil = [
    { texte: "Accueil", chemin: "/" },
    { texte: "Stock", chemin: "/stock" },
    ...(articleId !== null
      ? [
          {
            texte: article?.nom ?? "Fiche de l'article",
            chemin: retourVersLaFiche(state, articleId),
          },
        ]
      : []),
  ];

  return (
    <Page titre={titre} fil={fil}>
      <div className="impression-stock space-y-3">
        {id === null && (
          <Alert variant="refus">
            <p>Cette adresse ne désigne aucune opération.</p>
          </Alert>
        )}
        {operation.isError && (
          <Alert variant="refus">
            <AlertTitle>L'opération n'a pas pu être lue.</AlertTitle>
            <AlertDescription>{operation.error.message}</AlertDescription>
          </Alert>
        )}
        <p role="status">
          {id !== null && operation.isPending
            ? "Chargement de l'opération…"
            : ""}
        </p>

        {op && annonce && navigation !== "POP" && (
          <NotificationSucces key={key} titre="Modification enregistrée">
            {annonce}.
          </NotificationSucces>
        )}
        {op && <AvertissementStockNegatif negatifs={negatifsRecus(state)} />}
        {op && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p>
                {modifiable
                  ? "Geste enregistré : il ne s'efface pas. Le modifier écrit sa contre-passation et un document corrigé."
                  : "Geste enregistré : il ne se modifie pas et ne s'efface pas."}
              </p>
              <div className="flex flex-wrap gap-2">
                {modifiable && (
                  <Button
                    asChild
                    variant="outline"
                    className="pas-a-l-impression"
                  >
                    <Link to={cheminModifier(op.id)}>Modifier</Link>
                  </Button>
                )}
                <ImprimerPdf chemin={`/api/operations/${op.id}`} />
              </div>
            </div>
            {op.remplacee_par_id != null && op.remplacee_par_numero && (
              <p>
                <span className={MENTION}>Document remplacé</span> par{" "}
                <Link
                  to={cheminDeLaFiche(op.remplacee_par_id)}
                  className={LIEN}
                >
                  {op.remplacee_par_numero}
                </Link>
              </p>
            )}
            {op.remplace_id != null && op.remplace_numero && (
              <p>
                Remplace{" "}
                <Link to={cheminDeLaFiche(op.remplace_id)} className={LIEN}>
                  {op.remplace_numero}
                </Link>
              </p>
            )}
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
                <dt className="font-semibold">Pourquoi</dt>
                <dd>{pourquoi(op)}</dd>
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
                  <TableHead>Unité</TableHead>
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
                        <span className="block text-sm">
                          ne change pas le stock
                        </span>
                      )}
                    </TableCell>
                    <TableCell className="text-right whitespace-nowrap">
                      {mouvementLisible(ligne.quantite)}
                    </TableCell>
                    <TableCell>{ligne.unite}</TableCell>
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
