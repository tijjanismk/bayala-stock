import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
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
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  ChoixDestination,
  ID_DESTINATION,
} from "@/deplacements/ChoixDestination";
import {
  cleDuDeplacement,
  messageDeLecture,
  nomDuLieu,
  useDestinations,
  type Annonce,
  type DeplacementDetail,
} from "@/deplacements/donnees";
import { articles } from "@/pages/commandes/commandes";
import { pointsDesLignes } from "@/pages/commandes/lignes";
import { LignesDeSaisie } from "@/pages/LignesDeSaisie";
import { quantitePourEnvoi, retenirEntree, type Site } from "@/pages/saisie";
import { useGeste, type Issue } from "@/pages/useGeste";
import { useLignes } from "@/pages/useLignes";
import { quantiteLisible } from "@/stock/formats";

const ID_ORIGINE = "origine";
const CLASSE_LISTE =
  "flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground";

type CorpsSaisi = components["schemas"]["DeplacementSaisi"];
type CorpsModifie = components["schemas"]["DeplacementModifie"];

/**
 * Ce que l'écran envoie. La destination manque tant qu'elle n'est pas choisie :
 * le corps part sans elle et le serveur dit « obligatoire » sous le champ
 * (comme la cause d'une annulation, T318) ; l'écran ne juge rien.
 */
type Corps = Omit<CorpsSaisi, "destination"> & { destination?: number };

/** Le site d'origine tel que l'écran le montre : choisi (création) ou lu (modification). */
type Origine = { id: number; nom: string; nature?: string };

/**
 * Le formulaire d'un déplacement en brouillon (E-29, ADR 0024) : origine,
 * destination, lignes au clavier, un seul bouton. Avec `sites`, il prépare un
 * brouillon (`POST`, clé d'idempotence, ADR 0007) ; avec `depart`, il modifie
 * la destination et les lignes d'un brouillon (`PATCH` : renvoyé, il donne le
 * même brouillon ; l'origine ne change pas). Aucun stock ne bouge : le serveur
 * juge les sites et les lignes ici, le stock à la validation.
 */
