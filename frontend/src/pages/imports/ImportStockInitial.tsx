import { useRef, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { ChoixSite } from "@/components/Saisie";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Page } from "@/coque/Page";
import { RefusImport, Tableau } from "@/pages/imports/ImportArticles";
import {
  envoiDu,
  lireRefus,
  pluriel,
  type Refus,
} from "@/pages/imports/commun";
import { nomDuSite, nouvelleCle, useSitesEnEcriture } from "@/pages/saisie";
import { ExportExcel } from "@/rapports/ExportExcel";
import { BoutonImprimer } from "@/stock/BoutonImprimer";
import { MESSAGE_RESEAU } from "@/stock/donnees";
import { nombreLisible, quantiteLisible } from "@/stock/formats";

const FIL = [{ texte: "Accueil", chemin: "/" }];

type Apercu = components["schemas"]["ApercuStockInitial"];
type Resultat = components["schemas"]["ResultatImportStockInitial"];
type Controle = components["schemas"]["ControleStockInitial"];

/**
 * Import du stock initial d'un site (I-3, H10, H34, H61) : choisir le site et
 * le `.xlsx`, voir l'aperçu et son rapport de contrôle (rien n'est écrit),
 * puis importer. Le serveur seul juge : articles, quantités, site déjà fait,
 * fichier déjà servi. La clé d'idempotence naît avec l'aperçu et reste la
 * même aux essais de l'import (ADR 0007). Le rapport s'imprime.
 */
