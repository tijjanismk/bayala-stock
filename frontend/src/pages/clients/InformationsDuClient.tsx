import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import type { Client } from "@/pages/clients/FormulaireClient";
import {
  cheminNouvelleCommande,
  cheminRapport,
  type GestesPermis,
} from "@/pages/clients/gestes-du-client";

/** Le premier champ du formulaire de la fiche (`FormulaireClient`, préfixe « client »). */
const PREMIER_CHAMP = "client-nom";

/**
 * Ce qu'on sait du client, en lecture, et les gestes qui partent de lui
 * (E-42) : « Nouvelle commande » (client déjà choisi), « Rapport du client »,
 * « Modifier la fiche » (mène au formulaire, plus bas). Rien ne s'y saisit.
 */
export function InformationsDuClient({
  client,
  gestes,
}: {
  client: Client;
  gestes: GestesPermis;
}) {
  const vide = (texte: string) => texte.trim() || "Non renseigné";
  return (
    <Card aria-labelledby="titre-informations">
      <h2 id="titre-informations" className="text-lg font-bold">
        Informations
      </h2>
      <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-2 sm:gap-x-6 [&_dd]:break-words">
        <dt className="font-semibold">Code</dt>
        <dd>{client.code}</dd>
        <dt className="font-semibold">Téléphone</dt>
        <dd>{vide(client.telephone)}</dd>
        <dt className="font-semibold">Quartier</dt>
        <dd>{vide(client.quartier)}</dd>
        <dt className="font-semibold">État</dt>
        <dd>{client.archive ? "Archivé" : "Actif"}</dd>
      </dl>
      <div className="flex flex-wrap gap-2 pas-a-l-impression">
        {/* Un client archivé n'est plus proposé à la saisie (E-37). */}
        {gestes.nouvelleCommande && !client.archive && (
          <Button asChild>
            <Link to={cheminNouvelleCommande(client.id)}>
              Nouvelle commande
            </Link>
          </Button>
        )}
        <Button asChild variant="outline">
          <Link to={cheminRapport(client.id)}>Rapport du client</Link>
        </Button>
        {gestes.modifier && (
          <Button
            type="button"
            variant="outline"
            onClick={() => {
              const champ = document.getElementById(PREMIER_CHAMP);
              champ?.scrollIntoView?.({ block: "center" });
              champ?.focus({ preventScroll: true });
            }}
          >
            Modifier la fiche
          </Button>
        )}
      </div>
    </Card>
  );
}
