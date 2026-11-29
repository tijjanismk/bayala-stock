import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate, useParams } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import {
  BarreValidation,
  BoutonsFiges,
  DateDuGeste,
  MessageEnvoi,
} from "@/components/Saisie";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Page } from "@/coque/Page";
import {
  avecUnite,
  dateReelle,
  jourABamako,
  jourEnMots,
  quantitePourEnvoi,
  retenirEntree,
} from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { entierPositif } from "@/stock/donnees";
import { dateHeureCourte, quantiteLisible } from "@/stock/formats";
import {
  articles,
  messageDeLecture,
  useTransfert,
  type TransfertDetail,
} from "@/transferts/donnees";
import type { Annonce, Retour } from "@/transferts/ListeTransferts";

type CorpsReception = components["schemas"]["ReceptionSaisie"];

/**
 * Réception d'un envoi (E-7, H11, H37) ou retour à l'expéditeur (H33) :
 * mêmes lignes, même route. `retour` vient de l'écran d'où l'on arrive
 * (arrivées ou envois), jamais d'une comparaison des sites (consigne A-4).
 */
export function ReceptionTransfert({ retour }: { retour: boolean }) {
  const { transfertId } = useParams();
  const id = entierPositif(transfertId);
  const transfert = useTransfert(id);
  const titre = retour ? "Reprendre un envoi" : "Recevoir un transfert";
  const fil = retour
    ? [
        { texte: "Accueil", chemin: "/" },
        { texte: "Envoyer un transfert", chemin: "/transferts/envoi" },
        { texte: "Mes envois en transit", chemin: "/transferts/envois" },
      ]
    : [
        { texte: "Accueil", chemin: "/" },
        { texte: "Recevoir un transfert", chemin: "/transferts/arrivees" },
      ];

  if (!transfert.data) {
    return (
      <Page titre={titre} fil={fil}>
        {id === null ? (
          <MessageLecture detail="Cet envoi n'existe pas." />
        ) : transfert.isError ? (
          <MessageLecture detail={messageDeLecture(transfert.error)} />
        ) : (
          <p role="status">Chargement de l'envoi…</p>
        )}
      </Page>
    );
  }
  if (transfert.data.etat !== "en_cours") {
    return (
      <Page titre={`Envoi ${transfert.data.numero}`} fil={fil}>
        <Alert>
          <AlertTitle>Envoi déjà reçu</AlertTitle>
          <AlertDescription>
            {transfert.data.retour_expediteur
              ? "Cet envoi est revenu à l'expéditeur : il est clos."
              : "Cet envoi a déjà sa réception : il est clos."}
          </AlertDescription>
        </Alert>
      </Page>
    );
  }
  return (
    <FormulaireReception
      key={transfert.data.id}
      transfert={transfert.data}
      relire={transfert.refetch}
      retour={retour}
      fil={fil}
    />
  );
}

function MessageLecture({ detail }: { detail: string }) {
  return (
    <Alert variant="refus">
      <AlertTitle>L'envoi ne s'affiche pas</AlertTitle>
      <AlertDescription>{detail}</AlertDescription>
    </Alert>
  );
}

