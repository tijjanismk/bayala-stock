import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import {
  BandeauPoints,
  type Point,
} from "@/components/formulaire/BandeauPoints";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Champ, ValeurLue } from "@/components/formulaire/Champ";
import {
  BoutonsFiges,
  MessageEnvoi,
} from "@/components/formulaire/MessageEnvoi";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Page } from "@/coque/Page";
import { NouveauClientRapide } from "@/pages/clients/NouveauClientRapide";
import {
  nomDeLaCommande,
  referencePourEnvoi,
  refusDeLaReference,
  type Client,
  type Commande,
  articles,
} from "@/pages/commandes/commandes";
import { ChampReference, ID_REFERENCE } from "@/pages/commandes/ChampReference";
import { LignesCommande } from "@/pages/commandes/LignesCommande";
import { pointsDesLignes } from "@/pages/commandes/lignes";
import { RechercheClient } from "@/pages/commandes/RechercheClient";
import { EtatDesSites } from "@/pages/EtatDesSites";
import {
  dateReelle,
  jourABamako,
  jourEnMots,
  quantitePourEnvoi,
  retenirEntree,
  useSitesEnEcriture,
} from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { useLignes } from "@/pages/useLignes";

const FIL = [{ texte: "Accueil", chemin: "/" }];
const ID_CLIENT = "commande-client";
const SANS_CLIENT = "Choisissez le client, ou créez-le par « Nouveau client ».";

type CorpsCommande = components["schemas"]["CommandeCreation"];

/**
 * Saisie rapide d'une commande (E-3, refaite par E-21 selon la maquette
 * `docs/maquettes/formulaires/commande.html`) : client, magasin et date sur
 * une ligne, la table des lignes dessous, la barre collée au bas de la
 * fenêtre ; le récapitulatif est retiré (règle 2, changée le 2026-11-29).
 * Clé d'idempotence et saisie figée après une réponse non reçue : `useGeste`
 * (ADR 0007, T249). Le succès mène à la fiche de la commande enregistrée
 * (T154), d'où on la modifie ou la livre.
 */
