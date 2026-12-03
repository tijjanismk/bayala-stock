import { Page } from "@/coque/Page";
import { FormulaireDeplacement } from "@/deplacements/FormulaireDeplacement";
import { EtatDesSites } from "@/pages/EtatDesSites";
import { useSitesEnEcriture } from "@/pages/saisie";

const TITRE = "Déplacer de la marchandise";
const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Déplacements", chemin: "/deplacements" },
];

/**
 * « Déplacer de la marchandise » (E-29, ADR 0024) : préparer un déplacement
 * en brouillon, d'un de mes sites vers un autre. Rien ne sort ni n'entre : le
 * stock bouge à la validation, faite depuis la fiche par qui en a le droit.
 */
export function NouveauDeplacement() {
  const sites = useSitesEnEcriture();
  if (!sites.data?.length) {
    return (
      <Page titre={TITRE} fil={FIL}>
        <EtatDesSites requete={sites} />
      </Page>
    );
  }
  return (
    <Page
      titre={TITRE}
      fil={FIL}
      sousTitre="Un brouillon : aucun stock ne bouge avant sa validation."
    >
      <FormulaireDeplacement sites={sites.data} />
    </Page>
  );
}
