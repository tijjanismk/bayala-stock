import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Champ, ValeurLue } from "@/components/formulaire/Champ";
import { ChampDate } from "@/components/formulaire/ChampDate";
import {
  BoutonsFiges,
  MessageEnvoi,
} from "@/components/formulaire/MessageEnvoi";
import { RefusDeLaSaisie } from "@/components/formulaire/RefusDeLaSaisie";
import { useFocusSurLeRefus } from "@/components/formulaire/useFocusSurLeRefus";
import {
  CaseQuantite,
  CHAMP_SERRE,
  LigneTable,
  TableLignes,
  type Colonne,
} from "@/components/formulaire/TableLignes";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { Page } from "@/coque/Page";
import { AnnulerNonLivre } from "@/pages/commandes/AnnulerNonLivre";
import { LectureEnEchec } from "@/pages/commandes/LectureEnEchec";
import {
  articles,
  negatifsDesGestes,
  nomDeLaCommande,
  nomDuSite,
  nomDuSiteDeLaLigne,
  useEmplacements,
  useSuperutilisateur,
  type Commande,
  type LigneCommande,
} from "@/pages/commandes/commandes";
import {
  aUnReste,
  cleDuChamp,
  enGardantLeDetail,
  lignesALivrer,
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
  retenirEntree,
} from "@/pages/saisie";
import { useGeste } from "@/pages/useGeste";
import { dateHeureLongue, quantiteLisible } from "@/stock/formats";
import { deSite, nomAvecNature } from "@/lib/sites";
import { cn } from "@/lib/utils";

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

/** Trois chiffres lus sur un même rang sous 640 px (E-23). */
const REPLI_CHIFFRE =
  "@max-[40rem]:col-span-2 @max-[40rem]:w-auto! @max-[40rem]:border-t";

const COLONNES: Colonne[] = [
  {
    entete: "Commandé",
    className: "w-24 text-right",
    repli: `${REPLI_CHIFFRE} @max-[40rem]:border-l-0!`,
  },
  {
    entete: "Déjà livré",
    className: "w-24 text-right",
    repli: REPLI_CHIFFRE,
  },
  { entete: "Reste", className: "w-24 text-right", repli: REPLI_CHIFFRE },
  { entete: "Site", className: "w-[22%]" },
  { entete: "À livrer", className: "w-56" },
];

const CLASSE_LISTE =
  "flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground";

/** Un site d'où une ligne peut partir, et son stock présent lu du serveur. */
type Depart = { id: number; nom: string; stock: string | null };

/** « 2 articles ne seront pas livrés » : compté dans ce que la route rend. */
function annonceAnnulation(rendu: AnnulationSortie): string {
  const n = rendu.lignes.length;
  return `Annulation enregistrée : ${articles(n)} ne ${n > 1 ? "seront pas livrés" : "sera pas livré"}.`;
}

/**
 * Écran « Livrer la commande » (E-4 ; H5, H59, T104 ; E-24, ADR 0022) : une
 * ligne par (article, site), avec son site et son reste, que le serveur a lus
 * de la commande. Le reste est proposé en entier, on le corrige au clavier : une
 * quantité changée livre en partie, un champ vidé ne part pas. La livraison ne
 * demande plus le site ; seul le superutilisateur voit « Livrer depuis », pour
 * partir d'un autre site, et le motif qui va avec (le serveur juge). Le
 * serveur ne refuse plus faute de stock : la livraison passe, et la fiche de
 * la commande dit le stock écrit quand il est négatif (ADR 0027, E-36). Le
 * chef seul peut annuler le non-livré, jamais d'office. Lignes serrées comme
 * celles de la commande (E-39, T1114) : 36 px à la souris, 44 px au doigt.
 */
