import { ImprimerPdf } from "@/components/ImprimerPdf";
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import { api } from "@/api/client";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import {
  BoutonsFiges,
  MessageEnvoi,
} from "@/components/formulaire/MessageEnvoi";
import {
  LigneTable,
  TableLignes,
  type Colonne,
} from "@/components/formulaire/TableLignes";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Page } from "@/coque/Page";
import {
  idDeLAdresse,
  messageDeLecture,
  useDroits,
  type Annonce,
} from "@/deplacements/donnees";
import { ClotureInventaire } from "@/inventaires/ClotureInventaire";
import {
  ComptageLigne,
  type ACompter,
  type ArticleACompter,
} from "@/inventaires/ComptageLigne";
import {
  ETATS,
  ETATS_DE_LIGNE,
  cleDeLInventaire,
  ecartLisible,
  lignes,
  peutCompter,
  peutValider,
  refusParArticle,
  useInventaire,
  type InventaireDetail,
  type InventaireValide,
  type LigneInventaire,
} from "@/inventaires/donnees";
import { cn } from "@/lib/utils";
import { articles } from "@/pages/commandes/commandes";
import { avecUnite } from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import {
  dateHeureCourte,
  dateHeureLongue,
  quantiteLisible,
} from "@/stock/formats";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Inventaires", chemin: "/inventaires" },
];
const LIEN =
  "inline-flex min-h-11 items-center text-bleu underline underline-offset-4";
const PASTILLE = "rounded-full border px-2 py-0.5 text-sm font-semibold";

/** Trois chiffres lus sur un même rang sous 640 px (comme la livraison, E-23). */
const REPLI_CHIFFRE =
  "@max-[40rem]:col-span-2 @max-[40rem]:w-auto! @max-[40rem]:border-t";

const COLONNES: Colonne[] = [
  {
    entete: "Stock lu",
    className: "w-32 text-right",
    repli: `${REPLI_CHIFFRE} @max-[40rem]:border-l-0!`,
  },
  { entete: "Compté", className: "w-32 text-right", repli: REPLI_CHIFFRE },
  { entete: "Écart", className: "w-36 text-right", repli: REPLI_CHIFFRE },
  { entete: "État", className: "w-64" },
];

/** L'état en une phrase : ce qu'il veut dire pour le comptage et le stock. */
const PHRASES: Record<InventaireDetail["etat"], string> = {
  ouvert:
    "il se compte et se valide, en une ou plusieurs fois ; le stock ne bouge qu'à la validation.",
  clos: "il ne change plus ; ses lignes non validées n'ont pas touché au stock.",
};

/** Le dernier geste abouti ici, pour l'annoncer. */
type Fait =
  | { genre: "comptage"; article: number }
  | {
      genre: "validation";
      validees: number;
      refusees: number;
      operationId: number | null;
      operationNumero: string | null;
      deja: boolean;
    }
  | { genre: "cloture" };

/**
 * Fiche d'un inventaire (E-33, ADR 0025) : son site, son état en mots, ses
 * lignes (stock lu, compté, écart, état dont « à recompter »). Ouvert : « Compter
 * un article » et « Recompter » pour qui saisit ; « Valider l'inventaire » et
 * « Clore l'inventaire » pour qui a `stock.valider_inventaire`. L'écran ne juge
 * rien : le serveur lit le stock, calcule l'écart, dit l'état de chaque ligne
 * et refuse seul ; son refus d'une ligne se dit sous la ligne.
 */
export function FicheInventaire() {
  const { inventaireId } = useParams();
  const id = idDeLAdresse(inventaireId);
  const { state } = useLocation() as { state: Annonce };
  const inventaire = useInventaire(id);
  const lu = inventaire.data;
  const titre = lu ? `Inventaire ${lu.numero}` : "Inventaire";

  // Une relecture en arrière-plan qui échoue garde l'inventaire déjà lu.
  if (id === null || (inventaire.isError && !lu)) {
    return (
      <Page titre={titre} fil={FIL}>
        <Alert variant="refus">
          <AlertTitle>L'inventaire ne se charge pas</AlertTitle>
          <AlertDescription>
            {id === null
              ? "Cette adresse ne désigne aucun inventaire."
              : messageDeLecture(inventaire.error)}
          </AlertDescription>
        </Alert>
      </Page>
    );
  }
  if (!lu) {
    return (
      <Page titre={titre} fil={FIL}>
        <Alert>
          <AlertDescription>Chargement de l'inventaire…</AlertDescription>
        </Alert>
      </Page>
    );
  }
  return (
    <Page titre={titre} fil={FIL} sousTitre={lu.site_nom}>
      <ImprimerPdf chemin={`/api/inventaires/${lu.id}`} />
      <Fiche key={lu.id} lu={lu} annonce={state?.message} />
    </Page>
  );
}

