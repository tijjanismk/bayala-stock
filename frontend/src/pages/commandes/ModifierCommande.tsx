import { useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api } from "@/api/client";
import { BandeauPoints } from "@/components/formulaire/BandeauPoints";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { ValeurLue } from "@/components/formulaire/Champ";
import { MessageRefus } from "@/components/formulaire/MessageEnvoi";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { nomAvecNature } from "@/lib/sites";
import { LectureEnEchec } from "@/pages/commandes/LectureEnEchec";
import { ChampReference, ID_REFERENCE } from "@/pages/commandes/ChampReference";
import {
  articleDeLaLigne,
  etapesDeModification,
  lignesDesignees,
  lireCommande,
  nomDeLaCommande,
  nomDuSiteDeLaLigne,
  quantiteDeDepart,
  refusDeLaReference,
  useCommande,
  useMagasinSansStockPropre,
  type Commande,
  type Etape,
  type LigneCommande,
} from "@/pages/commandes/commandes";
import { LignesCommande } from "@/pages/commandes/LignesCommande";
import {
  compteDesLignes,
  pointsDesLignes,
  type LigneParSite,
  type SiteDeLaLigne,
} from "@/pages/commandes/lignes";
import { lireRefus, retenirEntree } from "@/pages/saisie";
import { useLignes } from "@/pages/useLignes";
import { dateHeureLongue } from "@/stock/formats";

const FIL = [{ texte: "Accueil", chemin: "/" }];

function appeler(id: number, etape: Etape) {
  if (etape.genre === "reference") {
    return api.PATCH("/api/commandes/{commande_id}", {
      params: { path: { commande_id: id } },
      body: { reference: etape.reference },
    });
  }
  if (etape.genre === "ajout") {
    return api.POST("/api/commandes/{commande_id}/lignes", {
      params: { path: { commande_id: id } },
      body: {
        article: etape.article,
        quantite: etape.quantite,
        // Sans site : le serveur donne le sien à la ligne (ADR 0023, E-28).
        ...(etape.site === null ? {} : { site: etape.site }),
      },
    });
  }
  // La ligne se désigne par son article et son site (`?site=`, A-19, T640).
  const ligne = {
    path: { commande_id: id, article_id: etape.article },
    query: { site: etape.site },
  };
  if (etape.genre === "quantite") {
    return api.PATCH("/api/commandes/{commande_id}/lignes/{article_id}", {
      params: ligne,
      body: { quantite: etape.quantite },
    });
  }
  return api.POST("/api/commandes/{commande_id}/lignes/{article_id}/retrait", {
    params: ligne,
  });
}

/** Une ligne enregistrée, rouverte à l'écran : sa clé est son `id` (E-27). */
function ligneRouverte(commande: Commande, ligne: LigneCommande): LigneParSite {
  return {
    article: articleDeLaLigne(ligne),
    quantite: quantiteDeDepart(ligne.quantite),
    cle: ligne.id,
    site: ligne.site_id,
    nomDuSite: nomDuSiteDeLaLigne(commande, ligne),
  };
}

/**
 * Le site que le serveur a donné à chaque ligne saisie sans site, par la clé
 * de la ligne (E-28) : celui de la ligne enregistrée qu'elle désigne.
 */
function sitesRendus(
  commande: Commande,
  lignes: LigneParSite[],
): Map<number, Pick<SiteDeLaLigne, "site" | "nomDuSite">> {
  const designees = lignesDesignees(commande, lignes);
  const rendus = new Map<number, Pick<SiteDeLaLigne, "site" | "nomDuSite">>();
  lignes.forEach((ligne, rang) => {
    const enregistree = designees[rang];
    if (ligne.site === null && enregistree) {
      rendus.set(ligne.cle, {
        site: enregistree.site_id,
        nomDuSite: nomDuSiteDeLaLigne(commande, enregistree),
      });
    }
  });
  return rendus;
}

/**
 * Envoie une étape ; chaque route rend la commande telle qu'enregistrée.
 * Statut 0 : pas de réponse, l'étape est peut-être faite. Ne lève jamais.
 */
