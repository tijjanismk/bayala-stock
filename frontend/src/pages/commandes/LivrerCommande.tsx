import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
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
import { Page } from "@/coque/Page";
import {
  AnnulerNonLivre,
  type Proposee,
} from "@/pages/commandes/AnnulerNonLivre";
import { LectureEnEchec } from "@/pages/commandes/LectureEnEchec";
import {
  articles,
  nomDeLaCommande,
  nomDuSite,
  useEmplacements,
  type Commande,
} from "@/pages/commandes/commandes";
import {
  aUnReste,
  cleDuChamp,
  enGardantLeDetail,
  envoisParSite,
  manquesAProposer,
  peutAnnuler,
  posterAnnulation,
  posterLivraisonSites,
  relireApresRefus,
  SANS_DETAIL,
  useCommandeALivrer,
  useDroits,
  type AnnulationSortie,
  type CorpsAnnulation,
  type CorpsLivraisonSites,
  type DetailRefus,
  type LivraisonsSortie,
} from "@/pages/commandes/livraison";
import {
  avecUnite,
  dateReelle,
  jourABamako,
  jourEnMots,
  retenirEntree,
} from "@/pages/saisie";
import { useGeste } from "@/pages/useGeste";
import { dateHeureLongue, quantiteLisible } from "@/stock/formats";
import { nomAvecNature } from "@/lib/sites";

/**
 * « 3 articles livrés », « 1 article livré, depuis 2 sites » : compté dans ce
 * que la route rend, une livraison par site touché (A-13).
 */
function annonceLivraison(rendu: LivraisonsSortie): string {
  const n = new Set(
    rendu.livraisons.flatMap((livraison) =>
      livraison.lignes.map((ligne) => ligne.article_id),
    ),
  ).size;
  const sites = rendu.livraisons.length;
  return `Livraison enregistrée : ${articles(n)} ${n > 1 ? "livrés" : "livré"}${sites > 1 ? `, depuis ${sites} sites` : ""}.`;
}

/** Un site où livrer un article, et son stock présent lu du serveur. */
type SiteDeLaLigne = { id: number; nom: string; stock: string | null };

/** « 2 articles ne seront pas livrés » : compté dans ce que la route rend. */
function annonceAnnulation(rendu: AnnulationSortie): string {
  const n = rendu.lignes.length;
  return `Annulation enregistrée : ${articles(n)} ne ${n > 1 ? "seront pas livrés" : "sera pas livré"}.`;
}

/**
 * Écran « Livrer la commande » (E-4 ; H5, H59, T104 ; E-12, ADR 0015) : chaque
 * ligne a un champ par site, le magasin puis ses dépôts, avec le stock présent
 * lu du serveur. Tout le reste à livrer est proposé depuis le magasin (T380) ;
 * on le répartit entre les sites au clavier. Une quantité changée livre en
 * partie, un champ vidé ne part pas. Quand le serveur refuse faute de stock,
 * son message (disponible, manque) s'affiche sous le site en cause ; au chef
 * seul, l'écran propose d'annuler le non-livré, jamais d'office.
 */
