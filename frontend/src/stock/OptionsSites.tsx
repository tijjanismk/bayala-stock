import { nomDuSite, TOUS, type Site } from "./donnees";

/**
 * Les sites lus en options, puis « Tous mes sites ». Un site choisi dans
 * l'adresse mais absent de la liste garde son option, pour que la liste dise
 * ce que l'écran demande (le serveur juge s'il est lisible).
 */
export function OptionsSites({
  sites,
  choisi,
}: {
  sites: Site[] | undefined;
  choisi: string;
}) {
  const absent =
    choisi !== TOUS && !sites?.some((site) => String(site.id) === choisi);
  return (
    <>
      {sites?.map((site) => (
        <option key={site.id} value={site.id}>
          {site.nom}
          {site.archive ? " (archivé)" : ""}
        </option>
      ))}
      {absent && (
        <option value={choisi}>{nomDuSite(sites, Number(choisi))}</option>
      )}
      <option value={TOUS}>Tous mes sites</option>
    </>
  );
}
