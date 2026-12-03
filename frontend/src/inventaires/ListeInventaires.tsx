import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import {
  Champ,
  MessageDeChamp,
  ValeurLue,
} from "@/components/formulaire/Champ";
import { BoutonsFiges } from "@/components/formulaire/MessageEnvoi";
import { RefusDeLaSaisie } from "@/components/formulaire/RefusDeLaSaisie";
import { useFocusSurLeRefus } from "@/components/formulaire/useFocusSurLeRefus";
import { TITRE_DE_BLOC } from "@/components/LienDeLigne";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import {
  messageDeLecture,
  useDroits,
  type Annonce,
} from "@/deplacements/donnees";
import {
  ETATS,
  cleDeLInventaire,
  peutCompter,
  useInventaires,
  type Filtre,
  type InventaireDetail,
  type InventaireResume,
} from "@/inventaires/donnees";
import { nomAvecNature } from "@/lib/sites";
import { cn } from "@/lib/utils";
import { articles } from "@/pages/commandes/commandes";
import { useGeste, type Issue } from "@/pages/useGeste";
import { CLASSES_CHOIX, entierPositif, nomDuSite } from "@/stock/donnees";
import { dateHeureCourte } from "@/stock/formats";

const FIL = [{ texte: "Accueil", chemin: "/" }];
const ID_SITE = "site-inventaire";

type CorpsOuverture = components["schemas"]["Ouverture"];

// Les inventaires ouverts d'abord : ce sont eux qui se comptent et se valident.
const ONGLETS: { etat: Filtre; texte: string; vide: string }[] = [
  {
    etat: "ouvert",
    texte: "Ouverts",
    vide: "Aucun inventaire ouvert sur ce site.",
  },
  { etat: "clos", texte: "Clos", vide: "Aucun inventaire clos sur ce site." },
  { etat: "tous", texte: "Tous", vide: "Aucun inventaire sur ce site." },
];

/** L'état demandé dans l'adresse (`?etat=`) ; les ouverts sinon. */
function etatDemande(texte: string | null): Filtre {
  return ONGLETS.find((onglet) => onglet.etat === texte)?.etat ?? "ouvert";
}

/** L'adresse de la liste pour ce site et cet état ; les valeurs par défaut n'y sont pas. */
function adresse(site: number | null, etat: Filtre): string {
  const parametres = new URLSearchParams();
  if (site !== null) parametres.set("site", String(site));
  if (etat !== "ouvert") parametres.set("etat", etat);
  const suite = parametres.toString();
  return suite ? `/inventaires?${suite}` : "/inventaires";
}

/** Ce qui s'est passé en dernier, en mots : ouvert ou clos, quand et par qui. */
function histoire(inventaire: InventaireResume): string {
  if (inventaire.etat === "clos" && inventaire.clos_le) {
    return `clos le ${dateHeureCourte(inventaire.clos_le)} par ${inventaire.clos_par ?? "?"}`;
  }
  return `ouvert le ${dateHeureCourte(inventaire.ouvert_le)} par ${inventaire.auteur}`;
}

/** « 3 articles comptés, dont 1 validé » : les deux nombres que rend le serveur. */
function comptes(inventaire: InventaireResume): string {
  const valides = inventaire.articles_valides;
  return `${articles(inventaire.articles)} ${inventaire.articles > 1 ? "comptés" : "compté"}, dont ${valides} ${valides > 1 ? "validés" : "validé"}`;
}

/**
 * Les inventaires d'un site (E-33, ADR 0025), un état à la fois : les ouverts
 * d'abord, puis les clos, ou tous. Le site est le site courant, ou celui de
 * l'adresse (`?site=`) ; le serveur filtre, trie (récents d'abord) et refuse un
 * site que je ne lis pas. « Ouvrir un inventaire » ouvre, sur ce site, un
 * comptage sans stock (clé d'idempotence, ADR 0007) et mène à sa fiche.
 */