export function LivrerCommande() {
  const { commandeId } = useParams();
  const id = Number(commandeId);
  const valide = Number.isInteger(id) && id > 0;
  const commande = useCommandeALivrer(id);
  const queryClient = useQueryClient();
  // E-42 : `?annuler=oui` (venu de la fiche du client) ouvre la fenêtre
  // d'annulation à l'arrivée, une fois ; le droit et le reste se jugent comme
  // pour le bouton.
  const [parametres] = useSearchParams();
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
    <Page titre={titre} fil={fil}>
      {annonce && (
        <div ref={succes} tabIndex={-1} className="outline-none">
          <Alert variant="succes">
            <AlertTitle>{annonce}</AlertTitle>
            <AlertDescription>
              {lue.soldee_le
                ? "La commande est terminée : plus rien n'est à livrer."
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
        annulerALArrivee={tour === 0 && parametres.get("annuler") === "oui"}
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
  annulerALArrivee = false,
  bloque,
  relire,
  onEnvoi,
  onAbandon,
  onAnnulee,
}: {
  commande: Commande;
  /** La fenêtre d'annulation s'ouvre d'emblée, pour qui a le droit (E-42). */
  annulerALArrivee?: boolean;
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
  const superutilisateur = useSuperutilisateur();
  const aujourdhui = jourABamako();
  const lignes = commande.lignes.filter(aUnReste);

  // Le reste est proposé en entier, ligne par ligne : l'écran ne répartit rien
  // de lui-même (T380, ADR 0022).
  const [quantites, setQuantites] = useState<Record<string, string>>(() =>
    Object.fromEntries(
      lignes.map((ligne) => [
        cleDuChamp(ligne.article_id, ligne.site_id),
        quantiteLisible(ligne.reste),
      ]),
    ),
  );
  // Seul le superutilisateur change le site d'où part une ligne (T681).
  const [departs, setDeparts] = useState<Record<string, number>>({});
  const [motif, setMotif] = useState("");
  const emplacements = useEmplacements(
    commande.magasin_id,
    lignes.map((ligne) => ligne.article_id),
  );
  const stockDe = (article: number, site: number): string | null =>
    emplacements.data?.find(
      (lu) => lu.article_id === article && lu.site_id === site,
    )?.quantite ?? null;
  // Où une ligne peut partir : son site d'abord, puis les sites qui ont du stock.
  const departsDe = (ligne: LigneCommande): Depart[] => [
    {
      id: ligne.site_id,
      nom: nomDuSiteDeLaLigne(commande, ligne),
      stock: stockDe(ligne.article_id, ligne.site_id),
    },
    ...(emplacements.data ?? [])
      .filter(
        (lu) =>
          lu.article_id === ligne.article_id && lu.site_id !== ligne.site_id,
      )
      .map((lu) => ({
        id: lu.site_id,
        nom: nomDuSite(lu),
        stock: lu.quantite,
      })),
  ];
  const departChoisi = (ligne: LigneCommande): number =>
    superutilisateur
      ? (departs[cleDuChamp(ligne.article_id, ligne.site_id)] ?? ligne.site_id)
      : ligne.site_id;

  const [jour, setJour] = useState<string | null>(null);
  const [envoyes, setEnvoyes] = useState<{ site: number; article: number }[]>(
    [],
  );
  const [detailAnnulation, setDetailAnnulation] =
    useState<DetailRefus>(SANS_DETAIL);
  const [annulation, setAnnulation] = useState<{
    ouverte: boolean;
    tour: number;
    /** La fenêtre repart vide après un abandon, avec son message. */
    abandon: boolean;
  }>(() => ({
    ouverte: chef && annulerALArrivee && lignes.length > 0,
    tour: 0,
    abandon: false,
  }));

  const boutonAnnuler = useRef<HTMLButtonElement>(null);
  const geste = useGeste(
    enGardantLeDetail(
      (corps: CorpsLivraisonSites, cle: string) =>
        posterLivraisonSites(commande.id, corps, cle),
      (_, statut) => {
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

  const aEnvoyer = lignesALivrer(
    lignes.map((ligne) => ({
      article: ligne.article_id,
      site: ligne.site_id,
      depuis: departChoisi(ligne),
      quantite: quantites[cleDuChamp(ligne.article_id, ligne.site_id)] ?? "",
    })),
  );
  const articlesEnvoyes = new Set(
    aEnvoyer.envoyes.map((envoye) => envoye.article),
  ).size;
  // Le motif ne se montre que si une ligne part d'un autre site que le sien ;
  // il ne part que dans ce cas (le serveur juge, T681).
  const autreSite = lignes.some(
    (ligne) => departChoisi(ligne) !== ligne.site_id,
  );

  // Le refus du serveur, placé sous sa ligne : le rang compte les lignes
  // envoyées dans l'ordre saisi (A-19, T642) ; celui d'une ligne qui ne s'affiche
  // plus se lit sous le message général (relecture d'E-4, point 5).
  const erreurs = new Map<string, string>();
  const orphelins: string[] = [];
  for (const [rang, message] of geste.refus?.lignes ?? []) {
    const envoye = envoyes[rang - 1];
    if (envoye) erreurs.set(cleDuChamp(envoye.article, envoye.site), message);
    else orphelins.push(message);
  }
  const affiches = new Set(
    lignes.map((ligne) => cleDuChamp(ligne.article_id, ligne.site_id)),
  );
  for (const [cle, message] of erreurs) {
    if (!affiches.has(cle)) {
      erreurs.delete(cle);
      orphelins.push(message);
    }
  }
  const erreurMotif = geste.refus?.champs?.motif;

  const points = [
    ...lignes.flatMap((ligne, rang) => {
      const cle = cleDuChamp(ligne.article_id, ligne.site_id);
      const erreur = erreurs.get(cle);
      return erreur
        ? [
            {
              cible: `${id}-q-${cle}`,
              texte: `Ligne ${rang + 1}, ${ligne.article_nom}, ${nomDuSiteDeLaLigne(commande, ligne)} : ${erreur}`,
            },
          ]
        : [];
    }),
    ...(erreurMotif && autreSite
      ? [{ cible: `${id}-motif`, texte: `Motif : ${erreurMotif}` }]
      : []),
  ];

  useFocusSurLeRefus(geste.refus, geste.figee, points);

  // L'écran part dès la réponse, sans attendre la relecture : la clé a déjà
  // changé, un second appui livrerait deux fois (T320, relecture d'E-4, point 1).
  const apresLivraison = (rendu: LivraisonsSortie) => {
    void queryClient.invalidateQueries({ queryKey: ["commandes"] });
    navigate(`/commandes/${commande.id}`, {
      state: {
        message: annonceLivraison(rendu),
        // Le stock écrit sous zéro, dit par le serveur : il suit le message (ADR 0027).
        negatifs: negatifsDesGestes(commande, rendu.livraisons),
      },
    });
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (geste.figee || gesteAnnulation.figee || bloque) return;
    onEnvoi();
    setEnvoyes(aEnvoyer.envoyes);
    const issue = await geste.envoyer(
      {
        date_reelle: dateReelle(jour),
        lignes: aEnvoyer.lignes,
        ...(autreSite ? { motif } : {}),
      },
      aEnvoyer.envoyes.map((envoye) => envoye.article),
    );
    if (!issue) return;
    if ("enregistre" in issue) apresLivraison(issue.enregistre);
  };

  // La fenêtre s'ouvre sur toutes les lignes, rien de prérempli (T381).
  const ouvrirAnnulation = () => {
    setAnnulation((avant) => ({
      ouverte: true,
      // Une annulation figée garde sa saisie : même tour, même fenêtre.
      tour: gesteAnnulation.figee ? avant.tour : avant.tour + 1,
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
        <RefusDeLaSaisie
          points={points}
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
        {gesteAnnulation.figee && (
          <Alert variant="attention">
            <AlertTitle>Une annulation attend la réponse du serveur</AlertTitle>
            <AlertDescription>
              Rouvrez « Annuler le non-livré » pour réessayer le même envoi ou
              l'abandonner avant de livrer.
            </AlertDescription>
          </Alert>
        )}
        {superutilisateur && emplacements.isError && (
          <p className="font-semibold">
            Le stock par site ne se lit pas : chaque ligne part de son site.
            Rechargez la page pour livrer depuis un autre site.
          </p>
        )}
        <fieldset disabled={geste.figee} className="min-w-0 space-y-4">
          <Card className="@container">
            <h2 className="sr-only">Client, commande et date</h2>
            <div className="grid gap-3 @min-[40rem]:grid-cols-3 @min-[40rem]:items-start">
              <ValeurLue libelle="Client">
                <p>{commande.client_nom}</p>
              </ValeurLue>
              <ValeurLue libelle="Commande">
                <p>{commande.numero}</p>
                <p className="text-muted-foreground">
                  du {dateHeureLongue(commande.date_reelle)},{" "}
                  {nomAvecNature(commande.magasin_nom, "magasin", false)}
                </p>
              </ValeurLue>
              <ChampDate
                id={`${id}-date`}
                libelle="Date de la livraison"
                jour={jour}
                aujourdhui={aujourdhui}
                onChange={setJour}
              />
            </div>
          </Card>
          <TableLignes
            titre="Quantités remises au client"
            idTitre={`${id}-titre`}
            colonnes={COLONNES}
            pied={
              <>
                <strong>{articles(articlesEnvoyes)}</strong> à livrer
                {aEnvoyer.departs > 1
                  ? `, depuis ${aEnvoyer.departs} sites`
                  : ""}
              </>
            }
          >
            {lignes.map((ligne, rang) => {
              const cle = cleDuChamp(ligne.article_id, ligne.site_id);
              const champ = `${id}-q-${cle}`;
              const site = nomDuSiteDeLaLigne(commande, ligne);
              const stock = stockDe(ligne.article_id, ligne.site_id);
              const erreur = erreurs.get(cle);
              const possibles = departsDe(ligne);
              return (
                <LigneTable
                  key={ligne.id}
                  numero={rang + 1}
                  article={{ nom: ligne.article_nom, code: ligne.article_code }}
                  colonnes={COLONNES}
                  idErreur={`${champ}-erreur`}
                  erreur={erreur}
                  serree
                  cases={[
                    <p key="commande" className="tabular-nums">
                      {quantiteLisible(ligne.quantite)}
                    </p>,
                    <p key="livre" className="tabular-nums">
                      {quantiteLisible(ligne.livre)}
                    </p>,
                    <p key="reste" className="font-semibold tabular-nums">
                      {quantiteLisible(ligne.reste)}
                    </p>,
                    // Le site et son stock côte à côte : la ligne reste basse (E-39).
                    <div
                      key="site"
                      className="flex min-h-11 flex-wrap items-center gap-x-2 pointer-fine:min-h-9"
                    >
                      <span>{site}</span>
                      {stock !== null && (
                        <span className="text-sm text-muted-foreground tabular-nums">
                          {avecUnite(quantiteLisible(stock), ligne.unite)} en
                          stock
                        </span>
                      )}
                    </div>,
                    <div key="saisie" className="space-y-2">
                      <CaseQuantite
                        id={champ}
                        article={{
                          nom: ligne.article_nom,
                          unite: ligne.unite,
                        }}
                        libelle={`À livrer depuis ${site} : ${ligne.article_nom}, en ${ligne.unite}`}
                        valeur={quantites[cle] ?? ""}
                        erreur={erreur}
                        idErreur={`${champ}-erreur`}
                        serree
                        onChange={(valeur) =>
                          setQuantites((avant) => ({
                            ...avant,
                            [cle]: valeur,
                          }))
                        }
                      />
                      {superutilisateur && possibles.length > 1 && (
                        <div className="space-y-1">
                          <label
                            htmlFor={`${champ}-depuis`}
                            className="block text-sm text-muted-foreground"
                          >
                            Livrer depuis
                            <span className="sr-only">
                              {" "}
                              : {ligne.article_nom}, ligne {deSite(site)}
                            </span>
                          </label>
                          <select
                            id={`${champ}-depuis`}
                            className={cn(CLASSE_LISTE, CHAMP_SERRE)}
                            value={departChoisi(ligne)}
                            onChange={(evenement) =>
                              setDeparts((avant) => ({
                                ...avant,
                                [cle]: Number(evenement.target.value),
                              }))
                            }
                          >
                            {possibles.map((depart) => (
                              <option key={depart.id} value={depart.id}>
                                {depart.nom}
                                {depart.id !== ligne.site_id &&
                                depart.stock !== null
                                  ? ` (${quantiteLisible(depart.stock)} en stock)`
                                  : ""}
                              </option>
                            ))}
                          </select>
                        </div>
                      )}
                    </div>,
                  ]}
                />
              );
            })}
          </TableLignes>
          {superutilisateur && autreSite && (
            <Card>
              <Champ
                id={`${id}-motif`}
                libelle="Motif"
                aide="Obligatoire : une ligne part d'un autre site que le sien. Exemple : « Entrepôt Sogoniko vide, le riz est à Kalaban. »"
                erreur={erreurMotif}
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
            </Card>
          )}
        </fieldset>
        {chef && !geste.figee && (
          <div className="pas-a-l-impression">
            <Button
              type="button"
              variant="outline"
              ref={boutonAnnuler}
              onClick={ouvrirAnnulation}
            >
              Annuler le non-livré…
            </Button>
          </div>
        )}
        <BarreValidation
          resume={
            <>
              <strong>{articles(articlesEnvoyes)}</strong> à livrer à{" "}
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
                    apresLivraison(issue.enregistre);
                });
              }}
              onAbandonner={() => {
                geste.abandonner();
                onAbandon();
              }}
            />
          ) : (
            <Button
              type="submit"
              disabled={geste.envoi || gesteAnnulation.figee || bloque}
            >
              {geste.envoi ? "Enregistrement…" : "Enregistrer la livraison"}
            </Button>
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
          retour={boutonAnnuler}
          apresAbandon={annulation.abandon}
          onAbandon={() => {
            gesteAnnulation.abandonner();
            relire();
            setAnnulation((avant) => ({
              ...avant,
              tour: avant.tour + 1,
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
