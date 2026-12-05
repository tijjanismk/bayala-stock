import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import type { Point } from "@/components/formulaire/BandeauPoints";
import {
  Champ,
  MessageDeChamp,
  ValeurLue,
} from "@/components/formulaire/Champ";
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
import {
  articles,
  useCommande,
  type Commande,
} from "@/pages/commandes/commandes";
import { idQuantite } from "@/pages/commandes/lignes";
import { CAUSES } from "@/pages/commandes/livraison";
import { CAUSES_RETOUR, useLivraisons } from "@/pages/commandes/retour";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import {
  jourABamako,
  jourEnMots,
  quantitePourEnvoi,
  retenirEntree,
  sansSigne,
  type Article,
  type Refus,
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
  textesDe,
  useAnnulations,
  type Annulation,
  type Envoi,
  type Livraison,
  type Operation,
  type Remplace,
  type Retour,
  type Sorte,
} from "./remplacement";

const FIL = [
  { texte: "Accueil", chemin: "/" },
  { texte: "Stock", chemin: "/stock" },
];

const LIEN = "font-semibold text-bleu underline underline-offset-4";

type Sens = "retirer" | "ajouter";
/**
 * Ce qu'une ligne porte de plus : sa clé, le sens d'une correction, le site
 * d'une ligne livrée ou annulée, et, dans une livraison modifiée avec ses
 * retours, le retour dont elle est une ligne (`null` : le document lui-même).
 */
type Extra = {
  cle: number;
  sens: Sens;
  site: number | null;
  retour: number | null;
};
type Ligne = LigneSaisie<Extra>;

const ID_MOTIF = "motif-modification";
const ID_DATE = "date-reelle";
const ID_REFERENCE = "reference";
const ID_CAUSE = "cause";
const ID_MOTIF_DU_CORRIGE = "motif-du-corrige";
const idDateDuRetour = (retour: number) => `date-retour-${retour}`;

const SENS: Colonne[] = [{ entete: "Sens", className: "w-72" }];
const QUANTITE: Colonne = { entete: "Quantité", className: "w-48" };
const SITE: Colonne = { entete: "Site" };

/** Les documents lus pour pré-remplir, selon la sorte. */
type Lus = {
  livraison?: Livraison;
  retour?: Retour;
  annulation?: Annulation;
  commande?: Commande;
};

/**
 * Les lignes de l'original, telles qu'on les retape : celles de la livraison
 * (article et site de la ligne de commande) suivies de celles de ses retours
 * vivants, celles du retour, celles de l'annulation, sinon les mouvements de
 * l'opération ; une quantité négative d'une correction se lit « retirer ».
 * Le nom, le code et l'unité viennent de ce qui est lu : les mouvements de
 * l'opération, la livraison, la commande.
 */
function lignesDeDepart(
  operation: Operation,
  sorte: Sorte,
  { livraison, retour, annulation, commande }: Lus,
): Ligne[] {
  const connus = new Map<number, Article>();
  for (const ligne of livraison?.lignes ?? []) {
    connus.set(ligne.article_id, {
      id: ligne.article_id,
      code: ligne.article_code,
      nom: ligne.article_nom,
      unite: "",
      archive: false,
    });
  }
  for (const ligne of commande?.lignes ?? []) {
    connus.set(ligne.article_id, {
      id: ligne.article_id,
      code: ligne.article_code,
      nom: ligne.article_nom,
      unite: ligne.unite,
      archive: false,
    });
  }
  for (const ligne of operation.lignes) {
    connus.set(ligne.article_id, {
      id: ligne.article_id,
      code: ligne.code,
      nom: ligne.nom,
      unite: ligne.unite,
      archive: false,
    });
  }
  const article = (id: number): Article =>
    connus.get(id) ?? {
      id,
      code: "",
      nom: "Article inconnu",
      unite: "",
      archive: false,
    };
  let cle = 0;
  const ligne = (
    id: number,
    quantite: string,
    plus: Partial<Extra> = {},
  ): Ligne => ({
    cle: (cle += 1),
    article: article(id),
    quantite: quantiteLisible(quantite),
    sens: "ajouter",
    site: null,
    retour: null,
    ...plus,
  });

  if (sorte === "livraison" && livraison) {
    return [
      ...livraison.lignes.map((lue) =>
        ligne(lue.article_id, lue.livre, { site: lue.site_id }),
      ),
      ...(livraison.retours ?? []).flatMap((rendu) =>
        rendu.lignes.map((lue) =>
          ligne(lue.article_id, lue.quantite, { retour: rendu.id }),
        ),
      ),
    ];
  }
  if (sorte === "retour" && retour) {
    return retour.lignes.map((lue) => ligne(lue.article_id, lue.quantite));
  }
  if (sorte === "annulation" && annulation) {
    return annulation.lignes.map((lue) =>
      ligne(lue.article_id, lue.quantite, { site: lue.site_id }),
    );
  }
  return operation.lignes.map((lue) => {
    const retire = lue.quantite.startsWith("-");
    return ligne(
      lue.article_id,
      retire ? lue.quantite.slice(1) : lue.quantite,
      { sens: retire ? "retirer" : "ajouter" },
    );
  });
}

