import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { RechercheArticle } from "@/components/RechercheArticle";
import {
  BarreValidation,
  BoutonsFiges,
  ChoixSite,
  DateDuGeste,
  LigneArticle,
  MessageEnvoi,
} from "@/components/Saisie";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Page } from "@/coque/Page";
import { EtatDesSites } from "@/pages/EtatDesSites";
import {
  avecUnite,
  dateReelle,
  jourABamako,
  jourEnMots,
  nomDuSite,
  quantitePourEnvoi,
  phraseDuSite,
  retenirEntree,
  useSitesEnEcriture,
  type Operation,
} from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { useLignes } from "@/pages/useLignes";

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
      sousTitre={`Marchandise qui arrive au ${nomDuSite(site)}`}
    >
      <form
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de l'entrée"
        className="space-y-5"
      >
        {geste.enregistree && (
          <Alert variant="succes">
            <AlertTitle>Entrée enregistrée</AlertTitle>
            <AlertDescription>
              Opération {geste.enregistree.numero},{" "}
              {geste.enregistree.lignes.length}{" "}
              {geste.enregistree.lignes.length > 1 ? "articles" : "article"} au{" "}
              {phraseDuSite(sites.data, geste.enregistree)}.
            </AlertDescription>
          </Alert>
        )}
        <fieldset
          disabled={geste.figee}
          className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start"
        >
          <Card>
            <h2 className="sr-only">Saisie</h2>
            <ChoixSite
              sites={sites.data ?? []}
              site={site}
              onChange={setSiteChoisi}
            />
            <div className="space-y-1.5">
              <Label htmlFor="reference">Référence</Label>
              <Input
                id="reference"
                value={reference}
                aria-describedby="aide-reference"
                onChange={(evenement) => setReference(evenement.target.value)}
              />
              <p id="aide-reference" className="text-sm text-muted-foreground">
                Libre : provenance, numéro de conteneur, bon du transporteur.
              </p>
            </div>
            <DateDuGeste
              libelle="Date de l'entrée"
              jour={jour}
              aujourdhui={aujourdhui}
              onChange={setJour}
            />
            <div>
              <h3 id="titre-lignes" className="font-bold">
                Articles entrés
              </h3>
              <ol aria-labelledby="titre-lignes">
                {saisie.lignes.map((ligne) => (
                  <LigneArticle
                    key={ligne.article.id}
                    article={ligne.article}
                    quantite={ligne.quantite}
                    erreur={saisie.erreurs.get(ligne.article.id)}
                    champ={saisie.champQuantite(ligne.article.id)}
                    onQuantite={(quantite) =>
                      saisie.changer(ligne.article.id, { quantite })
                    }
                    onSuivante={() => saisie.recherche.current?.focus()}
                    onRetirer={() => saisie.retirer(ligne.article.id)}
                  />
                ))}
              </ol>
              <RechercheArticle
                champ={saisie.recherche}
                onChoisir={saisie.ajouter}
              />
            </div>
          </Card>
          <Card aria-labelledby="titre-recap" className="lg:sticky lg:top-4">
            <h2 id="titre-recap" className="text-lg font-bold">
              Récapitulatif
            </h2>
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
              <dt className="text-muted-foreground">Entre dans le stock de</dt>
              <dd>{site.nom}</dd>
              <dt className="text-muted-foreground">Référence</dt>
              <dd className="break-words">{reference.trim() || "aucune"}</dd>
              <dt className="text-muted-foreground">Date</dt>
              <dd>{jourEnMots(jour ?? aujourdhui)}</dd>
            </dl>
            <ol className="space-y-1">
              {saisie.lignes.map((ligne) => (
                <li
                  key={ligne.article.id}
                  className="flex justify-between gap-3"
                >
                  <span className="min-w-0 break-words">
                    {ligne.article.nom}
                  </span>
                  <span className="shrink-0 tabular-nums">
                    {avecUnite(ligne.quantite, ligne.article.unite)}
                  </span>
                </li>
              ))}
            </ol>
            <p className="text-sm text-muted-foreground">
              Une entrée enregistrée ne se modifie plus. Une erreur se répare
              par une correction du chef.
            </p>
          </Card>
        </fieldset>
        <MessageEnvoi
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste="L'entrée"
        />
        <BarreValidation
          resume={
            <>
              <strong>
                {nombre} {nombre > 1 ? "articles" : "article"}
              </strong>{" "}
              {nombre > 1 ? "entrent" : "entre"} au {nomDuSite(site)}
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
