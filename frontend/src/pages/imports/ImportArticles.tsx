import { useState } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Page } from "@/coque/Page";
import { ExportExcel } from "@/rapports/ExportExcel";
import { envoiDu, parLigne, pluriel, useAppel } from "./commun";
import {
  AlertesApercu,
  ChoixDuFichier,
  Etape,
  Focalise,
  RefusImport,
  Tableau,
} from "./Etapes";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Articles", chemin: "/articles" },
];

type Apercu = components["schemas"]["ApercuArticles"];
type Resultat = components["schemas"]["ResultatImportArticles"];

/**
 * Import des articles (I-1, refait en E-22 d'après `formulaires/import.html`) :
 * choisir un `.xlsx`, dont l'aperçu part aussitôt (rien n'est écrit), puis
 * importer par la barre. Le serveur seul juge : l'écran montre ses erreurs,
 * ligne et colonne du fichier, et renvoie le même fichier à l'import ; un
 * fichier qui contient une erreur n'importe rien, les codes déjà connus sont
 * ignorés.
 */
export function ImportArticles() {
  const [fichier, setFichier] = useState<File | null>(null);
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const { enCours, refus, etapeRefusee, appeler } = useAppel();

  function choisir(choisi: File) {
    setFichier(choisi);
    setResultat(null);
    setApercu(null);
    void appeler(
      "apercu",
      () => api.POST("/api/imports/articles/apercu", envoiDu(choisi)),
      setApercu,
    );
  }

  const importable =
    !!apercu &&
    apercu.erreurs.length === 0 &&
    apercu.deja_importe_le === null &&
    apercu.a_creer.length > 0;

  function importer() {
    if (!fichier || !importable) return;
    void appeler(
      "import",
      () => api.POST("/api/imports/articles", envoiDu(fichier)),
      (fait) => {
        setResultat(fait);
        setApercu(null);
        setFichier(null);
      },
    );
  }

  // Ce qui permet d'importer, ou ce qui l'empêche : dit à l'étape 3 et dans
  // la barre, dont le résumé se cache sous 640 px.
  let etat: string;
  if (!fichier) etat = "Aucun fichier choisi.";
  else if (enCours === "apercu") etat = "Lecture du fichier…";
  else if (!apercu)
    etat =
      "Pas d'aperçu : corrigez le fichier selon le message plus haut, puis choisissez-le de nouveau.";
  else if (apercu.erreurs.length > 0)
    etat = `${pluriel(apercu.erreurs.length, "erreur", "erreurs")} à corriger dans le fichier : rien n'est importé tant qu'il en reste une.`;
  else if (apercu.deja_importe_le !== null)
    etat = "Ce fichier a déjà été importé.";
  else if (apercu.a_creer.length === 0)
    etat = "Aucun article à créer dans ce fichier.";
  else
    etat = `${pluriel(apercu.a_creer.length, "article à créer", "articles à créer")} ; les codes déjà connus sont ignorés.`;

  return (
    <Page titre="Import des articles" fil={FIL}>
      <div className="space-y-4">
        {resultat && (
          <Focalise>
            <Alert variant="succes">
              <AlertTitle>Import terminé</AlertTitle>
              <AlertDescription>
                {pluriel(resultat.crees, "article créé", "articles créés")}
                {resultat.deja_connus > 0 &&
                  `, ${pluriel(resultat.deja_connus, "code déjà connu ignoré", "codes déjà connus ignorés")}`}
                .{" "}
                {!resultat.fichier_conserve &&
                  "Le fichier n'a pas pu être gardé sur le serveur : prévenez l'administrateur. "}
                <Link to="/articles" className="text-bleu underline">
                  Voir les articles
                </Link>
              </AlertDescription>
            </Alert>
          </Focalise>
        )}

        <Etape
          numero={1}
          titre="Choisir le fichier"
          phrase="Un fichier Excel, une ligne par article : le code (facultatif, donné par le serveur s'il est vide), le nom, puis l'unité (« pièce » si vide)."
        >
          <ChoixDuFichier
            nom={fichier?.name ?? null}
            desactive={enCours === "import"}
            onChoisir={choisir}
          />
          <ExportExcel
            href="/api/imports/articles/gabarit.xlsx"
            libelle="Télécharger le gabarit"
            echec="Le gabarit n'a pas pu être téléchargé."
          />
        </Etape>

        {refus && (
          <Focalise actif={etapeRefusee === "import"}>
            <RefusImport refus={refus} />
          </Focalise>
        )}

        <Etape
          numero={2}
          titre="Vérifier l'aperçu"
          phrase={
            apercu
              ? undefined
              : "L'aperçu s'affiche après le choix du fichier. Rien n'est encore enregistré."
          }
        >
          {apercu && (
            <>
              <p>
                <span className="font-semibold break-all">
                  {apercu.nom_fichier}
                </span>{" "}
                :{" "}
                {pluriel(
                  apercu.a_creer.length,
                  "article à créer",
                  "articles à créer",
                )}
                ,{" "}
                {pluriel(
                  apercu.deja_connus.length,
                  "code déjà connu",
                  "codes déjà connus",
                )}
                , {pluriel(apercu.erreurs.length, "erreur", "erreurs")}. Rien
                n'est encore écrit.
              </p>
              <AlertesApercu
                dejaImporteLe={apercu.deja_importe_le}
                colonnesIgnorees={apercu.colonnes_ignorees}
                erreurs={apercu.erreurs}
              />
              {apercu.a_creer.length + apercu.deja_connus.length > 0 && (
                <Tableau
                  titre="Lignes du fichier"
                  entetes={["Ligne", "Code", "Nom", "Unité", "Résultat"]}
                  lignes={parLigne([
                    ...apercu.a_creer.map((a) => [
                      a.ligne,
                      // Ligne sans code : le serveur en donnera un (ADR 0017).
                      a.code || "Donné à l'import",
                      a.nom,
                      a.unite,
                      "À créer",
                    ]),
                    ...apercu.deja_connus.map((c) => [
                      c.ligne,
                      c.code,
                      "",
                      "",
                      "Code déjà connu, ignoré",
                    ]),
                  ])}
                />
              )}
            </>
          )}
        </Etape>

        <Etape numero={3} titre="Importer" phrase={etat} />

        <BarreValidation resume={etat}>
          <Button
            type="button"
            disabled={!importable || enCours !== null}
            onClick={importer}
          >
            {enCours === "import"
              ? "Import en cours…"
              : importable
                ? `Importer ${pluriel(apercu.a_creer.length, "article", "articles")}`
                : "Importer"}
          </Button>
        </BarreValidation>
      </div>
    </Page>
  );
}
