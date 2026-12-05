import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Champ } from "@/components/formulaire/Champ";
import { ChampDate } from "@/components/formulaire/ChampDate";
import { SiteDuGeste } from "@/components/formulaire/ChoixSite";
import { BoutonsFiges } from "@/components/formulaire/MessageEnvoi";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { RefusDeLaSaisie } from "@/components/formulaire/RefusDeLaSaisie";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Page } from "@/coque/Page";
import { auSite } from "@/lib/sites";
import { pointsDesLignes } from "@/pages/commandes/lignes";
import { useArticleDeLArrivee } from "@/pages/articleDeLArrivee";
import { EtatDesSites } from "@/pages/EtatDesSites";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import {
  dateReelle,
  jourABamako,
  nomDuSite,
  quantitePourEnvoi,
  phraseDuSite,
  retenirEntree,
  useSitesEnEcriture,
  type Operation,
} from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { useLignes } from "@/pages/useLignes";
import { stocksNegatifs } from "@/stock/negatif";
import { AvertissementStockNegatif } from "@/stock/StockNegatif";

const FIL = [{ texte: "Accueil", chemin: "/" }];

type CorpsEntree = components["schemas"]["EntreeSaisie"];

/**
 * Saisie d'une entrée de marchandise (E-6, H8) : référence libre, date
 * repliée, lignes ajoutées au clavier, récapitulatif, un seul bouton. Clé
 * d'idempotence et saisie figée après une réponse non reçue : `useGeste`
 * (ADR 0007, T249).
 */
export function Entree() {
  const sites = useSitesEnEcriture();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site =
    sites.data?.find((choix) => choix.id === siteChoisi) ?? sites.data?.[0];
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  const [reference, setReference] = useState("");
  const saisie = useLignes(() => ({}));
  useArticleDeLArrivee(saisie.ajouter); // E-44
  const geste = useGeste((corps: CorpsEntree, cle: string) =>
    api.POST("/api/stock/entrees", {
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );

  const vider = () => {
    setReference("");
    setJour(null);
    saisie.vider();
    saisie.recherche.current?.focus();
  };

  const conclure = (issue: Issue<Operation>) => {
    if (!issue) return;
    if ("enregistre" in issue) vider();
    else saisie.montrerRefus(issue.refus, issue.envoyes);
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (!site || geste.figee) return;
    const corps: CorpsEntree = {
      site: site.id,
      reference,
      date_reelle: dateReelle(jour),
      lignes: saisie.lignes.map((ligne) => ({
        article: ligne.article.id,
        quantite: quantitePourEnvoi(ligne.quantite),
      })),
    };
    const envoyes = saisie.lignes.map((ligne) => ligne.article.id);
    conclure(await geste.envoyer(corps, envoyes));
  };

  if (!site) {
    return (
      <Page titre="Entrée" fil={FIL}>
        <EtatDesSites requete={sites} />
      </Page>
    );
  }

  const nombre = saisie.lignes.length;
  return (
    <Page
      titre="Entrée"
      fil={FIL}
      sousTitre={`Marchandise qui arrive ${auSite(nomDuSite(site))}`}
    >
      <form
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de l'entrée"
        className="space-y-4"
      >
        {geste.enregistree && (
          <Alert variant="succes">
            <AlertTitle>Entrée enregistrée</AlertTitle>
            <AlertDescription>
              Opération {geste.enregistree.numero},{" "}
              {geste.enregistree.lignes.length}{" "}
              {geste.enregistree.lignes.length > 1 ? "articles" : "article"}{" "}
              {auSite(phraseDuSite(sites.data, geste.enregistree))}.
            </AlertDescription>
          </Alert>
        )}
        {geste.enregistree && (
          // Une entrée peut laisser un stock sous zéro : le serveur le dit (ADR 0027).
          <AvertissementStockNegatif
            negatifs={stocksNegatifs(geste.enregistree.lignes, {
              id: geste.enregistree.site_id,
              lieu: auSite(phraseDuSite(sites.data, geste.enregistree)),
            })}
          />
        )}
        <RefusDeLaSaisie
          points={pointsDesLignes(saisie)}
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste="L'entrée"
        />
        <fieldset disabled={geste.figee} className="min-w-0 space-y-4">
          <Card className="@container">
            <h2 className="sr-only">Site, référence et date</h2>
            <div className="grid gap-3 @min-[40rem]:grid-cols-3 @min-[40rem]:items-start">
              <SiteDuGeste
                sites={sites.data ?? []}
                site={site}
                onChange={setSiteChoisi}
              />
              <Champ
                id="reference"
                libelle="Référence"
                facultatif
                aide="Libre : provenance, numéro de conteneur, bon du transporteur."
              >
                {(attributs) => (
                  <Input
                    {...attributs}
                    value={reference}
                    onChange={(evenement) =>
                      setReference(evenement.target.value)
                    }
                  />
                )}
              </Champ>
              <ChampDate
                id="date-entree"
                libelle="Date de l'entrée"
                jour={jour}
                aujourdhui={aujourdhui}
                onChange={setJour}
              />
            </div>
          </Card>
          <LignesDeSaisie saisie={saisie} titre="Articles entrés" />
        </fieldset>
        <BarreValidation
          resume={
            <>
              <strong>
                {nombre} {nombre > 1 ? "articles" : "article"}
              </strong>{" "}
              {nombre > 1 ? "entrent" : "entre"} {auSite(nomDuSite(site))}
            </>
          }
        >
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={async () => conclure(await geste.reessayer())}
              onAbandonner={() => {
                geste.abandonner();
                vider();
              }}
            />
          ) : (
            <Button type="submit" disabled={geste.envoi}>
              {geste.envoi ? "Enregistrement…" : "Enregistrer l'entrée"}
            </Button>
          )}
        </BarreValidation>
      </form>
    </Page>
  );
}
