import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { ChoixSite } from "@/components/formulaire/ChoixSite";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { EtatDesSites } from "@/pages/EtatDesSites";
import { nomDuSite, useSitesEnEcriture } from "@/pages/saisie";
import { dateHeureCourte } from "@/stock/formats";
import {
  articles,
  messageDeLecture,
  useTransfertsEnCours,
  type Sens,
} from "@/transferts/donnees";
import { TITRE_DE_BLOC } from "@/components/LienDeLigne";

const FIL = [{ texte: "Accueil", chemin: "/" }];

/** Message laissé par l'écran qui vient d'enregistrer (envoi, réception, retour). */
export type Annonce = { titre: string; texte: string };

/**
 * Ce que l'écran qui vient d'enregistrer passe à la liste : l'annonce et le
 * site du geste, pour que la liste s'ouvre sur lui (T300).
 */
export type Retour = { annonce: Annonce; site: number };

const TEXTES = {
  envois: {
    titre: "Mes envois en transit",
    compte: "Partis du",
    lien: "/retour",
    vide: "Aucun envoi de ce site n'attend sa réception.",
  },
  arrivees: {
    titre: "Recevoir un transfert",
    compte: "Arrivées attendues au",
    lien: "/reception",
    vide: "Aucun envoi n'est en route vers ce site.",
  },
} as const;

/**
 * Envois d'un site encore en transit (E-7) : ceux qu'il a faits (« Mes envois
 * en transit », d'où l'on reprend un envoi par un retour à l'expéditeur) ou
 * ceux qu'il attend (« Recevoir un transfert »). Le site est l'un de ceux où
 * l'on écrit : c'est lui qui recevra ou reprendra.
 */
export function ListeTransferts({ sens }: { sens: Sens }) {
  const textes = TEXTES[sens];
  const sites = useSitesEnEcriture();
  const lieu = useLocation();
  const navigate = useNavigate();
  const [retour] = useState(() => lieu.state as Retour | null);
  const [siteChoisi, setSiteChoisi] = useState(retour?.site);
  const [annonce, setAnnonce] = useState(retour?.annonce);
  const site =
    sites.data?.find((choix) => choix.id === siteChoisi) ?? sites.data?.[0];
  const transferts = useTransfertsEnCours(sens, site?.id);

  // L'annonce est lue une fois : effacée de l'historique, elle ne revient ni
  // au rechargement ni au retour arrière (T300).
  useEffect(() => {
    if (lieu.state)
      void navigate(lieu.pathname, { replace: true, state: null });
  }, [lieu.state, lieu.pathname, navigate]);
  const fil =
    sens === "envois"
      ? [...FIL, { texte: "Envoyer un transfert", chemin: "/transferts/envoi" }]
      : FIL;

  if (!site) {
    return (
      <Page titre={textes.titre} fil={fil}>
        <EtatDesSites requete={sites} />
      </Page>
    );
  }

  const elements = transferts.data?.elements ?? [];
  const total = transferts.data?.total;
  return (
    <Page
      titre={textes.titre}
      fil={fil}
      sousTitre={
        total === undefined
          ? `${textes.compte} ${nomDuSite(site)}`
          : `${textes.compte} ${nomDuSite(site)} et pas encore reçus : ${total}`
      }
    >
      {annonce && (
        <Alert variant="succes">
          <AlertTitle>{annonce.titre}</AlertTitle>
          <AlertDescription>{annonce.texte}</AlertDescription>
        </Alert>
      )}
      <ChoixSite
        sites={sites.data ?? []}
        site={site}
        onChange={(id) => {
          setSiteChoisi(id);
          setAnnonce(undefined);
        }}
      />
      {transferts.isPending ? (
        <p role="status">Chargement des envois…</p>
      ) : transferts.isError ? (
        <Alert variant="refus">
          <AlertTitle>La liste ne se charge pas</AlertTitle>
          <AlertDescription>
            {messageDeLecture(transferts.error)}
          </AlertDescription>
        </Alert>
      ) : elements.length === 0 ? (
        <p>{textes.vide}</p>
      ) : (
        <Card className="gap-0 p-0">
          <ul aria-label={textes.titre}>
            {elements.map((transfert) => (
              <li
                key={transfert.id}
                className="border-b border-input last:border-b-0"
              >
                <Link
                  to={`/transferts/${transfert.id}${textes.lien}`}
                  className="group flex min-h-11 flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 py-3 hover:bg-bleu-pale focus-visible:bg-bleu-pale"
                >
                  <span className="min-w-0">
                    <span className={`block ${TITRE_DE_BLOC}`}>
                      {sens === "envois"
                        ? `Vers ${transfert.destination_nom}`
                        : `Depuis ${transfert.origine_nom}`}
                    </span>
                    <span className="block text-sm text-muted-foreground">
                      Envoi {transfert.numero}, envoyé le{" "}
                      {dateHeureCourte(transfert.date_reelle)} par{" "}
                      {transfert.auteur}, {articles(transfert.articles)}
                    </span>
                  </span>
                  <span className="rounded-full border border-attention bg-attention-fond px-2 py-0.5 text-sm font-semibold text-attention">
                    En transit
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {total !== undefined && total > elements.length && (
        <p className="text-sm text-muted-foreground">
          Les {elements.length} envois les plus récents sur {total}.
        </p>
      )}
      {sens === "arrivees" ? (
        <p>
          Les envois partis de ce site sont dans{" "}
          <Link
            to="/transferts/envois"
            className="text-bleu underline underline-offset-4"
          >
            Mes envois en transit
          </Link>
          .
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">
          Un envoi enregistré ne s'annule pas. S'il est faux ou refusé à
          l'arrivée, ce site le reprend : choisissez-le pour un retour à
          l'expéditeur.
        </p>
      )}
    </Page>
  );
}
