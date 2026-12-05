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
  CHOIX_DU_REGLAGE,
  NATURES,
  nomProposeDuPremierEntrepot,
  REGLAGE,
  useRafraichirSites,
  type Site,
  type SiteCree,
  type SiteEnregistre,
} from "@/pages/sites/donnees";

const PREFIXE = "site";
const ID_REGLAGE = `${PREFIXE}-vend_son_stock`;
type Nature = Site["nature"];

// Dans l'ordre de l'écran : le bandeau des refus le suit.
const LIBELLES_CREATION = {
  nature: "Nature",
  nom: "Nom",
  magasin: "Magasin de rattachement",
  nom_depot: "Nom de son premier entrepôt",
  vend_son_stock: REGLAGE,
};
const CHAMPS_CREATION = Object.keys(LIBELLES_CREATION);
const LIBELLES_DU_NOM = { nom: "Nom" };
const LIBELLES_AVEC_REGLAGE = { ...LIBELLES_DU_NOM, vend_son_stock: REGLAGE };
const CHAMPS_MODIFICATION = Object.keys(LIBELLES_AVEC_REGLAGE);

/**
 * Le réglage d'un magasin (ADR 0023, E-28) : deux choix, celui qu'on lui donne
 * coché, aucun si `valeur` est nul. Le refus du serveur se lit dessous, relié
 * au groupe et à chaque choix ; le premier choix porte l'`id` où va le focus.
 */
function ChoixDuReglage({
  valeur,
  onChange,
  erreur,
}: {
  valeur: boolean | null;
  onChange: (valeur: boolean) => void;
  erreur?: string;
}) {
  const decrit = erreur ? `${ID_REGLAGE}-erreur` : undefined;
  return (
    <fieldset
      role="radiogroup"
      aria-labelledby={`${ID_REGLAGE}-libelle`}
      aria-describedby={decrit}
      aria-invalid={erreur ? true : undefined}
      className="min-w-0 space-y-1.5"
    >
      <legend id={`${ID_REGLAGE}-libelle`} className="mb-1.5 font-semibold">
        {REGLAGE}
      </legend>
      <div className="flex flex-col">
        {CHOIX_DU_REGLAGE.map((choix, rang) => (
          <label
            key={String(choix.valeur)}
            className="flex min-h-11 cursor-pointer items-center gap-2 py-1.5"
          >
            <input
              type="radio"
              id={rang === 0 ? ID_REGLAGE : undefined}
              name={ID_REGLAGE}
              className="size-5 shrink-0 accent-bleu"
              checked={valeur === choix.valeur}
              onChange={() => onChange(choix.valeur)}
              aria-describedby={decrit}
            />
            {choix.texte}
          </label>
        ))}
      </div>
      {erreur && (
        <MessageDeChamp id={`${ID_REGLAGE}-erreur`}>{erreur}</MessageDeChamp>
      )}
    </fieldset>
  );
}

/**
 * Création d'un site (E-13, refaite en E-22 : `formulaires/site.html`) :
 * la nature en boutons côte à côte, puis le nom et, pour un dépôt, son
 * magasin, en deux colonnes dès 768 px. Nom, nature, et pour un dépôt son magasin
 * choisi parmi les magasins actifs. Pas de code : le serveur le génère
 * (ADR 0017, M-16) et le rend, l'écran le montre ensuite. L'écran ne juge
 * rien : un dépôt sans magasin part tel quel, le serveur le refuse sous le
 * champ ; un refus sur un champ non affiché (le code) va en tête.
 *
 * Un magasin (E-28, ADR 0023) part du même geste avec son réglage, aucun
 * choix coché d'avance, et le nom de son premier entrepôt : proposé d'après
 * le nom du magasin tant qu'on n'y touche pas, envoyé tel qu'il se lit ;
 * vidé, il ne part pas et le serveur le nomme (T805).
 */
