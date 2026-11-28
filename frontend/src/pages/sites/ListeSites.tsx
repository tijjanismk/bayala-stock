import { Link } from "react-router";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Page } from "@/coque/Page";
import { Etat, MessageDeRetour } from "@/pages/referentiels/Formulaire";
import { compter } from "@/pages/referentiels/recherche";
import { NATURES, ranger, useSites, type Site } from "@/pages/sites/donnees";

/**
 * Liste des sites (E-13) : chaque magasin, puis ses dépôts en retrait,
 * archivés compris, avec leur état en mots. Le nom mène à la fiche.
 */
export function ListeSites() {
  const { data, error } = useSites();
  const groupes = data ? ranger(data) : [];
  const nomDuMagasin = new Map(
    (data ?? [])
      .filter((site) => site.nature === "magasin")
      .map((site) => [site.id, site.nom]),
  );

  let legende = "Lecture des sites…";
  if (data) {
    const magasins = data.filter((s) => s.nature === "magasin").length;
    legende = `${compter(magasins, "magasin", "magasins")} et ${compter(
      data.length - magasins,
      "dépôt",
      "dépôts",
    )}`;
  }

  function ligne(site: Site, enRetrait: boolean) {
    const nature =
      site.nature === "depot" && site.magasin != null
        ? `Dépôt de ${nomDuMagasin.get(site.magasin) ?? "magasin non lu"}`
        : NATURES[site.nature];
    return (
      <TableRow key={site.id}>
        <th
          scope="row"
          className={`py-0 pr-3 text-left ${enRetrait ? "pl-8 font-normal" : "pl-3 font-semibold"}`}
        >
          <Link
            to={`/sites/${site.id}`}
            className="inline-block min-h-11 py-2.5 text-bleu underline underline-offset-4"
          >
            {site.nom}
          </Link>
        </th>
        <TableCell className="whitespace-nowrap">{site.code}</TableCell>
        <TableCell>{nature}</TableCell>
        <TableCell>
          <Etat archive={site.archive} />
        </TableCell>
      </TableRow>
    );
  }

  return (
    <Page
      titre="Sites"
      sousTitre="Les magasins et leurs dépôts"
      fil={[{ texte: "Accueil", chemin: "/" }]}
    >
      <MessageDeRetour />
      <div>
        <Button asChild>
          <Link to="/sites/nouveau" className="no-underline">
            Nouveau site
          </Link>
        </Button>
      </div>
      {error ? (
        <Alert variant="refus">
          <AlertTitle>La liste des sites n'a pas pu être lue.</AlertTitle>
          <p>{error.message}</p>
        </Alert>
      ) : (
        <Table aria-busy={!data || undefined} aria-labelledby="titre-sites">
          <TableCaption id="titre-sites">{legende}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>Site</TableHead>
              <TableHead>Code</TableHead>
              <TableHead>Nature</TableHead>
              <TableHead>État</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {groupes.flatMap((groupe) => [
              ...(groupe.magasin ? [ligne(groupe.magasin, false)] : []),
              ...groupe.depots.map((depot) => ligne(depot, true)),
            ])}
          </TableBody>
        </Table>
      )}
    </Page>
  );
}
