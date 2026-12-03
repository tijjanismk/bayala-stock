import { Link, useParams } from "react-router";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Page } from "@/coque/Page";
import {
  ETATS,
  idDeLAdresse,
  messageDeLecture,
  useDeplacement,
} from "@/deplacements/donnees";
import { FormulaireDeplacement } from "@/deplacements/FormulaireDeplacement";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Déplacements", chemin: "/deplacements" },
];

/**
 * Modifier un brouillon (E-29, ADR 0024) : le formulaire de préparation,
 * rouvert avec sa destination et ses lignes. L'origine ne change pas (aucune
 * route ne la modifie) ; validé ou rejeté, un déplacement ne change plus : le
 * serveur le dit, l'écran ne rouvre que ce qu'il lit en brouillon.
 */
export function ModifierDeplacement() {
  const { deplacementId } = useParams();
  const id = idDeLAdresse(deplacementId);
  const deplacement = useDeplacement(id);
  const lu = deplacement.data;
  const titre = lu
    ? `Modifier le déplacement ${lu.numero}`
    : "Modifier un déplacement";
  const fil = lu
    ? [
        ...FIL,
        { texte: `Déplacement ${lu.numero}`, chemin: `/deplacements/${lu.id}` },
      ]
    : FIL;

  if (id === null || (deplacement.isError && !lu)) {
    return (
      <Page titre={titre} fil={FIL}>
        <Alert variant="refus">
          <AlertTitle>Le déplacement ne se charge pas</AlertTitle>
          <AlertDescription>
            {id === null
              ? "Cette adresse ne désigne aucun déplacement."
              : messageDeLecture(deplacement.error)}
          </AlertDescription>
        </Alert>
      </Page>
    );
  }
  if (!lu) {
    return (
      <Page titre={titre} fil={FIL}>
        <Alert>
          <AlertDescription>Chargement du déplacement…</AlertDescription>
        </Alert>
      </Page>
    );
  }
  if (lu.etat !== "brouillon") {
    return (
      <Page titre={titre} fil={fil}>
        <Alert variant="attention">
          <AlertTitle>Ce déplacement ne se modifie plus</AlertTitle>
          <AlertDescription>
            Il est {ETATS[lu.etat].mot.toLowerCase()}.{" "}
            <Link
              to={`/deplacements/${lu.id}`}
              className="text-bleu underline underline-offset-4"
            >
              Revenir au déplacement
            </Link>
          </AlertDescription>
        </Alert>
      </Page>
    );
  }
  return (
    <Page
      titre={titre}
      fil={fil}
      sousTitre="L'origine d'un brouillon ne se change pas ; sa destination et ses articles, oui."
    >
      {/* La saisie part du brouillon lu à l'ouverture : une relecture en
          arrière-plan ne la remplace pas. */}
      <FormulaireDeplacement key={lu.id} depart={lu} />
    </Page>
  );
}
