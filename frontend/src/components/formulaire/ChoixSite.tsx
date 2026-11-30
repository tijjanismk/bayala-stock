import { Champ, ValeurLue } from "@/components/formulaire/Champ";
import { type Site } from "@/pages/saisie";

const CLASSE_LISTE =
  "flex min-h-11 w-full rounded-md border border-input bg-card px-3 py-2 text-base text-foreground";

/**
 * Le site du geste, dans une liste : les sites où l'utilisateur peut écrire.
 * Rien n'est affiché s'il n'y en a qu'un (voir `SiteDuGeste` pour le dire).
 */
export function ChoixSite({
  sites,
  site,
  onChange,
  libelle = "Site",
  id = "site-du-geste",
}: {
  sites: Site[];
  site: Site | undefined;
  onChange: (id: number) => void;
  libelle?: string;
  id?: string;
}) {
  if (sites.length < 2) return null;
  return (
    <Champ id={id} libelle={libelle}>
      {(attributs) => (
        <select
          {...attributs}
          value={site?.id ?? ""}
          onChange={(evenement) => onChange(Number(evenement.target.value))}
          className={CLASSE_LISTE}
        >
          {sites.map((choix) => (
            <option key={choix.id} value={choix.id}>
              {choix.nom} ({choix.code})
            </option>
          ))}
        </select>
      )}
    </Champ>
  );
}

/**
 * Le site d'un geste dans l'en-tête du document (E-23) : une liste s'il y a
 * plusieurs sites où écrire, sa valeur lue sinon, à la même place.
 */
export function SiteDuGeste({
  sites,
  site,
  onChange,
  libelle = "Site",
}: {
  sites: Site[];
  site: Site;
  onChange: (id: number) => void;
  libelle?: string;
}) {
  return sites.length > 1 ? (
    <ChoixSite
      sites={sites}
      site={site}
      onChange={onChange}
      libelle={libelle}
    />
  ) : (
    <ValeurLue libelle={libelle}>
      <p>{site.nom}</p>
    </ValeurLue>
  );
}
