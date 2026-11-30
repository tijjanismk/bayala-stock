import { useState } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { ChoixSite } from "@/components/formulaire/ChoixSite";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { envoiDu, pluriel, useAppel } from "@/pages/imports/commun";
import {
  AlertesApercu,
  ChoixDuFichier,
  Etape,
  Focalise,
  RefusImport,
  Tableau,
} from "@/pages/imports/Etapes";
import { nomDuSite, nouvelleCle, useSitesEnEcriture } from "@/pages/saisie";
import { ExportExcel } from "@/rapports/ExportExcel";
import { BoutonImprimer } from "@/stock/BoutonImprimer";
import { nombreLisible, quantiteLisible } from "@/stock/formats";

const FIL = [{ texte: "Accueil", chemin: "/" }];

type Apercu = components["schemas"]["ApercuStockInitial"];
type Resultat = components["schemas"]["ResultatImportStockInitial"];
type Controle = components["schemas"]["ControleStockInitial"];

/**
 * Import du stock initial d'un site (I-3, H10, H34, H61 ; refait en E-22
 * d'après `formulaires/import.html`) : choisir le site et le `.xlsx`, dont
 * l'aperçu et le rapport de contrôle partent aussitôt (rien n'est écrit),
 * puis importer par la barre. Le serveur seul juge : articles, quantités,
 * site déjà fait, fichier déjà servi. La clé d'idempotence naît avec chaque
 * aperçu et reste la même aux essais de l'import (ADR 0007). Le rapport
 * s'imprime.
 */
