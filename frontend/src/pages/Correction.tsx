import { useId, useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Champ } from "@/components/formulaire/Champ";
import { ChampDate } from "@/components/formulaire/ChampDate";
import { SiteDuGeste } from "@/components/formulaire/ChoixSite";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { BoutonsFiges } from "@/components/formulaire/MessageEnvoi";
import { RefusDeLaSaisie } from "@/components/formulaire/RefusDeLaSaisie";
import type { Colonne } from "@/components/formulaire/TableLignes";
import { NotificationSucces } from "@/components/Notifications";
import { Alert } from "@/components/ui/alert";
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
import { Textarea } from "@/components/ui/textarea";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import { auSite } from "@/lib/sites";
import { pointsDesLignes } from "@/pages/commandes/lignes";
import { useArticleDeLArrivee } from "@/pages/articleDeLArrivee";
import { EtatDesSites } from "@/pages/EtatDesSites";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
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
import { stocksNegatifs } from "@/stock/negatif";
import { AvertissementStockNegatif } from "@/stock/StockNegatif";

const FIL = [{ texte: "Accueil", chemin: "/" }];

type CorpsCorrection = components["schemas"]["CorrectionSaisie"];
type Sens = "retirer" | "ajouter";
type Ligne = LigneSaisie<{ sens: Sens }>;

const COLONNES: Colonne[] = [{ entete: "Sens", className: "w-72" }];

function majuscule(texte: string) {
  return texte.charAt(0).toUpperCase() + texte.slice(1);
}

/** Ce qu'une ligne fait au stock, en mots : « retirer 3 sacs ». */
function enMots(ligne: Ligne) {
  return `${ligne.sens} ${avecUnite(ligne.quantite, ligne.article.unite)}`;
}

/**
 * Correction du stock (E-6, H9) : superutilisateur (jugé par le serveur), sens de
 * chaque ligne, motif, confirmation avant l'envoi (règle 5 de
 * docs/interface.md). « Retirer » est coché d'avance (T154) ; le sens seul
 * donne le signe envoyé, le champ n'en porte jamais (T248). Clé
 * d'idempotence et saisie figée comme l'entrée (`useGeste`, ADR 0007, T249).
 */
export function Correction() {
  const session = useSession();
  if (session && !session.moi.superutilisateur) {
    return (
      <Page titre="Correction" fil={FIL}>
        <Alert variant="refus">
          La correction du stock est réservée aux superutilisateurs.
        </Alert>
      </Page>
    );
  }
  return <SaisieCorrection />;
}

function SaisieCorrection() {
  const sites = useSitesEnEcriture();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site =
    sites.data?.find((choix) => choix.id === siteChoisi) ?? sites.data?.[0];
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  const [motif, setMotif] = useState("");
  const [confirmer, setConfirmer] = useState(false);
  const saisie = useLignes((): { sens: Sens } => ({ sens: "retirer" }));
  useArticleDeLArrivee(saisie.ajouter); // E-44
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
    <Page titre="Correction" fil={FIL} sousTitre={majuscule(nomDuSite(site))}>
      <form
        onSubmit={demander}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de la correction"
        className="space-y-4"
      >
        {geste.enregistree && (
          <NotificationSucces titre="Correction enregistrée">
            Opération {geste.enregistree.numero},{" "}
            {geste.enregistree.lignes.length}{" "}
            {geste.enregistree.lignes.length > 1 ? "articles" : "article"}{" "}
            {auSite(phraseDuSite(sites.data, geste.enregistree))}.
          </NotificationSucces>
        )}
        {geste.enregistree && (
          // Le serveur dit le stock écrit quand il est sous zéro (ADR 0027).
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
          geste="La correction"
        />
        <fieldset disabled={geste.figee} className="min-w-0 space-y-4">
          <Card className="@container">
            <h2 className="sr-only">Site, date et motif</h2>
            <div className="grid gap-3 @min-[40rem]:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,2fr)] @min-[40rem]:items-start">
              <SiteDuGeste
                sites={sites.data ?? []}
                site={site}
                onChange={setSiteChoisi}
              />
              <ChampDate
                id="date-correction"
                libelle="Date de la correction"
                jour={jour}
                aujourdhui={aujourdhui}
                onChange={setJour}
              />
              <Champ
                id={idMotif}
                libelle="Motif"
                aide="Obligatoire. Il paraît au rapport des corrections."
              >
                {(attributs) => (
                  <Textarea
                    {...attributs}
                    value={motif}
                    aria-required="true"
                    onChange={(evenement) => setMotif(evenement.target.value)}
                  />
                )}
              </Champ>
            </div>
          </Card>
          <LignesDeSaisie
            saisie={saisie}
            titre="Articles corrigés"
            colonnes={COLONNES}
            avantQuantite
            nettoyer={sansSigne}
            cases={(ligne) => [
              <fieldset key="sens" className="flex flex-wrap gap-x-4">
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
              </fieldset>,
            ]}
          />
        </fieldset>
        <BarreValidation
          resume={
            <>
              <strong>
                {nombre} {nombre > 1 ? "articles" : "article"}
              </strong>{" "}
              {nombre > 1 ? "corrigés" : "corrigé"} {auSite(nomDuSite(site))}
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