const ILLISIBLE: Partial<Record<Sorte, string>> = {
  livraison: "La livraison n'a pas pu être lue.",
  retour: "Le retour n'a pas pu être lu.",
  annulation: "L'annulation n'a pas pu être lue.",
};

/**
 * « Modifier » un document validé (E-19, E-35, ADR 0020) : la saisie de
 * l'original, pré-remplie, sa date réelle comprise, et le motif de la
 * modification. Un seul envoi écrit la contre-passation et le document
 * corrigé ; l'écran ne juge rien : le serveur réserve le geste au
 * superutilisateur et dit ses refus, sous le champ ou sous la ligne.
 *
 * Une livraison, un retour et une annulation se lisent dans leur commande
 * (A-28) : la livraison et ses retours vivants dans `GET …/livraisons`,
 * l'annulation dans `GET …/annulations`, par le `document_id` de l'opération.
 */
export function ModifierOperation() {
  const { operationId } = useParams();
  const id = entierPositif(operationId);
  const operation = useOperation(id);
  const op = operation.data;
  const sorte = op ? sorteDe(op) : null;
  const commandeId = op?.commande_id ?? 0;
  const parLivraisons = sorte === "livraison" || sorte === "retour";
  const livraisons = useLivraisons(parLivraisons ? commandeId : 0);
  const annulations = useAnnulations(commandeId, sorte === "annulation");
  const commande = useCommande(sorte === "annulation" ? commandeId : 0);

  const lus: Lus = {};
  if (sorte === "livraison") {
    lus.livraison = livraisons.data?.find((choix) => choix.operation_id === id);
  } else if (sorte === "retour" && op?.document_id != null) {
    lus.livraison = livraisons.data?.find((choix) =>
      choix.retours?.some((rendu) => rendu.id === op.document_id),
    );
    lus.retour = lus.livraison?.retours?.find(
      (rendu) => rendu.id === op.document_id,
    );
  } else if (sorte === "annulation" && op?.document_id != null) {
    lus.annulation = annulations.data?.find(
      (choix) => choix.id === op.document_id,
    );
    lus.commande = commande.data;
  }
  const lectures =
    sorte === "annulation"
      ? [annulations, commande]
      : parLivraisons
        ? [livraisons]
        : [];
  const lu =
    sorte === "livraison"
      ? lus.livraison
      : sorte === "retour"
        ? lus.retour
        : sorte === "annulation"
          ? lus.commande && lus.annulation
          : op;

  const titre =
    op && sorte
      ? `${textesDe(sorte).titre} ${op.numero}`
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
  } else if (!lu) {
    contenu =
      commandeId > 0 && lectures.some((lecture) => lecture.isPending) ? (
        <p role="status">Chargement du document…</p>
      ) : (
        <Alert variant="refus">
          <AlertTitle>{ILLISIBLE[sorte]}</AlertTitle>
          <AlertDescription>
            {lectures.find((lecture) => lecture.error)?.error?.message ??
              "Il manque aux documents lus de sa commande."}
          </AlertDescription>
        </Alert>
      );
  } else {
    contenu = <Formulaire key={op.id} operation={op} sorte={sorte} lus={lus} />;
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
  lus,
}: {
  operation: Operation;
  sorte: Sorte;
  lus: Lus;
}) {
  const navigate = useNavigate();
  const requetes = useQueryClient();
  const sites = useSites();
  const textes = textesDe(sorte);
  const aujourdhui = jourABamako();

  // Ce qui est lu à l'ouverture fait la saisie ; une relecture ne la défait pas.
  const [depart] = useState(() => ({
    lignes: lignesDeDepart(operation, sorte, lus),
    // Les retours vivants d'une livraison se remplacent avec elle (T620).
    retours: sorte === "livraison" ? (lus.livraison?.retours ?? []) : [],
    // L'id de la route : le retour d'abord, lu avec sa livraison.
    document: lus.retour?.id ?? lus.annulation?.id ?? lus.livraison?.id ?? 0,
    cause: lus.retour?.cause ?? lus.annulation?.cause ?? "",
  }));
  const { retours } = depart;
  const derniereCle = useRef(depart.lignes.length);
  const saisie = useLignes<Extra>(
    () => ({
      cle: (derniereCle.current += 1),
      sens: "retirer",
      site: null,
      retour: null,
    }),
    depart.lignes,
    (ligne) => ligne.cle,
  );
  const [motif, setMotif] = useState("");
  /** Le jour de chaque date de l'écran, par l'`id` de son champ. */
  const [jours, setJours] = useState<Record<string, string>>(() => ({
    [ID_DATE]: jourDe(operation.date_reelle),
    ...Object.fromEntries(
      retours.map((rendu) => [
        idDateDuRetour(rendu.id),
        jourDe(rendu.date_reelle),
      ]),
    ),
  }));
  const [reference, setReference] = useState(operation.reference);
  const [cause, setCause] = useState(depart.cause);
  const [motifDuCorrige, setMotifDuCorrige] = useState(operation.motif);
  // Les champs retouchés depuis le dernier refus, par leur `id` : leur message s'efface.
  const [retouches, setRetouches] = useState<ReadonlySet<string>>(new Set());
  // Les dates parties vides au dernier envoi, par l'`id` de leur champ.
  const [datesVides, setDatesVides] = useState<ReadonlySet<string>>(new Set());
  const geste = useGeste((envoi: Envoi, cle: string) =>
    remplacer(
      operation.id,
      envoi,
      cle,
      new Map(sites.data?.map((site) => [site.id, site.nature])),
    ),
  );

  const retoucher = (id: string) =>
    setRetouches((avant) => (avant.has(id) ? avant : new Set([...avant, id])));

  /** Les dates de l'écran, dans son ordre : celle du document, puis celle de chaque retour. */
  const dates = [
    { id: ID_DATE, libelle: textes.date as string },
    ...retours.map((rendu) => ({
      id: idDateDuRetour(rendu.id),
      libelle: `Date du retour ${rendu.numero}`,
    })),
  ];
  /**
   * Le serveur refuse une date par `champs.date_reelle`, sans dire laquelle
   * quand la livraison part avec ses retours (T963). L'écran n'envoie qu'une
   * date ISO ou une date vide : il montre le refus sous chaque date partie
   * vide ; aucune ne l'était, sous celle du document.
   */
  const datesVisees = (vides: ReadonlySet<string>) =>
    vides.size > 0 ? vides : new Set([ID_DATE]);
  const refusDeLaDate = (id: string) =>
    !retouches.has(id) && datesVisees(datesVides).has(id)
      ? geste.refus?.champs?.date_reelle
      : undefined;

  /** Les autres champs que le serveur peut nommer dans `champs`, dans l'ordre de l'écran. */
  const champs = [
    ...(sorte === "entree"
      ? [{ nom: "reference", id: ID_REFERENCE, libelle: "Référence" }]
      : []),
    ...(textes.causes
      ? [{ nom: "cause", id: ID_CAUSE, libelle: "Cause" }]
      : []),
    ...(textes.motif
      ? [
          {
            nom: "motif_du_corrige",
            id: ID_MOTIF_DU_CORRIGE,
            libelle: textes.motif,
          },
        ]
      : []),
    { nom: "motif", id: ID_MOTIF, libelle: "Motif de la modification" },
  ];
  const refusDuChamp = (nom: string, id: string) =>
    retouches.has(id) ? undefined : geste.refus?.champs?.[nom];

  const siteDeLaLigne = (ligne: Ligne) =>
    ligne.site === null ? null : nomDuSite(sites.data, ligne.site);
  /** Les lignes du document (`null`) ou d'un de ses retours, dans l'ordre de l'écran. */
  const lignesDe = (retour: number | null) =>
    saisie.lignes.filter((ligne) => ligne.retour === retour);
  const pointsDesLignes = (rendu: Retour | null): Point[] =>
    lignesDe(rendu?.id ?? null).flatMap((ligne, rang) => {
      const erreur = saisie.erreurs.get(ligne.cle);
      const site = siteDeLaLigne(ligne);
      const debut = rendu ? `Retour ${rendu.numero}, ligne` : "Ligne";
      return erreur
        ? [
            {
              cible: idQuantite(ligne.cle),
              texte: `${debut} ${rang + 1}, ${ligne.article.nom}${site ? `, ${site}` : ""} : ${erreur}`,
            },
          ]
        : [];
    });
  const pointDeLaDate = ({ id, libelle }: (typeof dates)[number]): Point[] => {
    const message = refusDeLaDate(id);
    // Aucune date n'est partie vide : le serveur ne dit pas laquelle il refuse.
    const nom =
      retours.length > 0 && datesVides.size === 0
        ? `${libelle} ou d'un de ses retours`
        : libelle;
    return message ? [{ cible: id, texte: `${nom} : ${message}` }] : [];
  };
  const points: Point[] = [
    ...pointDeLaDate(dates[0]),
    ...champs.flatMap((champ) => {
      const message = refusDuChamp(champ.nom, champ.id);
      return message
        ? [{ cible: champ.id, texte: `${champ.libelle} : ${message}` }]
        : [];
    }),
    ...pointsDesLignes(null),
    ...retours.flatMap((rendu, rang) => [
      ...pointDeLaDate(dates[rang + 1]),
      ...pointsDesLignes(rendu),
    ]),
  ];
  // Un refus qui nomme un champ de l'écran se dit sous lui ; corrigé, il ne
  // revient pas en message général. Les lignes d'un retour, de même.
  const vise = (refus: Refus | null) =>
    !!refus &&
    (!!refus.champs?.date_reelle ||
      champs.some((champ) => refus.champs?.[champ.nom]) ||
      (refus.retours?.size ?? 0) > 0);

  /**
   * Les refus de ligne, par rang dans l'envoi entier : le serveur donne le
   * rang d'une ligne du document, ou, avec `retour`, son rang dans les lignes
   * de ce retour (T925). `envoyes` : les clés parties, le document d'abord.
   */
  const refusParRang = (refus: Refus, envoyes: number[]) => {
    const retourDe = new Map(
      saisie.lignes.map((ligne) => [ligne.cle, ligne.retour]),
    );
    const rangsDe = (retour: number | null) =>
      envoyes.flatMap((cle, rang) =>
        retourDe.get(cle) === retour ? [rang + 1] : [],
      );
    const tous = new Map<number, string>();
    const placer = (retour: number | null, lignes: Map<number, string>) => {
      const rangs = rangsDe(retour);
      lignes.forEach((message, rang) => {
        const global = rangs[rang - 1];
        if (global !== undefined) tous.set(global, message);
      });
    };
    placer(null, refus.lignes);
    refus.retours?.forEach((lignes, retour) => placer(retour, lignes));
    return tous;
  };

  const conclure = (issue: Issue<Remplace>, vides = datesVides) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      const fait = issue.enregistre;
      // Le stock, les restes et les rapports ont changé : tout se relit, sauf la session.
      void requetes.invalidateQueries({
        predicate: (requete) => requete.queryKey[0] !== CLE_MOI[0],
      });
      void navigate(cheminDeLaFiche(fait.operation), {
        state: {
          annonce: annonceDuRemplacement(
            fait.original,
            fait.corrige,
            textes.masculin,
          ),
          // Le stock écrit sous zéro, dit par le serveur : il suit l'annonce (ADR 0027).
          negatifs: fait.negatifs,
        },
      });
      return;
    }
    const { refus } = issue;
    saisie.montrerRefus(
      { ...refus, lignes: refusParRang(refus, issue.envoyes) },
      issue.envoyes,
    );
    // Le focus va au premier point : un champ refusé passe avant une ligne.
    const visees = datesVisees(vides);
    const premier = [
      ...(refus.champs?.date_reelle && visees.has(ID_DATE) ? [ID_DATE] : []),
      ...champs.flatMap((champ) =>
        refus.champs?.[champ.nom] ? [champ.id] : [],
      ),
      ...(refus.champs?.date_reelle
        ? dates.slice(1).flatMap(({ id }) => (visees.has(id) ? [id] : []))
        : []),
    ][0];
    if (premier) document.getElementById(premier)?.focus();
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (geste.figee) return;
    const date_reelle = dateDuCorrige(operation.date_reelle, jours[ID_DATE]);
    const paire = (ligne: Ligne) => ({
      article: ligne.article.id,
      quantite: quantitePourEnvoi(ligne.quantite),
    });
    const avecSite = (ligne: Ligne) => ({ ...paire(ligne), site: ligne.site });
    const duDocument = lignesDe(null);
    const idDuDocument = depart.document;
    let envoi: Envoi;
    if (sorte === "entree") {
      envoi = {
        sorte,
        corps: { motif, date_reelle, reference, lignes: duDocument.map(paire) },
      };
    } else if (sorte === "correction") {
      envoi = {
        sorte,
        corps: {
          motif,
          motif_du_corrige: motifDuCorrige,
          date_reelle,
          lignes: duDocument.map((ligne) => ({
            article: ligne.article.id,
            quantite:
              (ligne.sens === "retirer" ? "-" : "") + paire(ligne).quantite,
          })),
        },
      };
    } else if (sorte === "retour") {
      envoi = {
        sorte,
        document: idDuDocument,
        corps: {
          motif,
          motif_du_corrige: motifDuCorrige,
          date_reelle,
          // Une cause que l'écran ne connaît pas ne part pas : le serveur garde celle de l'original.
          cause: CAUSES_RETOUR.find((choix) => choix.valeur === cause)?.valeur,
          lignes: duDocument.map(paire),
        },
      };
    } else if (sorte === "annulation") {
      envoi = {
        sorte,
        document: idDuDocument,
        corps: {
          motif,
          motif_du_corrige: motifDuCorrige,
          date_reelle,
          cause: CAUSES.find((choix) => choix.valeur === cause)?.valeur,
          lignes: duDocument.map(avecSite),
        },
      };
    } else {
      envoi = {
        sorte,
        document: idDuDocument,
        corps: {
          motif,
          date_reelle,
          lignes: duDocument.map(avecSite),
          // Un retour corrigé par retour vivant, chacun avec sa date et ses
          // lignes ; sa cause et son motif restent ceux du retour remplacé.
          retours: retours.map((rendu) => ({
            retour: rendu.id,
            date_reelle: dateDuCorrige(
              rendu.date_reelle,
              jours[idDateDuRetour(rendu.id)],
            ),
            lignes: lignesDe(rendu.id).map(paire),
          })),
        },
      };
    }
    const vides = new Set(dates.flatMap(({ id }) => (jours[id] ? [] : [id])));
    setDatesVides(vides);
    setRetouches(new Set());
    const envoyes = [
      ...duDocument,
      ...retours.flatMap((rendu) => lignesDe(rendu.id)),
    ].map((ligne) => ligne.cle);
    // Tout renvoi après un refus part sous une clé neuve (T763).
    conclure(await geste.envoyer(envoi, envoyes, geste.refus !== null), vides);
  };

  /** Retire une ligne fixe ; le focus va à sa voisine du même tableau, sinon au motif. */
  const retirerLaLigne = (ligne: Ligne) => {
    const voisines = lignesDe(ligne.retour);
    const rang = voisines.indexOf(ligne);
    const voisine = voisines[rang + 1] ?? voisines[rang - 1];
    saisie.retirer(ligne.cle);
    document
      .getElementById(voisine ? idQuantite(voisine.cle) : ID_MOTIF)
      ?.focus();
  };

  /** Une date de l'écran : pré-remplie, modifiable, son refus dessous. */
  const champDate = ({ id, libelle }: (typeof dates)[number]) => {
    const jour = jours[id];
    return (
      <Champ
        id={id}
        libelle={libelle}
        erreur={refusDeLaDate(id)}
        aide={/^\d{4}-\d{2}-\d{2}$/.test(jour) ? jourEnMots(jour) : undefined}
      >
        {(attributs) => (
          <Input
            {...attributs}
            type="date"
            value={jour}
            max={aujourdhui}
            onChange={(evenement) => {
              setJours((avant) => ({ ...avant, [id]: evenement.target.value }));
              retoucher(id);
            }}
          />
        )}
      </Champ>
    );
  };

  /**
   * Les lignes fixes d'un document d'une commande (livraison, retour,
   * annulation) ou d'un retour de la livraison : celles de l'original, la
   * quantité modifiable, la ligne retirable, sans ajout d'article (T955).
   */
  const tableDesLignes = (titre: string, rendu: Retour | null) => {
    const lignes = lignesDe(rendu?.id ?? null);
    const avecSite = lignes.some((ligne) => ligne.site !== null);
    const colonnes = avecSite ? [SITE, QUANTITE] : [QUANTITE];
    return (
      <TableLignes
        titre={titre}
        idTitre={rendu ? `titre-lignes-retour-${rendu.id}` : "titre-lignes"}
        colonnes={colonnes}
        pied={<strong>{articles(lignes.length)}</strong>}
        retirable
      >
        {lignes.map((ligne, rang) => {
          const id = idQuantite(ligne.cle);
          const erreur = saisie.erreurs.get(ligne.cle);
          const site = siteDeLaLigne(ligne);
          const precision = rendu ? `retour ${rendu.numero}` : site;
          const { nom, unite } = ligne.article;
          return (
            <LigneTable
              key={ligne.cle}
              numero={rang + 1}
              article={ligne.article}
              colonnes={colonnes}
              erreur={erreur}
              idErreur={`${id}-erreur`}
              onRetirer={() => retirerLaLigne(ligne)}
              precision={precision ?? undefined}
              cases={[
                ...(avecSite ? [<span key="site">{site}</span>] : []),
                <CaseQuantite
                  key="quantite"
                  id={id}
                  article={ligne.article}
                  valeur={ligne.quantite}
                  erreur={erreur}
                  idErreur={`${id}-erreur`}
                  libelle={`Quantité de ${nom}${unite ? `, en ${unite}` : ""}${precision ? `, ${precision}` : ""}`}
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
    );
  };

  const refusDeLaCause = refusDuChamp("cause", ID_CAUSE);
  const nombre = lignesDe(null).length;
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
        refus={geste.figee || !vise(geste.refus) ? geste.refus : null}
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
            {champDate(dates[0])}
            {sorte === "entree" && (
              <Champ
                id={ID_REFERENCE}
                libelle="Référence"
                facultatif
                erreur={refusDuChamp("reference", ID_REFERENCE)}
                aide="Libre : provenance, numéro de conteneur, bon du transporteur."
                className="@min-[40rem]:col-span-2"
              >
                {(attributs) => (
                  <Input
                    {...attributs}
                    value={reference}
                    onChange={(evenement) => {
                      setReference(evenement.target.value);
                      retoucher(ID_REFERENCE);
                    }}
                  />
                )}
              </Champ>
            )}
            {operation.commande_numero && (
              <ValeurLue libelle="Commande" className="@min-[40rem]:col-span-2">
                {operation.commande_numero}
                {operation.client_nom ? `, ${operation.client_nom}` : ""}
                {lus.retour ? `, livraison ${lus.retour.livraison_numero}` : ""}
              </ValeurLue>
            )}
            {textes.causes && (
              <fieldset
                className="min-w-0 space-y-1 @min-[40rem]:col-span-2"
                aria-describedby={
                  refusDeLaCause ? `${ID_CAUSE}-erreur` : undefined
                }
              >
                <legend className="font-semibold">Cause</legend>
                {textes.causes.map((choix, rang) => (
                  <label
                    key={choix.valeur}
                    className="flex min-h-11 cursor-pointer items-center gap-2"
                  >
                    <input
                      type="radio"
                      id={rang === 0 ? ID_CAUSE : undefined}
                      name="cause"
                      value={choix.valeur}
                      className="size-5 accent-bleu"
                      checked={cause === choix.valeur}
                      onChange={() => {
                        setCause(choix.valeur);
                        retoucher(ID_CAUSE);
                      }}
                    />
                    {choix.texte}
                  </label>
                ))}
                {refusDeLaCause && (
                  <MessageDeChamp id={`${ID_CAUSE}-erreur`}>
                    {refusDeLaCause}
                  </MessageDeChamp>
                )}
              </fieldset>
            )}
            {textes.motif && (
              <Champ
                id={ID_MOTIF_DU_CORRIGE}
                libelle={textes.motif}
                erreur={refusDuChamp("motif_du_corrige", ID_MOTIF_DU_CORRIGE)}
                aide="Celui du document ; le corrigé le garde."
                className="@min-[40rem]:col-span-2"
              >
                {(attributs) => (
                  <Textarea
                    {...attributs}
                    value={motifDuCorrige}
                    onChange={(evenement) => {
                      setMotifDuCorrige(evenement.target.value);
                      retoucher(ID_MOTIF_DU_CORRIGE);
                    }}
                  />
                )}
              </Champ>
            )}
            <Champ
              id={ID_MOTIF}
              libelle="Motif de la modification"
              erreur={refusDuChamp("motif", ID_MOTIF)}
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
                    retoucher(ID_MOTIF);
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
        {sorte !== "entree" &&
          sorte !== "correction" &&
          tableDesLignes(textes.lignes, null)}
        {retours.length > 0 && (
          <p>
            Cette livraison a {retours.length}{" "}
            {retours.length > 1 ? "retours" : "retour"} : le serveur{" "}
            {retours.length > 1 ? "les" : "le"} remplace avec elle. Chacun garde
            sa cause et son motif ; sa date et ses quantités se corrigent ici.
          </p>
        )}
        {retours.map((rendu, rang) => (
          <section
            key={rendu.id}
            aria-labelledby={`titre-retour-${rendu.id}`}
            className="min-w-0 space-y-3"
          >
            <Card>
              <h2 id={`titre-retour-${rendu.id}`} className="text-lg font-bold">
                Retour {rendu.numero}
              </h2>
              <p className="break-words">
                {CAUSES_RETOUR.find((choix) => choix.valeur === rendu.cause)
                  ?.texte ?? rendu.cause}
                . Motif : {rendu.motif || "aucun"}.
              </p>
              {champDate(dates[rang + 1])}
            </Card>
            {tableDesLignes(`Articles rendus, ${rendu.numero}`, rendu)}
          </section>
        ))}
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
