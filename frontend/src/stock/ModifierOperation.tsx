import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import type { Point } from "@/components/formulaire/BandeauPoints";
import { Champ, ValeurLue } from "@/components/formulaire/Champ";
import { BoutonsFiges } from "@/components/formulaire/MessageEnvoi";
import { RefusDeLaSaisie } from "@/components/formulaire/RefusDeLaSaisie";
import {
  CaseQuantite,
  LigneTable,
  TableLignes,
  type Colonne,
} from "@/components/formulaire/TableLignes";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { CLE_MOI } from "@/coque/moi";
import { Page } from "@/coque/Page";
import { articles } from "@/pages/commandes/commandes";
import { idQuantite, pointsDesLignes } from "@/pages/commandes/lignes";
import { useLivraisons } from "@/pages/commandes/retour";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import {
  jourABamako,
  jourEnMots,
  quantitePourEnvoi,
  retenirEntree,
  sansSigne,
} from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { useLignes, type LigneSaisie } from "@/pages/useLignes";
import { entierPositif, nomDuSite, useOperation, useSites } from "./donnees";
import { natureLisible, quantiteLisible } from "./formats";
import {
  annonceDuRemplacement,
  cheminDeLaFiche,
  dateDuCorrige,
  jourDe,
  remplacer,
  sorteDe,
  SORTES,
  type Envoi,
  type Livraison,
  type Operation,
  type Remplace,
  type Sorte,
} from "./remplacement";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Stock", chemin: "/stock" },
];

const LIEN = "font-semibold text-bleu underline underline-offset-4";

type Sens = "retirer" | "ajouter";
/** Ce qu'une ligne porte de plus : sa clé, le sens d'une correction, le site d'une ligne livrée. */
type Extra = { cle: number; sens: Sens; site: number | null };
type Ligne = LigneSaisie<Extra>;

const ID_MOTIF = "motif-modification";
const ID_DATE = "date-reelle";
const ID_REFERENCE = "reference";
const ID_MOTIF_DU_CORRIGE = "motif-du-corrige";

const SENS: Colonne[] = [{ entete: "Sens", className: "w-72" }];
const LIVREES: Colonne[] = [
  { entete: "Site" },
  { entete: "Quantité", className: "w-48" },
];

/**
 * Les lignes de l'original, telles qu'on les retape : celles de la livraison
 * (article et site de la ligne de commande), sinon les mouvements de
 * l'opération ; une quantité négative d'une correction se lit « retirer ».
 */
function lignesDeDepart(
  operation: Operation,
  livraison: Livraison | null,
): Ligne[] {
  if (livraison) {
    const unites = new Map(
      operation.lignes.map((ligne) => [ligne.article_id, ligne.unite]),
    );
    return livraison.lignes.map((ligne, rang) => ({
      cle: rang + 1,
      article: {
        id: ligne.article_id,
        code: ligne.article_code,
        nom: ligne.article_nom,
        unite: unites.get(ligne.article_id) ?? "",
        archive: false,
      },
      quantite: quantiteLisible(ligne.livre),
      sens: "ajouter",
      site: ligne.site_id,
    }));
  }
  return operation.lignes.map((ligne, rang) => {
    const retire = ligne.quantite.startsWith("-");
    return {
      cle: rang + 1,
      article: {
        id: ligne.article_id,
        code: ligne.code,
        nom: ligne.nom,
        unite: ligne.unite,
        archive: false,
      },
      quantite: quantiteLisible(
        retire ? ligne.quantite.slice(1) : ligne.quantite,
      ),
      sens: retire ? "retirer" : "ajouter",
      site: null,
    };
  });
}

/**
 * « Modifier » un document validé (E-19, ADR 0020) : la saisie de l'original,
 * pré-remplie, sa date réelle comprise, et le motif de la modification. Un
 * seul envoi écrit la contre-passation et le document corrigé ; l'écran ne
 * juge rien : le serveur réserve le geste au superutilisateur et dit ses
 * refus, sous le champ ou sous la ligne.
 */
