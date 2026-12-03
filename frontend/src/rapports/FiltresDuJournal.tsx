// Les filtres du journal des mouvements peaufiné (E-32). Aucune règle : chaque
// choix part au serveur avec « Afficher » (T741), qui seul le juge. Les
// raccourcis de période remplissent « Du » et « Au » : leurs dates sont la
// seule chose que l'écran calcule (`journal.ts`).

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  CLASSES_CHOIX,
  nomDuSite,
  type Requete,
  type Site,
} from "@/stock/donnees";
import { natureLisible } from "@/stock/formats";
import { ChampArticle } from "./ChampsMouvements";
import { magasins, useChoix } from "./commun";
import {
  ChampGroupe,
  ChampJour,
  ChampMagasin,
  FormulaireRapport,
} from "./Filtres";
import {
  NATURES,
  periodeDuRaccourci,
  RACCOURCIS_DE_PERIODE,
  useArticleAttendu,
  type ArticleChoisi,
} from "./journal";

export type Auteur = { id: number; identifiant: string };

export type ValeursDuJournal = {
  site: string;
  /** Le magasin dont on veut aussi les entrepôts : son identifiant, ou vide. */
  magasin: string;
  article: ArticleChoisi | null;
  /** L'identifiant de l'auteur, ou vide pour tout le monde. */
  auteur: string;
  nature: string;
  depuis: string;
  jusqua: string;
  commande: string;
  reference: string;
  apresCoup: boolean;
  groupe: string;
};

