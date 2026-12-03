import { Link, useSearchParams } from "react-router";
import { TITRE_DE_BLOC } from "@/components/LienDeLigne";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import {
  ETATS,
  messageDeLecture,
  peutPreparer,
  useDeplacements,
  useDroits,
  type DeplacementResume,
  type Etat,
} from "@/deplacements/donnees";
import { cn } from "@/lib/utils";
import { articles } from "@/pages/commandes/commandes";
import { dateHeureCourte } from "@/stock/formats";

const FIL = [{ texte: "Accueil", chemin: "/" }];

// Les brouillons d'abord : ce sont eux qui attendent un geste (E-29).
const ONGLETS: { etat: Etat; texte: string; vide: string }[] = [
  {
    etat: "brouillon",
    texte: "Brouillons à valider",
    vide: "Aucun brouillon n'attend sa validation.",
  },
  { etat: "valide", texte: "Validés", vide: "Aucun déplacement validé." },
  { etat: "rejete", texte: "Rejetés", vide: "Aucun déplacement rejeté." },
];

/** L'état demandé dans l'adresse (`?etat=`) ; les brouillons sinon. */
function etatDemande(texte: string | null): Etat {
  return ONGLETS.find((onglet) => onglet.etat === texte)?.etat ?? "brouillon";
}

/** Ce qui s'est passé en dernier, en mots : préparé, validé ou rejeté, quand et par qui. */
function histoire(deplacement: DeplacementResume): string {
  if (deplacement.etat === "brouillon" || !deplacement.decide_le) {
    return `préparé le ${dateHeureCourte(deplacement.cree_le)} par ${deplacement.auteur}`;
  }
  const mot = deplacement.etat === "valide" ? "validé" : "rejeté";
  return `${mot} le ${dateHeureCourte(deplacement.decide_le)} par ${deplacement.validateur ?? "?"}`;
}

/**
 * Les déplacements que je lis, par leur origine ou leur destination (E-29,
 * ADR 0024), un état à la fois : les brouillons à valider d'abord, puis les
 * validés et les rejetés. Le serveur filtre et trie (récents d'abord) ; l'état
 * choisi reste dans l'adresse.
 */
export function ListeDeplacements() {
  const [parametres] = useSearchParams();
  const etat = etatDemande(parametres.get("etat"));
  const onglet = ONGLETS.find((choix) => choix.etat === etat)!;
  const deplacements = useDeplacements(etat);
  const preparer = peutPreparer(useDroits());
  const elements = deplacements.data?.elements ?? [];
  const total = deplacements.data?.total;

  return (
    <Page
      titre="Déplacements"
      fil={FIL}
      sousTitre="La marchandise passée, ou à passer, d'un site à un autre."
    >
      <nav aria-label="État des déplacements">
        <ul className="flex flex-wrap gap-2">
          {ONGLETS.map((choix) => (
            <li key={choix.etat}>
              <Link
                to={
                  choix.etat === "brouillon"
                    ? "/deplacements"
                    : `/deplacements?etat=${choix.etat}`
                }
                aria-current={choix.etat === etat ? "page" : undefined}
                className={cn(
                  "inline-flex min-h-11 items-center rounded-md border px-3 py-2 font-semibold no-underline",
                  choix.etat === etat
                    ? "border-bleu bg-bleu-pale text-bleu-fonce"
                    : "border-input bg-card text-foreground hover:border-bleu hover:bg-bleu-pale",
                )}
              >
                {choix.texte}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      {deplacements.isPending ? (
        <p role="status">Chargement des déplacements…</p>
      ) : deplacements.isError ? (
        <Alert variant="refus">
          <AlertTitle>La liste ne se charge pas</AlertTitle>
          <AlertDescription>
            {messageDeLecture(deplacements.error)}
          </AlertDescription>
        </Alert>
      ) : elements.length === 0 ? (
        <p>{onglet.vide}</p>
      ) : (
        <Card className="gap-0 p-0">
          <ul aria-label={onglet.texte}>
            {elements.map((deplacement) => (
              <li
                key={deplacement.id}
                className="border-b border-input last:border-b-0"
              >
                <Link
                  to={`/deplacements/${deplacement.id}`}
                  className="group flex min-h-11 flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 py-3 no-underline hover:bg-bleu-pale focus-visible:bg-bleu-pale"
                >
                  <span className="min-w-0">
                    <span className={`block ${TITRE_DE_BLOC}`}>
                      De {deplacement.origine_nom} vers{" "}
                      {deplacement.destination_nom}
                    </span>
                    <span className="block text-sm text-muted-foreground">
                      Déplacement {deplacement.numero}, {histoire(deplacement)},{" "}
                      {articles(deplacement.articles)}
                    </span>
                  </span>
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-sm font-semibold",
                      ETATS[deplacement.etat].classe,
                    )}
                  >
                    {ETATS[deplacement.etat].mot}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {total !== undefined && total > elements.length && (
        <p className="text-sm text-muted-foreground">
          Les {elements.length} déplacements les plus récents sur {total}.
        </p>
      )}
      {preparer && (
        <p>
          <Button asChild variant="outline">
            <Link to="/deplacements/nouveau">Déplacer de la marchandise</Link>
          </Button>
        </p>
      )}
    </Page>
  );
}
