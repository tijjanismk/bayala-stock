import { useId, useState, type FormEvent } from "react";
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
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Page } from "@/coque/Page";
import { EtatDesSites } from "@/pages/EtatDesSites";
import {
  avecUnite,
  dateReelle,
  jourABamako,
  jourEnMots,
  nomDuSite,
  phraseDuSite,
  quantitePourEnvoi,
  retenirEntree,
  sansSigne,
  useSitesEnEcriture,
  type Operation,
} from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { useLignes, type LigneSaisie } from "@/pages/useLignes";

const FIL = [{ texte: "Accueil", chemin: "/" }];

type CorpsCorrection = components["schemas"]["CorrectionSaisie"];
type Sens = "retirer" | "ajouter";
type Ligne = LigneSaisie<{ sens: Sens }>;

function majuscule(texte: string) {
  return texte.charAt(0).toUpperCase() + texte.slice(1);
}

/** Ce qu'une ligne fait au stock, en mots : « retirer 3 sacs ». */
function enMots(ligne: Ligne) {
  return `${ligne.sens} ${avecUnite(ligne.quantite, ligne.article.unite)}`;
}

/**
 * Correction du stock (E-6, H9) : droit dédié (jugé par le serveur), sens de
 * chaque ligne, motif, confirmation avant l'envoi (règle 5 de
 * docs/interface.md). « Retirer » est coché d'avance (T154) ; le sens seul
 * donne le signe envoyé, le champ n'en porte jamais (T248). Clé
 * d'idempotence et saisie figée comme l'entrée (`useGeste`, ADR 0007, T249).
 */
