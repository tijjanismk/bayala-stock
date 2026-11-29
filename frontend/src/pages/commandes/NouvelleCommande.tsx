import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import {
  BarreValidation,
  BoutonsFiges,
  ChoixSite,
  DateDuGeste,
  MessageEnvoi,
} from "@/components/Saisie";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { NouveauClientRapide } from "@/pages/clients/NouveauClientRapide";
import {
  nomDeLaCommande,
  type Client,
  type Commande,
  articles,
} from "@/pages/commandes/commandes";
import {
  LignesCommande,
  Recapitulatif,
} from "@/pages/commandes/LignesCommande";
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

type CorpsCommande = components["schemas"]["CommandeCreation"];

/**
 * Saisie rapide d'une commande (E-3) : client cherché ou créé sans quitter
 * l'écran, magasin courant, date repliée, lignes au clavier, un seul bouton.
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
    } else saisie.montrerRefus(issue.refus, issue.envoyes);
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

  const nombre = saisie.lignes.length;
  return (
    <Page
      titre="Nouvelle commande"
      fil={FIL}
      sousTitre={`Magasin ${magasin.nom}`}
    >
      <form
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de la commande"
        className="space-y-5"
      >
        <fieldset
          disabled={geste.figee}
          className="grid min-w-0 gap-5 lg:grid-cols-[minmax(0,1fr)_20rem] lg:items-start"
        >
          <Card>
            <h2 className="sr-only">Saisie</h2>
            <RechercheClient
              client={client}
              onChoisir={choisirClient}
              champ={champClient}
              erreur={
                sansClient
                  ? "Choisissez le client, ou créez-le par « Nouveau client »."
                  : undefined
              }
              apres={<NouveauClientRapide onCree={choisirClient} />}
            />
            <ChoixSite
              sites={magasins ?? []}
              site={magasin}
              onChange={setMagasinChoisi}
              libelle="Magasin"
            />
            <DateDuGeste
              libelle="Date de la commande"
              jour={jour}
              aujourdhui={aujourdhui}
              onChange={setJour}
            />
            <LignesCommande saisie={saisie} magasin={magasin.id} />
          </Card>
          <Recapitulatif
            saisie={saisie}
            entete={[
              { terme: "Client", valeur: client?.nom ?? "à choisir" },
              { terme: "Magasin", valeur: magasin.nom },
              { terme: "Date", valeur: jourEnMots(jour ?? aujourdhui) },
            ]}
          />
        </fieldset>
        <MessageEnvoi
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste="La commande"
          verifier="Aucun écran ne liste encore les commandes : avant de la refaire, demandez au chef de vérifier."
        />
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
