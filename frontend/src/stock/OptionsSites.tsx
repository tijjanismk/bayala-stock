import { TOUS, type Site } from "./donnees";

/** Les sites lus en options, puis « Tous mes sites ». */
export function OptionsSites({ sites }: { sites: Site[] | undefined }) {
  return (
    <>
      {sites?.map((site) => (
        <option key={site.id} value={site.id}>
          {site.nom}
          {site.archive ? " (archivé)" : ""}
        </option>
      ))}
      <option value={TOUS}>Tous mes sites</option>
    </>
  );
}