export function NouveauSiteFormulaire({
  magasins,
  onEnregistre,
}: {
  /** Les magasins actifs, proposés pour rattacher un dépôt. */
  magasins: Site[];
  onEnregistre: (site: SiteCree) => void;
}) {
  const [nom, setNom] = useState("");
  const [nature, setNature] = useState<Nature>("magasin");
  const [magasin, setMagasin] = useState("");
  const [vendSonStock, setVendSonStock] = useState<boolean | null>(null);
  // `null` : pas encore touché, le nom proposé suit celui du magasin.
  const [nomDepotSaisi, setNomDepotSaisi] = useState<string | null>(null);
  const nomDepot = nomDepotSaisi ?? nomProposeDuPremierEntrepot(nom);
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
              : {
                  vend_son_stock: vendSonStock,
                  ...(nomDepot.trim() ? { nom_depot: nomDepot } : {}),
                }),
          },
        }),
      ),
    apres: async (site: SiteCree) => {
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
    <form noValidate onSubmit={soumettre} className="space-y-4">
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
                  : "Entrepôt : rattaché à un magasin"}
              </label>
            ))}
          </div>
          {erreurNature && (
            <MessageDeChamp id={`${PREFIXE}-nature-erreur`}>
              {erreurNature}
            </MessageDeChamp>
          )}
        </fieldset>
        <div className="grid gap-3 md:grid-cols-2 md:items-start">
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
          {nature === "depot" ? (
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
          ) : (
            <Champ
              id={`${PREFIXE}-nom_depot`}
              libelle="Nom de son premier entrepôt"
              facultatif
              aide="Créé avec le magasin. Vide : « Entrepôt » suivi du nom du magasin."
              erreur={refus?.champs.nom_depot}
            >
              {(attributs) => (
                <Input
                  {...attributs}
                  value={nomDepot}
                  onChange={(e) => setNomDepotSaisi(e.target.value)}
                  autoComplete="off"
                />
              )}
            </Champ>
          )}
        </div>
        {/* Pas `required` dans le schéma, mais exigé pour un magasin : le
            serveur le juge, sous le champ (ADR 0023). */}
        {nature === "magasin" && (
          <ChoixDuReglage
            valeur={vendSonStock}
            onChange={setVendSonStock}
            erreur={refus?.champs.vend_son_stock}
          />
        )}
      </Card>
      <BarreValidation
        resume={
          <>
            <strong className="text-foreground">
              {nom.trim()
                ? nomAvecNature(nom.trim(), nature)
                : `${NATURES[nature]}, nom à saisir`}
            </strong>
            {nature === "magasin" && " et son premier entrepôt"}
          </>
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
 * Modification d'un site (E-13) : le nom se modifie ; code, nature et magasin
 * ne changent pas (A-14) et s'affichent en texte sur la fiche. Le réglage
 * d'un magasin (E-28, ADR 0023) ne se montre en écriture qu'à qui peut le
 * changer (`reglageModifiable` : le superutilisateur, dit par `/api/moi`) ;
 * le serveur juge, son refus se lit sous le champ. Seul ce qui a changé part.
 */
export function ModifierSiteFormulaire({
  site,
  reglageModifiable,
  onEnregistre,
}: {
  site: Site;
  reglageModifiable: boolean;
  onEnregistre: (site: SiteEnregistre) => void;
}) {
  const reglageLu = site.vend_son_stock ?? null;
  const [nom, setNom] = useState(site.nom);
  const [vendSonStock, setVendSonStock] = useState(reglageLu);
  const [inchange, setInchange] = useState(false);
  const rafraichir = useRafraichirSites();
  const changes = {
    ...(nom !== site.nom ? { nom } : {}),
    ...(reglageModifiable && vendSonStock !== reglageLu
      ? { vend_son_stock: vendSonStock }
      : {}),
  };

  const { refus, enCours, envoyer } = useEnvoi({
    cle: ["sites", "modification"],
    prefixe: PREFIXE,
    champs: CHAMPS_MODIFICATION,
    envoyer: () =>
      exiger(
        api.PATCH("/api/sites/{site_id}", {
          params: { path: { site_id: site.id } },
          body: changes,
        }),
      ),
    apres: async (enregistre: SiteEnregistre) => {
      await rafraichir();
      onEnregistre(enregistre);
    },
  });

  function soumettre(evenement: FormEvent) {
    evenement.preventDefault();
    const rien = Object.keys(changes).length === 0;
    setInchange(rien);
    if (!rien) envoyer();
  }

  return (
    <form noValidate onSubmit={soumettre} className="space-y-4">
      <RefusDuFormulaire
        prefixe={PREFIXE}
        titre="Le site n'est pas modifié."
        refus={refus}
        libelles={reglageModifiable ? LIBELLES_AVEC_REGLAGE : LIBELLES_DU_NOM}
      />
      <MessageInchange visible={inchange} />
      <Card className="max-w-3xl">
        <div className="grid gap-3 md:grid-cols-2">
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
        {reglageModifiable && (
          <ChoixDuReglage
            valeur={vendSonStock}
            onChange={setVendSonStock}
            erreur={refus?.champs.vend_son_stock}
          />
        )}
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