export function ModifierOperation() {
  const { operationId } = useParams();
  const id = entierPositif(operationId);
  const operation = useOperation(id);
  const op = operation.data;
  const sorte = op ? sorteDe(op) : null;
  const livraisons = useLivraisons(
    sorte === "livraison" ? (op?.commande_id ?? 0) : 0,
  );
  const livraison =
    livraisons.data?.find((choix) => choix.operation_id === id) ?? null;

  const titre =
    op && sorte
      ? `${SORTES[sorte].titre} ${op.numero}`
      : "Modifier un document";
  const fil = op
    ? [
        ...FIL,
        {
          texte: `${natureLisible(op.nature)} ${op.numero}`,
          chemin: cheminDeLaFiche(op.id),
        },
      ]
    : FIL;

  let contenu;
  if (id === null) {
    contenu = (
      <Alert variant="refus">
        <p>Cette adresse ne désigne aucun document.</p>
      </Alert>
    );
  } else if (operation.isError && !op) {
    contenu = (
      <Alert variant="refus">
        <AlertTitle>Le document n'a pas pu être lu.</AlertTitle>
        <AlertDescription>{operation.error.message}</AlertDescription>
      </Alert>
    );
  } else if (!op) {
    contenu = <p role="status">Chargement du document…</p>;
  } else if (op.remplacee_par_id != null) {
    contenu = (
      <Alert>
        <AlertTitle>Ce document est déjà remplacé</AlertTitle>
        <AlertDescription>
          {op.numero} est remplacé par{" "}
          <Link to={cheminDeLaFiche(op.remplacee_par_id)} className={LIEN}>
            {op.remplacee_par_numero}
          </Link>{" "}
          : c'est ce document qui se modifie.
        </AlertDescription>
      </Alert>
    );
  } else if (!sorte) {
    contenu = (
      <Alert>
        <AlertTitle>Ce document ne se modifie pas à l'écran</AlertTitle>
        <AlertDescription>
          Revenir à{" "}
          <Link to={cheminDeLaFiche(op.id)} className={LIEN}>
            {op.numero}
          </Link>
          .
        </AlertDescription>
      </Alert>
    );
  } else if (sorte === "livraison" && !livraison) {
    contenu =
      livraisons.isPending && op.commande_id !== null ? (
        <p role="status">Chargement de la livraison…</p>
      ) : (
        <Alert variant="refus">
          <AlertTitle>La livraison n'a pas pu être lue.</AlertTitle>
          <AlertDescription>
            {livraisons.error?.message ??
              "Elle n'est pas dans les livraisons lues de sa commande."}
          </AlertDescription>
        </Alert>
      );
  } else {
    contenu = (
      <Formulaire
        key={op.id}
        operation={op}
        sorte={sorte}
        livraison={livraison}
      />
    );
  }

  return (
    <Page
      titre={titre}
      fil={fil}
      sousTitre={
        op && sorte
          ? `${op.numero} reste visible, marqué « remplacé par » : le serveur écrit sa contre-passation et le document corrigé.`
          : undefined
      }
    >
      {contenu}
    </Page>
  );
}