export function LivrerCommande() {
  const { commandeId } = useParams();
  const id = Number(commandeId);
  const valide = Number.isInteger(id) && id > 0;
  const commande = useCommandeALivrer(id);
  const queryClient = useQueryClient();
  // Après une annulation ou un abandon, le formulaire repart du reste relu
  // (nouvelle clé de React) ; pendant la relecture, rien ne part (T320).
  const [tour, setTour] = useState(0);
  const [annonce, setAnnonce] = useState<string | null>(null);
  const [abandon, setAbandon] = useState(false);
  const [relecture, setRelecture] = useState(false);
  const succes = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Le bouton qui ouvrait la fenêtre a disparu avec l'ancien formulaire :
    // le focus va au message de succès (relecture d'E-4, point 5).
    if (annonce) succes.current?.focus();
  }, [annonce, tour]);
  const repartir = async () => {
    setRelecture(true);
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["commandes"] }),
      queryClient.invalidateQueries({ queryKey: ["emplacements"] }),
    ]);
    setTour((avant) => avant + 1);
    setRelecture(false);
  };
  const numero = commande.data?.numero;
  const titre = numero ? `Livrer la commande ${numero}` : "Livrer une commande";
  const fil = [
    { texte: "Accueil", chemin: "/" },
    { texte: "Livrer", chemin: "/livrer" },
    ...(valide
      ? [{ texte: nomDeLaCommande(numero), chemin: `/commandes/${id}` }]
      : []),
  ];

  if (!valide || (commande.isError && !commande.data)) {
    return (
      <Page titre={titre} fil={fil}>
        <LectureEnEchec erreur={commande.error} />
      </Page>
    );
  }
  if (!commande.data) {
    return (
      <Page titre={titre} fil={fil}>
        <Alert>
          <AlertDescription>Chargement de la commande…</AlertDescription>
        </Alert>
      </Page>
    );
  }

  const lue = commande.data;
  return (
    <Page
      titre={titre}
      fil={fil}
      sousTitre={`${lue.client_nom}. Commande du ${dateHeureLongue(lue.date_reelle)}, ${nomAvecNature(lue.magasin_nom, "magasin", false)}.`}
    >
      {annonce && (
        <div ref={succes} tabIndex={-1} className="outline-none">
          <Alert variant="succes">
            <AlertTitle>{annonce}</AlertTitle>
            <AlertDescription>
              {lue.soldee_le
                ? "La commande est soldée : plus rien n'est à livrer."
                : "Le reste à livrer ci-dessous est relu du serveur."}
            </AlertDescription>
          </Alert>
        </div>
      )}
      {abandon && (
        <MessageEnvoi
          refus={null}
          figee={false}
          abandonnee
          geste="La livraison"
          verifier="Le reste à livrer ci-dessous est relu du serveur : vérifiez-le avant de livrer à nouveau."
        />
      )}
      <FormulaireLivraison
        key={tour}
        commande={lue}
        bloque={relecture}
        relire={() => {
          // Le stock par site a pu bouger lui aussi : il se relit (E-12).
          void commande.refetch();
          void queryClient.invalidateQueries({ queryKey: ["emplacements"] });
        }}
        onEnvoi={() => setAbandon(false)}
        onAbandon={() => {
          setAbandon(true);
          void repartir();
        }}
        onAnnulee={async (rendu) => {
          setAnnonce(annonceAnnulation(rendu));
          setAbandon(false);
          await repartir();
        }}
      />
    </Page>
  );
}

