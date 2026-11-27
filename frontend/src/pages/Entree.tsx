import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { RechercheArticle } from "@/components/RechercheArticle";
import {
  BarreValidation,
  ChoixSite,
  DateDuGeste,
  LigneArticle,
  MessageRefus,
} from "@/components/Saisie";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Page } from "@/coque/Page";
import { EtatDesSites } from "@/pages/EtatDesSites";
import {
  COUPURE,
  dateReelle,
  envoyerGeste,
  jourABamako,
  jourEnMots,
  nomDuSite,
  nouvelleCle,
  quantitePourEnvoi,
  useSitesEnEcriture,
  type Operation,
  type Refus,
} from "@/pages/saisie";
import { useLignes } from "@/pages/useLignes";

const FIL = [{ texte: "Accueil", chemin: "/" }];

/**
 * Saisie d'une entrée de marchandise (E-6, H8) : référence libre, date
 * repliée, lignes ajoutées au clavier, récapitulatif, un seul bouton. La clé
 * d'idempotence naît à l'ouverture, survit aux nouveaux essais et change
 * après un succès (ADR 0007).
 */
export function Entree() {
  const sites = useSitesEnEcriture();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site =
    sites.data?.find((choix) => choix.id === siteChoisi) ?? sites.data?.[0];
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState(aujourdhui);
  const [reference, setReference] = useState("");
  const [cle, setCle] = useState(nouvelleCle);
  const [envoi, setEnvoi] = useState(false);
  const [refus, setRefus] = useState<Refus | null>(null);
  const [enregistree, setEnregistree] = useState<Operation | null>(null);
  const saisie = useLignes(() => ({}));

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (!site || envoi) return;
    const envoyes = saisie.lignes.map((ligne) => ligne.article.id);
    setEnvoi(true);
    setRefus(null);
    setEnregistree(null);
    const resultat = await envoyerGeste(() =>
      api.POST("/api/stock/entrees", {
        headers: { "Idempotency-Key": cle },
        body: {
          site: site.id,
          reference,
          date_reelle: dateReelle(jour, aujourdhui),
          lignes: saisie.lignes.map((ligne) => ({
            article: ligne.article.id,
            quantite: quantitePourEnvoi(ligne.quantite),
          })),
        },
      }),
    );
    setEnvoi(false);
    if ("refus" in resultat) {
      setRefus(resultat.refus);
      saisie.montrerRefus(resultat.refus, envoyes);
      return;
    }
    setEnregistree(resultat.operation);
    setCle(nouvelleCle());
    setReference("");
    setJour(aujourdhui);
    saisie.vider();
    saisie.recherche.current?.focus();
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
        aria-label="Saisie de l'entrée"
        className="space-y-5"
      >
        {enregistree && (
          <Alert variant="succes">
            <AlertTitle>Entrée enregistrée</AlertTitle>
            <AlertDescription>
              Opération n° {enregistree.id}, {enregistree.lignes.length}{" "}
              {enregistree.lignes.length > 1 ? "articles" : "article"} au{" "}
              {enregistree.site_nom}.
            </AlertDescription>
          </Alert>
        )}
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start">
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
                aria-invalid={!!refus?.champs.reference}
                onChange={(evenement) => setReference(evenement.target.value)}
                onKeyDown={(evenement) => {
                  if (evenement.key === "Enter") evenement.preventDefault();
                }}
              />
              <p id="aide-reference" className="text-sm text-muted-foreground">
                {refus?.champs.reference ??
                  "Libre : provenance, numéro de conteneur, bon du transporteur."}
              </p>
            </div>
            <DateDuGeste
              libelle="Date de l'entrée"
              jour={jour}
              aujourdhui={aujourdhui}
              erreur={refus?.champs.date_reelle}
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
              <dd>{jourEnMots(jour)}</dd>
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
                    {ligne.quantite.trim() || "?"} {ligne.article.unite}
                  </span>
                </li>
              ))}
            </ol>
            <p className="text-sm text-muted-foreground">
              Une entrée enregistrée ne se modifie plus. Une erreur se répare
              par une correction du chef.
            </p>
          </Card>
        </div>
        {refus && (
          <MessageRefus
            detail={refus.detail}
            titre={
              refus === COUPURE ? "Réponse non reçue" : "Rien n'est enregistré"
            }
          />
        )}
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
          <Button type="submit" disabled={envoi}>
            {envoi ? "Enregistrement…" : "Enregistrer l'entrée"}
          </Button>
        </BarreValidation>
      </form>
    </Page>
  );
}
