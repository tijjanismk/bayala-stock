import { useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Champ, ValeurLue } from "@/components/formulaire/Champ";
import { ChampDate } from "@/components/formulaire/ChampDate";
import { usePeutAntidater } from "@/coque/moi";
import {
  BoutonsFiges,
  MessageEnvoi,
} from "@/components/formulaire/MessageEnvoi";
import { RefusDeLaSaisie } from "@/components/formulaire/RefusDeLaSaisie";
import { useFocusSurLeRefus } from "@/components/formulaire/useFocusSurLeRefus";
import {
  CaseQuantite,
  LigneTable,
  TableLignes,
  type Colonne,
} from "@/components/formulaire/TableLignes";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Page } from "@/coque/Page";
import { deSite } from "@/lib/sites";
import { LectureEnEchec } from "@/pages/commandes/LectureEnEchec";
import { LivraisonsEnEchec } from "@/pages/commandes/LivraisonsARetourner";
import {
  articles,
  negatifsDesGestes,
  nomDeLaCommande,
  type Commande,
} from "@/pages/commandes/commandes";
import {
  enGardantLeDetail,
  estVide,
  lignesEnvoyees,
  relireApresRefus,
  SANS_DETAIL,
  useCommandeALivrer,
  type DetailRefus,
} from "@/pages/commandes/livraison";
import {
  CAUSES_RETOUR,
  cheminRetours,
  dateDuRetour,
  posterRetour,
  useLivraisons,
  type CauseRetour,
  type CorpsRetour,
  type Livraison,
  type RetourSortie,
  siteDeLaLivraison,
} from "@/pages/commandes/retour";
import { avecUnite, jourABamako, retenirEntree } from "@/pages/saisie";
import { useGeste } from "@/pages/useGeste";
import { dateHeureLongue, quantiteLisible } from "@/stock/formats";

const COLONNES: Colonne[] = [
  { entete: "Livré", className: "w-40" },
  { entete: "Déjà rendu", className: "w-40" },
  { entete: "Rendu", className: "w-56" },
];

const idRendu = (article: number) => `rendu-${article}`;

/** « Retour enregistré : 2 articles rendus » : compté dans ce que la route rend. */
function annonceRetour(rendu: RetourSortie): string {
  const n = rendu.lignes.length;
  return `Retour enregistré : ${articles(n)} ${n > 1 ? "rendus" : "rendu"}.`;
}

/**
 * Écran « Retour sur une livraison » (E-5 ; H13, H42, T117) : quantités
 * rendues par ligne, cause, motif et date. Rien n'est proposé d'avance (un
 * retour est presque toujours partiel) ; une ligne vide ne part pas. Le
 * serveur juge tout : une quantité au-delà du livré est refusée par lui et
 * son message s'affiche sous la ligne ; un motif manquant, sous le motif.
 */
export function RetourLivraison() {
  const { commandeId, livraisonId } = useParams();
  const id = Number(commandeId);
  const idLivraison = Number(livraisonId);
  const valide =
    Number.isInteger(id) &&
    id > 0 &&
    Number.isInteger(idLivraison) &&
    idLivraison > 0;
  const commande = useCommandeALivrer(valide ? id : 0);
  const livraisons = useLivraisons(valide ? id : 0);
  const queryClient = useQueryClient();
  // Après un abandon, le formulaire repart vide (nouvelle clé de React).
  const [tour, setTour] = useState(0);
  const [abandon, setAbandon] = useState(false);
  const numeroLivraison = livraisons.data?.find(
    (l) => l.id === idLivraison,
  )?.numero;
  const titre = numeroLivraison
    ? `Retour sur la livraison ${numeroLivraison}`
    : "Retour d'un client";
  const fil = [
    { texte: "Accueil", chemin: "/" },
    { texte: "Retours", chemin: "/retours" },
    ...(valide
      ? [
          {
            texte: nomDeLaCommande(commande.data?.numero),
            chemin: cheminRetours(id),
          },
        ]
      : []),
  ];

  if (!valide || (commande.isError && !commande.data)) {
    return (
      <Page titre={titre} fil={fil}>
        <LectureEnEchec erreur={valide ? commande.error : null} />
      </Page>
    );
  }
  if (livraisons.isError && !livraisons.data) {
    return (
      <Page titre={titre} fil={fil}>
        <LivraisonsEnEchec erreur={livraisons.error} />
      </Page>
    );
  }
  if (!commande.data || !livraisons.data) {
    return (
      <Page titre={titre} fil={fil}>
        <Alert>
          <AlertDescription>Chargement de la livraison…</AlertDescription>
        </Alert>
      </Page>
    );
  }
  const lue = commande.data;
  const livraison = livraisons.data.find((l) => l.id === idLivraison);
  if (!livraison) {
    return (
      <Page titre={titre} fil={fil}>
        <Alert variant="refus">
          <AlertTitle>La livraison ne se charge pas</AlertTitle>
          <AlertDescription>
            Livraison inconnue sur cette commande.{" "}
            <Link
              to={cheminRetours(id)}
              className="text-bleu underline underline-offset-4"
            >
              Voir les livraisons de la commande
            </Link>
          </AlertDescription>
        </Alert>
      </Page>
    );
  }

  return (
    <Page titre={titre} fil={fil}>
      {abandon && (
        <MessageEnvoi
          refus={null}
          figee={false}
          abandonnee
          geste="Le retour"
          masculin
          verifier="Le déjà rendu ci-dessous est relu du serveur : vérifiez-le avant de refaire le retour."
        />
      )}
      <FormulaireRetour
        key={tour}
        commande={lue}
        livraison={livraison}
        relire={() => void livraisons.refetch()}
        onEnvoi={() => setAbandon(false)}
        onAbandon={() => {
          setAbandon(true);
          void queryClient.invalidateQueries({
            queryKey: ["commandes", id, "livraisons"],
          });
          setTour((avant) => avant + 1);
        }}
      />
    </Page>
  );
}