export function ImportStockInitial() {
  const sites = useSitesEnEcriture();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site =
    sites.data?.find((choix) => choix.id === siteChoisi) ?? sites.data?.[0];
  const [fichier, setFichier] = useState<File | null>(null);
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const [cle, setCle] = useState(nouvelleCle);
  const { enCours, refus, etapeRefusee, appeler, refuser } = useAppel();

  function voirApercu(pour: number | undefined, choisi: File) {
    setResultat(null);
    setApercu(null);
    setCle(nouvelleCle());
    if (pour === undefined) {
      refuser({ detail: "Aucun site où vous pouvez importer.", lignes: [] });
      return;
    }
    void appeler(
      "apercu",
      () =>
        api.POST("/api/imports/stock-initial/{site_id}/apercu", {
          params: { path: { site_id: pour } },
          ...envoiDu(choisi),
        }),
      setApercu,
    );
  }

  function choisirFichier(choisi: File) {
    setFichier(choisi);
    voirApercu(site?.id, choisi);
  }

  // Un autre site, avec un fichier déjà choisi : l'aperçu se refait pour lui.
  function choisirSite(id: number) {
    if (enCours === "import") return;
    setSiteChoisi(id);
    if (fichier) voirApercu(id, fichier);
  }

  const importable =
    !!apercu && apercu.erreurs.length === 0 && apercu.controle.articles > 0;

  function importer() {
    if (!fichier || !apercu || !importable) return;
    void appeler(
      "import",
      () =>
        api.POST("/api/imports/stock-initial/{site_id}", {
          params: { path: { site_id: apercu.site.id } },
          headers: { "Idempotency-Key": cle },
          ...envoiDu(fichier),
        }),
      // Un échec garde la clé : un nouvel essai rend l'import déjà fait.
      (fait) => {
        setResultat(fait);
        setApercu(null);
        setFichier(null);
        setCle(nouvelleCle());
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
  else if (apercu.controle.articles === 0)
    etat = "Aucun article en stock dans ce fichier.";
  else
    etat = `Stock initial de ${apercu.site.nom} : ${pluriel(apercu.controle.articles, "article", "articles")} en stock.`;

  return (
    <Page
      titre="Import du stock initial"
      fil={FIL}
      sousTitre="Le stock d'un site à son ouverture, une seule fois, avant tout autre geste."
    >
      <div className="space-y-5">
        {resultat && (
          <Focalise>
            <RapportImport resultat={resultat} />
          </Focalise>
        )}

        <Etape
          numero={1}
          titre="Choisir le site et le fichier"
          phrase="Un fichier Excel par site, une ligne par article : le code, puis la quantité. Une case de quantité vide vaut zéro et se compte à part."
          className="pas-a-l-impression"
        >
          <ChoixSite
            sites={sites.data ?? []}
            site={site}
            onChange={choisirSite}
          />
          {site && (sites.data?.length ?? 0) < 2 && (
            <p>
              Site : <span className="font-semibold">{nomDuSite(site)}</span>
            </p>
          )}
          <ChoixDuFichier
            nom={fichier?.name ?? null}
            desactive={enCours === "import"}
            onChoisir={choisirFichier}
          />
          <ExportExcel
            href="/api/imports/stock-initial/gabarit.xlsx"
            libelle="Télécharger le gabarit"
            echec="Le gabarit n'a pas pu être téléchargé."
          />
        </Etape>

        {refus && (
          <Focalise
            actif={etapeRefusee === "import"}
            className="pas-a-l-impression"
          >
            <RefusImport refus={refus} />
          </Focalise>
        )}

        <Etape
          numero={2}
          titre="Vérifier l'aperçu"
          className={apercu ? "impression-stock" : "pas-a-l-impression"}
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
                pour le site{" "}
                <span className="font-semibold">{apercu.site.nom}</span>. Rien
                n'est encore écrit.
              </p>
              <RapportControle controle={apercu.controle} />
              <AlertesApercu
                colonnesIgnorees={apercu.colonnes_ignorees}
                erreurs={apercu.erreurs}
              />
              {apercu.lignes.length > 0 && (
                <Tableau
                  titre="Lignes lues"
                  entetes={["Ligne", "Code", "Article", "Quantité"]}
                  lignes={apercu.lignes.map((l) => [
                    l.ligne,
                    l.code,
                    l.nom,
                    l.vide
                      ? "vide (0)"
                      : `${quantiteLisible(l.quantite)} ${l.unite}`,
                  ])}
                />
              )}
              <BoutonImprimer />
            </>
          )}
        </Etape>

        <Etape
          numero={3}
          titre="Importer"
          phrase={etat}
          className="pas-a-l-impression"
        />

        <BarreValidation resume={etat}>
          <Button
            type="button"
            disabled={!importable || enCours !== null}
            onClick={importer}
          >
            {enCours === "import"
              ? "Import en cours…"
              : "Importer le stock initial"}
          </Button>
        </BarreValidation>
      </div>
    </Page>
  );
}

/** Rapport de contrôle d'un fichier, à comparer au fichier lui-même (H61). */
function RapportControle({ controle }: { controle: Controle }) {
  return (
    <section aria-label="Rapport de contrôle" className="space-y-2">
      <h3 className="font-semibold">Rapport de contrôle</h3>
      <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1">
        <dt>Lignes lues</dt>
        <dd className="text-right font-semibold">
          {nombreLisible(controle.lignes)}
        </dd>
        <dt>Articles en stock (quantité non nulle)</dt>
        <dd className="text-right font-semibold">
          {nombreLisible(controle.articles)}
        </dd>
        <dt>Lignes à zéro</dt>
        <dd className="text-right font-semibold">
          {nombreLisible(controle.zeros)}
        </dd>
        <dt>Cases de quantité vides, comptées à zéro</dt>
        <dd className="text-right font-semibold">
          {nombreLisible(controle.cases_vides)}
        </dd>
        <dt>Total des quantités</dt>
        <dd className="text-right font-semibold">
          {quantiteLisible(controle.total)}
        </dd>
      </dl>
    </section>
  );
}

/** Ce qui a été écrit, à côté de ce que disait le fichier. */
function RapportImport({ resultat }: { resultat: Resultat }) {
  const conforme =
    resultat.fichier.articles === resultat.enregistre.articles &&
    resultat.fichier.total === resultat.enregistre.total;
  return (
    <Card className="impression-stock space-y-4">
      <Alert variant={conforme ? "succes" : "refus"}>
        <AlertTitle>
          {resultat.deja_enregistree
            ? "Stock initial déjà enregistré"
            : "Stock initial enregistré"}
        </AlertTitle>
        <AlertDescription>
          Site {resultat.site.nom},{" "}
          {pluriel(resultat.enregistre.articles, "article", "articles")}.{" "}
          {conforme
            ? "Les chiffres écrits sont ceux du fichier."
            : "Les chiffres écrits diffèrent du fichier : prévenez l'administrateur."}{" "}
          {!resultat.fichier_conserve &&
            "Le fichier n'a pas pu être gardé sur le serveur : prévenez l'administrateur. "}
          <Link to="/stock" className="text-bleu underline">
            Voir le stock
          </Link>
        </AlertDescription>
      </Alert>
      <section aria-label="Rapport de contrôle" className="space-y-2">
        <h2 className="text-lg font-bold">Rapport de contrôle</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead>
              <tr>
                <th scope="col" className="py-1 pr-4"></th>
                <th scope="col" className="py-1 pr-4 text-right">
                  Fichier
                </th>
                <th scope="col" className="py-1 text-right">
                  Enregistré
                </th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row" className="py-1 pr-4 font-normal">
                  Articles en stock
                </th>
                <td className="py-1 pr-4 text-right font-semibold">
                  {nombreLisible(resultat.fichier.articles)}
                </td>
                <td className="py-1 text-right font-semibold">
                  {nombreLisible(resultat.enregistre.articles)}
                </td>
              </tr>
              <tr>
                <th scope="row" className="py-1 pr-4 font-normal">
                  Total des quantités
                </th>
                <td className="py-1 pr-4 text-right font-semibold">
                  {quantiteLisible(resultat.fichier.total)}
                </td>
                <td className="py-1 text-right font-semibold">
                  {quantiteLisible(resultat.enregistre.total)}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p>
          Lignes lues : {nombreLisible(resultat.fichier.lignes)} ; lignes à zéro
          : {nombreLisible(resultat.fichier.zeros)} ; cases de quantité vides,
          comptées à zéro : {nombreLisible(resultat.fichier.cases_vides)}.
        </p>
      </section>
      <BoutonImprimer />
    </Card>
  );
}
