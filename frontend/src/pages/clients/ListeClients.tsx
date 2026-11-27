import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
import { exiger } from "@/pages/referentiels/erreurs";
import { Etat, MessageDeRetour } from "@/pages/referentiels/Formulaire";
import {
  compter,
  PAR_PAGE,
  useRecherche,
} from "@/pages/referentiels/recherche";

/**
 * Liste des clients (E-2, `clients.html`) : recherche dans le nom ou le
 * téléphone dès deux caractères ; archivés compris, avec leur état (T237).
 */
export function ListeClients() {
  const { terme, envoye, changer } = useRecherche();
  const { data, error, isPlaceholderData } = useQuery({
    queryKey: ["clients", "liste", envoye],
    queryFn: () =>
      exiger(
        api.GET("/api/clients", {
          params: {
            query: {
              recherche: envoye || undefined,
              archives: "inclus",
              par_page: PAR_PAGE,
            },
          },
        }),
      ),
    placeholderData: keepPreviousData,
  });

  // Pendant qu'une nouvelle recherche charge, les anciennes lignes restent
  // affichées, mais la légende ne donne pas leur nombre pour le nouveau terme.
  let legende = envoye
    ? `Recherche de « ${envoye} »…`
    : "Recherche des clients…";
  if (data && !isPlaceholderData) {
    const trouves = compter(data.total, "client trouvé", "clients trouvés");
    if (envoye) legende = `${trouves} pour « ${envoye} »`;
    else if (data.total > data.elements.length)
      legende = `Les ${data.elements.length} premiers clients par nom, sur ${data.total.toLocaleString("fr-FR")}`;
    else legende = `${compter(data.total, "client", "clients")}, par nom`;
  }

  return (
    <Page
      titre="Clients"
      sousTitre="Communs à tous les magasins"
      fil={[{ texte: "Accueil", chemin: "/" }]}
    >
      <MessageDeRetour />
      <div>
        <Button asChild>
          <Link to="/clients/nouveau" className="no-underline">
            Nouveau client
          </Link>
        </Button>
      </div>
      <div className="flex max-w-xl flex-col gap-1.5">
        <Label htmlFor="recherche">Chercher un client</Label>
        <Input
          type="search"
          id="recherche"
          value={terme}
          onChange={(evenement) => changer(evenement.target.value)}
          aria-describedby="aide-recherche"
          autoComplete="off"
        />
        <span id="aide-recherche" className="text-sm text-muted-foreground">
          Nom ou téléphone, dès deux lettres.
        </span>
      </div>
      <p role="status" className="sr-only">
        {data && !isPlaceholderData ? legende : ""}
      </p>
      {error ? (
        <Alert variant="refus">
          <AlertTitle>La liste des clients n'a pas pu être lue.</AlertTitle>
          <p>{error.message}</p>
        </Alert>
      ) : (
        <Table
          aria-busy={isPlaceholderData || undefined}
          aria-labelledby="titre-clients"
        >
          <TableCaption id="titre-clients">{legende}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead>Client</TableHead>
              <TableHead>Téléphone</TableHead>
              <TableHead>Quartier</TableHead>
              <TableHead>État</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data?.elements.map((client) => (
              <TableRow key={client.id}>
                <th scope="row" className="px-3 py-0 text-left font-normal">
                  <Link
                    to={`/clients/${client.id}`}
                    className="inline-block min-h-11 py-2.5 text-bleu underline underline-offset-4"
                  >
                    {client.nom}
                  </Link>
                </th>
                <TableCell className="whitespace-nowrap">
                  {client.telephone}
                </TableCell>
                <TableCell>{client.quartier}</TableCell>
                <TableCell>
                  <Etat archive={client.archive} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {data && !isPlaceholderData && data.total > data.elements.length && (
        <p className="text-muted-foreground">
          Seuls les {data.elements.length} premiers s'affichent : précisez la
          recherche par le nom ou le téléphone.
        </p>
      )}
    </Page>
  );
}