export function FormulaireDeplacement(
  props:
    | { sites: Site[]; depart?: undefined }
    | { depart: DeplacementDetail; sites?: undefined },
) {
  const { sites, depart } = props;
  const navigate = useNavigate();
  const requetes = useQueryClient();
  const lesDestinations = useDestinations();
  const [siteChoisi, setSiteChoisi] = useState<number>();
  const site = sites?.find((choix) => choix.id === siteChoisi) ?? sites?.[0];
  const origine: Origine = depart
    ? { id: depart.origine_id, nom: depart.origine_nom }
    : (site as Site);
  const [destination, setDestination] = useState(depart?.destination_id);
  // Les champs changés depuis le dernier refus : leur message ne revient pas.
  const [corriges, setCorriges] = useState<ReadonlySet<string>>(new Set());
  const saisie = useLignes(
    () => ({}),
    depart?.lignes.map((ligne) => ({
      article: {
        id: ligne.article_id,
        code: ligne.code,
        nom: ligne.nom,
        unite: ligne.unite,
        archive: false,
      },
      quantite: quantiteLisible(ligne.quantite),
    })),
  );
  const geste = useGeste<Corps, DeplacementDetail>((corps, cle) =>
    depart
      ? api.PATCH("/api/deplacements/{deplacement_id}", {
          params: { path: { deplacement_id: depart.id } },
          body: {
            destination: corps.destination,
            lignes: corps.lignes,
          } as CorpsModifie,
        })
      : api.POST("/api/deplacements", {
          headers: { "Idempotency-Key": cle },
          body: corps as CorpsSaisi,
        }),
  );

  // Les sites ouverts (ADR 0014), l'origine retirée ; une destination qui
  // n'est plus proposée (l'origine a changé) ne part pas.
  const destinations = (lesDestinations.data ?? []).filter(
    (choix) => choix.id !== origine.id,
  );
  const versSite = destinations.find((choix) => choix.id === destination);
  const envoyee = destination === origine.id ? undefined : destination;

  const refusDe = (champ: "origine" | "destination") =>
    geste.figee || corriges.has(champ)
      ? undefined
      : geste.refus?.champs?.[champ];
  const erreurOrigine = refusDe("origine");
  const erreurDestination = refusDe("destination");
  const corrige = (champ: string) =>
    setCorriges((avant) => new Set(avant).add(champ));

  const points = [
    ...(erreurOrigine
      ? [{ cible: ID_ORIGINE, texte: `Origine : ${erreurOrigine}` }]
      : []),
    ...(erreurDestination
      ? [{ cible: ID_DESTINATION, texte: `Destination : ${erreurDestination}` }]
      : []),
    ...pointsDesLignes(saisie),
  ];
  useFocusSurLeRefus(geste.refus, geste.figee, points);
  // Un refus dit sous son champ n'est pas répété en tête, même corrigé.
  const surChamp = Boolean(
    geste.refus?.champs?.origine || geste.refus?.champs?.destination,
  );

  const conclure = (issue: Issue<DeplacementDetail>) => {
    if (!issue) return;
    if ("enregistre" in issue) {
      const rendu = issue.enregistre;
      requetes.setQueryData(cleDuDeplacement(rendu.id), rendu);
      void requetes.invalidateQueries({ queryKey: ["deplacements", "liste"] });
      const annonce: Annonce = {
        message: depart
          ? `Déplacement ${rendu.numero} modifié`
          : `Brouillon ${rendu.numero} enregistré`,
      };
      void navigate(`/deplacements/${rendu.id}`, { state: annonce });
    } else saisie.montrerRefus(issue.refus, issue.envoyes);
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (geste.figee) return;
    setCorriges(new Set());
    const corps: Corps = {
      origine: origine.id,
      ...(envoyee === undefined ? {} : { destination: envoyee }),
      lignes: saisie.lignes.map((ligne) => ({
        article: ligne.article.id,
        quantite: quantitePourEnvoi(ligne.quantite),
      })),
    };
    const envoyes = saisie.lignes.map((ligne) => ligne.article.id);
    conclure(await geste.envoyer(corps, envoyes));
  };

  const nombre = saisie.lignes.length;
  return (
    <form
      onSubmit={enregistrer}
      noValidate
      onKeyDown={retenirEntree}
      aria-label={
        depart ? "Modification du déplacement" : "Saisie du déplacement"
      }
      className="space-y-5"
    >
      <RefusDeLaSaisie
        points={points}
        refus={geste.figee || !surChamp ? geste.refus : null}
        figee={geste.figee}
        abandonnee={geste.abandonnee}
        geste={depart ? "La modification" : "Le brouillon"}
        masculin={!depart}
        verifier={
          depart
            ? "Rouvrez le déplacement avant de la refaire."
            : "Vérifiez dans les déplacements avant de le refaire."
        }
      />
      <fieldset disabled={geste.figee} className="min-w-0 space-y-5">
        <Card className="@container">
          <h2 className="sr-only">Origine et destination</h2>
          <ChampOrigine
            sites={sites ?? []}
            origine={origine}
            erreur={erreurOrigine}
            onChange={(id) => {
              setSiteChoisi(id);
              corrige("origine");
            }}
          />
          <ChoixDestination
            sites={destinations}
            choisi={versSite?.id}
            charge={lesDestinations.isSuccess}
            panne={
              lesDestinations.isError
                ? messageDeLecture(lesDestinations.error)
                : undefined
            }
            erreur={erreurDestination}
            onChange={(id) => {
              setDestination(id);
              corrige("destination");
            }}
          />
        </Card>
        <LignesDeSaisie saisie={saisie} titre="Articles à déplacer" />
      </fieldset>
      <BarreValidation
        resume={
          <>
            <strong>{articles(nombre)}</strong>
            {versSite
              ? `, destination ${nomDuLieu(versSite.nom, versSite.nature)}`
              : ""}
          </>
        }
      >
        {geste.figee ? (
          <BoutonsFiges
            envoi={geste.envoi}
            onReessayer={async () => conclure(await geste.reessayer())}
            onAbandonner={() => {
              geste.abandonner();
              if (!depart) saisie.vider();
            }}
          />
        ) : (
          <Button type="submit" disabled={geste.envoi}>
            {geste.envoi
              ? "Enregistrement…"
              : depart
                ? "Enregistrer les modifications"
                : "Enregistrer le brouillon"}
          </Button>
        )}
      </BarreValidation>
    </form>
  );
}

/**
 * Le site d'où part la marchandise : une liste des sites où l'on écrit s'il y
 * en a plusieurs, sa valeur lue sinon (un seul site, ou un brouillon rouvert :
 * son origine ne se change pas). Le refus du serveur se dit dessous.
 */
function ChampOrigine({
  sites,
  origine,
  erreur,
  onChange,
}: {
  sites: Site[];
  origine: Origine;
  erreur?: string;
  onChange: (id: number) => void;
}) {
  if (sites.length > 1) {
    return (
      <Champ id={ID_ORIGINE} libelle="Origine" erreur={erreur}>
        {(attributs) => (
          <select
            {...attributs}
            value={origine.id}
            onChange={(evenement) => onChange(Number(evenement.target.value))}
            className={CLASSE_LISTE}
          >
            {sites.map((choix) => (
              <option key={choix.id} value={choix.id}>
                {nomDuLieu(choix.nom, choix.nature)}
              </option>
            ))}
          </select>
        )}
      </Champ>
    );
  }
  return (
    <ValeurLue libelle="Origine">
      <p
        id={ID_ORIGINE}
        tabIndex={-1}
        aria-describedby={erreur ? `${ID_ORIGINE}-erreur` : undefined}
      >
        {origine.nature ? nomDuLieu(origine.nom, origine.nature) : origine.nom}
      </p>
      {erreur && (
        <MessageDeChamp id={`${ID_ORIGINE}-erreur`}>{erreur}</MessageDeChamp>
      )}
    </ValeurLue>
  );
}