function FormulaireLivraison({
  commande,
  bloque,
  relire,
  onEnvoi,
  onAbandon,
  onAnnulee,
}: {
  commande: Commande;
  /** La commande se relit après une annulation : rien ne part avant (T320). */
  bloque: boolean;
  relire: () => void;
  onEnvoi: () => void;
  /** Saisie abandonnée : l'écran relit la commande et repart de son reste (T320). */
  onAbandon: () => void;
  onAnnulee: (rendu: AnnulationSortie) => Promise<void>;
}) {
  const id = useId();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const chef = peutAnnuler(useDroits());
  const aujourdhui = jourABamako();
  const lignes = commande.lignes.filter(aUnReste);

  // Le reste est proposé depuis le magasin, les dépôts vides : l'écran ne
  // répartit rien de lui-même (T380).
  const [quantites, setQuantites] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      lignes.map((ligne) => [
        cleDuChamp(ligne.article_id, commande.magasin_id),
        quantiteLisible(ligne.reste),
      ]),
    ),
  );
  const emplacements = useEmplacements(
    commande.magasin_id,
    lignes.map((ligne) => ligne.article_id),
  );
  // Sans le stock par site (lecture en échec ou en cours), seul le magasin.
  const sitesDe = (article: number): SiteDeLaLigne[] => {
    const lus = emplacements.data?.filter(
      (site) => site.article_id === article,
    );
    return lus?.length
      ? lus.map((site) => ({
          id: site.site_id,
          nom: nomDuSite(site),
          stock: site.quantite,
        }))
      : [
          {
            id: commande.magasin_id,
            nom: nomAvecNature(commande.magasin_nom, "magasin"),
            stock: null,
          },
        ];
  };
  const ordreDesSites = [
    ...new Set([
      commande.magasin_id,
      ...(emplacements.data ?? []).map((site) => site.site_id),
    ]),
  ];
  const [jour, setJour] = useState<string | null>(null);
  const [envoyes, setEnvoyes] = useState<{ site: number; article: number }[]>(
    [],
  );
  const [detail, setDetail] = useState<DetailRefus>(SANS_DETAIL);
  const [detailAnnulation, setDetailAnnulation] =
    useState<DetailRefus>(SANS_DETAIL);
  const [annulation, setAnnulation] = useState<{
    ouverte: boolean;
    tour: number;
    proposees: Record<number, Proposee> | null;
    /** La fenêtre repart vide après un abandon, avec son message. */
    abandon: boolean;
  }>({ ouverte: false, tour: 0, proposees: null, abandon: false });

  const boutonAnnuler = useRef<HTMLButtonElement>(null);
  const geste = useGeste(
    enGardantLeDetail(
      (corps: CorpsLivraisonSites, cle: string) =>
        posterLivraisonSites(commande.id, corps, cle),
      (lu, statut) => {
        setDetail(lu);
        if (relireApresRefus(statut)) relire();
      },
    ),
  );
  const gesteAnnulation = useGeste(
    enGardantLeDetail(
      (corps: CorpsAnnulation, cle: string) =>
        posterAnnulation(commande.id, corps, cle),
      (lu, statut) => {
        setDetailAnnulation(lu);
        if (relireApresRefus(statut)) relire(); // T317, relecture d'E-4, point 4
      },
    ),
  );

  const saisie = lignes.flatMap((ligne) =>
    sitesDe(ligne.article_id).map((site) => ({
      site: site.id,
      article: ligne.article_id,
      quantite: quantites[cleDuChamp(ligne.article_id, site.id)] ?? "",
    })),
  );
  const aEnvoyer = envoisParSite(saisie, ordreDesSites);
  const articlesEnvoyes = new Set(
    aEnvoyer.envoyes.map((envoye) => envoye.article),
  ).size;
  const nomsDesSites = new Map(
    lignes.flatMap((ligne) =>
      sitesDe(ligne.article_id).map((site) => [site.id, site.nom] as const),
    ),
  );

  // Le refus du serveur, placé sous son site : le site et l'article qu'il
  // nomme, sinon le rang, qui compte les lignes envoyées dans l'ordre des
  // envois (A-13).
  const erreurs = new Map<string, string>();
  for (const [rang, message] of geste.refus?.lignes ?? []) {
    const lue = detail.lignes.find((ligne) => ligne.rang === rang);
    const envoye =
      lue && lue.article !== null && lue.site !== null
        ? { article: lue.article, site: lue.site }
        : (envoyes[rang - 1] ?? {
            article: lue?.article ?? null,
            site: lue?.site ?? commande.magasin_id,
          });
    if (envoye.article !== null)
      erreurs.set(cleDuChamp(envoye.article, envoye.site), message);
  }
  const manque = detail.lignes.some((ligne) => ligne.manque !== null);
  // Un refus qui vise un champ qui n'est plus affiché (ligne livrée ailleurs
  // entre-temps) se lit sous le message général (relecture d'E-4, point 5).
  const affiches = new Set(saisie.map((l) => cleDuChamp(l.article, l.site)));
  const orphelins = [...erreurs]
    .filter(([cle]) => !affiches.has(cle))
    .map(([, message]) => message);

  // L'écran part dès la réponse, sans attendre la relecture : la clé a déjà
  // changé, un second appui livrerait deux fois (T320, relecture d'E-4, point 1).
  const apresLivraison = (rendu: LivraisonsSortie) => {
    void queryClient.invalidateQueries({ queryKey: ["commandes"] });
    navigate(`/commandes/${commande.id}`, {
      state: { message: annonceLivraison(rendu) },
    });
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (geste.figee || gesteAnnulation.figee || bloque) return;
    onEnvoi();
    setEnvoyes(aEnvoyer.envoyes);
    const issue = await geste.envoyer(
      { date_reelle: dateReelle(jour), envois: aEnvoyer.envois },
      aEnvoyer.envoyes.map((envoye) => envoye.article),
    );
    if (!issue) return;
    if ("enregistre" in issue) apresLivraison(issue.enregistre);
  };

  const ouvrirAnnulation = () => {
    const proposables = detail.annulationPossible
      ? manquesAProposer(detail.lignes)
      : [];
    // Aucun article refusé sur un seul site : la fenêtre s'ouvre comme sans
    // refus, toutes les lignes, rien de prérempli (T381).
    const proposees = proposables.length
      ? Object.fromEntries(
          proposables.map((ligne) => [
            ligne.article,
            {
              manque: quantiteLisible(ligne.manque!),
              disponible: ligne.disponible,
            },
          ]),
        )
      : null;
    setAnnulation((avant) => ({
      ouverte: true,
      // Une annulation figée garde sa saisie : même tour, même fenêtre.
      tour: gesteAnnulation.figee ? avant.tour : avant.tour + 1,
      proposees: gesteAnnulation.figee ? avant.proposees : proposees,
      abandon: false,
    }));
  };

  if (lignes.length === 0) {
    return (
      <Card>
        <p className="font-semibold">Plus rien n'est à livrer.</p>
        <p>
          <Link
            to={`/commandes/${commande.id}`}
            className="inline-block py-2 text-bleu underline underline-offset-4"
          >
            Voir la fiche de la commande
          </Link>
        </p>
      </Card>
    );
  }

  return (
    <>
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
          geste="La livraison"
          verifier="Vérifiez le reste à livrer sur la fiche de la commande avant de la refaire."
        />
        {orphelins.length > 0 && !geste.figee && (
          <ul className="space-y-1 font-semibold text-refus">
            {orphelins.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        )}
        {manque && !geste.figee && (
          <p className="font-semibold">
            {chef && detail.annulationPossible
              ? "Rien n'a été livré ni annulé. Corrigez les quantités pour livrer le disponible, ou annulez le non-livré de ces articles."
              : "Rien n'a été livré. Livrez ce qui est disponible : corrigez les quantités, puis enregistrez. Le reste non livré demeure dans la commande ; seul le chef peut l'annuler."}
          </p>
        )}
        {gesteAnnulation.figee && (
          <Alert variant="attention">
            <AlertTitle>Une annulation attend la réponse du serveur</AlertTitle>
            <AlertDescription>
              Rouvrez « Annuler le non-livré » pour réessayer le même envoi ou
              l'abandonner avant de livrer.
            </AlertDescription>
          </Alert>
        )}
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <Card aria-labelledby={`${id}-titre`}>
            <h2 id={`${id}-titre`} className="text-lg font-bold">
              Quantités remises au client
            </h2>
            <p className="text-muted-foreground">
              Tout le reste à livrer est proposé depuis le magasin. Répartissez
              une quantité entre le magasin et ses dépôts, changez-la pour
              livrer en partie, videz-la pour ne pas livrer depuis ce site.
            </p>
            {emplacements.isError && (
              <p className="font-semibold">
                Le stock par site ne se lit pas : seul le magasin est proposé.
                Rechargez la page pour livrer depuis un dépôt.
              </p>
            )}
            <DateDuGeste
              libelle="Date de la livraison"
              jour={jour}
              aujourdhui={aujourdhui}
              onChange={setJour}
            />
            {/* Le champ qui prend le focus ne passe pas sous la barre du bas, haute
              de trois lignes à 320 px quand le chef a deux boutons (comme T279). */}
            <ul
              aria-label="Articles à livrer"
              className="[&_input]:scroll-mt-4 [&_input]:scroll-mb-48"
            >
              {lignes.map((ligne) => (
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
                        <dt className="text-muted-foreground">Commandé</dt>
                        <dd>{quantiteLisible(ligne.quantite)}</dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">Déjà livré</dt>
                        <dd>{quantiteLisible(ligne.livre)}</dd>
                      </div>
                      <div>
                        <dt className="text-muted-foreground">Reste</dt>
                        <dd className="font-semibold">
                          {avecUnite(quantiteLisible(ligne.reste), ligne.unite)}
                        </dd>
                      </div>
                    </dl>
                  </div>
                  <ul
                    aria-label={`Sites de ${ligne.article_nom}`}
                    className="space-y-2"
                  >
                    {sitesDe(ligne.article_id).map((site) => {
                      const cle = cleDuChamp(ligne.article_id, site.id);
                      const champ = `${id}-q-${ligne.article_id}-${site.id}`;
                      const erreur = erreurs.get(cle);
                      return (
                        <li key={site.id} className="space-y-1">
                          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                            <Label
                              htmlFor={champ}
                              className="min-w-0 flex-1 basis-32 text-sm"
                            >
                              <span className="sr-only">À livrer depuis </span>
                              {site.nom}
                              <span className="sr-only">
                                {" "}
                                : {ligne.article_nom}, en {ligne.unite}
                              </span>
                            </Label>
                            {site.stock !== null && (
                              <p className="text-sm tabular-nums">
                                <span className="text-muted-foreground">
                                  Stock{" "}
                                </span>
                                {avecUnite(
                                  quantiteLisible(site.stock),
                                  ligne.unite,
                                )}
                              </p>
                            )}
                            <div className="flex items-center gap-2">
                              <Input
                                id={champ}
                                inputMode="decimal"
                                autoComplete="off"
                                className="w-28 text-right"
                                disabled={geste.figee}
                                value={quantites[cle] ?? ""}
                                aria-invalid={!!erreur}
                                aria-describedby={
                                  erreur ? `${champ}-erreur` : undefined
                                }
                                onChange={(evenement) =>
                                  setQuantites((avant) => ({
                                    ...avant,
                                    [cle]: evenement.target.value,
                                  }))
                                }
                              />
                              <span className="text-sm">{ligne.unite}</span>
                            </div>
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
                </li>
              ))}
            </ul>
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
                <dt className="text-sm text-muted-foreground">Date</dt>
                <dd>{jourEnMots(jour ?? aujourdhui)}</dd>
              </div>
            </dl>
            {aEnvoyer.envois.map((envoi) => (
              <section key={envoi.site} className="space-y-1">
                <h3 className="font-semibold">
                  Depuis {nomsDesSites.get(envoi.site)}
                </h3>
                <ul
                  className="space-y-1"
                  aria-label={`Quantités à livrer depuis ${nomsDesSites.get(envoi.site)}`}
                >
                  {lignes
                    .filter((ligne) =>
                      envoi.lignes.some((l) => l.article === ligne.article_id),
                    )
                    .map((ligne) => (
                      <li
                        key={ligne.article_id}
                        className="flex justify-between gap-2"
                      >
                        <span>{ligne.article_nom}</span>
                        <span className="tabular-nums">
                          {avecUnite(
                            quantites[
                              cleDuChamp(ligne.article_id, envoi.site)
                            ] ?? "",
                            ligne.unite,
                          )}
                        </span>
                      </li>
                    ))}
                </ul>
              </section>
            ))}
            <p className="text-sm text-muted-foreground">
              Une livraison enregistrée ne se modifie plus. Une erreur se répare
              par un retour.
            </p>
          </Card>
        </div>
        <BarreValidation
          resume={
            <>
              <strong>{articles(articlesEnvoyes)}</strong> à livrer
              {aEnvoyer.envois.length > 1
                ? `, depuis ${aEnvoyer.envois.length} sites`
                : ""}
            </>
          }
        >
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={() => {
                void geste.reessayer().then((issue) => {
                  if (issue && "enregistre" in issue)
                    apresLivraison(issue.enregistre);
                });
              }}
              onAbandonner={() => {
                geste.abandonner();
                onAbandon();
              }}
            />
          ) : (
            <div className="flex flex-wrap gap-2">
              {chef && (
                <Button
                  type="button"
                  variant="outline"
                  ref={boutonAnnuler}
                  onClick={ouvrirAnnulation}
                >
                  Annuler le non-livré…
                </Button>
              )}
              <Button
                type="submit"
                disabled={geste.envoi || gesteAnnulation.figee || bloque}
              >
                {geste.envoi ? "Enregistrement…" : "Enregistrer la livraison"}
              </Button>
            </div>
          )}
        </BarreValidation>
      </form>
      {chef && (
        <AnnulerNonLivre
          key={annulation.tour}
          ouverte={annulation.ouverte}
          onOuverte={(ouverte) =>
            setAnnulation((avant) => ({ ...avant, ouverte }))
          }
          commande={commande}
          lignes={lignes}
          proposees={annulation.proposees}
          retour={boutonAnnuler}
          apresAbandon={annulation.abandon}
          onAbandon={() => {
            gesteAnnulation.abandonner();
            relire();
            setAnnulation((avant) => ({
              ...avant,
              tour: avant.tour + 1,
              proposees: null,
              abandon: true,
            }));
          }}
          geste={gesteAnnulation}
          detail={detailAnnulation}
          onAnnulee={(rendu) => {
            setAnnulation((avant) => ({ ...avant, ouverte: false }));
            void onAnnulee(rendu);
          }}
        />
      )}
    </>
  );
}