export function NouvelleCommande() {
  const navigate = useNavigate();
  const sites = useSitesEnEcriture();
  // Le magasin courant : seuls les magasins livrent un client (H2) ; l'écran
  // masque les dépôts, le serveur juge (T277).
  const magasins = sites.data?.filter((site) => site.nature === "magasin");
  const [magasinChoisi, setMagasinChoisi] = useState<number>();
  const magasin =
    magasins?.find((choix) => choix.id === magasinChoisi) ?? magasins?.[0];
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  const [client, setClient] = useState<Client | null>(null);
  const [sansClient, setSansClient] = useState(false);
  const [reference, setReference] = useState("");
  const champClient = useRef<HTMLInputElement>(null);
  const saisie = useLignes(() => ({}));
  const geste = useGeste((corps: CorpsCommande, cle: string) =>
    api.POST("/api/commandes", {
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );

  const [allerA, setAllerA] = useState<{ client: Client | null } | null>(null);
  const choisirClient = (choisi: Client | null) => {
    setClient(choisi);
    setSansClient(false);
    setAllerA({ client: choisi });
  };
  // Le client choisi, la suite est l'article ; sinon, revenir au champ. Dans
  // un effet, et après lui : la fenêtre de création rapide rend d'abord le
  // focus à son bouton, qui vient de disparaître (vérifié au clavier, T278).
  const { recherche } = saisie;
  useEffect(() => {
    if (!allerA) return;
    const minuterie = setTimeout(() =>
      (allerA.client ? recherche : champClient).current?.focus(),
    );
    return () => clearTimeout(minuterie);
  }, [allerA, recherche]);

  const conclure = (issue: Issue<Commande>) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      navigate(`/commandes/${issue.enregistre.id}`, {
        state: {
          message: `${nomDeLaCommande(issue.enregistre.numero)} enregistrée.`,
        },
      });
    } else {
      saisie.montrerRefus(issue.refus, issue.envoyes);
      // Le refus de la référence se dit sous son champ : le focus y va.
      if (refusDeLaReference(issue.refus)) {
        document.getElementById(ID_REFERENCE)?.focus();
      }
    }
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (!magasin || geste.figee) return;
    if (!client) {
      // Sans client, il n'y a pas de corps à envoyer (T278).
      setSansClient(true);
      champClient.current?.focus();
      return;
    }
    const corps: CorpsCommande = {
      client: client.id,
      magasin: magasin.id,
      date_reelle: dateReelle(jour),
      reference: referencePourEnvoi(reference),
      livrer_maintenant: false, // la case est l'affaire d'E-17
      lignes: saisie.lignes.map((ligne) => ({
        article: ligne.article.id,
        quantite: quantitePourEnvoi(ligne.quantite),
      })),
    };
    const envoyes = saisie.lignes.map((ligne) => ligne.article.id);
    conclure(await geste.envoyer(corps, envoyes));
  };

  if (!sites.data?.length) {
    return (
      <Page titre="Nouvelle commande" fil={FIL}>
        <EtatDesSites requete={sites} />
      </Page>
    );
  }
  if (!magasin) {
    return (
      <Page titre="Nouvelle commande" fil={FIL}>
        <Alert variant="attention">
          <AlertTitle>Aucun magasin où saisir</AlertTitle>
          <AlertDescription>
            Une commande se saisit dans un magasin, et vous n'êtes autorisé à
            écrire dans aucun. Demandez au chef de vous en attribuer un.
          </AlertDescription>
        </Alert>
      </Page>
    );
  }

  // Le bandeau compte les points à corriger ; un refus qui ne vise aucune
  // ligne (droit, client archivé, coupure) reste un message en tête.
  const refusReference = geste.figee
    ? undefined
    : refusDeLaReference(geste.refus);
  const points: Point[] = [
    ...(sansClient
      ? [{ cible: ID_CLIENT, texte: `Client : ${SANS_CLIENT}` }]
      : []),
    ...(refusReference
      ? [{ cible: ID_REFERENCE, texte: `Référence : ${refusReference}` }]
      : []),
    ...pointsDesLignes(saisie),
  ];
  const nombre = saisie.lignes.length;
  const jourAffiche = jour ?? aujourdhui;
  return (
    <Page titre="Nouvelle commande" fil={FIL}>
      <form
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de la commande"
        className="space-y-5"
      >
        {points.length > 0 && !geste.figee ? (
          <BandeauPoints points={points} />
        ) : (
          <MessageEnvoi
            // Un refus qui visait des lignes est dit sous elles et compté par
            // le bandeau ; corrigées, il ne revient pas en message (E-21).
            refus={
              geste.figee || !(geste.refus?.lignes.size || refusReference)
                ? geste.refus
                : null
            }
            figee={geste.figee}
            abandonnee={geste.abandonnee}
            geste="La commande"
            verifier="Aucun écran ne liste encore les commandes : avant de la refaire, demandez au chef de vérifier."
          />
        )}
        <fieldset disabled={geste.figee} className="min-w-0 space-y-5">
          <Card className="@container">
            <h2 className="sr-only">Client, magasin et date</h2>
            <div className="grid gap-4 @min-[40rem]:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)] @min-[40rem]:items-start">
              <RechercheClient
                client={client}
                onChoisir={choisirClient}
                champ={champClient}
                idChamp={ID_CLIENT}
                erreurAnnoncee={false}
                erreur={sansClient ? SANS_CLIENT : undefined}
                apres={<NouveauClientRapide onCree={choisirClient} />}
              />
              {magasins && magasins.length > 1 ? (
                <Champ id="commande-magasin" libelle="Magasin">
                  {(attributs) => (
                    <select
                      {...attributs}
                      value={magasin.id}
                      onChange={(evenement) =>
                        setMagasinChoisi(Number(evenement.target.value))
                      }
                      className="flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground"
                    >
                      {magasins.map((choix) => (
                        <option key={choix.id} value={choix.id}>
                          {choix.nom} ({choix.code})
                        </option>
                      ))}
                    </select>
                  )}
                </Champ>
              ) : (
                <ValeurLue libelle="Magasin">
                  <p>{magasin.nom}</p>
                </ValeurLue>
              )}
              <Champ
                id="commande-date"
                libelle="Date de la commande"
                aide={
                  jourAffiche === aujourdhui
                    ? "aujourd'hui"
                    : jourEnMots(jourAffiche)
                }
              >
                {(attributs) => (
                  <Input
                    {...attributs}
                    type="date"
                    value={jourAffiche}
                    max={aujourdhui}
                    onChange={(evenement) => {
                      const choisi = evenement.target.value;
                      setJour(!choisi || choisi === aujourdhui ? null : choisi);
                    }}
                  />
                )}
              </Champ>
            </div>
            <ChampReference
              valeur={reference}
              onChange={setReference}
              erreur={refusReference}
              className="@min-[40rem]:max-w-sm"
            />
          </Card>
          <LignesCommande saisie={saisie} magasin={magasin.id} />
        </fieldset>
        <BarreValidation
          resume={
            <>
              <strong>{articles(nombre)}</strong>
              {client ? ` pour ${client.nom}` : ""}
            </>
          }
        >
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={async () => conclure(await geste.reessayer())}
              onAbandonner={() => {
                // Le client et la date restent : seules les lignes, peut-être
                // déjà enregistrées, sont à refaire après vérification (T297).
                geste.abandonner();
                saisie.vider();
              }}
            />
          ) : (
            <Button type="submit" disabled={geste.envoi}>
              {geste.envoi ? "Enregistrement…" : "Enregistrer la commande"}
            </Button>
          )}
        </BarreValidation>
      </form>
    </Page>
  );
}