export function ListeInventaires() {
  const [parametres] = useSearchParams();
  const navigate = useNavigate();
  const requetes = useQueryClient();
  const session = useSession();
  const sites = session?.moi.sites ?? [];
  const etat = etatDemande(parametres.get("etat"));
  const onglet = ONGLETS.find((choix) => choix.etat === etat)!;
  const siteId =
    entierPositif(parametres.get("site")) ?? session?.site?.id ?? null;
  const site = sites.find((choix) => choix.id === siteId);
  const inventaires = useInventaires(siteId, etat);
  const elements = inventaires.data?.elements ?? [];
  const total = inventaires.data?.total;
  // « Ouvrir » se montre à qui saisit, sur un site où il écrit (le serveur juge).
  const ouvrable = peutCompter(useDroits()) && site?.ecriture === true;

  const geste = useGeste<CorpsOuverture, InventaireDetail>((corps, cle) =>
    api.POST("/api/inventaires", {
      headers: { "Idempotency-Key": cle },
      body: corps,
    }),
  );
  // Le site du dernier envoi refusé : son refus ne suit pas un autre site.
  const [siteDuRefus, setSiteDuRefus] = useState<number | null>(null);
  const erreurSite =
    !geste.figee && siteDuRefus === siteId
      ? geste.refus?.champs?.site
      : undefined;
  const points = erreurSite
    ? [{ cible: ID_SITE, texte: `Site : ${erreurSite}` }]
    : [];
  useFocusSurLeRefus(geste.refus, geste.figee, points);
  // Un refus qui ne vise pas le site (droit, clé) reste dit en tête tant que
  // le site n'a pas changé ; celui du site est dit sous le champ.
  const refusGeneral =
    geste.figee || (siteDuRefus === siteId && !geste.refus?.champs?.site)
      ? geste.refus
      : null;

  const conclure = (issue: Issue<InventaireDetail>) => {
    if (!issue || !("enregistre" in issue)) return;
    const rendu = issue.enregistre;
    requetes.setQueryData(cleDeLInventaire(rendu.id), rendu);
    void requetes.invalidateQueries({ queryKey: ["inventaires", "liste"] });
    const annonce: Annonce = { message: `Inventaire ${rendu.numero} ouvert` };
    void navigate(`/inventaires/${rendu.id}`, { state: annonce });
  };

  const ouvrir = async () => {
    if (geste.figee || siteId === null) return;
    setSiteDuRefus(siteId);
    // Un refus n'écrit rien : le renvoi qui le suit part sous une clé neuve (T763).
    conclure(await geste.envoyer({ site: siteId }, [], geste.refus !== null));
  };

  const changerDeSite = (id: number) => void navigate(adresse(id, etat));

  return (
    <Page
      titre="Inventaires"
      fil={FIL}
      sousTitre="Le comptage d'un site, article par article ; le stock ne bouge qu'à la validation."
    >
      <RefusDeLaSaisie
        points={points}
        refus={refusGeneral}
        figee={geste.figee}
        abandonnee={geste.abandonnee}
        geste="L'ouverture"
        verifier="Regardez les inventaires ouverts du site avant de la refaire."
      />
      {siteId !== null && (
        <Card>
          <h2 className="sr-only">Site</h2>
          <fieldset disabled={geste.figee} className="min-w-0 sm:max-w-md">
            {sites.length > 1 || !site ? (
              <Champ id={ID_SITE} libelle="Site" erreur={erreurSite}>
                {(attributs) => (
                  <select
                    {...attributs}
                    value={siteId}
                    onChange={(evenement) =>
                      changerDeSite(Number(evenement.target.value))
                    }
                    className={CLASSES_CHOIX}
                  >
                    {sites.map((choix) => (
                      <option key={choix.id} value={choix.id}>
                        {nomAvecNature(choix.nom, choix.nature)}
                        {choix.archive ? " (archivé)" : ""}
                      </option>
                    ))}
                    {!site && (
                      <option value={siteId}>{nomDuSite(sites, siteId)}</option>
                    )}
                  </select>
                )}
              </Champ>
            ) : (
              <ValeurLue libelle="Site">
                <p
                  id={ID_SITE}
                  tabIndex={-1}
                  aria-describedby={
                    erreurSite ? `${ID_SITE}-erreur` : undefined
                  }
                >
                  {nomAvecNature(site.nom, site.nature)}
                </p>
                {erreurSite && (
                  <MessageDeChamp id={`${ID_SITE}-erreur`}>
                    {erreurSite}
                  </MessageDeChamp>
                )}
              </ValeurLue>
            )}
          </fieldset>
        </Card>
      )}
      <nav aria-label="État des inventaires">
        <ul className="flex flex-wrap gap-2">
          {ONGLETS.map((choix) => (
            <li key={choix.etat}>
              <Link
                to={adresse(entierPositif(parametres.get("site")), choix.etat)}
                aria-current={choix.etat === etat ? "page" : undefined}
                className={cn(
                  "inline-flex min-h-11 items-center rounded-md border px-3 py-2 font-semibold no-underline",
                  choix.etat === etat
                    ? "border-bleu bg-bleu-pale text-bleu-fonce"
                    : "border-input bg-card text-foreground hover:border-bleu hover:bg-bleu-pale",
                )}
              >
                {choix.texte}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      {inventaires.isPending ? (
        <p role="status">Chargement des inventaires…</p>
      ) : inventaires.isError ? (
        <Alert variant="refus">
          <AlertTitle>La liste ne se charge pas</AlertTitle>
          <AlertDescription>
            {messageDeLecture(inventaires.error)}
          </AlertDescription>
        </Alert>
      ) : elements.length === 0 ? (
        <p>{onglet.vide}</p>
      ) : (
        <Card className="gap-0 p-0">
          <ul aria-label={`Inventaires : ${onglet.texte.toLowerCase()}`}>
            {elements.map((inventaire) => (
              <li
                key={inventaire.id}
                className="border-b border-input last:border-b-0"
              >
                <Link
                  to={`/inventaires/${inventaire.id}`}
                  className="group flex min-h-11 flex-wrap items-center justify-between gap-x-3 gap-y-1 px-4 py-3 no-underline hover:bg-bleu-pale focus-visible:bg-bleu-pale"
                >
                  <span className="min-w-0">
                    <span className={`block ${TITRE_DE_BLOC}`}>
                      Inventaire {inventaire.numero}, {inventaire.site_nom}
                    </span>
                    <span className="block text-sm text-muted-foreground">
                      {histoire(inventaire)}, {comptes(inventaire)}
                    </span>
                  </span>
                  <span
                    className={cn(
                      "rounded-full border px-2 py-0.5 text-sm font-semibold",
                      ETATS[inventaire.etat].classe,
                    )}
                  >
                    {ETATS[inventaire.etat].mot}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}
      {total !== undefined && total > elements.length && (
        <p className="text-sm text-muted-foreground">
          Les {elements.length} inventaires les plus récents sur {total}.
        </p>
      )}
      {ouvrable && site && (
        <BarreValidation
          fixe={false}
          resume={<>Sur {nomAvecNature(site.nom, site.nature, false)}</>}
        >
          {geste.figee ? (
            <BoutonsFiges
              envoi={geste.envoi}
              onReessayer={async () => conclure(await geste.reessayer())}
              onAbandonner={() => {
                geste.abandonner();
                void requetes.invalidateQueries({
                  queryKey: ["inventaires", "liste"],
                });
              }}
            />
          ) : (
            <Button
              type="button"
              disabled={geste.envoi}
              onClick={() => void ouvrir()}
            >
              {geste.envoi ? "Ouverture…" : "Ouvrir un inventaire"}
            </Button>
          )}
        </BarreValidation>
      )}
    </Page>
  );
}