async function envoyerEtape(
  id: number,
  etape: Etape,
): Promise<{ commande: Commande } | { statut: number; error: unknown }> {
  try {
    const { data, error, response } = await appeler(id, etape);
    if (data && response.ok) return { commande: data };
    return { statut: response.status, error };
  } catch {
    return { statut: 0, error: null };
  }
}

type Arret =
  // `surLigne` : le refus est déjà dit sous sa ligne ou sous le champ de la référence.
  | { genre: "refus"; detail: string; faites: number; surLigne: boolean }
  | { genre: "figee"; detail: string }
  | { genre: "coupure"; relue: boolean }
  | { genre: "inchangee" };

/**
 * Modification d'une commande tant que rien n'est livré (E-3, H6, ADR 0008) :
 * l'écran de saisie rouvert avec ses lignes. Le client, le magasin et la date
 * ne changent pas : aucune route ne les modifie. Chaque ligne est celle d'un
 * article à un site (E-27, ADR 0022) : un article sur deux sites fait deux
 * lignes ; le site se lit, il ne se change pas ici (porteur, 2026-12-02).
 * Un article ajouté va au magasin (T790), sauf si le magasin ne vend pas son
 * propre stock (E-28, ADR 0023) : il part alors sans site, et la ligne montre
 * celui que le serveur lui donne.
 */
