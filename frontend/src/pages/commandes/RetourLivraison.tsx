import { useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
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
import { LectureEnEchec } from "@/pages/commandes/LectureEnEchec";
import { LivraisonsEnEchec } from "@/pages/commandes/LivraisonsARetourner";
import {
  articles,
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
import {
  avecUnite,
  jourABamako,
  jourEnMots,
  retenirEntree,
} from "@/pages/saisie";
import { useGeste } from "@/pages/useGeste";
import { dateHeureLongue, quantiteLisible } from "@/stock/formats";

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
    <Page
      titre={titre}
      fil={fil}
      sousTitre={`${lue.client_nom}. ${nomDeLaCommande(lue.numero)}, livrée le ${dateHeureLongue(livraison.date_reelle)}. Livrée depuis : ${siteDeLaLivraison(livraison, lue.magasin_id)}.`}
    >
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
  const date = dateDuRetour({ cause, jourChoisi, aujourdhui, livraison });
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
      state: { message: annonceRetour(rendu) },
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

  return (
    <form
      onSubmit={(evenement) => void enregistrer(evenement)}
      onKeyDown={retenirEntree}
      className="space-y-4"
      noValidate
    >
      <MessageEnvoi
        refus={geste.refus}
        figee={geste.figee}
        abandonnee={geste.abandonnee}
        geste="Le retour"
        masculin
        verifier="Vérifiez le déjà rendu de la livraison avant de refaire le retour."
      />
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Card aria-labelledby={`${id}-titre`}>
          <h2 id={`${id}-titre`} className="text-lg font-bold">
            Quantités rendues
          </h2>
          <fieldset className="space-y-1" disabled={geste.figee}>
            <legend className="font-semibold">Cause</legend>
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
          {cause === "erreur_saisie" && (
            <p className="text-sm">
              La date proposée est celle de la livraison. Le reste à livrer de
              la commande se rouvre pour les quantités reprises.
            </p>
          )}
          <DateDuGeste
            libelle="Date du retour"
            jour={date.jour === aujourdhui ? null : date.jour}
            aujourdhui={aujourdhui}
            onChange={setJourChoisi}
          />
          {/* Le champ qui prend le focus ne passe pas sous la barre du bas (T279). */}
          <ul
            aria-label="Articles livrés"
            className="[&_input]:scroll-mt-4 [&_input]:scroll-mb-48"
          >
            {livraison.lignes.map((ligne) => {
              const champ = `${id}-q-${ligne.article_id}`;
              const erreur = erreurs.get(ligne.article_id);
              const fermee = estVide(ligne.retournable);
              return (
                <li
                  key={ligne.article_id}
                  className="space-y-2 border-b border-input py-3 last:border-b-0"
                >
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                    <div className="min-w-0 flex-1 basis-40">
                      <p className="font-semibold">{ligne.article_nom}</p>
                      <p className="text-sm text-muted-foreground">
                        {ligne.article_code}
                      </p>
                    </div>
                    <dl className="flex gap-4 text-sm tabular-nums">
                      <div>
                        <dt className="text-muted-foreground">Livré</dt>
                        <dd>
                          {avecUnite(
                            quantiteLisible(ligne.livre),
                            unite(ligne.article_id),
                          )}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">Déjà rendu</dt>
                        <dd>{quantiteLisible(ligne.retourne)}</dd>
                      </div>
                    </dl>
                    {fermee ? (
                      <p className="text-sm font-semibold">
                        Tout est déjà rendu.
                      </p>
                    ) : (
                      <div className="flex items-center gap-2">
                        <Label htmlFor={champ} className="text-sm">
                          Rendu
                          <span className="sr-only">
                            {" "}
                            : {ligne.article_nom}, en {unite(ligne.article_id)}
                          </span>
                        </Label>
                        <Input
                          id={champ}
                          inputMode="decimal"
                          autoComplete="off"
                          className="w-28 text-right"
                          disabled={geste.figee}
                          value={quantites[ligne.article_id] ?? ""}
                          aria-invalid={!!erreur}
                          aria-describedby={
                            erreur ? `${champ}-erreur` : undefined
                          }
                          onChange={(evenement) =>
                            setQuantites((avant) => ({
                              ...avant,
                              [ligne.article_id]: evenement.target.value,
                            }))
                          }
                        />
                        <span className="text-sm">
                          {unite(ligne.article_id)}
                        </span>
                      </div>
                    )}
                  </div>
                  {erreur && (
                    <p
                      id={`${champ}-erreur`}
                      role="alert"
                      className="text-sm font-semibold text-refus"
                    >
                      {erreur}
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-motif`}>Motif</Label>
            <p
              id={`${id}-motif-aide`}
              className="text-sm text-muted-foreground"
            >
              Obligatoire. Exemple : « Deux sacs humides, repris au client. »
            </p>
            <Textarea
              id={`${id}-motif`}
              value={motif}
              maxLength={500}
              disabled={geste.figee}
              className="scroll-mb-48"
              aria-invalid={!!erreurMotif}
              aria-describedby={`${id}-motif-aide${erreurMotif ? ` ${id}-motif-erreur` : ""}`}
              onChange={(evenement) => setMotif(evenement.target.value)}
            />
            {erreurMotif && (
              <p
                id={`${id}-motif-erreur`}
                role="alert"
                className="text-sm font-semibold text-refus"
              >
                {erreurMotif}
              </p>
            )}
          </div>
        </Card>
        <Card aria-labelledby={`${id}-recap`} className="h-fit">
          <h2 id={`${id}-recap`} className="text-lg font-bold">
            Récapitulatif
          </h2>
          <dl className="space-y-1">
            <div>
              <dt className="text-sm text-muted-foreground">Client</dt>
              <dd>{commande.client_nom}</dd>
            </div>
            <div>
              <dt className="text-sm text-muted-foreground">
                Rentre dans le stock de
              </dt>
              <dd>{siteDeLaLivraison(livraison, commande.magasin_id)}</dd>
            </div>
            <div>
              <dt className="text-sm text-muted-foreground">Cause</dt>
              <dd>
                {cause === "client"
                  ? "Retour du client"
                  : "Reprise pour erreur de saisie"}
              </dd>
            </div>
            <div>
              <dt className="text-sm text-muted-foreground">Date</dt>
              <dd>{jourEnMots(date.jour)}</dd>
            </div>
          </dl>
          <ul className="space-y-1" aria-label="Quantités rendues">
            {livraison.lignes
              .filter((ligne) => aEnvoyer.envoyes.includes(ligne.article_id))
              .map((ligne) => (
                <li
                  key={ligne.article_id}
                  className="flex justify-between gap-2"
                >
                  <span>{ligne.article_nom}</span>
                  <span className="tabular-nums">
                    {avecUnite(
                      quantites[ligne.article_id] ?? "",
                      unite(ligne.article_id),
                    )}
                  </span>
                </li>
              ))}
          </ul>
          <p className="text-sm text-muted-foreground">
            Un retour enregistré ne se modifie plus.
          </p>
        </Card>
      </div>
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
