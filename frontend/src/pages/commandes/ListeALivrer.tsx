import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "@/api/client";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Page } from "@/coque/Page";
import { useSession } from "@/coque/moi";
import { nomDeLaCommande } from "@/pages/commandes/commandes";
import { cheminLivraison } from "@/pages/commandes/livraison";
import { lireRefus, RefusLu } from "@/pages/saisie";
import { dateHeureCourte, nombreLisible } from "@/stock/formats";
import { nomAvecNature } from "@/lib/sites";
import { TITRE_DE_BLOC } from "@/components/LienDeLigne";

const FIL = [{ texte: "Accueil", chemin: "/" }];
const PAR_PAGE = 50;

/**
 * « Livrer » (E-4, maquette livrer.html) : les commandes pas encore soldées,
 * celles du magasin courant s'il en est un, sinon toutes celles du périmètre
 * (le serveur filtre). L'API ne rend pas le reste par commande : l'état se
 * lit de ses dates, « Jamais livrée » ou « En cours de livraison » (T319).
 */
export function ListeALivrer() {
  const site = useSession()?.site ?? null;
  const magasin = site?.nature === "magasin" ? site : null;
  const [page, setPage] = useState(1);
  const liste = useQuery({
    queryKey: ["commandes", "ouvertes", magasin?.id ?? null, page],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/commandes", {
        params: {
          query: {
            etat: "ouvertes",
            page,
            par_page: PAR_PAGE,
            ...(magasin ? { magasin: magasin.id } : {}),
          },
        },
      });
      if (error || !data) throw new RefusLu(lireRefus(response.status, error));
      return data;
    },
  });

  const ou = magasin
    ? ` du ${nomAvecNature(magasin.nom, "magasin", false)}`
    : "";
  const pages = liste.data ? Math.ceil(liste.data.total / PAR_PAGE) : 1;
  return (
    <Page titre="Livrer" fil={FIL}>
      {liste.isError && !liste.data ? (
        <Alert variant="refus">
          <AlertTitle>Les commandes ne se chargent pas</AlertTitle>
          <AlertDescription>
            {liste.error instanceof RefusLu
              ? liste.error.refus.detail
              : "La connexion a coupé : la liste ne s'est pas lue. Vérifiez la connexion, puis rechargez la page."}
          </AlertDescription>
        </Alert>
      ) : !liste.data ? (
        <Alert>
          <AlertDescription>Chargement des commandes…</AlertDescription>
        </Alert>
      ) : (
        <Card aria-labelledby="titre-a-livrer">
          <h2 id="titre-a-livrer" className="text-lg font-bold">
            Commandes à livrer{ou} : {nombreLisible(liste.data.total)}
          </h2>
          {liste.data.elements.length === 0 ? (
            <p>
              Aucune commande n'attend de livraison
              {ou}.{" "}
              <Link
                to="/commandes/nouvelle"
                className="inline-block py-2 text-bleu underline underline-offset-4"
              >
                Nouvelle commande
              </Link>
            </p>
          ) : (
            <ul className="divide-y divide-input">
              {liste.data.elements.map((commande) => (
                <li key={commande.id}>
                  <Link
                    to={cheminLivraison(commande.id)}
                    className="group flex min-h-11 flex-wrap items-center justify-between gap-x-4 gap-y-1 py-3 hover:bg-accent"
                  >
                    <span className="min-w-0">
                      <span className={`block ${TITRE_DE_BLOC}`}>
                        {commande.client_nom}
                      </span>
                      <span className="block text-sm text-muted-foreground">
                        {nomDeLaCommande(commande.numero)},{" "}
                        {dateHeureCourte(commande.date_reelle)}
                        {magasin
                          ? ""
                          : `, ${nomAvecNature(commande.magasin_nom, "magasin", false)}`}
                      </span>
                    </span>
                    <span className="text-sm font-semibold">
                      {commande.figee_le
                        ? "En cours de livraison"
                        : "Jamais livrée"}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {pages > 1 && (
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={page <= 1}
                onClick={() => setPage((avant) => avant - 1)}
              >
                Précédentes
              </Button>
              <span>
                Page {page} sur {pages}
              </span>
              <Button
                type="button"
                variant="outline"
                disabled={page >= pages}
                onClick={() => setPage((avant) => avant + 1)}
              >
                Suivantes
              </Button>
            </div>
          )}
        </Card>
      )}
    </Page>
  );
}
