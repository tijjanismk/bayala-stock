import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { ChampDate } from "@/components/formulaire/ChampDate";
import { SiteDuGeste } from "@/components/formulaire/ChoixSite";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import {
  BoutonsFiges,
  MessageRefus,
} from "@/components/formulaire/MessageEnvoi";
import { RefusDeLaSaisie } from "@/components/formulaire/RefusDeLaSaisie";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { pointsDesLignes } from "@/pages/commandes/lignes";
import { EtatDesSites } from "@/pages/EtatDesSites";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import {
  dateReelle,
  jourABamako,
  nomDuSite,
  quantitePourEnvoi,
  retenirEntree,
  useSitesEnEcriture,
} from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { useLignes } from "@/pages/useLignes";
import {
  articles,
  messageDeLecture,
  nomDeDestination,
  useDestinations,
  useTransfertsEnCours,
  type Destination,
  type TransfertDetail,
} from "@/transferts/donnees";
import type { Annonce, Retour } from "@/transferts/ListeTransferts";
import { nomAvecNature } from "@/lib/sites";

const FIL = [{ texte: "Accueil", chemin: "/" }];
const SANS_DESTINATION = "Choisissez la destination de l'envoi.";

type CorpsEnvoi = components["schemas"]["EnvoiSaisie"];

/**
 * Envoi d'un transfert (E-7, H11, H12) : site d'origine, destination, date
 * repliée, lignes au clavier, récapitulatif, un seul bouton. Clé
 * d'idempotence et saisie figée après une réponse non reçue : `useGeste`
 * (ADR 0007, T249). Le serveur juge le stock, la destination et les lignes.
 */
export function EnvoiTransfert() {
  const navigate = useNavigate();
  const requetes = useQueryClient();
  const sitesEcriture = useSitesEnEcriture();
  const lesDestinations = useDestinations();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site =
    sitesEcriture.data?.find((choix) => choix.id === siteChoisi) ??
    sitesEcriture.data?.[0];
  const [destination, setDestination] = useState<number>();
  const [sansDestination, setSansDestination] = useState(false);
  const aujourdhui = jourABamako();
  const [jour, setJour] = useState<string | null>(null);
  const saisie = useLignes(() => ({}));
  const enTransit = useTransfertsEnCours("envois", site?.id);
  const geste = useGeste((corps: CorpsEnvoi, cle: string) =>
    api.POST("/api/transferts", {
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );

  // Destinations : la route d'A-12 (ADR 0014), l'origine retirée (T283).
  const destinations = (lesDestinations.data ?? []).filter(
    (choix) => choix.id !== site?.id,
  );
  const versSite = destinations.find((choix) => choix.id === destination);

  /** « le magasin Sogoniko » : le site rendu par le serveur, dit comme ailleurs. */
  const versLe = (envoi: TransfertDetail) => {
    const vers = lesDestinations.data?.find(
      (choix) => choix.id === envoi.destination_id,
    );
    return vers
      ? `le ${nomDeDestination(vers)}`
      : `le site ${envoi.destination_nom}`;
  };

  const conclure = (issue: Issue<TransfertDetail>) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      const nombre = issue.enregistre.lignes.length;
      const annonce: Annonce = {
        titre: `Envoi ${issue.enregistre.numero} enregistré`,
        texte: `${articles(nombre)} en transit vers ${versLe(issue.enregistre)}.`,
      };
      // Les listes et le compte des envois se relisent (T286).
      void requetes.invalidateQueries({ queryKey: ["transferts"] });
      const etat: Retour = { annonce, site: issue.enregistre.origine_id };
      void navigate("/transferts/envois", { state: etat });
    } else saisie.montrerRefus(issue.refus, issue.envoyes);
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (!site || geste.figee) return;
    // Sans destination, rien ne part : le corps ne peut pas s'écrire (T283).
    if (!versSite) {
      setSansDestination(true);
      document.getElementById("destination-0")?.focus();
      return;
    }
    const corps: CorpsEnvoi = {
      site: site.id,
      site_destination: versSite.id,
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
      <Page titre="Envoyer un transfert" fil={FIL}>
        <EtatDesSites requete={sitesEcriture} />
      </Page>
    );
  }

  const nombre = saisie.lignes.length;
  return (
    <Page
      titre="Envoyer un transfert"
      fil={FIL}
      sousTitre={`Depuis le ${nomDuSite(site)}`}
    >
      <p>
        <Link
          to="/transferts/envois"
          className="inline-flex min-h-11 items-center text-bleu underline underline-offset-4"
        >
          Mes envois en transit
          {enTransit.data ? ` : ${enTransit.data.total}` : ""}
        </Link>
      </p>
      <form
        onSubmit={enregistrer}
        noValidate
        onKeyDown={retenirEntree}
        aria-label="Saisie de l'envoi"
        className="space-y-5"
      >
        <RefusDeLaSaisie
          points={[
            ...(sansDestination && !versSite
              ? [
                  {
                    cible: "destination-0",
                    texte: `Destination : ${SANS_DESTINATION}`,
                  },
                ]
              : []),
            ...pointsDesLignes(saisie),
          ]}
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste="L'envoi"
          masculin
          verifier="Vérifiez dans Mes envois en transit avant de le refaire."
        />
        <fieldset disabled={geste.figee} className="min-w-0 space-y-5">
          <Card className="@container">
            <h2 className="sr-only">Site, destination et date</h2>
            <div className="grid gap-4 @min-[40rem]:grid-cols-2 @min-[40rem]:items-start">
              <SiteDuGeste
                sites={sitesEcriture.data ?? []}
                site={site}
                libelle="Départ"
                onChange={(id) => {
                  setSiteChoisi(id);
                  if (id === destination) setDestination(undefined);
                }}
              />
              <ChampDate
                id="date-envoi"
                libelle="Date de l'envoi"
                jour={jour}
                aujourdhui={aujourdhui}
                onChange={setJour}
              />
            </div>
            <ChoixDestination
              sites={destinations}
              choisi={versSite?.id}
              charge={lesDestinations.isSuccess}
              panne={
                lesDestinations.isError
                  ? messageDeLecture(lesDestinations.error)
                  : undefined
              }
              erreur={
                sansDestination && !versSite ? SANS_DESTINATION : undefined
              }
              onChange={(id) => {
                setDestination(id);
                setSansDestination(false);
              }}
            />
          </Card>
          <LignesDeSaisie saisie={saisie} titre="Articles envoyés" />
        </fieldset>
        <BarreValidation
          resume={
            <>
              <strong>{articles(nombre)}</strong>
              {versSite ? ` vers le ${nomDeDestination(versSite)}` : ""}
            </>
          }
        >
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={async () => conclure(await geste.reessayer())}
              onAbandonner={() => {
                geste.abandonner();
                saisie.vider();
                setJour(null);
              }}
            />
          ) : (
            <Button type="submit" disabled={geste.envoi}>
              {geste.envoi ? "Enregistrement…" : "Enregistrer l'envoi"}
            </Button>
          )}
        </BarreValidation>
      </form>
    </Page>
  );
}

