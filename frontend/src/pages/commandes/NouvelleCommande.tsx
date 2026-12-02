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
} from "@/pages/commandes/commandes";
import { ChampReference, ID_REFERENCE } from "@/pages/commandes/ChampReference";
import {
  compteDesLignes,
  pointsDesLignes,
  type SiteDeLaLigne,
} from "@/pages/commandes/lignes";
import { LignesParSite } from "@/pages/commandes/LignesParSite";
import { peutLivrer, useDroits } from "@/pages/commandes/livraison";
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
type CommandeCreee = components["schemas"]["CommandeCreee"];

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
  // Chaque ligne a sa clé : un article pris sur deux sites fait deux lignes
  // (ADR 0022, T760).
  const compteur = useRef(0);
  const nouvelleCle = () => (compteur.current += 1);
  const saisie = useLignes<SiteDeLaLigne>(
    () => ({ cle: nouvelleCle(), site: null, nomDuSite: null }),
    [],
    (ligne) => ligne.cle,
  );
  // « Livrer maintenant » (A-16, T765) : à qui a le droit de livrer, décochée
  // d'avance ; le serveur juge le droit et le stock.
  const livraisonPermise = peutLivrer(useDroits());
  const [livrer, setLivrer] = useState(false);
  // Refus de stock d'une commande à livrer : « Enregistrer sans livrer » la
  // renvoie décochée (T662, T763, T771).
  const [sansLivrerPossible, setSansLivrerPossible] = useState(false);
  // Le site de chaque ligne refusée, nommé d'après le refus (T772).
  const [sitesRefuses, setSitesRefuses] = useState<Map<number, string>>(
    new Map(),
  );
  const formulaire = useRef<HTMLFormElement>(null);
  // Ce que « Réessayer le même envoi » doit savoir du dernier envoi.
  const dernierEnvoi = useRef<{
    livree: boolean;
    sitesEnvoyes: Map<number, string>[];
  }>({ livree: false, sitesEnvoyes: [] });
  const geste = useGeste((corps: CorpsCommande, cle: string) =>
    api.POST("/api/commandes", {
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );
  // L'offre « Enregistrer sans livrer » disparaît avec son bouton : une fois
  // l'envoi fini et l'écran redessiné, si le focus est perdu, il va au bouton
  // principal de la barre, le dernier (T775).
  const rendreFocus = useRef(false);
  useEffect(() => {
    if (!rendreFocus.current || geste.envoi) return;
    rendreFocus.current = false;
    // Tombé sur la page, ou resté dans un champ que la saisie figée désactive.
    const actif = document.activeElement;
    if (actif && actif !== document.body && !actif.matches(":disabled")) {
      return;
    }
    const boutons = formulaire.current?.querySelectorAll<HTMLElement>(
      "[data-barre-validation] button:enabled",
    );
    boutons?.[boutons.length - 1]?.focus();
  }, [geste.envoi, geste.figee]);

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

  const conclure = (
    issue: Issue<CommandeCreee>,
    livree: boolean,
    /** Le nom du site envoyé pour chaque ligne, par son id, dans l'ordre d'envoi. */
    sitesEnvoyes: Map<number, string>[],
  ) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      const fait = issue.enregistre.livraisons.length
        ? "enregistrée et livrée"
        : "enregistrée";
      navigate(`/commandes/${issue.enregistre.id}`, {
        state: {
          message: `${nomDeLaCommande(issue.enregistre.numero)} ${fait}.`,
        },
      });
    } else {
      setSansLivrerPossible(livree && (issue.refus.manques?.size ?? 0) > 0);
      const noms = new Map<number, string>();
      issue.refus.sites?.forEach((site, rang) => {
        const nom = sitesEnvoyes[rang - 1]?.get(site);
        const cle = issue.envoyes[rang - 1];
        if (nom && cle !== undefined) noms.set(cle, nom);
      });
      setSitesRefuses(noms);
      saisie.montrerRefus(issue.refus, issue.envoyes);
      // Le refus de la référence se dit sous son champ : le focus y va.
      if (refusDeLaReference(issue.refus)) {
        document.getElementById(ID_REFERENCE)?.focus();
      }
    }
  };

  /**
   * Envoie la commande. Sans client, rien ne part et le champ le dit (T278,
   * T771). Après un refus, le renvoi part sous une clé neuve : le refus n'a
   * rien écrit (T763) ; « Réessayer » après une coupure garde la sienne.
   */
  const envoyer = async (avecLivraison: boolean) => {
    if (!magasin || geste.figee) return false;
    if (!client) {
      setSansClient(true);
      champClient.current?.focus();
      return false;
    }
    setSansLivrerPossible(false);
    const corps: CorpsCommande = {
      client: client.id,
      magasin: magasin.id,
      date_reelle: dateReelle(jour),
      reference: referencePourEnvoi(reference),
      livrer_maintenant: avecLivraison,
      lignes: saisie.lignes.map((ligne) => ({
        article: ligne.article.id,
        quantite: quantitePourEnvoi(ligne.quantite),
        // Sans site lu, le serveur prend le magasin de la commande (T640), ou
        // l'entrepôt d'un magasin qui ne vend pas son stock (ADR 0023).
        ...(ligne.site === null ? {} : { site: ligne.site }),
      })),
    };
    const envoyes = saisie.lignes.map((ligne) => ligne.cle);
    // Le nom du site de chaque ligne envoyée ; sans site, le serveur prend le
    // magasin (T640).
    const sitesEnvoyes = saisie.lignes.map(
      (ligne) =>
        new Map([
          [magasin.id, `Magasin ${magasin.nom}`],
          ...(ligne.site === null || !ligne.nomDuSite
            ? []
            : [[ligne.site, ligne.nomDuSite] as [number, string]]),
        ]),
    );
    dernierEnvoi.current = { livree: avecLivraison, sitesEnvoyes };
    const issue = await geste.envoyer(corps, envoyes, geste.refus !== null);
    conclure(issue, avecLivraison, sitesEnvoyes);
    return true;
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    await envoyer(livrer && livraisonPermise);
  };

  /** Après un refus de stock de la commande à livrer : la garder, sans livraison. */
  const enregistrerSansLivrer = async () => {
    if (!client) {
      await envoyer(false);
      return;
    }
    setLivrer(false);
    rendreFocus.current = true;
    await envoyer(false);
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
    ...pointsDesLignes(
      saisie,
      (ligne) => sitesRefuses.get(ligne.cle) ?? ligne.nomDuSite,
    ),
  ];
  const jourAffiche = jour ?? aujourdhui;
  return (
    <Page titre="Nouvelle commande" fil={FIL}>
      <form
        ref={formulaire}
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de la commande"
        className="space-y-5"
      >
        {points.length > 0 && !geste.figee ? (
          <>
            <BandeauPoints points={points}>
              {sansLivrerPossible && (
                // Dans l'alerte, pour s'annoncer avec le refus (T775).
                <div className="mt-3 flex flex-col items-start gap-2 border-t border-refus pt-3 text-foreground">
                  <p>
                    Rien n'est enregistré, ni la commande ni la livraison.
                    Corrigez les lignes, ou gardez la commande sans la livrer :
                    la case « Livrer maintenant » sera décochée.
                  </p>
                  <Button
                    type="button"
                    variant="outline"
                    disabled={geste.envoi}
                    onClick={enregistrerSansLivrer}
                  >
                    Enregistrer sans livrer
                  </Button>
                </div>
              )}
            </BandeauPoints>
          </>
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
                      onChange={(evenement) => {
                        setMagasinChoisi(Number(evenement.target.value));
                        // Les sites de l'autre magasin ne servent pas celui-ci :
                        // chaque ligne reçoit de nouveau un site proposé (T766).
                        for (const ligne of saisie.lignes) {
                          saisie.changer(ligne.cle, {
                            site: null,
                            nomDuSite: null,
                          });
                        }
                      }}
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
          <LignesParSite
            saisie={saisie}
            magasin={magasin}
            nouvelleCle={nouvelleCle}
          />
          {livraisonPermise && (
            <div>
              <label className="flex min-h-11 w-fit items-center gap-3 font-semibold">
                <input
                  type="checkbox"
                  checked={livrer}
                  onChange={(evenement) => setLivrer(evenement.target.checked)}
                  aria-describedby="aide-livrer-maintenant"
                  className="size-6 accent-primary"
                />
                Livrer maintenant
              </label>
              <p
                id="aide-livrer-maintenant"
                className="text-sm text-muted-foreground"
              >
                Cochée, la commande est aussi livrée, depuis le site de chaque
                ligne. Décochée, elle est seulement enregistrée.
              </p>
            </div>
          )}
        </fieldset>
        <BarreValidation
          resume={
            <>
              <strong>{compteDesLignes(saisie.lignes)}</strong>
              {client ? ` pour ${client.nom}` : ""}
            </>
          }
        >
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={async () =>
                conclure(
                  await geste.reessayer(),
                  dernierEnvoi.current.livree,
                  dernierEnvoi.current.sitesEnvoyes,
                )
              }
              onAbandonner={() => {
                // Le client et la date restent : seules les lignes, peut-être
                // déjà enregistrées, sont à refaire après vérification (T297).
                geste.abandonner();
                saisie.vider();
              }}
            />
          ) : (
            <Button type="submit" disabled={geste.envoi}>
              {geste.envoi
                ? "Enregistrement…"
                : livrer && livraisonPermise
                  ? "Enregistrer et livrer la commande"
                  : "Enregistrer la commande"}
            </Button>
          )}
        </BarreValidation>
      </form>
    </Page>
  );
}