function FormulaireRetour({
  commande,
  livraison,
  relire,
  onEnvoi,
  onAbandon,
}: {
  commande: Commande;
  livraison: Livraison;
  relire: () => void;
  onEnvoi: () => void;
  onAbandon: () => void;
}) {
  const id = useId();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const aujourdhui = jourABamako();
  const [quantites, setQuantites] = useState<Record<number, string>>({});
  const [cause, setCause] = useState<CauseRetour>("client");
  const [motif, setMotif] = useState("");
  const [jourChoisi, setJourChoisi] = useState<string | null | undefined>(
    undefined,
  );
  const [envoyes, setEnvoyes] = useState<number[]>([]);
  const [detail, setDetail] = useState<DetailRefus>(SANS_DETAIL);

  const geste = useGeste(
    enGardantLeDetail(
      (corps: CorpsRetour, cle: string) =>
        posterRetour(livraison.id, corps, cle),
      (lu, statut) => {
        setDetail(lu);
        // Un autre poste a pu rendre entre-temps : le déjà rendu se relit.
        if (relireApresRefus(statut)) relire();
      },
    ),
  );

  const unites = new Map(
    commande.lignes.map((ligne) => [ligne.article_id, ligne.unite]),
  );
  const unite = (article: number) => unites.get(article) ?? "";
  const antidatagePermis = usePeutAntidater();
  const date = dateDuRetour({
    cause,
    jourChoisi,
    aujourdhui,
    livraison,
    antidatagePermis,
  });
  const aEnvoyer = lignesEnvoyees(
    livraison.lignes.map((ligne) => ({
      article: ligne.article_id,
      quantite: quantites[ligne.article_id] ?? "",
    })),
  );

  // Le refus du serveur, placé sous sa ligne : le rang compte les lignes envoyées.
  const erreurs = new Map<number, string>();
  for (const [rang, message] of geste.refus?.lignes ?? []) {
    const article =
      envoyes[rang - 1] ??
      detail.lignes.find((ligne) => ligne.rang === rang)?.article;
    if (article !== undefined && article !== null)
      erreurs.set(article, message);
  }
  const erreurMotif = geste.figee ? undefined : detail.champs.motif;

  const apresRetour = (rendu: RetourSortie) => {
    // L'écran part dès la réponse : la clé a déjà changé, un second appui
    // enregistrerait un second retour (comme T320).
    void queryClient.invalidateQueries({ queryKey: ["commandes"] });
    navigate(`/commandes/${commande.id}`, {
      state: {
        message: annonceRetour(rendu),
        // Un retour peut laisser un stock sous zéro : le serveur le dit (ADR 0027).
        // Le retour ne nomme pas son site : c'est celui de sa livraison (ADR 0016).
        negatifs: negatifsDesGestes(commande, [
          { ...rendu, site_nom: livraison.site_nom },
        ]),
      },
    });
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (geste.figee) return;
    onEnvoi();
    setEnvoyes(aEnvoyer.envoyes);
    const issue = await geste.envoyer(
      {
        site: livraison.site_id,
        cause,
        motif,
        date_reelle: date.envoyee,
        lignes: aEnvoyer.lignes,
      },
      aEnvoyer.envoyes,
    );
    if (issue && "enregistre" in issue) apresRetour(issue.enregistre);
  };

  const idMotif = `${id}-motif`;
  const points = [
    ...livraison.lignes.flatMap((ligne, rang) => {
      const erreur = erreurs.get(ligne.article_id);
      return erreur
        ? [
            {
              cible: idRendu(ligne.article_id),
              texte: `Ligne ${rang + 1}, ${ligne.article_nom} : ${erreur}`,
            },
          ]
        : [];
    }),
    ...(erreurMotif
      ? [{ cible: idMotif, texte: `Motif : ${erreurMotif}` }]
      : []),
  ];

  useFocusSurLeRefus(geste.refus, geste.figee, points);

  return (
    <form
      onSubmit={(evenement) => void enregistrer(evenement)}
      onKeyDown={retenirEntree}
      className="space-y-4"
      noValidate
    >
      <RefusDeLaSaisie
        points={points}
        refus={geste.refus}
        figee={geste.figee}
        abandonnee={geste.abandonnee}
        geste="Le retour"
        masculin
        verifier="Vérifiez le déjà rendu de la livraison avant de refaire le retour."
      />
      <fieldset disabled={geste.figee} className="min-w-0 space-y-4">
        <Card className="@container">
          <h2 className="sr-only">Cause, date et motif</h2>
          <div className="grid gap-3 @min-[40rem]:grid-cols-3 @min-[40rem]:items-start">
            <fieldset className="flex min-w-0 flex-col gap-1.5">
              <legend className="mb-1.5 font-semibold">Cause</legend>
              {CAUSES_RETOUR.map((choix) => (
                <label
                  key={choix.valeur}
                  className="flex min-h-11 cursor-pointer items-center gap-2"
                >
                  <input
                    type="radio"
                    name={`${id}-cause`}
                    value={choix.valeur}
                    className="size-5 accent-bleu"
                    checked={cause === choix.valeur}
                    onChange={() => setCause(choix.valeur)}
                  />
                  {choix.texte}
                </label>
              ))}
            </fieldset>
            <ValeurLue libelle="Livraison">
              <p>
                {livraison.numero}, {commande.client_nom}
              </p>
              <p className="text-muted-foreground">
                livrée le {dateHeureLongue(livraison.date_reelle)}
              </p>
              <p className="text-muted-foreground">
                la marchandise rentre dans le stock{" "}
                {deSite(siteDeLaLivraison(livraison, commande.magasin_id))}
              </p>
            </ValeurLue>
            <ChampDate
              id={`${id}-date`}
              libelle="Date du retour"
              jour={date.jour === aujourdhui ? null : date.jour}
              aujourdhui={aujourdhui}
              onChange={setJourChoisi}
            />
            <Champ
              id={idMotif}
              libelle="Motif"
              erreur={erreurMotif}
              aide="Obligatoire. Exemple : « Deux sacs humides, repris au client. »"
              className="@min-[40rem]:col-span-3"
            >
              {(attributs) => (
                <Textarea
                  {...attributs}
                  value={motif}
                  maxLength={500}
                  onChange={(evenement) => setMotif(evenement.target.value)}
                />
              )}
            </Champ>
          </div>
          {cause === "erreur_saisie" && (
            <p className="text-sm">
              La date proposée est celle de la livraison. Le reste à livrer de
              la commande se rouvre pour les quantités reprises.
            </p>
          )}
        </Card>
        <TableLignes
          titre="Articles rendus"
          idTitre="titre-lignes"
          colonnes={COLONNES}
          pied={<strong>{articles(aEnvoyer.envoyes.length)}</strong>}
        >
          {livraison.lignes.map((ligne, rang) => {
            const champ = idRendu(ligne.article_id);
            const erreur = erreurs.get(ligne.article_id);
            const uniteDeLigne = unite(ligne.article_id);
            return (
              <LigneTable
                key={ligne.article_id}
                numero={rang + 1}
                article={{ nom: ligne.article_nom, code: ligne.article_code }}
                colonnes={COLONNES}
                erreur={erreur}
                idErreur={`${champ}-erreur`}
                cases={[
                  <p key="livre" className="tabular-nums">
                    {avecUnite(quantiteLisible(ligne.livre), uniteDeLigne)}
                  </p>,
                  <p key="rendu" className="tabular-nums">
                    {quantiteLisible(ligne.retourne)}
                  </p>,
                  estVide(ligne.retournable) ? (
                    <p key="fermee" className="font-semibold">
                      Tout est déjà rendu.
                    </p>
                  ) : (
                    <CaseQuantite
                      key="saisie"
                      id={champ}
                      article={{ nom: ligne.article_nom, unite: uniteDeLigne }}
                      libelle={`Rendu : ${ligne.article_nom}, en ${uniteDeLigne}`}
                      valeur={quantites[ligne.article_id] ?? ""}
                      erreur={erreur}
                      idErreur={`${champ}-erreur`}
                      onChange={(valeur) =>
                        setQuantites((avant) => ({
                          ...avant,
                          [ligne.article_id]: valeur,
                        }))
                      }
                    />
                  ),
                ]}
              />
            );
          })}
        </TableLignes>
      </fieldset>
      <BarreValidation
        resume={
          <>
            <strong>{articles(aEnvoyer.envoyes.length)}</strong>{" "}
            {aEnvoyer.envoyes.length > 1 ? "rendus" : "rendu"} par{" "}
            {commande.client_nom}
          </>
        }
      >
        {geste.figee ? (
          <BoutonsFiges
            envoi={geste.envoi}
            onReessayer={() => {
              void geste.reessayer().then((issue) => {
                if (issue && "enregistre" in issue)
                  apresRetour(issue.enregistre);
              });
            }}
            onAbandonner={() => {
              geste.abandonner();
              onAbandon();
            }}
          />
        ) : (
          <Button type="submit" disabled={geste.envoi}>
            {geste.envoi ? "Enregistrement…" : "Enregistrer le retour"}
          </Button>
        )}
      </BarreValidation>
    </form>
  );
}