export function FiltresDuJournal({
  sites,
  auteurs,
  erreurAuteurs,
  valeurs,
  groupes,
  connu,
  onAfficher,
}: {
  sites: Site[] | undefined;
  /** La liste servie par le serveur (A-27) ; absente tant qu'elle n'est pas lue. */
  auteurs: Auteur[] | undefined;
  erreurAuteurs: string | null;
  valeurs: ValeursDuJournal;
  groupes: { valeur: string; libelle: string }[];
  connu?: { id: number; nom: string; code: string };
  onAfficher: (choix: Requete) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const attendu = useArticleAttendu();
  const lesMagasins = magasins(sites);
  // Un choix de l'adresse absent de la liste lue garde son option : la liste
  // dit ce que l'écran demande, le serveur juge (comme `OptionsSites`).
  const magasinAbsent =
    choix.magasin !== "" &&
    !lesMagasins?.some((site) => String(site.id) === choix.magasin);
  const auteurAbsent =
    choix.auteur !== "" &&
    !auteurs?.some((auteur) => String(auteur.id) === choix.auteur);

  return (
    <FormulaireRapport
      onAfficher={() => {
        if (!attendu.verifier(choix.article)) return;
        onAfficher({
          site: choix.site,
          article: choix.article?.id,
          auteur: choix.auteur,
          nature: choix.nature,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
          magasin: choix.magasin,
          commande: choix.commande.trim(),
          reference: choix.reference.trim(),
          apres_coup: choix.apresCoup ? "true" : undefined,
          groupe: choix.groupe,
        });
      }}
    >
      <ChampMagasin
        id="journal-site"
        libelle="Site"
        sites={sites}
        valeur={choix.site}
        onChange={(site) => changer({ site })}
      />
      <div className="space-y-1">
        <Label htmlFor="journal-magasin">Magasin et ses entrepôts</Label>
        <select
          id="journal-magasin"
          className={CLASSES_CHOIX}
          value={choix.magasin}
          onChange={(e) => changer({ magasin: e.target.value })}
        >
          <option value="">Tous les magasins</option>
          {lesMagasins?.map((site) => (
            <option key={site.id} value={site.id}>
              {site.nom}
              {site.archive ? " (archivé)" : ""}
            </option>
          ))}
          {magasinAbsent && (
            <option value={choix.magasin}>
              {nomDuSite(sites, Number(choix.magasin))}
            </option>
          )}
        </select>
      </div>
      <div className="space-y-1">
        <Label htmlFor="journal-nature">Geste</Label>
        <select
          id="journal-nature"
          className={CLASSES_CHOIX}
          value={choix.nature}
          onChange={(e) => changer({ nature: e.target.value })}
        >
          <option value="">Tous les gestes</option>
          {NATURES.map((nature) => (
            <option key={nature} value={nature}>
              {natureLisible(nature)}
            </option>
          ))}
        </select>
      </div>
      <div className="space-y-1">
        <Label htmlFor="journal-auteur">Auteur</Label>
        <select
          id="journal-auteur"
          className={CLASSES_CHOIX}
          value={choix.auteur}
          aria-describedby={erreurAuteurs ? "journal-auteur-erreur" : undefined}
          onChange={(e) => changer({ auteur: e.target.value })}
        >
          <option value="">Tout le monde</option>
          {auteurs?.map((auteur) => (
            <option key={auteur.id} value={auteur.id}>
              {auteur.identifiant}
            </option>
          ))}
          {auteurAbsent && (
            <option value={choix.auteur}>Auteur n° {choix.auteur}</option>
          )}
        </select>
        {erreurAuteurs && (
          <p
            id="journal-auteur-erreur"
            role="alert"
            className="text-sm font-semibold text-refus"
          >
            La liste des auteurs n'a pas pu être lue. {erreurAuteurs}
          </p>
        )}
      </div>
      <ChampJour
        id="journal-depuis"
        libelle="Du"
        valeur={choix.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="journal-jusqua"
        libelle="Au"
        valeur={choix.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
      <div
        role="group"
        aria-labelledby="journal-raccourcis"
        aria-describedby="journal-raccourcis-aide"
        className="space-y-1 sm:col-span-2"
      >
        <p id="journal-raccourcis" className="font-semibold">
          Raccourcis de période
        </p>
        <div className="flex flex-wrap gap-2">
          {RACCOURCIS_DE_PERIODE.map((raccourci) => (
            <Button
              key={raccourci.cle}
              type="button"
              variant="outline"
              onClick={() =>
                changer(periodeDuRaccourci(raccourci.cle, new Date()))
              }
            >
              {raccourci.libelle}
            </Button>
          ))}
        </div>
        <p
          id="journal-raccourcis-aide"
          className="text-sm text-muted-foreground"
        >
          Un raccourci remplit « Du » et « Au » ; « Afficher » l'applique.
        </p>
      </div>
      <ChampArticle
        article={choix.article}
        connu={connu}
        attendu={attendu}
        onChoisir={(article) => changer({ article })}
      />
      <div className="space-y-1">
        <Label htmlFor="journal-commande">Numéro de commande</Label>
        <Input
          id="journal-commande"
          value={choix.commande}
          autoComplete="off"
          aria-describedby="journal-commande-aide"
          onChange={(e) => changer({ commande: e.target.value })}
        />
        <p id="journal-commande-aide" className="text-sm text-muted-foreground">
          Par exemple CMD-42.
        </p>
      </div>
      <div className="space-y-1">
        <Label htmlFor="journal-reference">Référence</Label>
        <Input
          id="journal-reference"
          value={choix.reference}
          autoComplete="off"
          aria-describedby="journal-reference-aide"
          onChange={(e) => changer({ reference: e.target.value })}
        />
        <p
          id="journal-reference-aide"
          className="text-sm text-muted-foreground"
        >
          Une partie du texte suffit.
        </p>
      </div>
      <label className="flex min-h-11 items-center gap-3 font-semibold sm:mt-7">
        <input
          type="checkbox"
          checked={choix.apresCoup}
          onChange={(e) => changer({ apresCoup: e.target.checked })}
          className="size-6 shrink-0 accent-primary"
        />
        Seulement les gestes saisis après coup
      </label>
      <ChampGroupe
        id="journal-groupe"
        options={groupes}
        valeur={choix.groupe}
        onChange={(groupe) => changer({ groupe })}
      />
    </FormulaireRapport>
  );
}