function FormulaireReception({
  transfert,
  relire,
  retour,
  fil,
}: {
  transfert: TransfertDetail;
  /** `refetch` de la lecture : stable d'un rendu à l'autre. */
  relire: () => unknown;
  retour: boolean;
  fil: { texte: string; chemin: string }[];
}) {
  const navigate = useNavigate();
  const requetes = useQueryClient();
  // Les quantités envoyées sont proposées, écrites comme à l'écran (T284).
  const proposees = new Map(
    transfert.lignes.map((ligne) => [
      ligne.article_id,
      quantiteLisible(ligne.envoye),
    ]),
  );
  const [quantites, setQuantites] = useState(proposees);
  const [erreurs, setErreurs] = useState<Map<number, string>>(new Map());
  const [motif, setMotif] = useState("");
  const [confirmer, setConfirmer] = useState(false);
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  const champs = useRef(new Map<number, HTMLInputElement>());
  const champMotif = useRef<HTMLTextAreaElement>(null);
  const idMotif = useId();
  const geste = useGeste((corps: CorpsReception, cle: string) =>
    api.POST("/api/transferts/{transfert_id}/reception", {
      params: { path: { transfert_id: transfert.id } },
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );

  // Un refus qui ne fige pas (422, 409, 403…) peut venir d'une réception
  // faite entre-temps par un autre poste : on relit l'envoi ; reçu, il
  // remplace le formulaire par « Envoi déjà reçu » (T302). Une saisie figée
  // reste à l'écran, avec son seul « Réessayer ».
  useEffect(() => {
    if (geste.refus && !geste.figee) void relire();
  }, [geste.refus, geste.figee, relire]);

  // La confirmation s'ouvre sur le motif, une fois le champ affiché.
  useEffect(() => {
    if (confirmer) champMotif.current?.focus();
  }, [confirmer]);

  const site = retour
    ? { id: transfert.origine_id, nom: transfert.origine_nom }
    : { id: transfert.destination_id, nom: transfert.destination_nom };
  // Lignes dont on a changé la quantité proposée : un état de l'écran, pas un
  // écart calculé ; le serveur dit s'il y a un écart et s'il manque le motif (T285).
  const changees = transfert.lignes.filter(
    (ligne) =>
      quantites.get(ligne.article_id) !== proposees.get(ligne.article_id),
  );
  const geste_ = retour ? "Le retour" : "La réception";
  const nombre = transfert.lignes.length;

  const conclure = (issue: Issue<TransfertDetail>) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      // Ce que le serveur a reçu : les lignes dont le reçu n'est pas zéro (T301).
      const recus = issue.enregistre.lignes.filter((ligne) =>
        /[1-9]/.test(ligne.recu ?? ""),
      ).length;
      const quoi =
        recus === 0
          ? `aucun article ${retour ? "revenu" : "reçu"}`
          : `${articles(recus)} ${retour ? "revenu" : "reçu"}${recus > 1 ? "s" : ""}`;
      const annonce: Annonce = retour
        ? {
            titre: "Retour à l'expéditeur enregistré",
            texte: `Envoi ${transfert.numero} : ${quoi} dans le stock du site ${site.nom}.`,
          }
        : {
            titre: "Réception enregistrée",
            texte: `Envoi ${transfert.numero} du site ${transfert.origine_nom} : ${quoi} au site ${site.nom}.`,
          };
      // Les listes et le compte des envois se relisent (T286).
      void requetes.invalidateQueries({ queryKey: ["transferts"] });
      const etat: Retour = { annonce, site: site.id };
      void navigate(retour ? "/transferts/envois" : "/transferts/arrivees", {
        state: etat,
      });
      return;
    }
    const parArticle = new Map<number, string>();
    issue.refus.lignes.forEach((message, rang) => {
      const article = issue.envoyes[rang - 1];
      if (article !== undefined) parArticle.set(article, message);
    });
    setErreurs(parArticle);
    const premiere = issue.envoyes.find((article) => parArticle.has(article));
    if (premiere !== undefined) champs.current.get(premiere)?.focus();
    else if (confirmer || retour) champMotif.current?.focus();
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (geste.figee) return;
    // Règle 5 de docs/interface.md : une quantité changée demande une
    // confirmation de plus, avec le motif sous les yeux.
    if (changees.length > 0 && !confirmer) {
      setConfirmer(true);
      return;
    }
    // Chaque article de l'envoi part, zéro compris, tel qu'écrit (T95, T284).
    const corps: CorpsReception = {
      site: site.id,
      retour_expediteur: retour,
      // Un motif tapé puis caché (quantités remises) ne part pas.
      motif: retour || changees.length > 0 ? motif : "",
      date_reelle: dateReelle(jour),
      lignes: transfert.lignes.map((ligne) => ({
        article: ligne.article_id,
        quantite: quantitePourEnvoi(quantites.get(ligne.article_id) ?? ""),
      })),
    };
    const envoyes = transfert.lignes.map((ligne) => ligne.article_id);
    conclure(await geste.envoyer(corps, envoyes));
  };

  const changer = (article: number, quantite: string) => {
    setQuantites((avant) => new Map(avant).set(article, quantite));
    setErreurs((avant) => {
      if (!avant.has(article)) return avant;
      const apres = new Map(avant);
      apres.delete(article);
      return apres;
    });
  };

  const avecConfirmation = confirmer && changees.length > 0;
  const montrerMotif = retour || avecConfirmation;
  const titre = retour
    ? `Reprendre l'envoi ${transfert.numero}`
    : `Recevoir l'envoi ${transfert.numero}`;
  return (
    <Page
      titre={titre}
      fil={fil}
      sousTitre={
        retour
          ? `Retour à l'expéditeur : la marchandise revient au site ${transfert.origine_nom} au lieu d'entrer au site ${transfert.destination_nom}.`
          : `Du site ${transfert.origine_nom} vers le site ${transfert.destination_nom}. Envoyé le ${dateHeureCourte(transfert.date_reelle)} par ${transfert.auteur}.`
      }
    >
      {avecConfirmation && (
        <Alert variant="attention">
          <AlertTitle>
            Quantité changée sur {articles(changees.length)} : rien n'est encore
            enregistré
          </AlertTitle>
          <AlertDescription>
            Vérifiez les quantités. Si le reçu diffère de l'envoi, écrivez le
            motif de l'écart, puis confirmez : l'écart sortira du stock total.
          </AlertDescription>
        </Alert>
      )}
      <form
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label={retour ? "Saisie du retour" : "Saisie de la réception"}
        className="space-y-5"
      >
        <fieldset
          disabled={geste.figee}
          className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start"
        >
          <Card>
            <h2 id="titre-lignes" className="text-lg font-bold">
              {retour ? "Quantités revenues" : "Quantités reçues"}
            </h2>
            <p className="text-sm text-muted-foreground">
              Les quantités envoyées sont proposées. Changez celles qui ne
              correspondent pas à ce que vous avez compté.
            </p>
            <DateDuGeste
              libelle={retour ? "Date du retour" : "Date de la réception"}
              jour={jour}
              aujourdhui={aujourdhui}
              onChange={setJour}
            />
            <ol aria-labelledby="titre-lignes">
              {transfert.lignes.map((ligne) => (
                <LigneRecue
                  key={ligne.article_id}
                  nom={ligne.nom}
                  code={ligne.code}
                  envoye={quantiteLisible(ligne.envoye)}
                  unite={ligne.unite}
                  libelle={retour ? "Revenu" : "Reçu"}
                  quantite={quantites.get(ligne.article_id) ?? ""}
                  erreur={erreurs.get(ligne.article_id)}
                  champ={(champ) => {
                    if (champ) champs.current.set(ligne.article_id, champ);
                    else champs.current.delete(ligne.article_id);
                  }}
                  onQuantite={(quantite) => changer(ligne.article_id, quantite)}
                />
              ))}
            </ol>
            {montrerMotif && (
              <div className="space-y-1.5">
                <Label htmlFor={idMotif}>
                  {retour
                    ? "Motif du retour à l'expéditeur"
                    : "Motif de l'écart"}
                </Label>
                <Textarea
                  ref={champMotif}
                  id={idMotif}
                  value={motif}
                  maxLength={500}
                  aria-describedby={`${idMotif}-aide`}
                  onChange={(evenement) => setMotif(evenement.target.value)}
                />
                <p
                  id={`${idMotif}-aide`}
                  className="text-sm text-muted-foreground"
                >
                  {retour
                    ? "Toujours obligatoire. Un écart sur un retour demande aussi le droit de corriger le stock."
                    : "Obligatoire dès qu'une quantité reçue diffère de l'envoi."}
                </p>
              </div>
            )}
            {!retour && (
              <p className="text-sm text-muted-foreground">
                Envoi arrivé par erreur ou refusé ? Ne le recevez pas : le site{" "}
                {transfert.origine_nom} le reprend, par un retour à
                l'expéditeur.
              </p>
            )}
          </Card>
          <Card aria-labelledby="titre-recap" className="lg:sticky lg:top-4">
            <h2 id="titre-recap" className="text-lg font-bold">
              Récapitulatif
            </h2>
            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1">
              <dt className="text-muted-foreground">
                {retour ? "Parti de" : "Vient de"}
              </dt>
              <dd>{transfert.origine_nom}</dd>
              <dt className="text-muted-foreground">
                {retour ? "Revient à" : "Entre dans le stock de"}
              </dt>
              <dd>{site.nom}</dd>
              <dt className="text-muted-foreground">Date</dt>
              <dd>{jourEnMots(jour ?? aujourdhui)}</dd>
            </dl>
            <ol className="space-y-1">
              {transfert.lignes.map((ligne) => (
                <li
                  key={ligne.article_id}
                  className="flex justify-between gap-3"
                >
                  <span className="min-w-0 break-words">{ligne.nom}</span>
                  <span className="shrink-0 tabular-nums">
                    {avecUnite(
                      quantites.get(ligne.article_id) ?? "",
                      ligne.unite,
                    )}
                  </span>
                </li>
              ))}
            </ol>
            <p className="text-sm text-muted-foreground">
              {retour ? "Le retour à l'expéditeur" : "Une réception"} clôt
              l'envoi et ne se modifie plus.
            </p>
          </Card>
        </fieldset>
        <MessageEnvoi
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste={geste_}
          masculin={retour}
          verifier={
            retour
              ? "Vérifiez dans Mes envois en transit avant de le refaire."
              : "Vérifiez dans les arrivées avant de la refaire."
          }
        />
        <BarreValidation
          resume={
            <>
              <strong>{articles(nombre)}</strong>{" "}
              {retour
                ? `${nombre > 1 ? "reviennent" : "revient"} au site ${site.nom}`
                : `reçu${nombre > 1 ? "s" : ""} du site ${transfert.origine_nom}`}
            </>
          }
        >
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={async () => conclure(await geste.reessayer())}
              onAbandonner={() => {
                geste.abandonner();
                setQuantites(proposees);
                setMotif("");
                setConfirmer(false);
                setErreurs(new Map());
              }}
            />
          ) : (
            <Button type="submit" disabled={geste.envoi}>
              {geste.envoi
                ? "Enregistrement…"
                : avecConfirmation
                  ? retour
                    ? "Confirmer le retour avec écart"
                    : "Confirmer la réception avec écart"
                  : retour
                    ? "Enregistrer le retour à l'expéditeur"
                    : "Enregistrer la réception"}
            </Button>
          )}
        </BarreValidation>
      </form>
    </Page>
  );
}

