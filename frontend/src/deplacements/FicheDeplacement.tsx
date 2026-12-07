import { ImprimerPdf } from "@/components/ImprimerPdf";
import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { ChampDate } from "@/components/formulaire/ChampDate";
import {
  BoutonsFiges,
  MessageEnvoi,
} from "@/components/formulaire/MessageEnvoi";
import {
  LigneTable,
  TableLignes,
  type Colonne,
} from "@/components/formulaire/TableLignes";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import {
  ETATS,
  cleDuDeplacement,
  idDeLAdresse,
  messageDeLecture,
  peutPreparer,
  peutValider,
  useDeplacement,
  useDroits,
  type Annonce,
  type DeplacementDetail,
} from "@/deplacements/donnees";
import { RejetDeplacement } from "@/deplacements/RejetDeplacement";
import { cn } from "@/lib/utils";
import { articles } from "@/pages/commandes/commandes";
import { avecUnite, dateReelle, jourABamako } from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { dateHeureLongue, quantiteLisible } from "@/stock/formats";
import { lieuDuSite, stocksNegatifs, type StockNegatif } from "@/stock/negatif";
import { AvertissementStockNegatif } from "@/stock/StockNegatif";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Déplacements", chemin: "/deplacements" },
];
const COLONNES: Colonne[] = [{ entete: "Quantité", className: "w-48" }];
const LIEN = "text-bleu underline underline-offset-4";

type CorpsValidation = components["schemas"]["Validation"];

/** L'état en une phrase : ce qu'il veut dire pour le stock. */
const PHRASES: Record<DeplacementDetail["etat"], string> = {
  brouillon: "aucun stock n'a bougé, il attend sa validation.",
  valide: "la marchandise est sortie de l'origine et entrée à la destination.",
  rejete: "aucun stock n'a bougé.",
};

/**
 * Les stocks écrits sous zéro par une validation, à l'origine puis à la
 * destination, tels que le serveur les dit (ADR 0027, T1061).
 */
function negatifsDeLaValidation(rendu: DeplacementDetail): StockNegatif[] {
  return [
    ...stocksNegatifs(
      rendu.lignes.map((ligne) => ({
        ...ligne,
        stock_negatif: ligne.stock_negatif_origine,
      })),
      { id: rendu.origine_id, lieu: lieuDuSite(rendu.origine_nom) },
    ),
    ...stocksNegatifs(
      rendu.lignes.map((ligne) => ({
        ...ligne,
        stock_negatif: ligne.stock_negatif_destination,
      })),
      { id: rendu.destination_id, lieu: lieuDuSite(rendu.destination_nom) },
    ),
  ];
}

/**
 * Fiche d'un déplacement (E-29, ADR 0024) : ses sites, son état en mots, ses
 * lignes. D'un brouillon : « Modifier » pour qui prépare ; « Valider le
 * déplacement » et « Rejeter » pour qui a `stock.valider_deplacement`. Validé :
 * les liens vers les mouvements écrits ; rejeté : le motif. L'écran ne juge
 * rien : un refus du serveur se dit sous sa ligne. Le serveur ne refuse plus
 * faute de stock : la validation passe, et l'écran redit le stock écrit quand
 * il est négatif, à l'origine comme à la destination (ADR 0027, E-36).
 */
export function FicheDeplacement() {
  const { deplacementId } = useParams();
  const id = idDeLAdresse(deplacementId);
  const { state } = useLocation() as { state: Annonce };
  const deplacement = useDeplacement(id);
  const lu = deplacement.data;
  const titre = lu ? `Déplacement ${lu.numero}` : "Déplacement";

  // Une relecture en arrière-plan qui échoue garde le déplacement déjà lu.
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
  return (
    <Page
      titre={titre}
      fil={FIL}
      sousTitre={`De ${lu.origine_nom} vers ${lu.destination_nom}`}
    >
      <ImprimerPdf chemin={`/api/deplacements/${lu.id}`} />
      <Fiche key={lu.id} lu={lu} annonce={state?.message} />
    </Page>
  );
}

