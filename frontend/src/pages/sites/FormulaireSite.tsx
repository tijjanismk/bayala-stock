import { useState, type FormEvent } from "react";
import { api } from "@/api/client";
import type { components } from "@/api/schema";
import { Icone } from "@/components/Icone";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { useEnvoi } from "@/pages/referentiels/envoi";
import { exiger } from "@/pages/referentiels/erreurs";
import {
  BarreValidation,
  ChampTexte,
  MessageInchange,
  MessageRefus,
} from "@/pages/referentiels/Formulaire";
import {
  NATURES,
  useRafraichirSites,
  type Site,
  type SiteEnregistre,
} from "@/pages/sites/donnees";

const PREFIXE = "site";
type Nature = Site["nature"];
type SiteCreation = components["schemas"]["SiteCreation"];

/** Refus du serveur sous un champ qui n'est pas un `ChampTexte`. */
function ErreurDuChamp({
  champ,
  message,
}: {
  champ: string;
  message?: string;
}) {
  if (!message) return null;
  return (
    <span
      id={`erreur-${PREFIXE}-${champ}`}
      role="alert"
      className="flex items-start gap-1.5 font-semibold text-refus"
    >
      <Icone nom="alerte" className="size-5" />
      {message}
    </span>
  );
}

/**
 * Création d'un site (E-13) : nom, nature, et pour un dépôt son magasin
 * choisi parmi les magasins actifs. Pas de code : le serveur le génère
 * (ADR 0017, M-16) et le rend, l'écran le montre ensuite. L'écran ne juge
 * rien : un dépôt sans magasin part tel quel, le serveur le refuse sous le
 * champ ; un refus sur un champ non affiché (le code) va en tête.
 */
const CHAMPS_CREATION = ["nom", "nature", "magasin"];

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
            // Contrat de M-16 : sans code. Les types d'A-14 l'exigent encore ;
            // le transtypage tombera avec `npm run api` après M-16.
          } as SiteCreation,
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

  const decritNature = refus?.champs.nature
    ? `erreur-${PREFIXE}-nature`
    : undefined;
  const decritMagasin = refus?.champs.magasin
    ? `erreur-${PREFIXE}-magasin`
    : undefined;

  return (
    <form noValidate onSubmit={soumettre} className="space-y-5">
      <MessageRefus
        prefixe={PREFIXE}
        titre="Le site n'est pas enregistré."
        refus={refus}
        champsAffiches={CHAMPS_CREATION}
      />
      <Card className="max-w-xl">
        <fieldset className="space-y-1" aria-describedby={decritNature}>
          <legend className="font-semibold">Nature</legend>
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
          <ErreurDuChamp champ="nature" message={refus?.champs.nature} />
        </fieldset>
        {nature === "depot" && (
          <div className="flex flex-col gap-1.5">
            <Label htmlFor={`${PREFIXE}-magasin`}>
              Magasin de rattachement
            </Label>
            <select
              id={`${PREFIXE}-magasin`}
              value={magasin}
              onChange={(e) => setMagasin(e.target.value)}
              aria-invalid={decritMagasin ? true : undefined}
              aria-describedby={decritMagasin}
              className="flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground"
            >
              <option value="">Choisir un magasin</option>
              {magasins.map((choix) => (
                <option key={choix.id} value={choix.id}>
                  {choix.nom} ({choix.code})
                </option>
              ))}
            </select>
            <ErreurDuChamp champ="magasin" message={refus?.champs.magasin} />
          </div>
        )}
        <ChampTexte
          id={`${PREFIXE}-nom`}
          libelle="Nom"
          value={nom}
          onChange={(e) => setNom(e.target.value)}
          autoComplete="off"
          erreur={refus?.champs.nom}
        />
      </Card>
      <BarreValidation
        resume={
          <>
            <strong className="text-foreground">
              {nom.trim() || "Site sans nom"}
            </strong>
            {`, ${NATURES[nature].toLowerCase()}`}
          </>
        }
      >
        <Button type="submit" disabled={enCours}>
          Enregistrer le site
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
    champs: ["nom"],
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
      <MessageRefus
        prefixe={PREFIXE}
        titre="Le site n'est pas modifié."
        refus={refus}
        champsAffiches={["nom"]}
      />
      <MessageInchange visible={inchange} />
      <Card className="max-w-xl">
        <ChampTexte
          id={`${PREFIXE}-nom`}
          libelle="Nom"
          value={nom}
          onChange={(e) => setNom(e.target.value)}
          autoComplete="off"
          erreur={refus?.champs.nom}
        />
      </Card>
      <BarreValidation
        resume={<strong className="text-foreground">{site.code}</strong>}
      >
        <Button type="submit" disabled={enCours}>
          Enregistrer le site
        </Button>
      </BarreValidation>
    </form>
  );
}
