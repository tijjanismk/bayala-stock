import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useBlocker, useNavigate, useSearchParams } from "react-router";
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
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Page } from "@/coque/Page";
import { NouveauClientRapide } from "@/pages/clients/NouveauClientRapide";
import {
  negatifsDesGestes,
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
import { clientDeLAdresse, useClient } from "@/rapports/commun";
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
  // d'avance ; le serveur juge le droit. Il ne refuse plus faute de stock : il
  // dit le stock écrit quand il est négatif (ADR 0027).
  const livraisonPermise = peutLivrer(useDroits());
  const [livrer, setLivrer] = useState(false);
  // Le site de chaque ligne refusée, nommé d'après le refus (T772).
  const [sitesRefuses, setSitesRefuses] = useState<Map<number, string>>(
    new Map(),
  );
  // Ce que « Réessayer le même envoi » doit savoir du dernier envoi.
  const dernierEnvoi = useRef<{ sitesEnvoyes: Map<number, string>[] }>({
    sitesEnvoyes: [],
  });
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
  // E-42 : `?client=<id>` (venu de la fiche du client) choisit ce client à
  // l'arrivée, une fois, s'il n'y en a pas encore ; il se change comme un autre.
  // Un client illisible laisse le champ vide : le serveur juge à l'envoi.
  const [parametres] = useSearchParams();
  const clientDeLArrivee = useClient(
    clientDeLAdresse(parametres.get("client")),
  );
  const [arriveeFaite, setArriveeFaite] = useState(false);
  if (!arriveeFaite && clientDeLArrivee.data) {
    setArriveeFaite(true);
    if (!client) choisirClient(clientDeLArrivee.data);
  }
  const aEnregistre = useRef(false);
  const focusAvantSortie = useRef<HTMLElement | null>(null);
  const saisieEnCours =
    (client !== null && client.id !== clientDeLArrivee.data?.id) ||
    (magasin !== undefined && magasin.id !== magasins?.[0]?.id) ||
    jour !== null ||
    reference.trim() !== "" ||
    saisie.lignes.length > 0 ||
    (livrer && livraisonPermise);
  const sortie = useBlocker(
    ({ currentLocation, nextLocation }) =>
      !aEnregistre.current &&
      saisieEnCours &&
      currentLocation.pathname !== nextLocation.pathname,
  );
  useEffect(() => {
    if (!saisieEnCours) return;
    const avertir = (evenement: BeforeUnloadEvent) => {
      if (!aEnregistre.current) evenement.preventDefault();
    };
    window.addEventListener("beforeunload", avertir);
    return () => window.removeEventListener("beforeunload", avertir);
  }, [saisieEnCours]);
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
    /** Le nom du site envoyé pour chaque ligne, par son id, dans l'ordre d'envoi. */
    sitesEnvoyes: Map<number, string>[],
  ) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      aEnregistre.current = true;
      const fait = issue.enregistre.livraisons.length
        ? "enregistrée et livrée"
        : "enregistrée";
      navigate(`/commandes/${issue.enregistre.id}`, {
        state: {
          message: `${nomDeLaCommande(issue.enregistre.numero)} ${fait}.`,
          // Livrée dans le même geste : le stock écrit sous zéro suit (ADR 0027).
          negatifs: negatifsDesGestes(
            issue.enregistre,
            issue.enregistre.livraisons,
          ),
        },
      });
    } else {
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
    dernierEnvoi.current = { sitesEnvoyes };
    const issue = await geste.envoyer(corps, envoyes, geste.refus !== null);
    conclure(issue, sitesEnvoyes);
    return true;
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    await envoyer(livrer && livraisonPermise);
  };

  const lienListe = (
    <Button asChild variant="outline" className="self-start">
      <Link to="/commandes">Liste des commandes</Link>
    </Button>
  );
  if (!sites.data?.length) {
    return (
      <Page titre="Nouvelle commande" fil={FIL}>
        {lienListe}
        <EtatDesSites requete={sites} />
      </Page>
    );
  }
  if (!magasin) {
    return (
      <Page titre="Nouvelle commande" fil={FIL}>
        {lienListe}
        <Alert variant="attention">
          <AlertTitle>Aucun magasin où saisir</AlertTitle>
          <AlertDescription>
            Vous n'êtes autorisé à écrire dans aucun magasin. Demandez au chef
            de vous en attribuer un.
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
      {lienListe}
      <Dialog
        open={sortie.state === "blocked"}
        onOpenChange={(ouvert) => {
          if (!ouvert && sortie.state === "blocked") sortie.reset();
        }}
      >
        <DialogContent
          onOpenAutoFocus={() => {
            const actif = document.activeElement;
            focusAvantSortie.current =
              actif instanceof HTMLElement ? actif : null;
          }}
          onCloseAutoFocus={(evenement) => {
            evenement.preventDefault();
            focusAvantSortie.current?.focus();
          }}
        >
          <DialogHeader>
            <DialogTitle>Quitter la saisie ?</DialogTitle>
            <DialogDescription>
              En quittant cet écran, vous perdrez la saisie en cours.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={sortie.reset}>
              Continuer la saisie
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={sortie.proceed}
            >
              Quitter la saisie
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <form
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de la commande"
        className="space-y-4"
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
            verifier="Vérifiez dans la liste des commandes avant de la refaire."
          />
        )}
        <fieldset disabled={geste.figee} className="min-w-0 space-y-4">
          <Card className="@container">
            <h2 className="sr-only">Client, magasin et date</h2>
            <div className="grid gap-3 @min-[40rem]:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)] @min-[40rem]:items-start">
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
