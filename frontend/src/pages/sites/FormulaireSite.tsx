import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import { BarreValidation } from "@/components/formulaire/BarreValidation";
import { Champ, MessageDeChamp } from "@/components/formulaire/Champ";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { nomAvecNature } from "@/lib/sites";
import { useEnvoi } from "@/pages/referentiels/envoi";
import { exiger } from "@/pages/referentiels/erreurs";
import {
  MessageInchange,
  RefusDuFormulaire,
} from "@/pages/referentiels/Formulaire";
import {
  NATURES,
  useRafraichirSites,
  type Site,
  type SiteEnregistre,
} from "@/pages/sites/donnees";

const PREFIXE = "site";
type Nature = Site["nature"];

const LIBELLES_CREATION = {
  nature: "Nature",
  nom: "Nom",
  magasin: "Magasin de rattachement",
};
const CHAMPS_CREATION = Object.keys(LIBELLES_CREATION);
const LIBELLES_MODIFICATION = { nom: "Nom" };
const CHAMPS_MODIFICATION = Object.keys(LIBELLES_MODIFICATION);

/**
 * Création d'un site (E-13, refaite en E-22 : `formulaires/site.html`) :
 * la nature en boutons côte à côte, puis le nom et, pour un dépôt, son
 * magasin, en deux colonnes dès 768 px. Nom, nature, et pour un dépôt son magasin
 * choisi parmi les magasins actifs. Pas de code : le serveur le génère
 * (ADR 0017, M-16) et le rend, l'écran le montre ensuite. L'écran ne juge
 * rien : un dépôt sans magasin part tel quel, le serveur le refuse sous le
 * champ ; un refus sur un champ non affiché (le code) va en tête.
 */
export function NouveauSiteFormulaire({
  magasins,
  onEnregistre,
}: {
  /** Les magasins actifs, proposés pour rattacher un dépôt. */
  magasins: Site[];
  onEnregistre: (site: SiteEnregistre) => void;
}) {
  const [nom, setNom] = useState("");
  const [nature, setNature] = useState<Nature>("magasin");
  const [magasin, setMagasin] = useState("");
  const rafraichir = useRafraichirSites();

  const { refus, enCours, envoyer } = useEnvoi({
    cle: ["sites", "creation"],
    prefixe: PREFIXE,
    champs: CHAMPS_CREATION,
    envoyer: () =>
      exiger(
        api.POST("/api/sites", {
          body: {
            nom,
            nature,
            ...(nature === "depot"
              ? { magasin: magasin ? Number(magasin) : null }
              : {}),
          },
        }),
      ),
    apres: async (site: SiteEnregistre) => {
      await rafraichir();
      onEnregistre(site);
    },
  });

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault();
    envoyer();
  }

  const erreurNature = refus?.champs.nature;
  return (
    <form noValidate onSubmit={soumettre} className="space-y-5">
      <RefusDuFormulaire
        prefixe={PREFIXE}
        titre="Le site n'est pas enregistré."
        refus={refus}
        libelles={LIBELLES_CREATION}
      />
      <Card className="max-w-3xl">
        <fieldset
          className="min-w-0 space-y-1.5"
          aria-describedby={
            erreurNature ? `${PREFIXE}-nature-erreur` : undefined
          }
        >
          <legend className="mb-1.5 font-semibold">Nature</legend>
          <div className="flex flex-wrap gap-x-6">
            {(Object.keys(NATURES) as Nature[]).map((choix, rang) => (
              <label
                key={choix}
                className="flex min-h-11 cursor-pointer items-center gap-2"
              >
                <input
                  type="radio"
                  id={rang === 0 ? `${PREFIXE}-nature` : undefined}
                  name={`${PREFIXE}-nature`}
                  className="size-5 accent-bleu"
                  checked={nature === choix}
                  onChange={() => setNature(choix)}
                />
                {choix === "magasin"
                  ? "Magasin : livre les clients"
                  : "Dépôt : rattaché à un magasin"}
              </label>
            ))}
          </div>
          {erreurNature && (
            <MessageDeChamp id={`${PREFIXE}-nature-erreur`}>
              {erreurNature}
            </MessageDeChamp>
          )}
        </fieldset>
        <div className="grid gap-4 md:grid-cols-2 md:items-start">
          <Champ id={`${PREFIXE}-nom`} libelle="Nom" erreur={refus?.champs.nom}>
            {(attributs) => (
              <Input
                {...attributs}
                value={nom}
                onChange={(e) => setNom(e.target.value)}
                autoComplete="off"
              />
            )}
          </Champ>
          {/* Pas `required` dans le schéma, mais exigé pour un dépôt : le
              serveur le juge ; pas de « (facultatif) » (E-22). */}
          {nature === "depot" && (
            <Champ
              id={`${PREFIXE}-magasin`}
              libelle="Magasin de rattachement"
              erreur={refus?.champs.magasin}
            >
              {(attributs) => (
                <select
                  {...attributs}
                  value={magasin}
                  onChange={(e) => setMagasin(e.target.value)}
                  className="flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground"
                >
                  <option value="">Choisir un magasin</option>
                  {magasins.map((choix) => (
                    <option key={choix.id} value={choix.id}>
                      {choix.nom}
                    </option>
                  ))}
                </select>
              )}
            </Champ>
          )}
        </div>
      </Card>
      <BarreValidation
        resume={
          <strong className="text-foreground">
            {nom.trim()
              ? nomAvecNature(nom.trim(), nature)
              : `${NATURES[nature]}, nom à saisir`}
          </strong>
        }
      >
        <Button type="submit" disabled={enCours}>
          {enCours ? "Enregistrement…" : "Enregistrer le site"}
        </Button>
      </BarreValidation>
    </form>
  );
}