function Formulaire({
  operation,
  sorte,
  livraison,
}: {
  operation: Operation;
  sorte: Sorte;
  livraison: Livraison | null;
}) {
  const navigate = useNavigate();
  const requetes = useQueryClient();
  const sites = useSites();
  const textes = SORTES[sorte];
  const aujourdhui = jourABamako();

  const [depart] = useState(() => lignesDeDepart(operation, livraison));
  const derniereCle = useRef(depart.length);
  const saisie = useLignes<Extra>(
    () => ({ cle: (derniereCle.current += 1), sens: "retirer", site: null }),
    depart,
    (ligne) => ligne.cle,
  );
  const [motif, setMotif] = useState("");
  const [jour, setJour] = useState(() => jourDe(operation.date_reelle));
  const [reference, setReference] = useState(operation.reference);
  const [motifDuCorrige, setMotifDuCorrige] = useState(operation.motif);
  // Les champs retouchés depuis le dernier refus : leur message s'efface.
  const [retouches, setRetouches] = useState<ReadonlySet<string>>(new Set());
  const geste = useGeste((envoi: Envoi, cle: string) =>
    remplacer(operation.id, envoi, cle),
  );

  /** Les champs que le serveur peut nommer dans `champs`, dans l'ordre de l'écran. */
  const champs = [
    { nom: "date_reelle", id: ID_DATE, libelle: textes.date },
    ...(sorte === "entree"
      ? [{ nom: "reference", id: ID_REFERENCE, libelle: "Référence" }]
      : []),
    ...(sorte === "correction"
      ? [
          {
            nom: "motif_du_corrige",
            id: ID_MOTIF_DU_CORRIGE,
            libelle: "Motif de la correction",
          },
        ]
      : []),
    { nom: "motif", id: ID_MOTIF, libelle: "Motif de la modification" },
  ];
  const refusDuChamp = (nom: string) =>
    retouches.has(nom) ? undefined : geste.refus?.champs?.[nom];
  const retoucher = (nom: string) =>
    setRetouches((avant) =>
      avant.has(nom) ? avant : new Set([...avant, nom]),
    );

  const siteDeLaLigne = (ligne: Ligne) =>
    ligne.site === null ? null : nomDuSite(sites.data, ligne.site);
  const points: Point[] = [
    ...champs.flatMap((champ) => {
      const message = refusDuChamp(champ.nom);
      return message
        ? [{ cible: champ.id, texte: `${champ.libelle} : ${message}` }]
        : [];
    }),
    ...pointsDesLignes(saisie, siteDeLaLigne),
  ];
  // Un refus qui nomme un champ de l'écran se dit sous lui ; corrigé, il ne
  // revient pas en message général.
  const viseUnChamp = champs.some((champ) => geste.refus?.champs?.[champ.nom]);

  const conclure = (issue: Issue<Remplace>) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      const fait = issue.enregistre;
      // Le stock, les restes et les rapports ont changé : tout se relit, sauf la session.
      void requetes.invalidateQueries({
        predicate: (requete) => requete.queryKey[0] !== CLE_MOI[0],
      });
      void navigate(cheminDeLaFiche(fait.operation), {
        state: {
          annonce: annonceDuRemplacement(fait.original, fait.corrige),
        },
      });
      return;
    }
    saisie.montrerRefus(issue.refus, issue.envoyes);
    const premier = champs.find((champ) => issue.refus.champs?.[champ.nom]);
    if (premier) document.getElementById(premier.id)?.focus();
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (geste.figee) return;
    const date_reelle = dateDuCorrige(operation.date_reelle, jour);
    const lignes = saisie.lignes.map((ligne) => ({
      article: ligne.article.id,
      quantite: quantitePourEnvoi(ligne.quantite),
    }));
    const envoi: Envoi =
      sorte === "entree"
        ? { sorte, corps: { motif, date_reelle, reference, lignes } }
        : sorte === "correction"
          ? {
              sorte,
              corps: {
                motif,
                motif_du_corrige: motifDuCorrige,
                date_reelle,
                lignes: saisie.lignes.map((ligne, rang) => ({
                  article: ligne.article.id,
                  quantite:
                    (ligne.sens === "retirer" ? "-" : "") +
                    lignes[rang].quantite,
                })),
              },
            }
          : {
              sorte,
              livraison: livraison!.id,
              corps: {
                motif,
                date_reelle,
                lignes: saisie.lignes.map((ligne, rang) => ({
                  ...lignes[rang],
                  site: ligne.site,
                })),
                // Les retours d'une livraison ne se lisent par aucune route :
                // l'écran n'en envoie pas, le serveur refuse s'il y en a.
                retours: [],
              },
            };
    setRetouches(new Set());
    // Tout renvoi après un refus part sous une clé neuve (T763).
    conclure(
      await geste.envoyer(
        envoi,
        saisie.lignes.map((ligne) => ligne.cle),
        geste.refus !== null,
      ),
    );
  };

  /** Retire une ligne livrée ; le focus va à sa voisine, sinon au motif. */
  const retirerLaLigne = (cle: number) => {
    const rang = saisie.lignes.findIndex((ligne) => ligne.cle === cle);
    const voisine = saisie.lignes[rang + 1] ?? saisie.lignes[rang - 1];
    saisie.retirer(cle);
    document
      .getElementById(voisine ? idQuantite(voisine.cle) : ID_MOTIF)
      ?.focus();
  };

  const nombre = saisie.lignes.length;
  return (
    <form
      onSubmit={enregistrer}
      noValidate
      onKeyDown={retenirEntree}
      aria-label={`${textes.titre} ${operation.numero}`}
      className="space-y-5"
    >
      <RefusDeLaSaisie
        points={points}
        refus={geste.figee || !viseUnChamp ? geste.refus : null}
        figee={geste.figee}
        abandonnee={geste.abandonnee}
        geste="La modification"
        verifier="Vérifiez sur la fiche du document avant de la refaire."
      />
      <fieldset disabled={geste.figee} className="min-w-0 space-y-5">
        <Card className="@container">
          <h2 className="sr-only">Site, date et motif</h2>
          <div className="grid gap-4 @min-[40rem]:grid-cols-2 @min-[40rem]:items-start">
            <ValeurLue libelle="Site">
              {operation.site_nom} ({operation.site_code})
            </ValeurLue>
            <Champ
              id={ID_DATE}
              libelle={textes.date}
              erreur={refusDuChamp("date_reelle")}
              aide={
                /^\d{4}-\d{2}-\d{2}$/.test(jour) ? jourEnMots(jour) : undefined
              }
            >
              {(attributs) => (
                <Input
                  {...attributs}
                  type="date"
                  value={jour}
                  max={aujourdhui}
                  onChange={(evenement) => {
                    setJour(evenement.target.value);
                    retoucher("date_reelle");
                  }}
                />
              )}
            </Champ>
            {sorte === "entree" && (
              <Champ
                id={ID_REFERENCE}
                libelle="Référence"
                facultatif
                erreur={refusDuChamp("reference")}
                aide="Libre : provenance, numéro de conteneur, bon du transporteur."
                className="@min-[40rem]:col-span-2"
              >
                {(attributs) => (
                  <Input
                    {...attributs}
                    value={reference}
                    onChange={(evenement) => {
                      setReference(evenement.target.value);
                      retoucher("reference");
                    }}
                  />
                )}
              </Champ>
            )}
            {sorte === "correction" && (
              <Champ
                id={ID_MOTIF_DU_CORRIGE}
                libelle="Motif de la correction"
                erreur={refusDuChamp("motif_du_corrige")}
                aide="Celui de la correction corrigée ; il paraît au rapport des corrections."
                className="@min-[40rem]:col-span-2"
              >
                {(attributs) => (
                  <Textarea
                    {...attributs}
                    value={motifDuCorrige}
                    onChange={(evenement) => {
                      setMotifDuCorrige(evenement.target.value);
                      retoucher("motif_du_corrige");
                    }}
                  />
                )}
              </Champ>
            )}
            {sorte === "livraison" && operation.commande_numero && (
              <ValeurLue libelle="Commande" className="@min-[40rem]:col-span-2">
                {operation.commande_numero}
                {operation.client_nom ? `, ${operation.client_nom}` : ""}
              </ValeurLue>
            )}
            <Champ
              id={ID_MOTIF}
              libelle="Motif de la modification"
              erreur={refusDuChamp("motif")}
              aide="Obligatoire : pourquoi ce document est remplacé."
              className="@min-[40rem]:col-span-2"
            >
              {(attributs) => (
                <Textarea
                  {...attributs}
                  value={motif}
                  aria-required="true"
                  onChange={(evenement) => {
                    setMotif(evenement.target.value);
                    retoucher("motif");
                  }}
                />
              )}
            </Champ>
          </div>
        </Card>
        {sorte === "entree" && (
          <LignesDeSaisie saisie={saisie} titre={textes.lignes} />
        )}
        {sorte === "correction" && (
          <LignesDeSaisie
            saisie={saisie}
            titre={textes.lignes}
            colonnes={SENS}
            avantQuantite
            nettoyer={sansSigne}
            cases={(ligne) => [
              <fieldset key="sens" className="flex flex-wrap gap-x-4">
                <legend className="sr-only">
                  Sens de la correction de {ligne.article.nom}
                </legend>
                {(["retirer", "ajouter"] as const).map((sens) => (
                  <label
                    key={sens}
                    className="flex min-h-11 cursor-pointer items-center gap-2"
                  >
                    <input
                      type="radio"
                      name={`sens-${ligne.cle}`}
                      value={sens}
                      checked={ligne.sens === sens}
                      className="size-5 accent-bleu"
                      onChange={() => saisie.changer(ligne.cle, { sens })}
                    />
                    {sens === "retirer"
                      ? "Retirer du stock"
                      : "Ajouter au stock"}
                  </label>
                ))}
              </fieldset>,
            ]}
          />
        )}
        {sorte === "livraison" && (
          <TableLignes
            titre={textes.lignes}
            idTitre="titre-lignes"
            colonnes={LIVREES}
            pied={<strong>{articles(nombre)}</strong>}
            retirable
          >
            {saisie.lignes.map((ligne, rang) => {
              const id = idQuantite(ligne.cle);
              const erreur = saisie.erreurs.get(ligne.cle);
              const site = siteDeLaLigne(ligne) ?? "";
              return (
                <LigneTable
                  key={ligne.cle}
                  numero={rang + 1}
                  article={ligne.article}
                  colonnes={LIVREES}
                  erreur={erreur}
                  idErreur={`${id}-erreur`}
                  onRetirer={() => retirerLaLigne(ligne.cle)}
                  precision={site}
                  cases={[
                    <span key="site">{site}</span>,
                    <CaseQuantite
                      key="quantite"
                      id={id}
                      article={ligne.article}
                      valeur={ligne.quantite}
                      erreur={erreur}
                      idErreur={`${id}-erreur`}
                      libelle={`Quantité de ${ligne.article.nom}, en ${ligne.article.unite}, ${site}`}
                      champ={saisie.champQuantite(ligne.cle)}
                      onChange={(quantite) =>
                        saisie.changer(ligne.cle, { quantite })
                      }
                    />,
                  ]}
                />
              );
            })}
          </TableLignes>
        )}
      </fieldset>
      <BarreValidation
        resume={
          <>
            <strong>{articles(nombre)}</strong>, {operation.numero}
          </>
        }
      >
        {geste.figee ? (
          <BoutonsFiges
            envoi={geste.envoi}
            onReessayer={async () => conclure(await geste.reessayer())}
            onAbandonner={() => {
              geste.abandonner();
              // Enregistrée ou non : la fiche relue le dira.
              void requetes.invalidateQueries({
                queryKey: ["operation", operation.id],
              });
            }}
          />
        ) : (
          <Button type="submit" disabled={geste.envoi}>
            {geste.envoi ? "Enregistrement…" : "Enregistrer la modification"}
          </Button>
        )}
      </BarreValidation>
    </form>
  );
}