/** Une ligne de l'envoi : l'envoyé, et le reçu à saisir ; le refus sous elle. */
function LigneRecue({
  nom,
  code,
  envoye,
  unite,
  libelle,
  quantite,
  erreur,
  champ,
  onQuantite,
}: {
  nom: string;
  code: string;
  envoye: string;
  unite: string;
  libelle: string;
  quantite: string;
  erreur?: string;
  champ: (champ: HTMLInputElement | null) => void;
  onQuantite: (quantite: string) => void;
}) {
  const id = useId();
  return (
    <li className="space-y-2 border-b border-input py-3 last:border-b-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1 basis-40">
          <p className="font-semibold">{nom}</p>
          <p className="text-sm text-muted-foreground">
            {code}, envoyé : {avecUnite(envoye, unite)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Label htmlFor={id}>
            {libelle}
            <span className="sr-only"> : {nom}</span>
          </Label>
          <Input
            ref={champ}
            id={id}
            inputMode="decimal"
            autoComplete="off"
            className="w-28 text-right"
            value={quantite}
            aria-invalid={!!erreur}
            aria-describedby={erreur ? `${id}-erreur` : undefined}
            onChange={(evenement) => onQuantite(evenement.target.value)}
          />
          <span className="text-sm">{unite}</span>
        </div>
      </div>
      {erreur && (
        <p
          id={`${id}-erreur`}
          role="alert"
          className="text-sm font-semibold text-refus"
        >
          {erreur}
        </p>
      )}
    </li>
  );
}