export function Correction() {
  const sites = useSitesEnEcriture();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site =
    sites.data?.find((choix) => choix.id === siteChoisi) ?? sites.data?.[0];
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  const [motif, setMotif] = useState("");
  const [confirmer, setConfirmer] = useState(false);
  const saisie = useLignes((): { sens: Sens } => ({ sens: "retirer" }));
  const idMotif = useId();
  const geste = useGeste((corps: CorpsCorrection, cle: string) =>
    api.POST("/api/stock/corrections", {
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );

  const vider = () => {
    setMotif("");
    setJour(null);
    saisie.vider();
    saisie.recherche.current?.focus();
  };

  const conclure = (issue: Issue<Operation>) => {
    if (!issue) return;
    if ("enregistre" in issue) vider();
    else saisie.montrerRefus(issue.refus, issue.envoyes);
  };

  const demander = (evenement: FormEvent) => {
    evenement.preventDefault();
    if (!geste.figee) setConfirmer(true);
  };

  const enregistrer = async () => {
    if (!site) return;
    setConfirmer(false);
    const corps: CorpsCorrection = {
      site: site.id,
      motif,
      date_reelle: dateReelle(jour),
      lignes: saisie.lignes.map((ligne) => ({
        article: ligne.article.id,
        quantite:
          (ligne.sens === "retirer" ? "-" : "") +
          quantitePourEnvoi(ligne.quantite),
      })),
    };
    const envoyes = saisie.lignes.map((ligne) => ligne.article.id);
    conclure(await geste.envoyer(corps, envoyes));
  };

  if (!site) {
    return (
      <Page titre="Correction" fil={FIL}>
        <EtatDesSites requete={sites} />
      </Page>
    );
  }

  const nombre = saisie.lignes.length;
  return (
    <Page
      titre="Correction"
      fil={FIL}
      sousTitre={`${majuscule(nomDuSite(site))}. Geste réservé au chef.`}
    >
      <form
        onSubmit={demander}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de la correction"
        className="space-y-5"
      >
        {geste.enregistree && (
          <Alert variant="succes">
            <AlertTitle>Correction enregistrée</AlertTitle>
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
            <DateDuGeste
              libelle="Date de la correction"
              jour={jour}
              aujourdhui={aujourdhui}
              onChange={setJour}
            />
            <div>
              <h3 id="titre-lignes" className="font-bold">
                Articles corrigés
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
                      saisie.changer(ligne.article.id, {
                        quantite: sansSigne(quantite),
                      })
                    }
                    onSuivante={() => saisie.recherche.current?.focus()}
                    onRetirer={() => saisie.retirer(ligne.article.id)}
                  >
                    <fieldset className="flex flex-wrap gap-x-4">
                      <legend className="sr-only">
                        Sens de la correction de {ligne.article.nom}
                      </legend>
                      {(["retirer", "ajouter"] as const).map((sens) => (
                        <label
                          key={sens}
                          className="flex min-h-11 cursor-pointer items-center gap-2"
                        >
                          <input
                            type="radio"
                            name={`sens-${ligne.article.id}`}
                            value={sens}
                            checked={ligne.sens === sens}
                            className="size-5 accent-bleu"
                            onChange={() =>
                              saisie.changer(ligne.article.id, { sens })
                            }
                          />
                          {sens === "retirer"
                            ? "Retirer du stock"
                            : "Ajouter au stock"}
                        </label>
                      ))}
                    </fieldset>
                  </LigneArticle>
                ))}
              </ol>
              <RechercheArticle
                champ={saisie.recherche}
                onChoisir={saisie.ajouter}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor={idMotif}>Motif</Label>
              <Textarea
                id={idMotif}
                value={motif}
                aria-required="true"
                aria-describedby={`${idMotif}-aide`}
                onChange={(evenement) => setMotif(evenement.target.value)}
              />
              <p
                id={`${idMotif}-aide`}
                className="text-sm text-muted-foreground"
              >
                Obligatoire. Il paraît au rapport des corrections.
              </p>
            </div>
          </Card>
          <Card aria-labelledby="titre-recap" className="lg:sticky lg:top-4">
            <h2 id="titre-recap" className="text-lg font-bold">
              Récapitulatif
            </h2>
            <Recapitulatif
              site={site.nom}
              jour={jour ?? aujourdhui}
              lignes={saisie.lignes}
            />
            <p className="text-sm text-muted-foreground">
              Une correction enregistrée ne se modifie plus.
            </p>
          </Card>
        </fieldset>
        <MessageEnvoi
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste="La correction"
        />
        <BarreValidation
          resume={
            <>
              <strong>
                {nombre} {nombre > 1 ? "articles" : "article"}
              </strong>{" "}
              {nombre > 1 ? "corrigés" : "corrigé"} au {nomDuSite(site)}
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
              {geste.envoi ? "Enregistrement…" : "Enregistrer la correction"}
            </Button>
          )}
        </BarreValidation>
      </form>
      <Dialog open={confirmer} onOpenChange={setConfirmer}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Confirmer la correction</DialogTitle>
            <DialogDescription>
              Une correction enregistrée ne se modifie plus.
            </DialogDescription>
          </DialogHeader>
          <Recapitulatif
            site={site.nom}
            jour={jour ?? aujourdhui}
            lignes={saisie.lignes}
          />
          <p className="break-words">
            <span className="text-muted-foreground">Motif : </span>
            {motif.trim() || "aucun"}
          </p>
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="outline">
                Revenir à la saisie
              </Button>
            </DialogClose>
            <Button type="button" onClick={enregistrer}>
              Confirmer la correction
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Page>
  );
}

function Recapitulatif({
  site,
  jour,
  lignes,
}: {
  site: string;
  jour: string;
  lignes: Ligne[];
}) {
  return (
    <>
      <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
        <dt className="text-muted-foreground">Site</dt>
        <dd>{site}</dd>
        <dt className="text-muted-foreground">Date</dt>
        <dd>{jourEnMots(jour)}</dd>
      </dl>
      <ol className="space-y-1">
        {lignes.map((ligne) => (
          <li key={ligne.article.id} className="flex justify-between gap-3">
            <span className="min-w-0 break-words">{ligne.article.nom}</span>
            <span className="shrink-0 tabular-nums">{enMots(ligne)}</span>
          </li>
        ))}
      </ol>
    </>
  );
}