function Fiche({ lu, annonce }: { lu: DeplacementDetail; annonce?: string }) {
  const requetes = useQueryClient();
  const droits = useDroits();
  const brouillon = lu.etat === "brouillon";
  const modifier = brouillon && peutPreparer(droits);
  const valider = brouillon && peutValider(droits);
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  /** Le geste qui vient d'aboutir ici : « validé » ou « rejeté ». */
  const [fait, setFait] = useState<"valide" | "rejete" | null>(null);
  // Les refus du serveur par article, pour le brouillon tel qu'il était à
  // l'envoi (`modifie_le`) : modifié depuis, ils ne le concernent plus.
  const [refusDeLignes, setRefusDeLignes] = useState<{
    version: string;
    parArticle: Map<number, string>;
  } | null>(null);
  // Dits par la seule réponse de la validation : une relecture ne les rend
  // plus, ils se gardent ici (T1061).
  const [negatifs, setNegatifs] = useState<StockNegatif[]>([]);
  const [rejetOuvert, setRejetOuvert] = useState(false);
  const boutonRejeter = useRef<HTMLButtonElement>(null);
  const geste = useGeste<CorpsValidation, DeplacementDetail>((corps, cle) =>
    api.POST("/api/deplacements/{deplacement_id}/validation", {
      params: { path: { deplacement_id: lu.id } },
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );

  const relire = () =>
    void requetes.invalidateQueries({ queryKey: cleDuDeplacement(lu.id) });

  const retenir = (rendu: DeplacementDetail, quoi: "valide" | "rejete") => {
    requetes.setQueryData(cleDuDeplacement(rendu.id), rendu);
    void requetes.invalidateQueries({ queryKey: ["deplacements", "liste"] });
    setRefusDeLignes(null);
    setNegatifs(quoi === "valide" ? negatifsDeLaValidation(rendu) : []);
    setFait(quoi);
  };

  const conclure = (issue: Issue<DeplacementDetail>) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      retenir(issue.enregistre, "valide");
      return;
    }
    // Le serveur rend le rang de la ligne du déplacement, à partir de 1 :
    // on le relie à l'article de la ligne envoyée à ce rang.
    const parArticle = new Map<number, string>();
    issue.refus.lignes.forEach((message, rang) => {
      const article = issue.envoyes[rang - 1];
      if (article !== undefined) parArticle.set(article, message);
    });
    setRefusDeLignes({ version: lu.modifie_le, parArticle });
    // Refusé ou sans réponse : l'état a pu changer (validé ailleurs), on relit.
    relire();
  };

  const validerLeDeplacement = async () => {
    if (geste.figee) return;
    setRefusDeLignes(null);
    conclure(
      await geste.envoyer(
        { date_reelle: dateReelle(jour) },
        lu.lignes.map((ligne) => ligne.article_id),
      ),
    );
  };

  const erreurs =
    brouillon &&
    !geste.figee &&
    refusDeLignes &&
    refusDeLignes.version === lu.modifie_le
      ? refusDeLignes.parArticle
      : new Map<number, string>();
  const nombre = lu.lignes.length;

  return (
    <>
      {fait === "valide" && lu.etat === "valide" && (
        <Alert variant="succes">
          <AlertTitle>Déplacement validé</AlertTitle>
          <AlertDescription>
            {articles(nombre)} : sortie de {lu.origine_nom}, entrée à{" "}
            {lu.destination_nom}.
          </AlertDescription>
        </Alert>
      )}
      {fait === "valide" && lu.etat === "valide" && (
        <AvertissementStockNegatif negatifs={negatifs} />
      )}
      {fait === "rejete" && lu.etat === "rejete" && (
        <Alert variant="succes">
          <AlertTitle>Déplacement rejeté</AlertTitle>
          <AlertDescription>Aucun stock n'a bougé.</AlertDescription>
        </Alert>
      )}
      {annonce && !fait && brouillon && !geste.refus && !geste.abandonnee && (
        <Alert variant="succes">
          <AlertTitle>{annonce}</AlertTitle>
          <AlertDescription>
            Aucun stock n'a bougé : il attend sa validation.
          </AlertDescription>
        </Alert>
      )}
      {brouillon && (
        <MessageEnvoi
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste="La validation"
          verifier="L'état du déplacement est relu : il dit s'il est validé."
        />
      )}
      <Card>
        <h2 className="sr-only">Sites et état</h2>
        <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-[auto_1fr]">
          <dt className="font-semibold">Origine</dt>
          <dd>
            {lu.origine_nom} ({lu.origine_code})
          </dd>
          <dt className="font-semibold">Destination</dt>
          <dd>
            {lu.destination_nom} ({lu.destination_code})
          </dd>
          <dt className="font-semibold">État</dt>
          <dd>
            <span
              className={cn(
                "mr-2 rounded-full border px-2 py-0.5 text-sm font-semibold",
                ETATS[lu.etat].classe,
              )}
            >
              {ETATS[lu.etat].mot}
            </span>
            {PHRASES[lu.etat]}
          </dd>
          <dt className="font-semibold">Préparé le</dt>
          <dd>
            {dateHeureLongue(lu.cree_le)}, par {lu.auteur}
          </dd>
          {!brouillon && lu.decide_le && (
            <>
              <dt className="font-semibold">
                {lu.etat === "valide" ? "Validé le" : "Rejeté le"}
              </dt>
              <dd>
                {dateHeureLongue(lu.decide_le)}
                {lu.validateur ? `, par ${lu.validateur}` : ""}
              </dd>
            </>
          )}
          {lu.etat === "rejete" && (
            <>
              <dt className="font-semibold">Motif du rejet</dt>
              <dd className="break-words">{lu.motif_rejet}</dd>
            </>
          )}
          {lu.etat === "valide" && lu.date_reelle && (
            <>
              <dt className="font-semibold">Date du déplacement</dt>
              <dd>{dateHeureLongue(lu.date_reelle)}</dd>
            </>
          )}
          {lu.etat === "valide" && (
            <>
              <dt className="font-semibold">Mouvements écrits</dt>
              <dd>
                <ul aria-label="Mouvements écrits">
                  {lu.envoi_id !== null && (
                    <li>
                      <Link
                        to={`/operations/${lu.envoi_id}`}
                        className={cn(
                          "inline-flex min-h-11 items-center",
                          LIEN,
                        )}
                      >
                        Sortie de {lu.origine_nom}, {lu.envoi_numero}
                      </Link>
                    </li>
                  )}
                  {lu.reception_id !== null && (
                    <li>
                      <Link
                        to={`/operations/${lu.reception_id}`}
                        className={cn(
                          "inline-flex min-h-11 items-center",
                          LIEN,
                        )}
                      >
                        Entrée à {lu.destination_nom}, {lu.reception_numero}
                      </Link>
                    </li>
                  )}
                </ul>
              </dd>
            </>
          )}
        </dl>
      </Card>
      <TableLignes
        titre={brouillon ? "Articles à déplacer" : "Articles du déplacement"}
        idTitre="titre-lignes"
        colonnes={COLONNES}
        pied={<strong>{articles(nombre)}</strong>}
      >
        {lu.lignes.map((ligne, rang) => (
          <LigneTable
            key={ligne.article_id}
            numero={rang + 1}
            article={ligne}
            colonnes={COLONNES}
            erreur={erreurs.get(ligne.article_id)}
            idErreur={`ligne-${ligne.article_id}-erreur`}
            cases={[
              <span key="quantite" className="tabular-nums">
                {avecUnite(quantiteLisible(ligne.quantite), ligne.unite)}
              </span>,
            ]}
          />
        ))}
      </TableLignes>
      {(modifier || valider) && (
        <>
          {valider && (
            <Card>
              <h2 className="sr-only">Date de la validation</h2>
              <fieldset disabled={geste.figee} className="min-w-0 sm:max-w-xs">
                <ChampDate
                  id="date-deplacement"
                  libelle="Date du déplacement"
                  jour={jour}
                  aujourdhui={aujourdhui}
                  onChange={setJour}
                />
              </fieldset>
            </Card>
          )}
          <BarreValidation
            fixe={false}
            resume={
              <>
                <strong>{articles(nombre)}</strong> de {lu.origine_nom} vers{" "}
                {lu.destination_nom}
              </>
            }
          >
            {geste.figee ? (
              <BoutonsFiges
                envoi={geste.envoi}
                onReessayer={async () => conclure(await geste.reessayer())}
                onAbandonner={() => {
                  geste.abandonner();
                  relire();
                }}
              />
            ) : (
              <div className="flex flex-wrap gap-2">
                {modifier && (
                  <Button asChild variant="outline">
                    <Link to={`/deplacements/${lu.id}/modifier`}>Modifier</Link>
                  </Button>
                )}
                {valider && (
                  <Button
                    ref={boutonRejeter}
                    type="button"
                    variant="outline"
                    disabled={geste.envoi}
                    onClick={() => setRejetOuvert(true)}
                  >
                    Rejeter
                  </Button>
                )}
                {valider && (
                  <Button
                    type="button"
                    disabled={geste.envoi}
                    onClick={() => void validerLeDeplacement()}
                  >
                    {geste.envoi ? "Validation…" : "Valider le déplacement"}
                  </Button>
                )}
              </div>
            )}
          </BarreValidation>
          {valider && (
            <RejetDeplacement
              ouverte={rejetOuvert}
              onOuverte={setRejetOuvert}
              deplacement={lu}
              onRejete={(rendu) => {
                setRejetOuvert(false);
                retenir(rendu, "rejete");
              }}
              onSansSucces={relire}
              retour={boutonRejeter}
            />
          )}
        </>
      )}
    </>
  );
}