/**
 * Destination de l'envoi, en boutons radio (maquette) : les sites ouverts
 * aux envois (ADR 0014), l'origine exceptée. Aucun choix d'office : une destination
 * se choisit.
 */
function ChoixDestination({
  sites,
  choisi,
  charge,
  panne,
  erreur,
  onChange,
}: {
  sites: Destination[];
  choisi: number | undefined;
  charge: boolean;
  panne?: string;
  erreur?: string;
  onChange: (id: number) => void;
}) {
  return (
    <fieldset
      className="space-y-2"
      aria-describedby={erreur ? "destination-erreur" : undefined}
    >
      <legend className="mb-1.5 font-medium">Destination</legend>
      {panne && (
        <MessageRefus
          titre="Les destinations ne se chargent pas"
          detail={panne}
        />
      )}
      {charge && sites.length === 0 && (
        <MessageRefus
          titre="Aucune destination"
          detail="Aucun autre site n'est ouvert : il n'y a nulle part où envoyer. Si un site manque, prévenez le chef."
        />
      )}
      <div className="grid gap-2 sm:grid-cols-2">
        {sites.map((choix, rang) => (
          <label
            key={choix.id}
            className="flex min-h-11 cursor-pointer items-center gap-3 rounded-md border border-input px-3 py-2 has-checked:border-bleu has-checked:bg-bleu-pale"
          >
            <input
              id={`destination-${rang}`}
              type="radio"
              name="destination"
              value={choix.id}
              checked={choisi === choix.id}
              onChange={() => onChange(choix.id)}
              className="size-5 accent-bleu"
            />
            <span>{nomAvecNature(choix.nom, choix.nature)}</span>
          </label>
        ))}
      </div>
      {erreur && (
        <MessageDeChamp id="destination-erreur">{erreur}</MessageDeChamp>
      )}
    </fieldset>
  );
}