export function ImportStockInitial() {
  const sites = useSitesEnEcriture();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site =
    sites.data?.find((choix) => choix.id === siteChoisi) ?? sites.data?.[0];
  const champ = useRef<HTMLInputElement>(null);
  const [fichier, setFichier] = useState<File | null>(null);
  const [apercu, setApercu] = useState<Apercu | null>(null);
  const [resultat, setResultat] = useState<Resultat | null>(null);
  const [refus, setRefus] = useState<Refus | null>(null);
  const [enCours, setEnCours] = useState<"apercu" | "import" | null>(null);
  const [cle, setCle] = useState(nouvelleCle);

  function oublierApercu() {
    setApercu(null);
    setRefus(null);
    setCle(nouvelleCle());
  }

  async function appeler<T>(
    etape: "apercu" | "import",
    appel: () => Promise<{ data?: T; error?: unknown; response: Response }>,
  ): Promise<T | null> {
    setEnCours(etape);
    setRefus(null);
    try {
      const { data, error, response } = await appel();
      if (data !== undefined) return data;
      setRefus(lireRefus(error, response.status));
    } catch {
      setRefus({ detail: MESSAGE_RESEAU, lignes: [] });
    } finally {
      setEnCours(null);
    }
    return null;
  }

  async function voirApercu(evenement: FormEvent) {
    evenement.preventDefault();
    setResultat(null);
    oublierApercu();
    if (!site) {
      setRefus({
        detail: "Aucun site où vous pouvez importer.",
        lignes: [],
      });
      return;
    }
    if (!fichier) {
      setRefus({ detail: "Choisissez d'abord un fichier.", lignes: [] });
      champ.current?.focus();
      return;
    }
    setApercu(
      await appeler("apercu", () =>
        api.POST("/api/imports/stock-initial/{site_id}/apercu", {
          params: { path: { site_id: site.id } },
          ...envoiDu(fichier),
        }),
      ),
    );
  }

  async function importer() {
    if (!fichier || !apercu) return;
    const fait = await appeler("import", () =>
      api.POST("/api/imports/stock-initial/{site_id}", {
        params: { path: { site_id: apercu.site.id } },
        headers: { "Idempotency-Key": cle },
        ...envoiDu(fichier),
      }),
    );
    if (!fait) return; // même clé au prochain essai : un import déjà fait est rendu
    setResultat(fait);
    setApercu(null);
    setFichier(null);
    setCle(nouvelleCle());
    if (champ.current) champ.current.value = "";
  }

  const importable =
    !!apercu && apercu.erreurs.length === 0 && apercu.controle.articles > 0;

  return (
    <Page
      titre="Import du stock initial"
      fil={FIL}
      sousTitre="Le stock d'un site à son ouverture, une seule fois, avant tout autre geste."
    >
      <div className="space-y-5">
        {resultat && <RapportImport resultat={resultat} />}

        <Card className="pas-a-l-impression">
          <form
            onSubmit={voirApercu}
            noValidate
            aria-label="Choix du site et du fichier"
            className="space-y-4"
          >
            <h2 className="text-lg font-bold">1. Le site et le fichier</h2>
            <ChoixSite
              sites={sites.data ?? []}
              site={site}
              onChange={(id) => {
                setSiteChoisi(id);
                oublierApercu();
              }}
            />
            {site && (sites.data?.length ?? 0) < 2 && (
              <p>
                Site : <span className="font-semibold">{nomDuSite(site)}</span>
              </p>
            )}
            <p className="text-muted-foreground">
              Un fichier par site, colonnes « code » et « quantité ». Une case
              de quantité vide vaut zéro et se compte à part. Partez du gabarit.
            </p>
            <ExportExcel
              href="/api/imports/stock-initial/gabarit.xlsx"
              libelle="Télécharger le gabarit"
              echec="Le gabarit n'a pas pu être téléchargé."
            />
            <div className="space-y-1.5">
              <Label htmlFor="fichier">Fichier Excel (.xlsx)</Label>
              <input
                id="fichier"
                ref={champ}
                type="file"
                accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                className="block min-h-11 w-full max-w-full text-base file:mr-3 file:min-h-11 file:rounded-md file:border file:border-input file:bg-card file:px-4 file:font-semibold"
                onChange={(evenement) => {
                  setFichier(evenement.target.files?.[0] ?? null);
                  oublierApercu();
                }}
              />
            </div>
            <Button type="submit" disabled={enCours !== null}>
              {enCours === "apercu" ? "Lecture du fichier…" : "Voir l'aperçu"}
            </Button>
          </form>
        </Card>

        {refus && (
          <div className="pas-a-l-impression">
            <RefusImport refus={refus} />
          </div>
        )}

        {apercu && (
          <Card className="impression-stock space-y-4">
            <h2 className="text-lg font-bold">2. L'aperçu</h2>
            <p>
              <span className="font-semibold">{apercu.nom_fichier}</span> pour
              le site <span className="font-semibold">{apercu.site.nom}</span>.
              Rien n'est encore écrit.
            </p>
            <RapportControle controle={apercu.controle} />
            {apercu.colonnes_ignorees.length > 0 && (
              <Alert variant="attention">
                <AlertDescription>
                  Colonnes ignorées : {apercu.colonnes_ignorees.join(", ")}.
                </AlertDescription>
              </Alert>
            )}
            {apercu.erreurs.length > 0 && (
              <>
                <Alert variant="refus">
                  <AlertTitle>Le fichier contient des erreurs</AlertTitle>
                  <AlertDescription>
                    Corrigez-les dans Excel, puis recommencez : rien ne sera
                    importé tant qu'il en reste une.
                  </AlertDescription>
                </Alert>
                <Tableau
                  titre="Erreurs"
                  entetes={["Ligne", "Colonne", "Erreur"]}
                  lignes={apercu.erreurs.map((e) => [
                    e.ligne,
                    e.colonne || e.champ,
                    e.message,
                  ])}
                />
              </>
            )}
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
            <div className="flex flex-wrap gap-3">
              {importable && (
                <Button
                  type="button"
                  className="pas-a-l-impression max-w-full shrink whitespace-normal text-left"
                  disabled={enCours !== null}
                  onClick={importer}
                >
                  {enCours === "import"
                    ? "Import en cours…"
                    : `Importer le stock initial de ${apercu.site.nom}`}
                </Button>
              )}
              <BoutonImprimer />
            </div>
          </Card>
        )}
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