function Fiche({ lu, annonce }: { lu: InventaireDetail; annonce?: string }) {
  const requetes = useQueryClient();
  const droits = useDroits();
  const ouvert = lu.etat === "ouvert";
  const compter = ouvert && peutCompter(droits);
  const valider = ouvert && peutValider(droits);
  const [aCompter, setACompter] = useState<ACompter | null>(null);
  const [fait, setFait] = useState<Fait | null>(null);
  // Les refus du serveur par article, pour la ligne telle qu'elle était à
  // l'envoi (`saisi_le`) : recomptée depuis, ils ne la concernent plus.
  const [refusDeLignes, setRefusDeLignes] = useState<
    Map<number, { message: string; version: string }>
  >(new Map());
  const [fenetre, setFenetre] = useState<"validation" | "cloture" | null>(null);
  const jeton = useRef(0);
  const recherche = useRef<HTMLInputElement>(null);
  const boutonValider = useRef<HTMLButtonElement>(null);
  const boutonClore = useRef<HTMLButtonElement>(null);
  const annonceDuGeste = useRef<HTMLDivElement>(null);
  const clotureFaite = fait?.genre === "cloture" && lu.etat === "clos";
  const validationFaite = fait?.genre === "validation";
  useEffect(() => {
    // Après une clôture, les boutons ont disparu avec l'inventaire ouvert : le
    // focus va à l'annonce, comme après une livraison. Après une validation,
    // seulement s'il s'est perdu (« Réessayer le même envoi » a laissé sa
    // place) ; sinon il reste sur « Valider l'inventaire ».
    if (
      clotureFaite ||
      (validationFaite && document.activeElement === document.body)
    ) {
      annonceDuGeste.current?.focus();
    }
  }, [fait, clotureFaite, validationFaite]);
  const geste = useGeste<null, InventaireValide>((_, cle) =>
    api.POST("/api/inventaires/{inventaire_id}/validation", {
      params: { path: { inventaire_id: lu.id } },
      headers: { "Idempotency-Key": cle },
    }),
  );

  const relire = () =>
    void requetes.invalidateQueries({ queryKey: cleDeLInventaire(lu.id) });

  const retenir = (rendu: InventaireDetail) => {
    requetes.setQueryData<InventaireDetail>(cleDeLInventaire(rendu.id), rendu);
    void requetes.invalidateQueries({ queryKey: ["inventaires", "liste"] });
  };

  const noterLesRefus = (
    parArticle: Map<number, string>,
    lues: LigneInventaire[],
  ) => {
    const notes = new Map<number, { message: string; version: string }>();
    for (const ligne of lues) {
      const message = parArticle.get(ligne.article_id);
      if (message)
        notes.set(ligne.article_id, { message, version: ligne.saisi_le });
    }
    setRefusDeLignes(notes);
  };

  const choisir = (article: ArticleACompter, quantite = "") => {
    jeton.current += 1;
    setACompter({ article, quantite, jeton: jeton.current });
  };

  const conclure = (issue: Issue<InventaireValide>) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      const rendu = issue.enregistre;
      retenir(rendu);
      noterLesRefus(
        refusParArticle(
          rendu.refusees,
          rendu.lignes.map((ligne) => ligne.article_id),
        ),
        rendu.lignes,
      );
      setFait({
        genre: "validation",
        validees: rendu.validees.length,
        refusees: rendu.refusees.length,
        operationId: rendu.operation_id,
        operationNumero: rendu.operation_numero,
        deja: rendu.deja_enregistree,
      });
      return;
    }
    // Le serveur rend le rang de la ligne dans l'inventaire, à partir de 1 :
    // on le relie à l'article de la ligne envoyée à ce rang.
    const parArticle = new Map<number, string>();
    issue.refus.lignes.forEach((message, rang) => {
      const article = issue.envoyes[rang - 1];
      if (article !== undefined) parArticle.set(article, message);
    });
    noterLesRefus(parArticle, lu.lignes);
    // Refusé ou sans réponse : l'état a pu changer (validé ailleurs), on relit.
    relire();
  };

  const validerLInventaire = async () => {
    if (geste.figee) return;
    setFait(null);
    setRefusDeLignes(new Map());
    conclure(
      await geste.envoyer(
        null,
        lu.lignes.map((ligne) => ligne.article_id),
        // Un refus n'écrit rien : le renvoi qui le suit part sous une clé neuve (T763).
        geste.refus !== null,
      ),
    );
  };

  const refusDe = (ligne: LigneInventaire) => {
    const refus = refusDeLignes.get(ligne.article_id);
    return ouvert &&
      !geste.figee &&
      ligne.etat !== "validee" &&
      refus?.version === ligne.saisi_le
      ? refus.message
      : undefined;
  };

  const aValider = lu.lignes.filter((l) => l.etat === "a_valider").length;
  const aRecompter = lu.lignes.filter((l) => l.etat === "a_recompter").length;
  // Les opérations d'écarts écrites par cet inventaire, une par validation.
  const operations = [
    ...new Map(
      lu.lignes.flatMap((ligne) =>
        ligne.operation_id !== null && ligne.operation_numero
          ? [[ligne.operation_id, ligne.operation_numero] as const]
          : [],
      ),
    ),
  ];
  const comptee =
    fait?.genre === "comptage"
      ? lu.lignes.find((ligne) => ligne.article_id === fait.article)
      : undefined;

  return (
    <>
      {comptee && (
        <Alert variant="succes">
          <AlertTitle>Comptage enregistré</AlertTitle>
          <AlertDescription>
            {comptee.nom} : compté{" "}
            {avecUnite(
              quantiteLisible(comptee.quantite_comptee),
              comptee.unite,
            )}{" "}
            ; stock lu{" "}
            {avecUnite(quantiteLisible(comptee.stock_lu), comptee.unite)} ;
            écart {ecartLisible(comptee.ecart)}. Aucun stock n'a bougé.
          </AlertDescription>
        </Alert>
      )}
      {fait?.genre === "validation" && (
        <div ref={annonceDuGeste} tabIndex={-1} className="outline-none">
          <Alert variant="succes">
            <AlertTitle>
              {fait.deja
                ? "Validation déjà enregistrée"
                : fait.refusees > 0
                  ? "Inventaire validé en partie"
                  : "Inventaire validé"}
            </AlertTitle>
            <AlertDescription>
              {lignes(fait.validees)}{" "}
              {fait.validees > 1 ? "validées" : "validée"}.{" "}
              {fait.operationId !== null && fait.operationNumero ? (
                <>
                  Écarts écrits dans le stock, opération{" "}
                  <Link to={`/operations/${fait.operationId}`} className={LIEN}>
                    {fait.operationNumero}
                  </Link>
                  .
                </>
              ) : (
                "Aucun mouvement écrit."
              )}
            </AlertDescription>
          </Alert>
        </div>
      )}
      {fait?.genre === "validation" && fait.refusees > 0 && (
        <Alert variant="attention">
          <AlertTitle>
            {lignes(fait.refusees)} {fait.refusees > 1 ? "refusées" : "refusée"}
          </AlertTitle>
          <AlertDescription>
            Le motif est dit sous chaque ligne. Recomptez-les, puis validez de
            nouveau.
          </AlertDescription>
        </Alert>
      )}
      {clotureFaite && (
        <div ref={annonceDuGeste} tabIndex={-1} className="outline-none">
          <Alert variant="succes">
            <AlertTitle>Inventaire clos</AlertTitle>
            <AlertDescription>
              Il ne change plus. Ses lignes non validées sont gardées ; elles
              n'ont pas touché au stock.
            </AlertDescription>
          </Alert>
        </div>
      )}
      {annonce && !fait && ouvert && !geste.refus && !geste.abandonnee && (
        <Alert variant="succes">
          <AlertTitle>{annonce}</AlertTitle>
          <AlertDescription>
            Aucun stock ne bouge avant la validation.
          </AlertDescription>
        </Alert>
      )}
      {ouvert && (
        <MessageEnvoi
          refus={geste.refus}
          figee={geste.figee}
          abandonnee={geste.abandonnee}
          geste="La validation"
          verifier="L'inventaire est relu : l'état de chaque ligne dit si elle est validée."
        />
      )}
      <Card>
        <h2 className="sr-only">Site et état</h2>
        <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-[auto_1fr]">
          <dt className="font-semibold">Site</dt>
          <dd>
            {lu.site_nom} ({lu.site_code})
          </dd>
          <dt className="font-semibold">État</dt>
          <dd>
            <span className={cn("mr-2", PASTILLE, ETATS[lu.etat].classe)}>
              {ETATS[lu.etat].mot}
            </span>
            {PHRASES[lu.etat]}
          </dd>
          <dt className="font-semibold">Ouvert le</dt>
          <dd>
            {dateHeureLongue(lu.ouvert_le)}, par {lu.auteur}
          </dd>
          {lu.clos_le && (
            <>
              <dt className="font-semibold">Clos le</dt>
              <dd>
                {dateHeureLongue(lu.clos_le)}
                {lu.clos_par ? `, par ${lu.clos_par}` : ""}
              </dd>
            </>
          )}
          {operations.length > 0 && (
            <>
              <dt className="font-semibold">Écarts écrits</dt>
              <dd>
                <ul
                  aria-label="Écarts écrits"
                  className="flex flex-wrap gap-x-4"
                >
                  {operations.map(([operationId, numero]) => (
                    <li key={operationId}>
                      <Link to={`/operations/${operationId}`} className={LIEN}>
                        Opération {numero}
                      </Link>
                    </li>
                  ))}
                </ul>
              </dd>
            </>
          )}
        </dl>
      </Card>
      {compter && (
        <ComptageLigne
          inventaire={lu}
          aCompter={aCompter}
          recherche={recherche}
          onChoisir={choisir}
          onCompte={(rendu, article) => {
            retenir(rendu);
            setFait({ genre: "comptage", article: article.id });
            setACompter((avant) =>
              avant?.article.id === article.id ? null : avant,
            );
            recherche.current?.focus();
          }}
          onSansSucces={relire}
        />
      )}
      {lu.lignes.length === 0 ? (
        <p>Aucun article compté dans cet inventaire.</p>
      ) : (
        <TableLignes
          titre="Articles comptés"
          idTitre="titre-lignes"
          colonnes={COLONNES}
          avant={
            ouvert &&
            aRecompter > 0 && (
              <p className="font-semibold text-attention">
                {lignes(aRecompter)} à recompter : l'article a bougé sur le site
                depuis son comptage. Une ligne à recompter ne se valide pas.
              </p>
            )
          }
          pied={
            <>
              <strong>
                {articles(lu.articles)} {lu.articles > 1 ? "comptés" : "compté"}
              </strong>
              , dont {lu.articles_valides}{" "}
              {lu.articles_valides > 1 ? "validés" : "validé"}
            </>
          }
        >
          {lu.lignes.map((ligne, rang) => {
            const erreur = refusDe(ligne);
            const idErreur = `ligne-${ligne.article_id}-erreur`;
            return (
              <LigneTable
                key={ligne.id}
                numero={rang + 1}
                article={ligne}
                colonnes={COLONNES}
                erreur={erreur}
                idErreur={idErreur}
                cases={[
                  <span key="lu" className="tabular-nums">
                    {avecUnite(quantiteLisible(ligne.stock_lu), ligne.unite)}
                  </span>,
                  <span key="compte" className="tabular-nums">
                    {avecUnite(
                      quantiteLisible(ligne.quantite_comptee),
                      ligne.unite,
                    )}
                  </span>,
                  <span key="ecart" className="tabular-nums">
                    {ecartLisible(ligne.ecart)}
                  </span>,
                  <div key="etat" className="space-y-1">
                    <p className="flex flex-wrap items-center gap-x-2">
                      <span
                        className={cn(
                          PASTILLE,
                          ETATS_DE_LIGNE[ligne.etat].classe,
                        )}
                      >
                        {ETATS_DE_LIGNE[ligne.etat].mot}
                      </span>
                      {ligne.operation_id !== null &&
                        ligne.operation_numero && (
                          <Link
                            to={`/operations/${ligne.operation_id}`}
                            className={LIEN}
                          >
                            {ligne.operation_numero}
                          </Link>
                        )}
                    </p>
                    <p className="text-sm text-muted-foreground">
                      {ligne.valide_le
                        ? `validée le ${dateHeureCourte(ligne.valide_le)} par ${ligne.valide_par ?? "?"}`
                        : `comptée le ${dateHeureCourte(ligne.compte_le)} par ${ligne.auteur}`}
                    </p>
                    {compter && ligne.etat !== "validee" && (
                      <Button
                        type="button"
                        variant="outline"
                        aria-label={`Recompter ${ligne.nom}`}
                        aria-describedby={erreur ? idErreur : undefined}
                        onClick={() => choisir(articleDe(ligne))}
                      >
                        Recompter
                      </Button>
                    )}
                  </div>,
                ]}
              />
            );
          })}
        </TableLignes>
      )}
      {valider && (
        <>
          <BarreValidation
            fixe={false}
            resume={
              <>
                <strong>{lignes(aValider)} à valider</strong>
                {aRecompter > 0 ? `, ${aRecompter} à recompter` : ""}
              </>
            }
          >
            {geste.figee ? (
              <BoutonsFiges
                envoi={geste.envoi}
                onReessayer={async () => conclure(await geste.reessayer())}
                onAbandonner={() => {
                  geste.abandonner();
                  relire();
                }}
              />
            ) : (
              <div className="flex flex-wrap gap-2">
                <Button
                  ref={boutonClore}
                  type="button"
                  variant="outline"
                  disabled={geste.envoi}
                  onClick={() => setFenetre("cloture")}
                >
                  Clore l'inventaire
                </Button>
                <Button
                  ref={boutonValider}
                  type="button"
                  // Pas `disabled` : il reprend le focus quand la fenêtre de
                  // confirmation se ferme, pendant l'envoi (2.4.3).
                  aria-disabled={geste.envoi || undefined}
                  onClick={() => {
                    if (!geste.envoi) setFenetre("validation");
                  }}
                >
                  {geste.envoi ? "Validation…" : "Valider l'inventaire"}
                </Button>
              </div>
            )}
          </BarreValidation>
          <Dialog
            open={fenetre === "validation"}
            onOpenChange={(ouverte) =>
              setFenetre(ouverte ? "validation" : null)
            }
          >
            <DialogContent
              onCloseAutoFocus={(evenement) => {
                if (!boutonValider.current) return;
                evenement.preventDefault();
                boutonValider.current.focus();
              }}
            >
              <DialogHeader>
                <DialogTitle>Valider l'inventaire {lu.numero}</DialogTitle>
                <DialogDescription>
                  {lu.site_nom}. Le stock de chaque article validé devient sa
                  quantité comptée : l'écart s'écrit dans le stock et ne se
                  modifie plus. Les lignes à recompter sont refusées une à une ;
                  les autres passent.
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <DialogClose asChild>
                  <Button type="button" variant="outline">
                    Ne pas valider
                  </Button>
                </DialogClose>
                <Button
                  type="button"
                  onClick={() => {
                    setFenetre(null);
                    void validerLInventaire();
                  }}
                >
                  Confirmer la validation
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
          <ClotureInventaire
            ouverte={fenetre === "cloture"}
            onOuverte={(ouverte) => setFenetre(ouverte ? "cloture" : null)}
            inventaire={lu}
            onClos={(rendu) => {
              setFenetre(null);
              retenir(rendu);
              setACompter(null);
              setFait({ genre: "cloture" });
            }}
            onSansSucces={relire}
            retour={boutonClore}
          />
        </>
      )}
    </>
  );
}

function articleDe(ligne: LigneInventaire): ArticleACompter {
  return {
    id: ligne.article_id,
    code: ligne.code,
    nom: ligne.nom,
    unite: ligne.unite,
  };
}