export function ModifierCommande() {
  const { commandeId } = useParams();
  const id = Number(commandeId);
  const commande = useCommande(id);
  const numero = commande.data?.numero;
  const titre = numero
    ? `Modifier la commande ${numero}`
    : "Modifier une commande";
  const fil = [
    ...FIL,
    { texte: nomDeLaCommande(numero), chemin: `/commandes/${id}` },
  ];

  // Une relecture en arrière-plan qui échoue garde la commande déjà lue
  // (TanStack relit au retour sur l'onglet) : l'erreur ne s'affiche que sans elle.
  if (
    !(Number.isInteger(id) && id > 0) ||
    (commande.isError && !commande.data)
  ) {
    return (
      <Page titre={titre} fil={FIL}>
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
  if (commande.data.figee_le) {
    return (
      <Page titre={titre} fil={fil}>
        <Figee id={id} />
      </Page>
    );
  }
  return (
    <Page titre={titre} fil={fil}>
      <Modification depart={commande.data} />
    </Page>
  );
}

function Figee({ id, detail }: { id: number; detail?: string }) {
  return (
    <Alert variant="attention">
      <AlertTitle>Cette commande ne se modifie plus</AlertTitle>
      <AlertDescription>
        {detail ??
          "Elle a une livraison ou une annulation. Un besoin en plus passe par une nouvelle commande."}{" "}
        <Link
          to={`/commandes/${id}`}
          className="text-bleu underline underline-offset-4"
        >
          Revenir à la commande
        </Link>
      </AlertDescription>
    </Alert>
  );
}

function Modification({ depart }: { depart: Commande }) {
  const navigate = useNavigate();
  const requetes = useQueryClient();
  // La commande telle que le serveur l'a rendue en dernier : chaque
  // enregistrement ne part que de ce qui diffère d'elle (T275).
  const [base, setBase] = useState(depart);
  const [envoi, setEnvoi] = useState(false);
  const [arret, setArret] = useState<Arret | null>(null);
  const enCours = useRef(false);
  const [reference, setReference] = useState(depart.reference ?? "");
  const [refusReference, setRefusReference] = useState<string | null>(null);
  // Une ligne lue garde son `id` pour clé ; une ligne ajoutée ici en reçoit une
  // négative, jamais celle d'une ligne lue, et va au magasin (T790) ; sans
  // site si le magasin ne vend pas son propre stock (E-28).
  const sansStockPropre = useMagasinSansStockPropre(depart.magasin_id);
  const compteur = useRef(0);
  const saisie = useLignes<SiteDeLaLigne>(
    () => ({
      cle: (compteur.current -= 1),
      site: sansStockPropre ? null : depart.magasin_id,
      nomDuSite: sansStockPropre
        ? null
        : nomAvecNature(depart.magasin_nom, "magasin"),
    }),
    depart.lignes.map((ligne) => ligneRouverte(depart, ligne)),
    (ligne) => ligne.cle,
  );

  const retenir = (lue: Commande) => {
    setBase(lue);
    requetes.setQueryData(["commandes", lue.id], lue);
  };

  const enregistrer = async (evenement: FormEvent) => {
    evenement.preventDefault();
    if (enCours.current || arret?.genre === "figee") return;
    // Une ligne partie sans site prend, dès que le serveur l'a enregistrée, le
    // site qu'il lui a donné : à l'écran, et pour les étapes d'après (E-28).
    let lignes = saisie.lignes;
    const adopter = (lue: Commande) => {
      const rendus = sitesRendus(lue, lignes);
      lignes = lignes.map((ligne) => ({
        ...ligne,
        ...rendus.get(ligne.cle),
      }));
      rendus.forEach((site, cle) => saisie.changer(cle, site, true));
    };
    adopter(base);
    const etapes = etapesDeModification(base, lignes, reference);
    saisie.montrerRefus(null, []);
    setRefusReference(null);
    if (!etapes.length) {
      setArret({ genre: "inchangee" });
      return;
    }
    enCours.current = true;
    setEnvoi(true);
    setArret(null);
    let courante = base;
    let faites = 0;
    try {
      for (const etape of etapes) {
        const reponse = await envoyerEtape(base.id, etape);
        if ("commande" in reponse) {
          faites += 1;
          courante = reponse.commande;
          retenir(reponse.commande);
          adopter(reponse.commande);
          continue;
        }
        const { statut, error } = reponse;
        if (statut === 0 || statut >= 500) {
          // Pas de réponse sûre : l'étape est peut-être faite. On relit la
          // commande ; le prochain enregistrement repart de ce qu'elle est.
          try {
            const relue = await lireCommande(base.id);
            retenir(relue);
            adopter(relue);
            setArret({ genre: "coupure", relue: true });
          } catch {
            setArret({ genre: "coupure", relue: false });
          }
          return;
        }
        const refus = lireRefus(statut, error);
        // Un 422 de la référence se dit sous son champ ; rien d'autre n'est
        // parti avant elle (c'est la première étape).
        if (etape.genre === "reference") {
          const surChamp = statut === 422;
          if (surChamp) {
            setRefusReference(refusDeLaReference(refus) ?? refus.detail);
            document.getElementById(ID_REFERENCE)?.focus();
          }
          setArret({
            genre: "refus",
            detail: refus.detail,
            faites,
            surLigne: surChamp,
          });
          return;
        }
        if (statut === 409) {
          setArret({ genre: "figee", detail: refus.detail });
          return;
        }
        // Un 422 juge la saisie de cette ligne : le refus va sous elle
        // (doublon, quantité). 401, 403 et 404 ne disent rien d'une ligne : en
        // tête seulement (relecture d'E-3, point 3).
        const sousLaLigne = {
          detail: refus.detail,
          lignes: new Map([[1, refus.detail]]),
        };
        let surLigne = false;
        // La ligne de l'étape : même article, même site (E-27) ; aucun site
        // pour un ajout parti sans (E-28).
        const vue = lignes.find(
          (ligne) =>
            ligne.article.id === etape.article && ligne.site === etape.site,
        );
        if (statut === 422 && etape.genre !== "retrait" && vue) {
          saisie.montrerRefus(sousLaLigne, [vue.cle]);
          surLigne = true;
        }
        // Un retrait refusé (la dernière ligne) : la ligne est encore
        // enregistrée, elle revient à l'écran avec sa quantité (point 4).
        const gardee = courante.lignes.find(
          (enregistree) =>
            enregistree.article_id === etape.article &&
            enregistree.site_id === etape.site,
        );
        if (statut === 422 && etape.genre === "retrait" && gardee) {
          const revenue = ligneRouverte(courante, gardee);
          saisie.inserer(revenue);
          saisie.montrerRefus(sousLaLigne, [revenue.cle]);
          surLigne = true;
        }
        setArret({ genre: "refus", detail: refus.detail, faites, surLigne });
        return;
      }
      navigate(`/commandes/${courante.id}`, {
        state: { message: `${nomDeLaCommande(courante.numero)} modifiée.` },
      });
    } finally {
      enCours.current = false;
      setEnvoi(false);
    }
  };

  if (arret?.genre === "figee") {
    return <Figee id={base.id} detail={arret.detail} />;
  }

  const points = [
    ...(refusReference
      ? [{ cible: ID_REFERENCE, texte: `Référence : ${refusReference}` }]
      : []),
    // Le point nomme le site de la ligne, comme à la saisie (T767).
    ...pointsDesLignes(saisie, (ligne) => ligne.nomDuSite),
  ];
  return (
    <form
      onSubmit={enregistrer}
      noValidate
      onKeyDown={retenirEntree}
      aria-label="Modification de la commande"
      className="space-y-5"
    >
      {/* Le bandeau compte les lignes refusées ; les autres arrêts (droit,
          coupure, rien de changé) restent des messages en tête (E-21). */}
      <BandeauPoints points={points} />
      {arret?.genre === "inchangee" && (
        <Alert>
          <AlertTitle>Rien n'a changé</AlertTitle>
          <AlertDescription>
            La commande est déjà enregistrée ainsi ; rien n'est envoyé.
          </AlertDescription>
        </Alert>
      )}
      {/* Un refus dit sous sa ligne n'est pas répété ici : seul ce qui est
          déjà enregistré reste à dire (E-21). */}
      {arret?.genre === "refus" && !(arret.surLigne && arret.faites === 0) && (
        <MessageRefus
          titre="Enregistrement arrêté"
          detail={`${arret.surLigne ? "" : `${arret.detail} `}${
            arret.faites === 0
              ? "Rien n'est enregistré."
              : arret.faites === 1
                ? "Le changement d'avant celui-ci est enregistré ; corrigez, puis enregistrez de nouveau."
                : `Les ${arret.faites} changements d'avant celui-ci sont enregistrés ; corrigez, puis enregistrez de nouveau.`
          }`}
        />
      )}
      {arret?.genre === "coupure" && (
        <Alert variant="attention">
          <AlertTitle>Réponse non reçue</AlertTitle>
          <AlertDescription>
            {arret.relue
              ? "La connexion a coupé pendant l'enregistrement. L'écran a relu la commande : enregistrez de nouveau, seul ce qui manque partira."
              : "La connexion a coupé pendant l'enregistrement, et la commande ne se relit pas. Rouvrez la commande avant de recommencer."}
          </AlertDescription>
        </Alert>
      )}
      {/* Pas de fieldset désactivé pendant l'envoi : le focus doit pouvoir
          aller à la ligne refusée ; un changement tapé pendant l'envoi partira
          au prochain enregistrement, comparé à la commande rendue (T275). */}
      <Card className="@container">
        <h2 className="sr-only">Client, magasin et date</h2>
        <div className="grid gap-4 @min-[40rem]:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
          <ValeurLue libelle="Client">
            <p>{base.client_nom}</p>
          </ValeurLue>
          <ValeurLue libelle="Magasin">
            <p>{base.magasin_nom}</p>
          </ValeurLue>
          <ValeurLue libelle="Date de la commande">
            <p>{dateHeureLongue(base.date_reelle)}</p>
          </ValeurLue>
        </div>
        <ChampReference
          valeur={reference}
          onChange={(texte) => {
            setReference(texte);
            setRefusReference(null);
          }}
          erreur={refusReference ?? undefined}
          className="@min-[40rem]:max-w-sm"
        />
        <p className="text-sm text-muted-foreground">
          Le client, le magasin et la date ne se changent pas.
        </p>
      </Card>
      <LignesCommande saisie={saisie} magasin={base.magasin_id} />
      <BarreValidation
        resume={
          <>
            <strong>{compteDesLignes(saisie.lignes)}</strong> pour{" "}
            {base.client_nom}
          </>
        }
      >
        <Button type="submit" disabled={envoi}>
          {envoi ? "Enregistrement…" : "Enregistrer les modifications"}
        </Button>
      </BarreValidation>
    </form>
  );
}
