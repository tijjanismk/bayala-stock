// Les filtres de la liste des retours (E-34). Aucune règle : chaque choix part
// au serveur avec « Afficher », qui seul le juge ; son refus d'un filtre
// (422 qui nomme le champ) s'écrit sous ce filtre.

import { useState } from "react";
import { MessageDeChamp } from "@/components/formulaire/Champ";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { Client } from "@/pages/commandes/commandes";
import { CAUSES } from "@/pages/commandes/liste-retours";
import { RechercheClient } from "@/pages/commandes/RechercheClient";
import { ChampArticle } from "@/rapports/ChampsMouvements";
import { useChoix } from "@/rapports/commun";
import {
  ChampAuteur,
  ChampJour,
  ChampMagasin,
  ChampMagasinEtEntrepots,
  FormulaireRapport,
  type Auteur,
} from "@/rapports/Filtres";
import { useArticleAttendu, type ArticleChoisi } from "@/rapports/journal";
import { CLASSES_CHOIX, TOUS, type Requete, type Site } from "@/stock/donnees";

export type ValeursRetours = {
  client: Client | null;
  site: string;
  /** Le magasin dont on veut aussi les entrepôts : son identifiant, ou vide. */
  magasin: string;
  depuis: string;
  jusqua: string;
  article: ArticleChoisi | null;
  commande: string;
  cause: string;
  /** L'identifiant de l'auteur, ou vide pour tout le monde. */
  auteur: string;
};

const SANS_FILTRE: ValeursRetours = {
  client: null,
  site: TOUS,
  magasin: "",
  depuis: "",
  jusqua: "",
  article: null,
  commande: "",
  cause: "",
  auteur: "",
};

export function FiltresRetours({
  sites,
  auteurs,
  erreurAuteurs,
  valeurs,
  connu,
  refus,
  onAfficher,
}: {
  sites: Site[] | undefined;
  /** Les auteurs que le filtre propose, lus du serveur. */
  auteurs: Auteur[] | undefined;
  /** Le message du serveur si la liste des auteurs n'a pas pu être lue. */
  erreurAuteurs: string | null;
  valeurs: ValeursRetours;
  /** L'article de l'adresse tel que le serveur l'a lu, s'il est arrivé. */
  connu?: { id: number; nom: string; code: string };
  /** Les messages du serveur par filtre refusé (`champs` d'un 422). */
  refus: Record<string, string>;
  onAfficher: (choix: Requete) => void;
}) {
  const [choix, changer] = useChoix(valeurs);
  const attendu = useArticleAttendu();
  // « Effacer les filtres » vide aussi le texte tapé dans les recherches du
  // client et de l'article, qui le gardent chez elles : elles repartent.
  const [tour, setTour] = useState(0);

  return (
    <FormulaireRapport
      onAfficher={() => {
        if (!attendu.verifier(choix.article)) return;
        onAfficher({
          client: choix.client?.id,
          site: choix.site,
          magasin: choix.magasin,
          depuis: choix.depuis,
          jusqua: choix.jusqua,
          article: choix.article?.id,
          commande: choix.commande.trim(),
          cause: choix.cause,
          auteur: choix.auteur,
        });
      }}
      apres={
        <Button
          type="button"
          variant="outline"
          className="sm:col-span-2 lg:col-span-1 lg:mt-7"
          onClick={() => {
            changer(SANS_FILTRE);
            attendu.taper("");
            setTour((avant) => avant + 1);
            onAfficher({});
          }}
        >
          Effacer les filtres
        </Button>
      }
    >
      <div key={`client-${tour}`} className="space-y-1 sm:col-span-2">
        <RechercheClient
          client={choix.client}
          erreur={refus.client}
          erreurAnnoncee={false}
          onChoisir={(client) => changer({ client })}
        />
        <p className="text-sm text-muted-foreground">
          Sans client choisi : tous les clients.
        </p>
      </div>
      <ChampMagasin
        id="retours-site"
        libelle="Site"
        sites={sites}
        valeur={choix.site}
        erreur={refus.site}
        onChange={(site) => changer({ site })}
      />
      <ChampMagasinEtEntrepots
        id="retours-magasin"
        sites={sites}
        valeur={choix.magasin}
        erreur={refus.magasin}
        onChange={(magasin) => changer({ magasin })}
      />
      <ChampJour
        id="retours-depuis"
        libelle="Du"
        valeur={choix.depuis}
        erreur={refus.depuis}
        onChange={(depuis) => changer({ depuis })}
      />
      <ChampJour
        id="retours-jusqua"
        libelle="Au"
        valeur={choix.jusqua}
        erreur={refus.jusqua}
        onChange={(jusqua) => changer({ jusqua })}
      />
      <ChampArticle
        key={`article-${tour}`}
        article={choix.article}
        connu={connu}
        attendu={attendu}
        onChoisir={(article) => changer({ article })}
      />
      <div className="space-y-1">
        <Label htmlFor="retours-commande">Numéro de commande</Label>
        <Input
          id="retours-commande"
          value={choix.commande}
          autoComplete="off"
          aria-invalid={refus.commande ? true : undefined}
          aria-describedby={
            refus.commande
              ? "retours-commande-erreur retours-commande-aide"
              : "retours-commande-aide"
          }
          onChange={(e) => changer({ commande: e.target.value })}
        />
        {refus.commande && (
          <MessageDeChamp id="retours-commande-erreur">
            {refus.commande}
          </MessageDeChamp>
        )}
        <p id="retours-commande-aide" className="text-sm text-muted-foreground">
          Par exemple CMD-42 ; une partie du numéro suffit.
        </p>
      </div>
      <div className="space-y-1">
        <Label htmlFor="retours-cause">Cause</Label>
        <select
          id="retours-cause"
          className={CLASSES_CHOIX}
          value={choix.cause}
          aria-invalid={refus.cause ? true : undefined}
          aria-describedby={refus.cause ? "retours-cause-erreur" : undefined}
          onChange={(e) => changer({ cause: e.target.value })}
        >
          <option value="">Toutes les causes</option>
          {Object.entries(CAUSES).map(([valeur, libelle]) => (
            <option key={valeur} value={valeur}>
              {libelle}
            </option>
          ))}
        </select>
        {refus.cause && (
          <MessageDeChamp id="retours-cause-erreur">
            {refus.cause}
          </MessageDeChamp>
        )}
      </div>
      <ChampAuteur
        id="retours-auteur"
        auteurs={auteurs}
        valeur={choix.auteur}
        erreurDeLecture={erreurAuteurs}
        erreur={refus.auteur}
        onChange={(auteur) => changer({ auteur })}
      />
    </FormulaireRapport>
  );
}