/**
 * Modification d'un site (E-13) : seul le nom se modifie ; code, nature et
 * magasin ne changent pas (A-14) et s'affichent en texte sur la fiche.
 */
export function NomDuSiteFormulaire({
  site,
  onEnregistre,
}: {
  site: Site;
  onEnregistre: (site: SiteEnregistre) => void;
}) {
  const [nom, setNom] = useState(site.nom);
  const [inchange, setInchange] = useState(false);
  const rafraichir = useRafraichirSites();

  const { refus, enCours, envoyer } = useEnvoi({
    cle: ["sites", "modification"],
    prefixe: PREFIXE,
    champs: CHAMPS_MODIFICATION,
    envoyer: () =>
      exiger(
        api.PATCH("/api/sites/{site_id}", {
          params: { path: { site_id: site.id } },
          body: { nom },
        }),
      ),
    apres: async (enregistre: SiteEnregistre) => {
      await rafraichir();
      onEnregistre(enregistre);
    },
  });

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault();
    const rien = nom === site.nom;
    setInchange(rien);
    if (!rien) envoyer();
  }

  return (
    <form noValidate onSubmit={soumettre} className="space-y-5">
      <RefusDuFormulaire
        prefixe={PREFIXE}
        titre="Le site n'est pas modifié."
        refus={refus}
        libelles={LIBELLES_MODIFICATION}
      />
      <MessageInchange visible={inchange} />
      <Card className="max-w-3xl">
        <div className="grid gap-4 md:grid-cols-2">
          <Champ id={`${PREFIXE}-nom`} libelle="Nom" erreur={refus?.champs.nom}>
            {(attributs) => (
              <Input
                {...attributs}
                value={nom}
                onChange={(e) => setNom(e.target.value)}
                autoComplete="off"
              />
            )}
          </Champ>
        </div>
      </Card>
      <BarreValidation
        fixe={false}
        resume={<strong className="text-foreground">{site.code}</strong>}
      >
        <Button type="submit" disabled={enCours}>
          {enCours ? "Enregistrement…" : "Enregistrer le site"}
        </Button>
      </BarreValidation>
    </form>
  );
}
